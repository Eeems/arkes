# pyright: reportUnnecessaryTypeIgnoreComment=false
import os
import shutil
import subprocess
from collections.abc import Callable, Generator
from contextlib import contextmanager
from functools import partial
from glob import iglob
from hashlib import sha256
from typing import cast

import xattr  # pyright:ignore [reportMissingTypeStubs]

from .console import (
    bytes_to_stderr,
    bytes_to_stdout,
)
from .exec import execute


def file_hash(file: str) -> str:
    m = sha256()
    st = os.stat(file)
    m.update(f"{st.st_mode, st.st_uid, st.st_gid}".encode())
    xattrList = cast(Callable[[str], list[bytes]], getattr(xattr, "list"))
    m.update(b"\n".join(xattrList(file)))
    if os.path.isdir(file):
        m.update(os.path.basename(file).encode("utf-8"))

    else:
        with open(file, "rb") as f:
            m.update(f.read())

    return m.hexdigest()


@contextmanager
def mount(
    source: str,
    target: str,
    *,
    rbind: bool = False,
    bind: bool = False,
    onstdout: Callable[[bytes], None] = bytes_to_stdout,
    onstderr: Callable[[bytes], None] = bytes_to_stderr,
) -> Generator[None]:
    execute_ = partial(execute, onstdout=onstdout, onstderr=onstderr)
    execute_(
        "mount",
        *(["--rbind"] if rbind else []),
        *(["-o", "bind"] if bind else []),
        source,
        target,
    )

    try:
        if rbind:
            try:
                execute_("mount", "--make-rslave", target)

            except subprocess.CalledProcessError as e:
                # rslave failed: the mount is still in the source's peer group.
                # Sever propagation so the umount cannot leak into host mounts.
                onstderr(f"Failed to make {target} rslave: {e}\n".encode())
                execute_("mount", "--make-rprivate", target)
                raise

        yield

    finally:
        try:
            execute_("umount", *(["--recursive"] if rbind else []), target)

        except subprocess.CalledProcessError as e:
            onstderr(f"Failed to umount {target}: {e}\n".encode())


def delete(glob: str) -> None:
    for path in iglob(glob):
        if os.path.islink(path) or os.path.isfile(path):
            os.unlink(path)

        else:
            shutil.rmtree(path)