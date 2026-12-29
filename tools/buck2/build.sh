#!/usr/bin/env bash
set -euo pipefail

root=$PWD
src=$root/out/src
target=$root/out/targets/${TRIPLE:?}
stage=$root/out/stage
rust_target=${TRIPLE/arm64-apple-darwin/aarch64-apple-darwin}
resolver=${BUCKMOD_SOURCE:-$root/out/buckmod}
python3 tools/buck2/bundle.py "$resolver" "$src"
for patch in "$root"/tools/buck2/*.patch; do
  git -C "$src" apply --index "$patch"
done

(
  cd "$src"
  channel=$(sed -n 's/^channel = "\(.*\)"$/\1/p' rust-toolchain.toml)
  rustup toolchain install "${channel:?}" --profile minimal --no-self-update
  export RUSTUP_TOOLCHAIN=$channel
  export BUCK2_SET_EXPLICIT_VERSION=${PACKAGE_VERSION:?}
  BUCK2_RELEASE_TIMESTAMP=$(git log -1 --format=%cI)
  export BUCK2_RELEASE_TIMESTAMP
  export RUSTFLAGS='--cfg tokio_unstable -C strip=debuginfo -C codegen-units=1'
  if [[ $rust_target == aarch64-unknown-linux-gnu ]]; then
    export JEMALLOC_SYS_WITH_LG_PAGE=16
  fi
  cargo build --locked --release --bin buck2 --target "$rust_target" --target-dir "$root/out/build"
)

mkdir -p "$target" "$stage/bin" "$stage/share/licenses/buck2"
install -m 755 "out/build/$rust_target/release/buck2" "$stage/bin/buck2"
git -C "$resolver" rev-parse HEAD > "$stage/share/buckmod.commit"
cp "$src"/{LICENSE-APACHE,LICENSE-MIT,NOTICE} "$stage/share/licenses/buck2/"
"$stage/bin/buck2" --version | grep -F "$PACKAGE_VERSION"
python3 tools/buck2/verify.py "$stage/bin/buck2"
python3 tools/buck2/verify_commands.py "$stage/bin/buck2"
COPYFILE_DISABLE=1 tar -C "$stage" -cf - bin share | zstd -T0 -15 -o "$target/buck2.tar.zst"
