"""Build a relocatable, offline Python tree per target using uv (not the user's venv)."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

VERSION = "3.14.10"
LOCK = Path(__file__).parent / "runtime/requirements.txt"
TARGETS = {
    "windows": [("x64", "windows-x86_64-none", "x86_64-pc-windows-msvc")],
    "linux": [("x64", "linux-x86_64-gnu", "x86_64-unknown-linux-gnu")],
    "macos": [("arm64", "macos-aarch64-none", "aarch64-apple-darwin"),
              ("x64", "macos-x86_64-none", "x86_64-apple-darwin")],
}


def bundle(platform, resources):
    target = resources.resolve() / "runtime"
    if target.exists():
        raise FileExistsError(f"Use a clean package directory: {target}")
    with tempfile.TemporaryDirectory(dir=resources.resolve()) as work:
        stage = Path(work)
        for arch, suffix, triple in TARGETS[platform]:
            folder = stage / "runtime" / arch
            folder.mkdir(parents=True)
            key = f"cpython-{VERSION}-{suffix}"
            subprocess.run(["uv", "python", "install", key, "--install-dir", stage / "interpreters",
                            "--no-bin", "--no-registry"], check=True)
            shutil.copytree(stage / "interpreters" / key, folder / "python", symlinks=True,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            env = os.environ.copy()
            if platform == "macos":
                # Both CSPA wheels use the macosx_14_0 tag.
                env["MACOSX_DEPLOYMENT_TARGET"] = "14.0"
            subprocess.run(["uv", "pip", "install", "--target", folder / "packages",
                            "--python-version", VERSION, "--python-platform", triple,
                            "--link-mode", "copy", "--require-hashes", "-r", LOCK], check=True, env=env)
            # Do not ship console scripts with host-specific interpreter paths.
            (folder / "packages" / ".lock").unlink(missing_ok=True)
            for name in ("bin", "Scripts"):
                commands = folder / "packages" / name
                if commands.is_dir():
                    shutil.rmtree(commands)
        shutil.copyfile(LOCK, stage / "runtime/requirements.txt")
        (stage / "runtime").rename(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("platform", choices=TARGETS)
    parser.add_argument("resources", type=Path)
    args = parser.parse_args()
    args.resources.mkdir(parents=True, exist_ok=True)
    bundle(args.platform, args.resources)
