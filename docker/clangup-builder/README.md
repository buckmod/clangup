# clangup builder image

The builder image provides the native build environment shared by LLVM
toolchain builds:

- GCC and the platform C/C++ development files;
- CMake, Ninja, Python, Perl, Git and archive tools;
- static compression, TLS, HTTP and XML dependencies under
  `/opt/clangup-builder`.

The multi-architecture image uses an EL7 base for `linux/amd64` and an EL8 base
for `linux/arm64`.

## Build

```sh
docker build \
  --network host \
  -f docker/clangup-builder/Dockerfile \
  -t clangup-builder:1 .
```

```sh
docker build \
  --network host \
  --platform linux/arm64 \
  --build-arg BASE_IMAGE=quay.io/centos/centos:8 \
  --build-arg BASE_PROFILE=el8 \
  -f docker/clangup-builder/Dockerfile \
  -t clangup-builder:1 .
```

Published tags are immutable version numbers (`1`, …) and `latest` via
[`.github/workflows/clangup-builder.yml`](../../.github/workflows/clangup-builder.yml),
which refuses to overwrite an existing version tag.

## Restore a build image

Use [Restore build image](../../.github/workflows/restore-image.yml) on
`main` to recover a missing builder or seed image from a public GHCR
namespace. Supply the source owner, image name, version and the index digest
from a trusted build record. The workflow verifies both Linux architectures,
copies the index and its images by digest, and checks the destination against
the original index. It refuses to replace an existing tag with a different
digest. Select `latest` only when restoring the current version.
