# pyright: reportUnnecessaryTypeIgnoreComment=false
import json
import os
import subprocess
import tempfile
from collections.abc import Generator
from contextlib import contextmanager
from typing import cast

import dbus  # pyright:ignore [reportMissingTypeStubs]

from .console import bytes_to_stderr


def baseImage(systemFile: str = "/etc/system/Systemfile") -> str:
    from .podman import base_images  # noqa: PLC0415

    results = list(base_images(systemFile))
    if not results:
        raise RuntimeError("No FROM statement in the Systemfile")

    if len(results) > 1:
        raise RuntimeError(
            "Multiple FROM statements are not currently supported in a Systemfile"
        )

    return results[0]


def system_kernelCommandLine() -> str:
    if os.path.exists("/etc/system/commandline"):
        with open("/etc/system/commandline") as f:
            return f.read().strip()

    return ""


def checkupdates(image: str | None = None) -> list[str]:
    from .ostree import current_deployment  # noqa: PLC0415
    from .podman import (  # noqa: PLC0415
        context_hash,
        image_labels,
        system_hash,
    )

    if image is None:
        image = baseImage()

    updates: list[str] = []
    new_hash = context_hash(f"KARGS={system_kernelCommandLine()}".encode())
    current_hash = system_hash()
    if new_hash != current_hash:
        updates.append(f"Systemfile {current_hash[:9]} -> {new_hash[:9]}")

    remote_labels = image_labels(image, remote=True)
    with open("/usr/lib/os-release") as f:
        local_info = {
            x[0]: x[1]
            for x in [
                x.strip().split("=", 1)
                for x in f
                if x.startswith(("VERSION_ID=", "VERSION="))
            ]
        }

    local_id = local_info.get("VERSION_ID", "0")
    remote_id = remote_labels.get("os-release.VERSION_ID", "0")
    if local_id != remote_id:
        remote_version = remote_labels.get("os-release.VERSION", "0")
        local_version = local_info.get("VERSION", "0")
        updates.append(
            f"{image} {local_version}.{local_id} -> {remote_version}.{remote_id}"
        )

    system_updates: list[str] = []
    deployment = current_deployment()
    try:
        system_updates = (
            deployment.nspawn_output(
                "bash",
                "-ec",
                "\n".join(
                    [
                        "chronic /usr/lib/system/initialize_pacman",
                        "checkupdates",
                    ]
                ),
                etc="overlay",
                overlays=["+/var/lib/system::/var/lib/system"],
            )
            .strip()
            .decode("utf-8")
            .splitlines()
        )

    except subprocess.CalledProcessError as e:
        if e.returncode != 2:
            raise

    version_changes: dict[str, tuple[str, str]] = {}
    for pkg, change in [x.split(" ", 1) for x in system_updates if " " in x]:
        if " " not in change:
            continue

        fromv, tov = change.split(" -> ", 1)
        version_changes[pkg] = fromv, tov

    removals: dict[str, str] = {}
    additions: dict[str, str] = {}
    remote_packages = remote_labels.get("packages", "")
    remote_pkgs: dict[str, str] = {}
    for line in remote_packages.splitlines():
        if " " not in line:
            continue

        pkg, ver = line.split(" ", 1)
        remote_pkgs[pkg] = ver

    image_packages = deployment.imagePackages
    deployment_packages = deployment.packages
    local_pkgs = image_packages or deployment_packages

    for pkg, value in local_pkgs.items():
        if pkg in version_changes:
            continue

        if pkg not in remote_pkgs:
            removals[pkg] = value

        elif remote_pkgs[pkg] != value:
            version_changes[pkg] = value, remote_pkgs[pkg]

    for pkg, value in remote_pkgs.items():
        if pkg in version_changes or pkg in local_pkgs:
            continue

        additions[pkg] = value

    user_pkgs = {
        k: v
        for k, v in deployment_packages.items()
        if k not in image_packages and k not in remote_pkgs
    }
    mirrorlist_str = remote_labels.get("mirrorlist", "")
    if mirrorlist_str and user_pkgs:
        mirrorlist_urls = (
            cast(list[str], json.loads(mirrorlist_str)) if mirrorlist_str else []
        )
        mirrorlist_content = "\n".join(f"Server = {url}" for url in mirrorlist_urls)
        mirrorlist_path: str | None = None
        packages_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".mirrorlist", delete=False
            ) as f:
                _ = f.write(mirrorlist_content)
                mirrorlist_path = f.name

            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".packages", delete=False
            ) as f:
                packages_path = f.name
                for pkg in user_pkgs:
                    _ = f.write(f"{pkg}\n")

            packages_script: list[str] = [
                "set -e",
                "overlay_dir=$(mktemp -d)",
                'mkdir -p "$overlay_dir/upper" "$overlay_dir/work"',
                'mount -t overlay overlay -o lowerdir=/usr/lib/pacman,upperdir="$overlay_dir/upper",workdir="$overlay_dir/work" /usr/lib/pacman',
                "chronic pacman -Sy",
                "error_dir=$(mktemp -d)",
                "c(){",
                "  output=$(pacman -Sp --print-format '%n %v' \"$1\" 2>&1)",
                "  ret=$?",
                "  if [ $ret -ne 0 ]; then",
                "    case $output in",
                "      'error: target not found:'*) echo \"$output\" >&2;;",
                "      *'could not satisfy dependencies'*|*'failed to prepare transaction'*)",
                "        version=$(pacman -Si \"$1\" 2>/dev/null | grep '^Version' | awk '{print $3}')",
                '        if [ -n "$version" ]; then',
                '          echo "$1 $version"',
                "        else",
                '          echo "$output" >&2',
                "        fi",
                "        ;;",
                '      *) echo "$output" > "${error_dir}/${BASHPID}";;',
                "    esac",
                "  else",
                '    echo "$output"',
                "  fi",
                "}",
                "export -f c",
                "export error_dir",
                "cat /tmp/packages | xargs -rn 1 -P $(nproc) bash -c 'c \"$@\"' _",
                "umount /usr/lib/pacman",
                'rm -rf "$overlay_dir"',
                'if ls "$error_dir"/* >/dev/null 2>&1; then',
                '  cat "$error_dir"/*',
                '  rm -rf "$error_dir"',
                "  exit 1",
                "fi",
                'rm -rf "$error_dir"',
            ]
            output = (
                deployment.nspawn_output(
                    "sh",
                    "-ec",
                    "\n".join(packages_script),
                    binds=[
                        f"{packages_path}:/tmp/packages",
                        f"{mirrorlist_path}:/etc/pacman.d/mirrorlist",
                    ],
                )
                .strip()
                .decode("utf-8")
            )

            for line in output.splitlines():
                if " " not in line:
                    continue

                name, version = line.split(" ", 1)
                if name not in deployment_packages:
                    if name not in additions:
                        additions[name] = version

                elif (
                    name not in version_changes and deployment_packages[name] != version
                ):
                    version_changes[name] = deployment_packages[name], version

        finally:
            if mirrorlist_path is not None:
                os.unlink(mirrorlist_path)

            if packages_path is not None:
                os.unlink(packages_path)

    return (
        updates
        + [
            f"{k} {' -> '.join(version_changes[k])}"
            for k in sorted(version_changes.keys())
        ]
        + [f"{k} - -> {additions[k]}" for k in sorted(additions.keys())]
        + [f"{k} {removals[k]} -> -" for k in sorted(removals.keys())]
    )


def is_root() -> bool:
    return os.geteuid() == 0


@contextmanager
def inhibit(
    what: str,
    who: str,
    why: str,
    mode: str,
) -> Generator[int | None]:
    try:
        fd = cast(
            int,
            dbus.Interface(
                dbus.SystemBus().get_object(  # pyright:ignore [reportUnknownMemberType]
                    "org.freedesktop.login1",
                    "/org/freedesktop/login1",
                ),
                "org.freedesktop.login1.Manager",
            )
            .Inhibit(  # pyright:ignore [reportUnknownMemberType, reportUnknownVariableType]
                what, who, why, mode
            )
            .take(),
        )

    except dbus.exceptions.DBusException as e:
        bytes_to_stderr(f"Failed to acquire inhibitor: {e}\n".encode())
        yield None
        return

    try:
        yield fd

    finally:
        os.close(fd)
