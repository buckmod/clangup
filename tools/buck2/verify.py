"""Check archive cells, per-cell names and direct CLI access with a real Buck2 daemon."""

from functools import partial
from hashlib import sha256
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from threading import Thread


def verify(buck2: Path, work: Path) -> None:
    root = work / "consumer"
    root.mkdir()
    source = work / "pkg"
    source.mkdir()
    (source / "BUCK").write_text(
        'load("@hook//:defs.bzl", "data")\ndata(glob(["*.txt"]))\n'
    )
    (source / "file.txt").write_text("archive input\n")
    archive = work / "pkg.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(source, "release")
    digest = sha256(archive.read_bytes()).hexdigest()
    (root / "adapter").mkdir()
    (root / "adapter/defs.bzl").write_text(
        'def data(files):\n    native.filegroup(name="data", srcs=files, visibility=["PUBLIC"])\n'
    )
    (root / "adapter/BUCK").write_text('filegroup(name="direct", srcs=[])\n')
    (root / "adapter/hidden").mkdir()
    (root / "adapter/hidden/BUCK").write_text('filegroup(name="bad", srcs=["pkg//:data"])\n')
    (root / "BUCK").write_text('filegroup(name="app", srcs=["pkg//:data"])\n')

    def buck(*args: str, error: str = "") -> None:
        result = subprocess.run(
            [buck2, *args], cwd=root, text=True, capture_output=True, timeout=120,
            env={**os.environ, "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"},
        )
        if bool(result.returncode) != bool(error) or error not in result.stderr:
            raise RuntimeError(f"buck2 {args} exited {result.returncode}\n{result.stdout}{result.stderr}")

    handler = partial(SimpleHTTPRequestHandler, directory=str(work))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        config = f"""[cells]
root = .
pkg = pkg
adapter = adapter
prelude = prelude
toolchains = toolchains
none = none
[external_cells]
prelude = bundled
pkg = archive
[external_cell_pkg]
url = http://127.0.0.1:{server.server_port}/pkg.tar.gz
sha256 = {digest}
strip_prefix = release
[buck2]
strict_cell_mappings = true
[cell_mappings]
root = pkg,prelude,toolchains
pkg = hook=adapter
prelude = toolchains,config=prelude,ovr_config=prelude,fbcode=none,fbcode_macros=none,fbsource=none,buck=none
[build]
execution_platforms = prelude//platforms:default
[parser]
target_platform_detector_spec = target://...->prelude//platforms:default
"""
        path = root / ".buckconfig"
        path.write_text(config)
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            buck("build", "//:app")
            buck("targets", "adapter//:direct")
            buck("targets", "adapter//hidden:bad", error="unknown cell alias")
            path.write_text(config.replace("pkg = hook=adapter\n", ""))
            buck("build", "//:app", error="unknown cell alias")
            path.write_text(config.replace(digest, "0" * 64))
            buck("targets", "pkg//:data", error="0" * 64)
            path.write_text(config)
            buck("build", "//:app")
            (root / "BUCK").write_text('filegroup(name="app", srcs=["adapter//:direct"])\n')
            buck("targets", "//:app", error="unknown cell alias")
        finally:
            server.shutdown()
            buck("kill")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        verify(Path(sys.argv[1]).resolve(), Path(directory).resolve())
