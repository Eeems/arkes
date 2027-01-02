import atexit
import os
import shutil
import sys
from argparse import (
    ArgumentParser,
    Namespace,
)
from datetime import datetime
from typing import (
    Any,
    cast,
)

from .. import (
    OS_NAME,
    ROOTFS_PATH,
    SYSTEM_PATH,
)
from ..exec import execute
from ..podman import (
    export,
    layers_arg,
    podman,
    storage_graph_driver,
    storage_graph_root,
    storage_run_root,
)
from ..system import (
    baseImage,
    is_root,
)

kwds = {"help": "Build a bootable ISO image to install your system"}


def register(_: ArgumentParser) -> None:
    pass


def command(_: Namespace) -> None:
    if not is_root():
        print("Must be run as root", file=sys.stderr)
        sys.exit(1)

    name = iso()
    print(f"ISO Created: {name}")


def iso() -> str:
    cwd = os.getcwd()
    os.chdir(SYSTEM_PATH)
    if os.path.exists("archiso"):
        shutil.rmtree("archiso")

    if os.path.exists("work"):
        shutil.rmtree("work")

    cache = "/var/cache/pacman"
    if not os.path.exists(cache):
        os.makedirs(cache, exist_ok=True)

    dkms_cache = "/var/cache/dkms"
    if not os.path.exists(dkms_cache):
        os.makedirs(dkms_cache, exist_ok=True)

    uuid = datetime.now().strftime("%Y-%m-%d-%H-%M-%S-00")
    buildImage = baseImage()

    os.chdir("/etc/system")
    podman(
        "build",
        layers_arg(),
        f"--build-arg=UUID={uuid}",
        f"--build-arg=BASE_IMAGE={buildImage}",
        "--cap-add=SYS_ADMIN",
        "--force-rm",
        "--pull=never",
        f"--volume={cache}:{cache}",
        f"--volume={dkms_cache}:{dkms_cache}",
        f"--tag=system:iso-{uuid}",
        "--file=/etc/system/Isofile",
    )
    os.chdir(SYSTEM_PATH)
    exitFunc1 = atexit.register(podman, "rmi", f"system:iso-{uuid}")
    if os.path.exists(ROOTFS_PATH):
        shutil.rmtree(ROOTFS_PATH)

    with export(
        f"iso-{uuid}",
        workingDir=SYSTEM_PATH,
    ) as t:
        if not os.path.exists(ROOTFS_PATH):
            os.makedirs(ROOTFS_PATH, exist_ok=True)

        t.extractall(ROOTFS_PATH, numeric_owner=True, filter="fully_trusted")

    atexit.unregister(exitFunc1)
    podman("rmi", f"system:iso-{uuid}")
    dest_storage = os.path.join(ROOTFS_PATH, "var/lib/containers/storage")
    if os.path.isdir("/host-storage"):
        src_root = "/host-storage"
        src_runroot = "/host-runroot"
        driver = os.environ.get("HOST_STORAGE_DRIVER", "overlay")

    else:
        src_root = storage_graph_root()
        src_runroot = storage_run_root()
        driver = storage_graph_driver()

    execute(
        "skopeo",
        "--insecure-policy",
        "copy",
        f"containers-storage:[{driver}@{src_root}+{src_runroot}]{buildImage}",
        f"containers-storage:[overlay@{dest_storage}+/tmp/podman-runroot]{buildImage}",
    )
    _ = shutil.copytree(os.path.join(ROOTFS_PATH, "etc/system/archiso"), "archiso")
    for path in [
        "loader/entries/01-archiso-x86_64-linux.conf",
        "grub/grub.cfg",
        "syslinux/syslinux-linux.cfg",
    ]:
        with open(os.path.join("archiso", path), "r+") as f:
            content = f.read()
            _ = f.seek(0)
            _ = f.truncate()
            _ = f.write(content.replace("%UUID%", uuid))

    execute(
        "mksquashfs", ROOTFS_PATH, "archiso/arkes/x86_64/airootfs.sfs", "-comp", "zstd"
    )
    _ = shutil.copy2(os.path.join(ROOTFS_PATH, "etc/system/efiboot.img"), "efiboot.img")
    _ = execute(
        "umount", "--recursive", os.path.join(dest_storage, "overlay"), check=False
    )
    shutil.rmtree(ROOTFS_PATH)

    parts = buildImage.split(":")
    variant = parts[-1] if len(parts) == 2 else "latest"
    name = f"{OS_NAME}-{variant}-{uuid}.iso"
    # fmt: off
    execute(
        "xorriso",
        "-volume_date", "uuid", uuid.replace("-", ""),
        "-as", "mkisofs",
        "-iso-level", "3",
        "-partition_offset", "16",
        "--mbr-force-bootable",
        "-append_partition", "2", "0xEF", "efiboot.img",
        "-appended_part_as_gpt",
        "-c", "/boot.catalog",
        "-b", "boot/grub/eltorito.img",
        "-no-emul-boot",
        "-boot-load-size", "4",
        "-boot-info-table",
        "--grub2-boot-info",
        "-eltorito-alt-boot",
        "-e", "--interval:appended_partition_2:all::",
        "-no-emul-boot",
        "-o", name,
        "archiso",
    )
    # fmt: on
    os.unlink("efiboot.img")
    shutil.rmtree("archiso")
    os.chdir(cwd)
    return name


if __name__ == "__main__":
    parser = ArgumentParser(
        **cast(dict[str, Any], kwds),  # pyright:ignore [reportAny,reportExplicitAny]
    )
    register(parser)
    args = parser.parse_args()
    command(args)
