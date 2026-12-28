"""Exercise root-owned CLI extensions with the packaged client and daemon."""

import fcntl
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def verify_commands(binary: Path, root: Path) -> None:
    dependency = root / "dep"
    dependency.mkdir()
    (root / ".buckconfig").write_text("""[cells]
root = .
dep = dep
private = private
[cell_mappings]
root = dep,alias=dep
[command_groups]
inspect = alias//catalog.bxl:commands
internal_only = private//catalog.bxl:commands
[commands]
build = dep//tool.bxl:bad
inspect.explicit = dep//tool.bxl:echo
internal_only.echo = private//tool.bxl:echo
tools.echo = dep//tool.bxl:echo
tools.record = command dep//tool.bxl:plan
tools.read = command dep//tool.bxl:plan
tools.invalid = command dep//tool.bxl:plan
[command_outputs]
tools.record = .buckconfig.d/example.lock
tools.invalid = ../escaped.lock
inspect.write = .buckconfig.d/inspect.lock
""")
    (dependency / ".buckconfig").write_text("""[commands]
tools.echo = dep//tool.bxl:bad
tools.hidden = dep//tool.bxl:bad
[command_outputs]
tools.read = .buckconfig.d/hidden.lock
[command_groups]
foreign = dep//catalog.bxl:commands
""")
    catalog = dependency / "catalog.bxl"
    catalog.write_text("""def _commands(ctx):
    ctx.output.print_json({"version": 1, "commands": [
        {"name": "echo", "entry": "//tool.bxl:echo", "help": "Show arguments"},
        {"name": "write", "entry": "//tool.bxl:plan", "workflow": True, "help": "Write state"},
        {"name": "denied", "entry": "//tool.bxl:plan", "workflow": True, "help": "No grant"},
    ]})
commands = bxl_main(impl = _commands, cli_args = {})
""")
    (dependency / "tool.bxl").write_text("""def _echo(ctx):
    ctx.output.print_json([ctx.cli_args.value, ctx.cli_args.count, ctx.cli_args.config, _setting])

_setting = read_root_config("example", "value", "default")
echo = bxl_main(impl = _echo, cli_args = {
    "value": cli_args.string(short = "n"),
    "count": cli_args.int(default = 1),
    "config": cli_args.string(default = ""),
})

def _plan(ctx):
    req = ctx.cli_args.request
    if req["version"] != 1:
        fail("Unexpected command version")
    argv = req["argv"]
    if "digest" not in req or argv == ["again"]:
        path = "data" if argv != ["escape"] else "../bad"
        ctx.output.print("BUCK2_PREPARE_V1")
        ctx.output.print_json({
            "imports": ["root"],
            "cells": {"_cmd_records": {"path": path}},
            "digest": "same",
        })
        return
    if req["digest"] != "same":
        fail("Changed request")
    if argv == ["fail"]:
        fail("Failed before commit")
    if argv == ["hidden"]:
        ctx.fs.read_text("private//value")
    if argv == ["link"]:
        ctx.fs.read_text("_cmd_records//link")
    if argv == ["nested"]:
        ctx.fs.read_text("root//private/value")
    value = ctx.fs.read_text("_cmd_records//value")
    ctx.output.print("BUCK2_LOCK_V1")
    ctx.output.print("# Example")
    ctx.output.print("[example]")
    ctx.output.print("value = " + value)
    ctx.output.print("args = " + json.encode(argv))

plan = bxl_main(impl = _plan, cli_args = {"request": cli_args.json()})
""")
    (root / "data").mkdir()
    (root / "data/value").write_text("first")
    (root / "private").mkdir()
    (root / "private/value").write_text("hidden")
    (root / "data/link").symlink_to(root / "private/value")
    def buck(*args, cwd=root, error=""):
        p = subprocess.run(
            [binary, *args],
            check=False,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if bool(p.returncode) != bool(error) or error not in p.stderr:
            raise RuntimeError(f"{args} exited {p.returncode}\n{p.stdout}{p.stderr}")
        return p

    try:
        assert "Workspace command" in buck("--help").stdout
        top = buck("--help", cwd=dependency).stdout
        assert "inspect" in top and "internal_only" not in top and "foreign" not in top
        group = buck("inspect", "--help", cwd=dependency).stdout
        assert (
            "Show arguments" in group and "explicit" in group and "Write state" in group
        )
        assert "Write state" in buck("inspect", "write", "--help").stdout
        assert not (root / ".buckconfig.d/inspect.lock").exists()
        echo = buck(
            "inspect",
            "echo",
            "-n",
            "two words",
            "-c",
            "example.value=yes",
            cwd=dependency,
        )
        assert json.loads(echo.stdout) == ["two words", 1, "", "yes"]
        buck("inspect", "write", "discover", cwd=dependency)
        assert b"discover" in (root / ".buckconfig.d/inspect.lock").read_bytes()
        buck("inspect", "denied", error="Result and [command_outputs] disagree")
        buck("inspect", "missing", error="unrecognized subcommand")
        source = catalog.read_text()
        for entry in ("root//other.bxl:run", "//../other.bxl:run", "///other.bxl:run"):
            catalog.write_text(source.replace("//tool.bxl:echo", entry))
            buck("inspect", "echo", error="Invalid workspace command")
        catalog.write_text(source.replace('"echo"', '"explicit"'))
        buck("inspect", "--help", error="Duplicate workspace command")
        catalog.write_text(source)
        assert "Build the specified targets" in buck("build", "--help").stdout
        assert "hidden" not in buck("tools", "--help", cwd=dependency).stdout
        for shell in ("bash", "zsh", "fish", "powershell"):
            script = buck("completion", shell).stdout
            assert "Workspace command" in script or "tools__subcmd__record" in script
        value = buck(
            "-v",
            "1",
            "tools",
            "echo",
            "-n",
            "@literal",
            "--count",
            "2",
            "-c",
            "example.value=ok",
            "--",
            "--config",
            "user",
            cwd=dependency,
        )
        assert json.loads(value.stdout) == ["@literal", 2, "user", "ok"]
        local = root / ".buckconfig.local"
        local.write_text("[commands]\ntools.echo = root//replacement.bxl:echo\n")
        (root / "replacement.bxl").write_text(
            'def _echo(ctx):\n    ctx.output.print("local")\n'
            "echo = bxl_main(impl = _echo, cli_args = {})\n"
        )
        assert buck("tools", "echo", cwd=dependency).stdout == "local\n"
        local.unlink()
        buck("tools", "echo", "-n", "ok", "--count", "bad", error="invalid value")
        buck("tools", "hidden", error="unrecognized subcommand")
        buck("tools", "invalid", error="Expected .buckconfig.d/NAME.lock")
        buck("tools", "read", error="Result and [command_outputs] disagree")
        buck("tools", "record", "escape", error="Invalid temporary cell binding")
        lock = root / ".buckconfig.d/example.lock"
        assert not lock.exists()
        args = ["two words", "", "@target", "-m", "debug"]
        p = buck("tools", "record", "--", *args)
        assert not p.stdout and p.stderr.count("Build ID:") == 1, p
        (root / ".buckconfig.d/injected.lock").write_text(
            "[commands]\nfrom_lock = dep//tool.bxl:echo\n"
            "[command_groups]\nfrom_lock_group = dep//catalog.bxl:commands\n"
            "[command_outputs]\ninspect.denied = .buckconfig.d/hidden.lock\n"
        )
        assert "from_lock" not in buck("--help").stdout
        buck("inspect", "denied", error="Result and [command_outputs] disagree")
        buck("tools", "record", "again", error="Only one cell request")
        buck("tools", "record", "nested", error="Crosses a nested cell")
        buck("tools", "record", "hidden", error="unknown cell alias")
        buck("tools", "record", "link", error="Missing or invalid file")
        buck("tools", "record", "discover")
        assert b"discover" in lock.read_bytes()
        buck("tools", "record", "--", *args)
        original = lock.read_bytes()
        assert json.loads(original.split(b"args = ")[1]) == args
        inode = lock.stat().st_ino
        cache = root / ".buck2-commands"
        before = set(cache.glob("*"))
        buck("tools", "record", "--", *args)
        assert lock.stat().st_ino == inode and set(cache.glob("*")) == before
        buck("tools", "record", "fail", error="Failed before commit")
        assert lock.read_bytes() == original
        fd = os.open(root, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            buck("tools", "record", error="Another workspace command")
        finally:
            os.close(fd)
        assert lock.read_bytes() == original
        (root / "data/value").write_text("second")
        buck("tools", "record", "--", *args)
        assert b"value = second" in lock.read_bytes()
        original = lock.read_bytes()
        lock.rename(root / "unrelated")
        lock.symlink_to(root / "unrelated")
        buck("tools", "record", error="Symlink in command path")
        assert (root / "unrelated").read_bytes() == original
    finally:
        buck("kill")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        verify_commands(Path(sys.argv[1]).resolve(), Path(tmp).resolve())
