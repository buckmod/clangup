# Buck2 with bundled Buckmod

The client and resolver ship in one executable. Buckmod has its own
bundled cell alongside Prelude. A project selects the resolver by choosing
a Buck2 build and registers it in the root `.buckconfig` before resolving
any packages.

```ini
[cells]
root = .
buckmod = .buckmod/buckmod
prelude = prelude

[external_cells]
buckmod = bundled
prelude = bundled

[cell_mappings]
buckmod = root
```

Keep the project's other cells and Prelude mappings. The resolver reads
`root//:MODULE.bzl` and generates root and package mappings in
`.buckconfig.d/modules.lock`. Commit the lock with the manifest. See the
[Buckmod workspace guide](https://github.com/buckmod/buckmod/blob/main/docs/workspaces.md)
for a complete C++ configuration.

## Native module commands

Use the [project launcher](../../docs/toolchains.md#installing-host-build-tools)
to select the same client locally and in CI. After editing Git pins in
the [C++ starter](https://github.com/buckmod/buck2-cpp-starter), run

```sh
./buck2 mod resolve
./buck2 mod check
./buck2 mod graph
./buck2 mod explain rules_cppm
```

Commit the generated lock. A fresh checkout can build directly. In CI
run `./buck2 mod check` before regenerating any files.

The CLI parses the subcommand and runs the corresponding bundled
`buckmod//mod.bxl` entry once at the project root. To import a local catalog, use
`buck2 mod resolve --records FILE` with a project-relative path. The
Rust command `buckmod sync` verifies the remote index and supplies that file.
Ordinary builds read the committed configuration directly.

Local files are tracked through DICE. The bundled resolver can also read
the fixed producer lock path from Git commits and verified archives
through the external cell implementation. Fetching a source may download
its full tree. The producer lock supplies transitive public metadata, so
the current invocation can compute the graph before the new cells exist
in the active configuration.

Only `mod resolve` installs the lock. The client serializes writers for the
workspace, limits the result to 64 MiB, checks the previous contents and
atomically replaces a changed file after successful evaluation. A direct
`buck2 bxl buckmod//mod.bxl:resolve` prints the candidate. The next command
loads the updated configuration.

## BXL aliases

Use the root's `[bxl_aliases]` section to expose a script from a visible
cell. Each name selects one full function label.

```ini
[bxl_aliases]
fmt = cpp_devtools//check.bxl:fmt
```

```sh
./buck2 bxl fmt -m release -- --target root//app:app
./buck2 bxl cpp_devtools//check.bxl:fmt -m release -- --target root//app:app
```

The first form resolves the label with the root's build aliases even from
a subdirectory. Both forms keep the caller's working directory for script
arguments. Buck2 options precede `--`. The BXL function handles the rest.
An alias cannot supply arguments, chain to another alias or install a lock.
Removing a provider makes its aliases unavailable. Other aliases and native
module commands continue to work.

## Build and verify

Apply the HTTP cell and strict mapping patches first. The alias and Buckmod
patches can then be applied independently. The alias tests run in a project
that registers only Prelude as a bundled cell. The module tests register Buckmod and use full
BXL labels to verify the native command output.

The [workflow](../../.github/workflows/buck2-release.yml) checks out the
upstream Buck2 revision and a reviewed full Buckmod commit. [bundle.py](bundle.py)
stages the Starlark files selected by Buckmod's `bundle.json` in
`out/src/buckmod`, next to `out/src/prelude`. Cargo embeds each directory
as its own cell. The archive records the resolver revision in
`share/buckmod.commit`.

For a local Linux x86-64 build, start with a fresh `out/` and a checkout
of the resolver matching the manifest API. Run from the clangup root.

```sh
git clone --depth 1 --branch 2026-12-15 https://github.com/meta/buck2 out/src
BUCKMOD_SOURCE="$PWD/../buckmod" TRIPLE=x86_64-unknown-linux-gnu \
  PACKAGE_VERSION=2026-12-15-clangup.local bash tools/buck2/build.sh
python3 tools/buck2/verify.py "$PWD/out/stage/bin/buck2"
python3 tools/buck2/verify_commands.py "$PWD/out/stage/bin/buck2"
```

For repeated Cargo builds, refresh `out/src/buckmod` from a clean staging
directory to drop removed files. Use a distinct client version for a
changed bundle so existing daemons restart.
