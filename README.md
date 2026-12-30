# clangup & cmk

**Versioned C/C++ toolchains (`clangup`) and a pragmatic C++ project runner (`cmk`) for Linux and macOS.**

- **`clangup`** installs Clang and GCC, composes target runtimes and sysroots, and manages versioned host tools such as CMake and Ninja.

- **`cmk`** drives **CMake** projects (Ninja Multi-Config presets, sanitizers, C++20/23 modules, content-addressed external dependencies, in-tree Rust crates, `clang-format`/`clang-tidy`, and IDE presets).

Supported platforms: Linux (`x86_64`, `aarch64`) and macOS (Apple Silicon / `aarch64`).

## Installation

Install prebuilt `clangup` and `cmk` binaries:

```sh
curl -fsSL https://dl.clangup.dev/install.sh | sh
```

Run the installer again to update both commands to the latest stable release. To also install shell completions, replace `| sh` with `| sh -s -- --completion zsh` (supports `bash`, `fish`, or `zsh`; for Zsh, add the printed directory to `fpath` before `compinit`).

By default, binaries install to `~/.local/bin` (override with `CLANGUP_BIN_DIR` or `--bin-dir`). Add it to `PATH` if needed (`export PATH="$HOME/.local/bin:$PATH"`). You can also download verified binaries from [GitHub Releases](https://github.com/buckmod/clangup/releases), or build from source with Go:

```sh
go install ./cmd/clangup ./cmd/cmk
```

## Quickstart

### 1. Install a toolchain

```sh
clangup install clang
cmk toolchain clang --runtime libcxx
```

See [Managing toolchains](docs/toolchains.md) for host requirements, Linux cross compilation and static or shared runtime selection.

### 2. Start a CMake project

Use Git and [uv](https://docs.astral.sh/uv/) to create a C++23 project from [cmk-starter](https://github.com/buckmod/cmk-starter). Select managed Clang to build with LLVM libc++.

```sh
uvx copier copy --defaults -d toolchain=clang gh:buckmod/cmk-starter hello
cd hello
cmk run
cmk run -c Asan
cmk test
```

Add `-d modules=true` before the template URL for a named module library, an application and a CTest suite. The first configure installs the pinned CMake and Ninja versions and records their checksums in `cmk.lock`. Commit the lock and `.copier-answers.yml` with the project.

For an existing CMake repository, generate `cmk.yaml` with `cmk init`, or run `cmk build`, `run`, `test`, `tu`, `fmt`, and `lint` directly against an already-configured build tree without `cmk.yaml`.

### 3. Everyday commands

```sh
# CMake workflow
cmk build app -j8                 # build targets in the default configuration (Debug)
cmk build -c Release              # switch configuration without reconfiguring CMake
cmk run app -- --port 8080        # build and run with arguments
cmk tu src/parser.cc              # compile a single translation unit without linking
cmk check --syntax -c Debug       # check CMake translation units with clang-check
cmk fmt --staged                  # format staged C/C++ files with clang-format
cmk lint --branch                 # run clang-tidy on branch changes
cmk doctor                        # inspect toolchain, build tools, trees, modules, and store
```

Enable interactive shell completions for Bash, Zsh, Fish, or PowerShell:

```sh
source <(clangup completion zsh) && source <(cmk completion zsh)
```

## Documentation

Browse the full [Documentation Index](docs/README.md), or jump directly to a topic:

### Toolchains & build tools

- [Audit Linux artifacts](docs/toolchains.md#audit-linux-artifacts) with `clangup audit` to check a sysroot baseline, compare releases and inspect staged shared libraries.

- **[Managing toolchains (`clangup`)](docs/toolchains.md)** — Components (`clang`, `libcxx`, `gcc`), host requirements, package revisions, installing host build tools (`cmake`, `ninja`, `cmk`), offline reuse of installed releases, and handling removed upstream releases.

### CMake projects (`cmk`)

- **[Daily CMake workflow](docs/cmake/workflow.md)** — Copier and `cmk init`, foreign CMake trees, presets vs. multi-config sanitizers, auto-reconfigure, `build`/`run`/`test`/`install`/`tu`, `fmt`/`lint`, `ccache`, `env`/`shell`, IDE setup, and `cmk doctor`.
- **[C++20 and C++23 modules](docs/cmake/cxx-modules.md)** — `import std;` with CMake 4.5+, patched CMake (`4.5.2-clangup.1`), `CmkModules.cmake`, static layout & graph checks (`cmk modules check`), `cmk prepare`, and exporting modular libraries.
- **[External dependency store & recipes](docs/cmake/dependencies.md)** — `FetchContent` vs. `cmk` recipes, content-addressed caching, patches, `cmk dev` local overlays, `.cmk-exports`, `pkg-config`, and prerequisite ordering (`needs`).
- **[In-tree Rust crates](docs/cmake/rust.md)** — Exposing Cargo `staticlib` crates as CMake `find_package()` targets, `cxxbridge`/`cbindgen` headers, LTO, and calling Rust from C++ modules.

### Buck2 projects

The [C++ starter](https://github.com/buckmod/buck2-cpp-starter) selects
exact Registry releases by default and also supports Git pins. Its DotSlash
launchers pin [Buck2](https://github.com/buckmod/buck2/releases) and the
[Buckmod CLI](https://github.com/buckmod/buckmod/releases) independently.
Use `./buck2` to build a locked checkout and `./buckmod` to edit direct
dependencies. The root registers
[rules_cpp_toolchain](https://github.com/buckmod/rules_cpp_toolchain)
for an installed compiler or uses the [SDK adapter](https://github.com/buckmod/buckmod/blob/main/docs/toolchains.md#use-direct-sources)
to select clangup compiler, runtime and sysroot archives. Use
[the bundled Prelude](https://github.com/buckmod/buck2/blob/buckmod/BUCKMOD.md#named-modules) for named modules
and [cpp_devtools](https://github.com/buckmod/cpp_devtools) for compilation
databases and Clang checks.

### Reference, releases & internals

- **[Reference manual](docs/reference.md)** — Complete `cmk.yaml`, `cmk.user.yaml`, `cmk.lock`, and `cmk.dev.yaml` specifications, CMake injection & staleness rules, recipe environment contract, full `cmk` & `clangup` CLI flags, JSON schemas, and environment variables.
- **[Release policy](docs/releases.md)** — 1.x public interface guarantees, trying prereleases, checksum/attestation verification, and release publishing.
- **[Linux libc++ module manifest](docs/internals/linux-libcxx-module-manifest.md)** — How `clangup` pairs static libc++ with its `libc++.modules.json` manifest on Linux.
- **[Build configurations across C++ dependencies](docs/internals/cxx-build-configurations.md)** — Design notes comparing multi-configuration dependency graphs across Bazel, Cargo, CMake 4.5, `cmk`, and Buck2.
- **Maintainer guides**: [Building toolchain components](distribution/README.md) · [CMake and Ninja packages](tools/README.md) · [Docker builder & seed images](docker/clangup-seed/README.md) · [cmk-starter](https://github.com/buckmod/cmk-starter).

## License

The project is licensed under the [MIT License](LICENSE). Third-party components and distributed toolchains retain their own licenses.
