import contextlib
import json
import os
import shlex
import shutil
import subprocess
import sys

try:
    import pty
except ImportError:
    pty = None  # type: ignore[assignment]
from argparse import (
    ArgumentParser,
    Namespace,
)
from collections.abc import (
    Callable,
)
from concurrent.futures import (
    ThreadPoolExecutor,
)
from time import (
    sleep,
)
from typing import (
    Any,
    cast,
)

from . import (
    IMAGE,
    OS_NAME,
    REGISTRY,
    REPO,
    _osDir,  # pyright: ignore[reportPrivateUsage]
    chronic,
)
from .__podman import (
    image_qualified_name,
)
from .boot import (
    expect_prompt,
    run,
)

kwds: dict[str, str] = {
    "help": "Check the codebase and ensure it follows standards",
}


def register(parser: ArgumentParser) -> None:
    _ = parser.add_argument(
        "--fix",
        action="store_true",
        help="Apply any automatic fixes that can be applied",
    )


def command(args: Namespace) -> None:
    failed = False
    fix = cast(bool, args.fix)

    def _assert_name(name: str, expected: str) -> bool:
        image = image_qualified_name(name)
        if image == expected:
            return True

        print(f" Failed: image_qualified_name({json.dumps(name)})")
        print(f"  Expected: {json.dumps(expected)}")
        print(f"  Actual: {json.dumps(image)}")
        return False

    def _assert_run(cmd: str, expected: bytes) -> bool:
        env = os.environ.copy()
        env["PS1"] = "[test@host ~]# "
        env["TERM"] = "dumb"
        master_fd, slave_fd = pty.openpty()
        proc = subprocess.Popen(
            ["bash", "--norc", "--noprofile", "-i"],
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            close_fds=True,
            preexec_fn=os.setsid,  # noqa: PLW1509
            env=env,
        )
        os.close(slave_fd)
        proc.stdout = os.fdopen(master_fd, "rb", 0)
        proc.stdin = os.fdopen(os.dup(master_fd), "wb", 0)
        try:
            with contextlib.redirect_stdout(open(os.devnull, "w")):
                if expect_prompt(proc, timeout=2) is None:
                    return False

                result = run(proc, cmd, timeout=2)
        finally:
            proc.stdin.close()
            proc.stdout.close()
            proc.kill()
            _ = proc.wait()

        if result == expected:
            return True

        print(f" Failed: run({json.dumps(cmd)})")
        print(f"  Expected: {expected!r}")
        print(f"  Actual:   {result!r}")
        return False

    print("[check] Running tests")
    failed = failed or not _assert_name(
        "hello-world:latest@sha256:123",
        "docker.io/hello-world@sha256:123",
    )
    failed = failed or not _assert_name(
        "hello-world@sha256:123",
        "docker.io/hello-world@sha256:123",
    )
    failed = failed or not _assert_name(
        "hello-world:latest",
        "docker.io/hello-world:latest",
    )
    failed = failed or not _assert_name("hello-world", "docker.io/hello-world")
    failed = failed or not _assert_name("system:latest", "localhost/system:latest")
    failed = failed or not _assert_name(
        f"{REPO}:latest@sha256:123",
        f"{REPO}@sha256:123",
    )
    failed = failed or not _assert_name(f"{REPO}:latest", f"{REPO}:latest")
    failed = failed or not _assert_name(f"{REPO}@sha256:123", f"{REPO}@sha256:123")
    failed = failed or not _assert_name(REPO, REPO)
    failed = failed or not _assert_name(
        f"{IMAGE}:latest@sha256:123",
        f"{REPO}@sha256:123",
    )
    failed = failed or not _assert_name(f"{IMAGE}:latest", f"{REPO}:latest")
    failed = failed or not _assert_name(IMAGE, REPO)
    failed = failed or not _assert_name(OS_NAME, REPO)
    failed = failed or not _assert_name(f"{REGISTRY}/{IMAGE}", REPO)
    failed = failed or not _assert_name(
        f"other.example/{OS_NAME}",
        f"other.example/{OS_NAME}",
    )
    if pty is None:
        print("[check] Skipping bash tests (pty module not available)")
    else:
        try:
            failed = failed or not _assert_run("echo hello", b"hello\r\n")
            failed = failed or not _assert_run("printf 'a\\nb'", b"a\r\nb")
            failed = failed or not _assert_run(
                "printf '\\033[32mhello\\033[0m'", b"hello"
            )
            failed = failed or not _assert_run(
                "printf '\\033[?2004larkes\\033[?2004h'", b"arkes"
            )
            failed = failed or not _assert_run("echo -n hello", b"hello")
            failed = failed or not _assert_run("printf 'hello\\rX'", b"hello\rX")
        except OSError:
            print("[check] Skipping bash tests (out of pty devices)")
    if failed:
        sys.exit(1)

    print("[check] Setting up venv", file=sys.stderr)
    if not os.path.exists(".venv/bin/activate"):
        chronic("python", "-m", "venv", "--system-site-packages", ".venv")

    chronic(
        "bash",
        "-ec",
        ";".join(
            [
                "source .venv/bin/activate",
                "python -m ensurepip",
                "pip install "
                + " ".join(
                    [
                        "ruff",
                        "basedpyright",
                        "requests",
                        "dbus-python",
                        "PyGObject",
                        "pyxattr",
                        "podman",
                        "progressbar2",
                    ]
                ),
            ]
        ),
    )

    def run_cmd(cmd: list[str], cwd: str | None = None) -> tuple[int, str, str]:
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=False,
                cwd=cwd,
            )
        except OSError as exc:
            return 127, "", f"{shlex.join(cmd)}: {exc}\n"
        return proc.returncode, proc.stdout, proc.stderr

    bash_files: list[str] = []
    if shutil.which("shfmt"):
        for root, _, files in os.walk("overlay"):
            for name in files:
                path = os.path.join(root, name)
                if os.path.islink(path):
                    continue

                with open(path, "rb") as file:
                    shebang = file.readline().strip()

                if not shebang.startswith(b"#!"):
                    continue

                interpreter_args: list[bytes] = shebang[2:].split()
                if not interpreter_args:
                    continue

                interpreter = os.path.basename(interpreter_args[0])
                if interpreter == b"env":
                    for arg in interpreter_args[1:]:
                        if arg.startswith(b"-"):
                            continue

                        interpreter = os.path.basename(arg)
                        break

                if interpreter not in (b"bash", b"sh", b"mksh", b"bats"):
                    continue

                bash_files.append(path)

    Task = tuple[str, Callable[[], tuple[bool, str]]]

    def cmd_task(
        name: str,
        cmd: list[str],
        cwd: str | None = None,
    ) -> Task:
        def task() -> tuple[bool, str]:
            res, stdout, stderr = run_cmd(cmd, cwd)
            return bool(res), f"{shlex.join(cmd)} exited with {res}\n{stdout}{stderr}"

        return name, task

    def regen_task(name: str, check: list[str], update: list[str]) -> Task:
        def task() -> tuple[bool, str]:
            res, stdout, stderr = run_cmd(check)
            if res != 2:
                return (
                    bool(res),
                    f"{shlex.join(check)} exited with {res}\n{stdout}{stderr}",
                )

            if not fix:
                return True, f"{name} is out of date"

            res, stdout, stderr = run_cmd(update)
            return (
                bool(res),
                f"{shlex.join(update)} exited with {res}\n{stdout}{stderr}",
            )

        return name, task

    def run_tasks(tasks: list[Task], label: str) -> bool:
        if not tasks:
            return False

        failed = False
        print(f"[check] {label}", file=sys.stderr)
        with ThreadPoolExecutor(max_workers=len(tasks)) as executor:
            futures = [(name, executor.submit(fn)) for name, fn in tasks]
            while not all(f.done() for _, f in futures):
                sleep(0.1)

            for name, future in futures:
                bad, detail = future.result()
                if bad:
                    failed = True
                    print(f"[check] {name}: FAIL", file=sys.stderr)
                    print(detail, file=sys.stderr)
                else:
                    print(f"[check] {name}: PASS", file=sys.stderr)

        return failed

    fixes: list[Task] = []
    checks: list[Task] = []

    if shutil.which("gofmt"):
        fixes.append(cmd_task("gofmt", ["gofmt", "-w", "tools/dockerfile2llbjson"]))

        def gofmt_check() -> tuple[bool, str]:
            cmd = ["gofmt", "-e", "-d", "tools/dockerfile2llbjson"]
            res, stdout, stderr = run_cmd(cmd)
            detail = f"{shlex.join(cmd)} exited with {res}\n{stdout}{stderr}"
            return bool(res) or bool(stdout) or bool(stderr), detail

        checks.append(("gofmt", gofmt_check))

    if shutil.which("go"):
        if fix:
            fixes.append(
                cmd_task(
                    "go-mod-tidy", ["go", "mod", "tidy"], "tools/dockerfile2llbjson"
                )
            )
        checks.append(cmd_task("go-vet", ["go", "vet"], "tools/dockerfile2llbjson"))

    if shutil.which("shfmt") and bash_files:
        fixes.append(cmd_task("shfmt", ["shfmt", "-i=2", "-w", *bash_files]))
        checks.append(cmd_task("shfmt", ["shfmt", "-i=2", "-d", *bash_files]))

    fixes.append(cmd_task("ruff", [".venv/bin/ruff", "check", "--fix"]))
    checks.append(cmd_task("ruff", [".venv/bin/ruff", "check"]))
    checks.append(
        cmd_task(
            "basedpyright",
            [
                ".venv/bin/basedpyright",
                "--pythonversion=3.14",
                "--pythonplatform=Linux",
                "--venvpath=.venv",
                "make.py",
                _osDir,
            ],
        )
    )

    if shutil.which("niri"):
        checks.append(
            cmd_task(
                "niri",
                [
                    "niri",
                    "validate",
                    "--config=overlay/atomic/usr/share/niri/config.kdl",
                ],
            )
        )

    checks.append(
        regen_task(
            "variants-diagram",
            ["python", "make.py", "variants-diagram", "--check"],
            ["python", "make.py", "variants-diagram", "--update"],
        )
    )
    checks.append(
        regen_task(
            "workflow",
            ["python", "make.py", "workflow", "--check"],
            ["python", "make.py", "workflow"],
        )
    )

    # Fix tasks must finish before check tasks, so writers do not race with
    # readers over the same files.
    fix_failed = run_tasks(fixes if fix else [], "Applying fixes")
    failed = run_tasks(checks, "Running checks") or fix_failed

    if shutil.which("actionlint"):
        failed = (
            run_tasks([cmd_task("actionlint", ["actionlint"])], "Running checks")
            or failed
        )

    if failed:
        print("[check] One or more checks failed", file=sys.stderr)
        sys.exit(1)

    print("[check] All checks passed", file=sys.stderr)


if __name__ == "__main__":
    kwds["description"] = kwds["help"]
    del kwds["help"]
    parser = ArgumentParser(
        **cast(  # pyright: ignore[reportAny]
            dict[str, Any],  # pyright: ignore[reportExplicitAny]
            kwds,
        ),
    )
    register(parser)
    args = parser.parse_args()
    command(args)
