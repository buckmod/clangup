# Managed Host Tools (`tools/`)

This directory builds and publishes standalone host tool archives distributed via `clangup`'s R2 storage (`tools/<tool>/<version>/targets/<triple>/<tool>.tar.zst`), consumed by `clangup tool`. Projects can also pin Buck2 through DotSlash and CMake and Ninja through `cmk.yaml`.

## Published tools

| Tool | Workflow | Purpose |
| --- | --- | --- |
| Buck2 | [`.github/workflows/buck2-release.yml`](../.github/workflows/buck2-release.yml) | Resolve dependencies with [bundled Buckmod](buck2/README.md), verify HTTP archive cells, restrict cell mappings and expose BXL aliases. |
| Patched CMake (`4.5.2-clangup.1`) | [`.github/workflows/cmake-release.yml`](../.github/workflows/cmake-release.yml) | CMake 4.5.2 built with [`cmake/unused-partition-bmis.patch`](cmake/unused-partition-bmis.patch) so Unix Clang + Ninja skips generating BMIs for unimported private C++20 module implementation partitions. |
| Ninja (`1.13.2`) | [`.github/workflows/ninja-release.yml`](../.github/workflows/ninja-release.yml) | Linux builds link libc++ statically and use the target sysroot for dynamic glibc (EL7 on x86-64, EL8 on AArch64). |

All three tools publish for `x86_64-unknown-linux-gnu`, `aarch64-unknown-linux-gnu`, and `arm64-apple-darwin`.

> Upstream Kitware CMake releases (numeric versions such as `4.5.2`) and `cmk` releases are downloaded directly from GitHub Releases rather than published here. See [Installing host build tools](../docs/toolchains.md#installing-host-build-tools).

## Buck2 distribution

The [build script](buck2/build.sh) compiles a pinned revision of
[buckmod/buck2](https://github.com/buckmod/buck2/tree/buckmod) with its
Rust toolchain and Cargo lockfile. The fork maintains HTTP external cells,
strict mappings, BXL aliases, bundled Buckmod and named C++ modules in Prelude.
See [configuration and verification](buck2/README.md) for the release procedure.

The upload Worker creates the [DotSlash launcher](../docs/toolchains.md#installing-host-build-tools)
from the three archive descriptors and publishes it at `tools/buck2/<version>/buck2`
before updating the index. The launcher and `clangup tool` use the same binary.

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
