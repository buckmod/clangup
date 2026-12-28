# Workspace commands

The workspace root chooses which BXL functions appear as Buck2 commands.
An application can expose tools from its dependencies and keep the same
short names when it changes providers. A library's own command registrations
apply when a developer works on that library as the root.

## Delegate a command group

The root assigns a local name to a provider's command catalog. A workspace
can pin `buckmod` during bootstrap, select `cpp_devtools` through the lock
and expose a separate toolchain command under the same group.

```ini
[command_groups]
mod = buckmod//catalog.bxl:commands
cpp = cpp_devtools//commands.bxl:commands

[commands]
cpp.explain = cxx_rules//explain.bxl:explain

[command_outputs]
mod.resolve = .buckconfig.d/modules.lock
```

The client reads root registrations before fetching cells. It also accepts
root `.buckconfig.d/` fragments other than `*.lock` and local overrides in
`.buckconfig.local`. Built-in commands and their aliases take precedence.
The client resolves labels through the root's build aliases, even when
invoked in a dependency directory. An absent alias disables that provider.
With strict mappings, a transitive cell's canonical CLI name alone cannot
register commands. Removing `cpp_devtools` and resolving again leaves
`cpp explain` available from the toolchain.

```sh
./buck2 mod --help
./buck2 mod resolve
./buck2 mod check
./buck2 cpp compdb --help
./buck2 cpp compdb -m release --target root//app:app --source-only true
```

Top-level help and shell completion work before fetching cells. Group help
and delegated commands use a BXL request to read the selected catalog.
For pinned Git and archive providers the client caches names under
`.buck2-commands/` for completion. The cache key includes the entry label
and source pin. Dispatch always reads the catalog through Buck2.

## Publish a catalog

Expose a BXL function with no arguments. Keep it independent of the root
manifest so users can ask for help before the project loads successfully.

```python
def _commands(ctx):
    ctx.output.print_json({
        "version": 1,
        "commands": [
            {"name": "graph", "entry": "//commands.bxl:graph",
             "help": "Show the dependency graph", "workflow": True},
        ],
    })

commands = bxl_main(impl = _commands, cli_args = {})
```

Each entry supplies a single subcommand name, a one-line description and a
label relative to the provider cell. Use distinct names for catalog entries
and explicit commands. The client rejects conflicting catalog entries.
The optional `workflow` flag enables the two-phase protocol below. The root
grants lock writes separately for each fully qualified command.

A plain label runs one ordinary BXL request. Its function defines the typed
arguments and leaf help, so asking for leaf help can fetch its cell. Buck2
handles global and BXL options such as `-c` and `-m`. Use `--` to pass a
conflicting option name to the function. The client passes argument values
directly and never evaluates a shell command.

## Read metadata from a cell

A BXL function can call `ctx.fs.read_text("alias//path/to/file")` to read
UTF-8 text. The label uses the function's cell mappings. The path must
stay in that cell and contain no symbolic links. DICE tracks the input,
and the normal external cell backend fetches a pinned tree when needed.
Reading metadata does not require a BUCK file or an execution platform.

## Run a workflow

Use `workflow = True` in a command catalog or prefix a direct BXL label
with `command ` to enable protocol v1. Register trusted providers only.
The root grants each lock output separately in `[command_outputs]`.

The function accepts `request = cli_args.json()`. Buck2 sends
`{"version":1,"argv":[...]}` and captures the result. The function can
return its final response immediately. When it needs more inputs, it
prints `BUCK2_PREPARE_V1` on the first line and one JSON object below it.

```json
{
  "digest": "project-input-fingerprint",
  "imports": ["root"],
  "cells": {
    "_cmd_lib": {"path": "libs/lib"},
    "_cmd_existing": {"alias": "another_cell"}
  }
}
```

Use names beginning with `_cmd_` for temporary bindings. Each value
identifies an existing cell, a workspace-relative path, a Git source
(`git`, `commit`) or an HTTP archive (`url`, `sha256`, optional
`strip_prefix`). The client creates a request-local configuration with
these bindings and the named imports visible to the provider. It invokes
the same function once more with the original arguments and the supplied
`digest`. Check that the project inputs still match before using the
prepared cells. Each response is limited to 64 MiB.

Return ordinary text for stdout. For a registered lock output, print
`BUCK2_LOCK_V1` on its own line followed by the complete file. The client
checks the grant, rejects symlinks and concurrent writers, and replaces
the file atomically if its contents changed. The temporary configuration
expires when the command finishes. Only completion hints persist in
`.buck2-commands/`. Normal BXL actions use the workspace execution policy.
