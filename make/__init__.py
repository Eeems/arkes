#!/usr/bin/env python
import atexit
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from collections.abc import (
    Callable,
    Generator,
    Iterable,
)
from concurrent.futures import (
    Future,
    ThreadPoolExecutor,
)
from time import (
    sleep,
    time,
)
from typing import (
    IO,
    Any,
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
import _os.podman  # pyright:ignore [reportMissingImports]
import _os.system  # pyright:ignore [reportMissingImports]

podman = cast(Callable[..., None], _os.podman.podman)  # pyright:ignore [reportUnknownMemberType]
podman_cmd = cast(Callable[..., list[str]], _os.podman.podman_cmd)  # pyright:ignore [reportUnknownMemberType]
_execute = cast(Callable[..., int], _os.exec._execute)  # pyright:ignore [reportUnknownMemberType]
execute = cast(Callable[..., None], _os.exec.execute)  # pyright:ignore [reportUnknownMemberType]
execute_pipe = cast(Callable[..., None], _os.exec.execute_pipe)  # pyright:ignore [reportUnknownMemberType]
chronic = cast(Callable[..., None], _os.exec.chronic)  # pyright:ignore [reportUnknownMemberType]
in_system = cast(Callable[..., int], _os.podman.in_system)  # pyright:ignore [reportUnknownMemberType]
in_system_output = cast(Callable[..., bytes], _os.podman.in_system_output)  # pyright:ignore [reportUnknownMemberType]
is_root = cast(Callable[[], bool], _os.system.is_root)  # pyright:ignore [reportUnknownMemberType]
image_hash = cast(Callable[[str], str], _os.podman.image_hash)  # pyright:ignore [reportUnknownMemberType]
image_labels = cast(Callable[[str, bool], dict[str, str]], _os.podman.image_labels)  # pyright:ignore [reportUnknownMemberType]
image_exists = cast(Callable[[str, bool, bool], bool], _os.podman.image_exists)  # pyright:ignore [reportUnknownMemberType]
image_tags = cast(Callable[[str, bool], list[str]], _os.podman.image_tags)  # pyright:ignore [reportUnknownMemberType]
hex_to_base62 = cast(Callable[[str], str], _os.podman.hex_to_base62)  # pyright:ignore [reportUnknownMemberType]
escape_label = cast(Callable[[str], str], _os.podman.escape_label)  # pyright: ignore[reportUnknownMemberType]
image_digest = cast(Callable[[str, bool, bool], str], _os.podman.image_digest)  # pyright:ignore [reportUnknownMemberType]
image_qualified_name = cast(Callable[[str], str], _os.podman.image_qualified_name)  # pyright:ignore [reportUnknownMemberType]
file_hash = cast(Callable[[str], str], _os.filesystem.file_hash)  # pyright:ignore [reportUnknownMemberType]
base_images = cast(
    Callable[[str, dict[str, str] | None], Iterable[str]],
    _os.podman.base_images,  # pyright:ignore [reportUnknownMemberType]
)
image_name_parts = cast(
    Callable[[str], tuple[str | None, str, str | None, str | None]],
    _os.podman.image_name_parts,  # pyright:ignore [reportUnknownMemberType]
)
image_name_from_parts = cast(
    Callable[[str | None, str, str | None, str | None], str],
    _os.podman.image_name_from_parts,  # pyright:ignore [reportUnknownMemberType]
)
parse_containerfile = cast(
    Callable[[str | IO[str], dict[str, str] | None, bool], list[dict[str, Any]]],  # pyright: ignore[reportExplicitAny]
    _os.podman.parse_containerfile,  # pyright: ignore[reportUnknownMemberType]
)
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


_executor = ThreadPoolExecutor(max_workers=max(os.cpu_count() or 1, 15))
_image_sizes: dict[str, Future[int]] = {}
_image_sizes_lock = threading.Lock()


def _image_size_cached(image: str) -> Future[int] | int:
    future = _image_sizes.get(image)
    if future is None:
        with _image_sizes_lock:
            # In case it was added after we locked
            future = _image_sizes.get(image)
            if future is None:
                future = _executor.submit(
                    cast(
                        Callable[[str], int],
                        _os.podman.image_size,  # pyright: ignore[reportUnknownMemberType]
                    ),
                    image,
                )
                _image_sizes[image] = future

    return future


def image_size_cached(image: str) -> int:
    future = _image_size_cached(image)
    if isinstance(future, Future):
        return future.result()

    return future


DIGEST_CACHE_PATH = os.path.join(os.environ.get("TMPDIR", "/tmp"), "manifest_cache")  # noqa: S108
_image_digests: dict[str, Future[str]] = {}
_image_digests_lock = threading.Lock()
_image_digests_write_lock = threading.Lock()
if os.path.exists(DIGEST_CACHE_PATH):
    with open(DIGEST_CACHE_PATH) as f:
        try:
            data = json.load(f)  # pyright: ignore[reportAny]
            assert isinstance(data, dict)
            for image, digest in cast(dict[str, str], data).items():
                assert isinstance(image, str)
                assert isinstance(digest, str)
                future: Future[str] = Future()
                future.set_result(digest)
                with _image_digests_lock:
                    _image_digests[image] = future

        except Exception as e:
            print(f"Failed to load digest cache: {e}", file=sys.stderr)
            os.unlink(DIGEST_CACHE_PATH)

if not os.path.exists(DIGEST_CACHE_PATH):
    with open(DIGEST_CACHE_PATH, "w") as f:
        _ = f.write("{}")


def _remote_image_digest(image: str, skip_manifest: bool = False) -> str:
    e: Exception | None = None
    for attempt in range(10):
        try:
            assert image_exists(image, True, True), (
                f"{image} does not exist on the remote server"
            )
            digest = image_digest(image, True, skip_manifest)
            _image_digests_write_cache(image, digest)
            return digest

        except PermissionError, AssertionError:
            raise

        except subprocess.CalledProcessError as ex:
            e = ex
            if e.returncode == 2:
                # Exit early, image cannot be found
                break

        except Exception as ex:
            e = ex

        sleep(1.0 * (2**attempt))  # pyright: ignore[reportAny]

    assert e is not None
    raise e


def image_digest_cached(image: str, skip_manifest: bool = False) -> Future[str]:
    global _image_digests  # noqa: PLW0602
    image = image_qualified_name(image)
    future = _image_digests.get(image, None)
    if future is None:
        with _image_digests_lock:
            # In case it was added after we locked
            future = _image_digests.get(image, None)
            if future is None:
                future = _executor.submit(_remote_image_digest, image, skip_manifest)
                _image_digests[image] = future

    return future


def _image_digests_write_cache(image: str, digest: str) -> None:
    global _image_digests  # noqa: PLW0602
    with _image_digests_write_lock:
        image = image_qualified_name(image)
        future: Future[str] = Future()
        future.set_result(digest)
        with _image_digests_lock:
            _image_digests[image] = future

        tries = 0
        while True:
            try:
                with open(DIGEST_CACHE_PATH, "w") as f:
                    with _image_digests_lock:
                        json.dump(
                            {
                                k: v.result()
                                for k, v in _image_digests.items()
                                if v.done()
                                and not v.cancelled()
                                and v.exception() is None
                            },
                            f,
                            sort_keys=True,
                        )

                    _ = f.truncate()
                    _ = f.flush()

                break

            except PermissionError:
                tries += 1
                if tries >= 5:
                    raise

                sleep(0.1)
