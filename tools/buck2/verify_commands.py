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
    argv = ctx.cli_args.request["argv"]
    files = {"config": "[cells]\\nrecords = __BUCK2_STAGE__/data\\n",
             "data/value.json": json.encode(argv)}
    if argv == ["escape"]:
        files["../bad.json"] = "bad"
    ctx.output.print_json({
        "version": ctx.cli_args.request["max_version"] if argv == ["discover"] else 1,
        "bxl": "//final.bxl:run",
        "files": files,
        "expect": "# Example",
    })

plan = bxl_main(impl = _plan, cli_args = {"request": cli_args.json()})
""")
    (dependency / "final.bxl").write_text("""load("@records//:value.json", "value")

_discovered = read_root_config("cells", "extra")

def _run(ctx):
    if value in [["discover"], ["frozen"]] and not _discovered:
        ctx.output.print("BUCK2_COMMAND_V1")
        ctx.output.print_json({"config": "[cells]\\nrecords = __BUCK2_STAGE__/data\\nextra = __BUCK2_STAGE__/extra\\n"})
        return
    if value == ["discover"] and "extra" not in ctx.audit().cell():
        fail("Missing continuation cell")
    if value == ["fail"]:
        fail("Failed before commit")
    ctx.output.print("# Example")
    ctx.output.print("[example]")
    ctx.output.print("args = " + json.encode(value))

run = bxl_main(impl = _run, cli_args = {})
""")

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
        buck("inspect", "denied", error="Plan and [command_outputs] disagree")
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
        buck("tools", "read", error="Plan and [command_outputs] disagree")
        buck("tools", "record", "escape", error="Invalid command file path")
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
        buck("inspect", "denied", error="Plan and [command_outputs] disagree")
        buck("tools", "record", "frozen", error="Invalid command continuation")
        buck("tools", "record", "discover")
        assert b"discover" in lock.read_bytes()
        buck("tools", "record", "--", *args)
        original = lock.read_bytes()
        assert json.loads(original.split(b"args = ")[1]) == args
        inode = lock.stat().st_ino
        cache = root / ".buck2-commands"
        before = set(cache.iterdir())
        buck("tools", "record", "--", *args)
        assert lock.stat().st_ino == inode and set(cache.iterdir()) == before
        buck("tools", "record", "fail", error="Failed before commit")
        assert lock.read_bytes() == original
        fd = os.open(root, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            buck("tools", "record", error="Another workspace command")
        finally:
            os.close(fd)
        assert lock.read_bytes() == original
        cached = next(
            path / "data/value.json"
            for path in before
            if json.loads((path / "data/value.json").read_text()) == args
        )
        cached.write_text("[]")
        buck("tools", "record", "--", *args, error="Command cache changed")
        assert lock.read_bytes() == original
        lock.rename(root / "unrelated")
        lock.symlink_to(root / "unrelated")
        buck("tools", "record", error="Symlink in command path")
        assert (root / "unrelated").read_bytes() == original
    finally:
        buck("kill")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        verify_commands(Path(sys.argv[1]).resolve(), Path(tmp).resolve())
