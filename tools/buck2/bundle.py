"""Stage the Buckmod Starlark files selected by the resolver checkout."""

import json
import shutil
import sys
from pathlib import Path


def stage(source: Path, output: Path) -> None:
    dest = output / "buckmod"
    dest.mkdir(parents=True)
    for entry in json.loads((source / "bundle.json").read_bytes()):
        if (
            not isinstance(entry, str)
            or not entry
            or Path(entry).name != entry
            or entry == ".."
        ):
            raise ValueError(f"invalid bundle path {entry!r}")
        path = source / entry
        for file in sorted(path.rglob("*")) if path.is_dir() else [path]:
            if file.suffix not in {".bzl", ".bxl"}:
                continue
            if file.is_symlink() or not file.resolve().is_relative_to(source.resolve()):
                raise ValueError(f"invalid source {file}")
            target = dest / file.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, target)
    for name in ("defs.bzl", "mod.bxl"):
        if not (dest / name).is_file():
            raise ValueError(f"missing Buckmod entry point {name}")


if __name__ == "__main__":
    stage(Path(sys.argv[1]), Path(sys.argv[2]))
