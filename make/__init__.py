#!/usr/bin/env python
import atexit
import os
import shutil
import signal
import sys
import tempfile
from collections.abc import (
    Callable,
    Generator,
    Iterable,
)
from time import time
from typing import (
    TextIO,
    cast,
)

_osDir = tempfile.mkdtemp()
os.makedirs(os.path.join(_osDir, "lib/system"))
os.makedirs(os.path.join(_osDir, "bin"))
_ = atexit.register(shutil.rmtree, _osDir)
_ = shutil.copytree(
    "overlay/base/usr/lib/system/_os",
    os.path.join(_osDir, "lib/system/_os"),
)
_ = shutil.copytree(
    "overlay/atomic/usr/lib/system/_os",
    os.path.join(_osDir, "lib/system/_os"),
    dirs_exist_ok=True,
)
_ = shutil.copy2("overlay/base/usr/bin/os", os.path.join(_osDir, "bin/os"))
_ = shutil.copystat("overlay/base/usr/bin/os", os.path.join(_osDir, "bin/os"))
sys.path.append(os.path.join(_osDir, "lib/system"))

import _os  # pyright:ignore [reportMissingImports]
import _os.exec  # pyright:ignore [reportMissingImports]
import _os.filesystem  # pyright:ignore [reportMissingImports]
import _os.system  # pyright:ignore [reportMissingImports]

_execute = cast(Callable[..., int], _os.exec._execute)  # pyright:ignore [reportUnknownMemberType]
execute = cast(Callable[..., None], _os.exec.execute)  # pyright:ignore [reportUnknownMemberType]
execute_pipe = cast(Callable[..., None], _os.exec.execute_pipe)  # pyright:ignore [reportUnknownMemberType]
chronic = cast(Callable[..., None], _os.exec.chronic)  # pyright:ignore [reportUnknownMemberType]
is_root = cast(Callable[[], bool], _os.system.is_root)  # pyright:ignore [reportUnknownMemberType]
file_hash = cast(Callable[[str], str], _os.filesystem.file_hash)  # pyright:ignore [reportUnknownMemberType]
bytes_to_stdout = cast(
    Callable[[bytes], None],
    _os.console.bytes_to_stdout,  # pyright: ignore[reportUnknownMemberType]
)
bytes_to_stderr = cast(
    Callable[[bytes], None],
    _os.console.bytes_to_stderr,  # pyright: ignore[reportUnknownMemberType]
)

OS_NAME = cast(str, _os.OS_NAME)
IMAGE = cast(str, _os.IMAGE)
REGISTRY = cast(str, _os.REGISTRY)
REPO = cast(str, _os.REPO)
BUILDER = "quay.io/eeems/arkes-builder"


def ci_log(*args: str) -> None:
    # Needed to get proper module
    import os  # noqa: PLC0415

    if "CI" not in os.environ:
        return

    print(*args)


def base62_to_hex(base62_str: str) -> str:
    assert base62_str, "Invalid base62 string"
    alphabet = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
    char_to_value = {char: idx for idx, char in enumerate(alphabet)}
    value = 0
    for char in base62_str:
        if char not in char_to_value:
            raise ValueError(f"Invalid Base62 character: '{char}'")
        value = value * 62 + char_to_value[char]

    hex_str = hex(value)[2:]
    assert hex_str, "Invalid base62 string"
    return hex_str


def progress_bar[T](
    iterable: list[T] | Iterable[T],
    count: int | None = None,
    prefix: str = "Progress: ",
    out: TextIO = sys.stdout,
    interval: int = 1,
) -> Generator[T]:
    # Needed to get proper module
    import os  # noqa: PLC0415

    if count is None:
        count = len(iterable)  # pyright: ignore[reportArgumentType]

    if not count:
        return

    no_progress = "CI" in os.environ or not out.isatty()
    if no_progress and interval < 10:
        interval = 10

    current = 0

    def show() -> None:
        nonlocal current
        current = min(current, count)
        if no_progress:
            print(f"{prefix} {current}/{count}")
            return

        size = os.get_terminal_size().columns
        count_size = len(str(count))
        size -= len(prefix) + 4 + (count_size * 2) + 1
        if size < 2:
            print(f"{current}/{count}")
            return

        x = int(size * current / count)
        current_size = len(str(current))
        print(
            f"{prefix}[{'█' * x}{'.' * (size - x)}] {' ' * (count_size - current_size)}{current}/{count}",
            end="\r",
            file=out,
            flush=True,
        )

    _ = signal.signal(signal.SIGWINCH, lambda _, _b: show())
    show()
    last_update = 0.0
    for i, item in enumerate(iterable):
        yield item
        now = time()
        if now - last_update < interval and i < count - 1:
            continue

        last_update = now
        current = i + 1
        show()

    print(end="\n", file=out, flush=True)
