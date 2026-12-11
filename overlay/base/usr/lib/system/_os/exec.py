# pyright: reportUnnecessaryTypeIgnoreComment=false
import os
import subprocess
from collections.abc import Callable
from select import select
from typing import (
    BinaryIO,
    Literal,
    TextIO,
    overload,
)

from .console import (
    bytes_to_stderr,
    bytes_to_stdout,
)


def _execute(cmd: str) -> int:  # pyright: ignore[reportUnusedFunction]
    status = os.system(cmd)  # noqa: S605  # pyright: ignore[reportDeprecated]
    return os.waitstatus_to_exitcode(status)


@overload
def execute(
    cmd: str | list[str],
    *args: str,
    check: Literal[True] = True,
    onstdout: Callable[[bytes], None] = bytes_to_stdout,
    onstderr: Callable[[bytes], None] = bytes_to_stderr,
) -> None:
    pass


@overload
def execute(
    cmd: str | list[str],
    *args: str,
    check: Literal[False],
    onstdout: Callable[[bytes], None] = bytes_to_stdout,
    onstderr: Callable[[bytes], None] = bytes_to_stderr,
) -> int:
    pass


@overload
def execute(
    cmd: str | list[str],
    *args: str,
    check: bool = False,
    onstdout: Callable[[bytes], None] = bytes_to_stdout,
    onstderr: Callable[[bytes], None] = bytes_to_stderr,
) -> int | None:
    pass


def execute(
    cmd: str | list[str],
    *args: str,
    check: bool = True,
    onstdout: Callable[[bytes], None] = bytes_to_stdout,
    onstderr: Callable[[bytes], None] = bytes_to_stderr,
) -> int | None:
    if isinstance(cmd, str):
        _args = [cmd]

    else:
        _args = cmd

    ret = execute_pipe(*_args, *args, onstdout=onstdout, onstderr=onstderr)
    if not check:
        return ret

    if ret:
        raise subprocess.CalledProcessError(ret, cmd, None, None)


def chronic(cmd: str | list[str], *args: str) -> None:
    argv: list[str] = []
    if isinstance(cmd, str):
        argv.append(cmd)

    else:
        argv += cmd

    if args:
        argv += args

    try:
        _ = subprocess.check_output(argv, stderr=subprocess.STDOUT)

    except subprocess.CalledProcessError as e:
        print(e.output.decode("utf-8"))  # pyright:ignore [reportAny]
        raise


def execute_pipe(
    *args: str,
    stdin: bytes | str | BinaryIO | TextIO | None = None,
    onstdout: Callable[[bytes], None] = bytes_to_stdout,
    onstderr: Callable[[bytes], None] = bytes_to_stderr,
) -> int:
    p = subprocess.Popen(
        args,
        stdin=None if stdin is None else subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    while p.stdout is None or p.stderr is None:
        pass

    if isinstance(stdin, bytes):
        while p.stdin is None:
            pass

        _ = p.stdin.write(stdin)
        p.stdin.close()

    elif isinstance(stdin, str):
        while p.stdin is None:
            pass

        _ = p.stdin.write(stdin.encode("utf-8"))
        p.stdin.close()
    elif stdin is not None:
        os.set_blocking(stdin.fileno(), False)

    if stdin is not None:
        while p.stdin is None:
            pass

    os.set_blocking(p.stdout.fileno(), False)
    os.set_blocking(p.stderr.fileno(), False)
    while p.poll() is None:
        _ = select(
            [p.stderr, p.stdout],
            [] if p.stdin is None or p.stdin.closed else [p.stdin],
            [],
        )
        line = p.stdout.readline()  # pyright: ignore[reportAny]
        if line:
            onstdout(line)  # pyright: ignore[reportAny]

        line = p.stderr.readline()  # pyright: ignore[reportAny]
        if line:
            onstderr(line)  # pyright: ignore[reportAny]

        if p.stdin is None or p.stdin.closed:
            continue

        if isinstance(stdin, BinaryIO):
            line = stdin.readline()
            if line:
                _ = p.stdin.write(line)

            if stdin.closed:
                p.stdin.close()

        elif isinstance(stdin, TextIO):
            line = stdin.readline().encode("utf-8")
            if line:
                _ = p.stdin.write(line)

            if stdin.closed:
                p.stdin.close()

        else:
            p.stdin.close()

    # Drain remaining buffered data from file objects
    for line in p.stdout.readlines():  # pyright: ignore[reportAny]
        onstdout(line)  # pyright: ignore[reportAny]

    for line in p.stderr.readlines():  # pyright: ignore[reportAny]
        onstderr(line)  # pyright: ignore[reportAny]

    return p.returncode


def wait_for_processes(
    *processes: subprocess.Popen[bytes],
    cleanup: Callable[[], None] | None = None,
    fast_fail: bool = True,
) -> None:
    errors: list[subprocess.CalledProcessError] = []
    queue = list(processes)
    while queue:
        for proc in list(queue):
            try:
                _ = proc.wait(1)

            except subprocess.TimeoutExpired:
                continue

            if proc.returncode is None:
                continue

            queue.remove(proc)
            if not proc.returncode:
                continue

            errors.append(subprocess.CalledProcessError(proc.returncode, proc.args))
            if not fast_fail:
                continue

            for proc2 in queue:
                proc2.terminate()

            for proc2 in queue:
                try:
                    if proc2.returncode is None:
                        _ = proc2.wait(timeout=5)

                except subprocess.TimeoutExpired:
                    proc2.kill()

            for proc2 in queue:
                if proc2.wait():
                    errors.append(
                        subprocess.CalledProcessError(proc2.returncode, proc2.args)
                    )

            queue = []
            break

    if cleanup is not None:
        cleanup()

    if errors:
        raise ExceptionGroup("CalledProcessError", errors)