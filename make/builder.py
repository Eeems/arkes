import os
import shutil
import subprocess
from argparse import (
    ArgumentParser,
    Namespace,
)
from typing import (
    Any,
    cast,
)

from . import (
    BUILDER,
)
from .__podman import (
    layers_arg,
    podman,
)

kwds: dict[str, str] = {
    "help": f"Build the {BUILDER} image",
}


def register(_: ArgumentParser) -> None:
    pass


def command(_: Namespace) -> None:
    args: list[str] = []
    if shutil.which("niri") is not None:
        gomodcache = subprocess.check_output(["go", "env", "GOMODCACHE"])
        if gomodcache and os.path.exists(gomodcache):
            args.append(f"--volume={gomodcache}:/go/pkg/mod")
            print(f"Using GOMODCACHE: {gomodcache}")

    podman(
        "build",
        layers_arg(),
        f"--tag={BUILDER}",
        *args,
        "--file=tools/builder/Containerfile",
        ".",
    )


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
