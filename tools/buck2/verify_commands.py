"""Exercise native module resolution and scoped BXL alias dispatch."""

import fcntl
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def verify(binary: Path, root: Path, test) -> None:
    def buck(*args, cwd=root, error=""):
        result = subprocess.run(
            [binary, *args],
            cwd=cwd,
            check=False,
            capture_output=True,
            text=True,
            timeout=90,
        )
        if error:
            assert result.returncode and error in result.stderr, (args, result)
        else:
            assert result.returncode == 0, (args, result.stderr)
        return result.stdout

    try:
        test(root, buck)
    finally:
        buck("kill")


def aliases(root, buck):
    (root / ".buckconfig").write_text(
        """[cells]
root = .
prelude = prelude
toolchains = toolchains
tools = tools
none = none
hidden = hidden

[external_cells]
prelude = bundled

[buck2]
strict_cell_mappings = true

[cell_mappings]
root = prelude,toolchains,dev=tools
prelude = toolchains,config=prelude,ovr_config=prelude,fbcode=none,fbcode_macros=none,fbsource=none,buck=none
tools = dev=hidden

[bxl_aliases]
fmt = dev//tools.bxl:fmt
private = hidden//tools.bxl:fmt
recursive = fmt
arguments = dev//tools.bxl:fmt --text injected
"""
    )
    tools = root / "tools"
    tools.mkdir()
    (tools / ".buckconfig").write_text("[bxl_aliases]\nfmt = hidden//other.bxl:other\n")
    (tools / "tools.bxl").write_text(
        """def _fmt(ctx):
    ctx.output.print(ctx.cli_args.text)
fmt = bxl_main(impl = _fmt, cli_args = {"text": cli_args.string(default = "OK")})
"""
    )
    assert buck("bxl", "fmt").strip() == "OK"
    args = ("--", "--text", "two words")
    assert buck("bxl", "fmt", *args, cwd=tools) == buck(
        "bxl", "dev//tools.bxl:fmt", *args
    )
    buck("bxl", "private", error="unknown cell alias")
    for name in ("arguments", "recursive"):
        buck("bxl", name, error="Expected a full BXL label")
    buck("bxl", "unknown", error="Unknown BXL alias")


def modules(root, buck):
    subdir = root / "subdir"
    subdir.mkdir()
    config = root / ".buckconfig"
    config.write_text(
        """[cells]
root = .
buckmod = .buckmod/buckmod
prelude = prelude
toolchains = toolchains
none = none

[external_cells]
prelude = bundled
buckmod = bundled

[cell_mappings]
buckmod = root
prelude = toolchains,config=prelude,ovr_config=prelude,fbcode=none,fbcode_macros=none,fbsource=none,buck=none
"""
    )
    (root / "probe.bxl").write_text(
        """def _source(ctx):
    ctx.fs.source_lock("git", "file:///unavailable", "0"*40, "")
source = bxl_main(impl = _source, cli_args = {})
"""
    )
    help_text = buck("mod", "--help")
    assert "resolve" in help_text and "requests" not in help_text
    buck("bxl", "//probe.bxl:source", error="Only the bundled resolver")
    manifest = root / "MODULE.bzl"
    lock = root / ".buckconfig.d/modules.lock"
    load = 'load("@buckmod//:defs.bzl", "module", "local")\n'
    manifest.write_text(load + 'manifest = module("sample")\n')
    buck("mod", "resolve", cwd=subdir)
    initial = lock.read_bytes()
    assert buck("bxl", "buckmod//mod.bxl:resolve").encode() == initial
    inode = lock.stat().st_ino
    buck("mod", "resolve")
    assert lock.stat().st_ino == inode
    buck("mod", "check")
    fd = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        buck("mod", "resolve", error="Another resolver")
    finally:
        os.close(fd)

    manifest.write_text(load + 'manifest = module("app", deps={"wire":"acme/lib@1"})\n')
    (root / "records.json").write_text(
        '{"acme/lib@1":{"git":"https://example.org/lib.git","commit":"'
        + "a" * 40
        + '"}}'
    )
    buck("mod", "resolve", "--records", "records.json")
    (root / "records.json").unlink()
    buck("mod", "check")
    assert "wire=_bmr_acme__lib" in lock.read_text()

    lib = root / "lib" / ".buckconfig.d"
    lib.mkdir(parents=True)
    nested = lib / "modules.lock"
    nested.write_bytes(initial)
    manifest.write_text(
        load + 'manifest = module("app", deps={"sample":local("lib")})\n'
    )
    buck("mod", "resolve")
    buck("mod", "check")
    assert "sample" in buck("mod", "graph")
    assert "local lib" in buck("mod", "explain", "sample")
    updated = lock.read_bytes()
    nested.write_text("invalid")
    buck("mod", "resolve", error="Missing public lock")
    assert lock.read_bytes() == updated
    nested.unlink()
    nested.symlink_to(lock)
    buck("mod", "resolve", error="invalid file")
    assert lock.read_bytes() == updated


if __name__ == "__main__":
    for test in (aliases, modules):
        with TemporaryDirectory() as directory:
            verify(Path(sys.argv[1]).resolve(), Path(directory).resolve(), test)
