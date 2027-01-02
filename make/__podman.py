import json
import os
import subprocess
import sys
import threading
from collections.abc import Callable
from concurrent.futures import (
    Future,
    ThreadPoolExecutor,
)
from time import sleep
from typing import cast

import _os.podman  # pyright:ignore [reportMissingImports]

image_size = _os.podman.image_size
get_client = _os.podman.get_client
pull = _os.podman.pull
context_hash = _os.podman.context_hash
image_info = _os.podman.image_info
podman = _os.podman.podman
podman_cmd = _os.podman.podman_cmd
layers_arg = _os.podman.layers_arg
image_digest = _os.podman.image_digest
image_exists = _os.podman.image_exists
image_qualified_name = _os.podman.image_qualified_name
parse_containerfile = _os.podman.parse_containerfile
base_images = _os.podman.base_images
in_system = _os.podman.in_system
in_system_output = _os.podman.in_system_output
image_hash = _os.podman.image_hash
image_labels = _os.podman.image_labels
image_tags = _os.podman.image_tags
escape_label = _os.podman.escape_label
_latest_manifest = _os.podman._latest_manifest  # pyright:ignore [reportPrivateUsage]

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
                    cast(Callable[[str], int], image_size),  # pyright: ignore[reportUnknownMemberType]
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
