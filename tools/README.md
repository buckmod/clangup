# Managed Host Tools (`tools/`)

This directory builds and publishes standalone host tool archives distributed via `clangup`'s R2 storage (`tools/<tool>/<version>/targets/<triple>/<tool>.tar.zst`), consumed by `clangup tool`. Projects can also pin Buck2 through DotSlash and CMake and Ninja through `cmk.yaml`.

## Published tools

| Tool | Workflow | Purpose |
| --- | --- | --- |
| Patched Buck2 | [`.github/workflows/buck2-release.yml`](../.github/workflows/buck2-release.yml) | Use checked HTTP archives as cells, scope build aliases to direct dependencies and resolve modules with bundled Buckmod and name BXL scripts. |
| Patched CMake (`4.5.2-clangup.1`) | [`.github/workflows/cmake-release.yml`](../.github/workflows/cmake-release.yml) | CMake 4.5.2 built with [`cmake/unused-partition-bmis.patch`](cmake/unused-partition-bmis.patch) so Unix Clang + Ninja skips generating BMIs for unimported private C++20 module implementation partitions. |
| Ninja (`1.13.2`) | [`.github/workflows/ninja-release.yml`](../.github/workflows/ninja-release.yml) | Linux builds link libc++ statically and use the target sysroot for dynamic glibc (EL7 on x86-64, EL8 on AArch64). |

All three tools publish for `x86_64-unknown-linux-gnu`, `aarch64-unknown-linux-gnu`, and `arm64-apple-darwin`.

> Upstream Kitware CMake releases (numeric versions such as `4.5.2`) and `cmk` releases are downloaded directly from GitHub Releases rather than published here. See [Installing host build tools](../docs/toolchains.md#installing-host-build-tools).

## Patched Buck2

The workflow pins the commit behind the upstream date tag. [The build script](buck2/build.sh) applies the numbered patches in order, installs the Rust nightly specified in `rust-toolchain.toml`, and builds the binary with bundled Prelude and Buckmod using the patched Cargo lockfile. The version reported by `buck2 --version` includes the package revision. Increment the revision whenever a release for the same upstream tag changes.

1. [HTTP archive cells](buck2/0001-http-archive-cells.patch) add the `archive` origin. The root configuration supplies `url`, `sha256` and an optional `strip_prefix` in `[external_cell_<name>]`. Buck2 verifies the bytes before extracting regular files and directories from plain, gzip or zstd tar archives. The cell is available to Starlark imports and `glob()`.
2. [Cell mappings](buck2/0002-strict-cell-mappings.patch) give each cell a set of names for dependencies. For example, `client = codec=codec_v2` in `[cell_mappings]` lets `client` use `codec//:lib`. With `[buck2] strict_cell_mappings = true`, a cell missing from the table can refer only to itself. CLI arguments accept canonical cell names so maintainers can inspect transitive dependencies. Build files keep their scoped names.
3. [BXL aliases](buck2/0003-bxl-aliases.patch) resolve short function names in the root mapping.
4. [Buckmod](buck2/0004-buckmod.patch) embeds the resolver alongside Prelude and adds native `mod` commands. The resolver reads producer locks through Buck2's tracked filesystem and external cell cache. Only `mod resolve` installs the workspace lock. See [configuration and verification](buck2/README.md).

Run `python3 tools/buck2/verify.py /path/to/buck2` to build from a loopback archive, change mappings and check CLI and build-file lookup in the same daemon. Run `python3 tools/buck2/verify_commands.py /path/to/buck2` to check command selection, argument forwarding and lock replacement. CI runs both checks on each host before packaging. The upload Worker generates the [DotSlash launcher](../docs/toolchains.md#installing-host-build-tools) from the three verified archive descriptors and publishes it at `tools/buck2/<version>/buck2` before updating the tool index. The launcher and `clangup tool` use the same `bin/buck2` in each archive.

## Linux Ninja

Ninja's bootstrap runs the first executable to rebuild itself. Each Ubuntu runner uses its own CPU architecture and selects the target distribution with `cmk toolchain`. For example, from an unpacked Ninja source tree on x86-64, run

```sh
prefix=$(cmk toolchain clang --runtime libcxx --target x86_64-unknown-linux-gnu --sysroot el7 --linkage static)
CXX="$prefix/bin/clang++" AR="$prefix/bin/llvm-ar" CXXFLAGS="-O2" python3 configure.py --bootstrap
```

For AArch64, use `--target aarch64-unknown-linux-gnu --sysroot el8`. CI checks the packaged executable's loader, shared libraries and glibc symbol versions against the target baseline (2.17 or 2.28). It then runs Ninja in a matching CentOS container to check its version and build a small target.

## Patched CMake (`tools/cmake/`)

- [`cmake/unused-partition-bmis.patch`](cmake/unused-partition-bmis.patch) — Teaches Ninja dyndep generation for Unix Clang's GNU frontend to emit `-x c++` (object-only compilation without a BMI) for private implementation partitions that no translation unit imports.
- [`cmake/build.sh`](cmake/build.sh) builds CMake with Clang and static LLVM libc++. Linux packages also link OpenSSL statically. Each tool must exit successfully and report the upstream version before packaging.
- [`cmake/verify.sh`](cmake/verify.sh) exercises C++20 named modules to confirm unused private implementation partitions skip BMI creation while imported partitions and primary interfaces build normally.

## Assembling and publishing (`publish.py`)

[`publish.py`](publish.py) packages per-target `<tool>.tar.zst` archives into a `clangup.tool-release/v1` descriptor (`release.json`) and optionally uploads them to the R2 uploader endpoint using `/v1/tools/uploads:presign` and `/v1/tools:publish` with `Cache-Control: public, max-age=31536000, immutable`:

```sh
# Assemble release.json locally without uploading
python3 tools/publish.py \
  --tool cmake \
  --version 4.5.2-clangup.1 \
  --targets /path/to/targets \
  --output /path/to/out

# Run unit tests
python3 -m unittest discover -s tools -p 'test_*.py'
```
