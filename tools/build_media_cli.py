"""Build FFmpeg once per ABI and bind both ffpyplayer and the CLI to that build."""
import argparse
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
import zipfile

TOOLS = Path(__file__).resolve().parent
LOCK = TOOLS / "runtime/media-sources.txt"
SOURCES = [line.split() for line in LOCK.read_text().splitlines() if line]
WINDOWS_TOOLS = [
    ("7f4e94c4c3a22644d55d161c15c3c0cb4aae2373a83af87e460bb8c0af7058be",
     "https://github.com/mstorsjo/llvm-mingw/releases/download/20261215/"
     "llvm-mingw-20261215-ucrt-ubuntu-22.04-x86_64.tar.xz"),
    ("dddafbf0705a8cbe1f97c69680886ce147ed4d38f1d04e03523681298e081b0f",
     "https://github.com/libsdl-org/SDL/releases/download/release-2.30.12/SDL2-devel-2.30.12-mingw.tar.gz"),
]
# Original dependency names embedded in ffpyplayer 4.5.4, retained for ABI-compatible 6.1.
LIBRARIES = {
    "avdevice": "60.1.100", "avfilter": "9.3.100", "avformat": "60.3.100",
    "avcodec": "60.3.100", "swresample": "4.10.100", "swscale": "7.1.100",
    "avutil": "58.2.100", "postproc": "57.1.100",
}


def fetch(folder, digest, url):
    archive = folder / url.rsplit("/", 1)[-1]
    if not archive.exists():
        subprocess.run(["curl", "-fLsS", "--retry", "4", "--max-time", "300",
                        "-o", str(archive), url], check=True)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Unexpected source archive checksum: {archive.name}")
    return archive


def sources(destination):
    with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(destination, "x") as bundle:
        for entry in SOURCES:
            path = fetch(Path(folder), *entry)
            bundle.write(path, path.name)
        for path in (LOCK, TOOLS / "build_media.sh", Path(__file__)):
            bundle.write(path, str(path.resolve().relative_to(TOOLS.parent)))


def collect(work, target, dest):
    dest.mkdir(parents=True, exist_ok=True)
    out = work / "output"
    if target == "windows":
        for item in (out / "bin").iterdir():
            if item.suffix in (".dll", ".exe"):
                shutil.copy2(item, dest)
        shutil.copy2(next(work.glob("SDL2-*/x86_64-w64-mingw32/bin/SDL2.dll")), dest)
    else:
        for lib, version in LIBRARIES.items():
            major = version.split(".")[0]
            name = f"lib{lib}.{major}.dylib" if target == "macos" else f"lib{lib}.so.{major}"
            shutil.copy2(out / "lib" / name, dest)
        for name in ("ffmpeg", "ffprobe"):
            shutil.copy2(out / "bin" / name, dest)
    licences = dest / "licenses"
    licences.mkdir(exist_ok=True)
    for pattern in ("ffmpeg-6.1.7/COPYING.GPLv2", "x264-*/COPYING", "lame-*/COPYING",
                    "freetype-*/docs/FTL.TXT", "harfbuzz-*/COPYING"):
        path, = work.glob(pattern)
        shutil.copy2(path, licences / (pattern.split("-")[0] + ".txt"))
    if target == "windows":
        shutil.copy2(work / "zlib-1.3.1/README", licences / "zlib.txt")
    shutil.copy2(LOCK, licences)


def compile_media(target, arch, dest):
    with tempfile.TemporaryDirectory(prefix="praat-av-") as name:
        work = Path(name)
        env = os.environ.copy()
        entries = SOURCES[:5]
        if target == "windows":
            entries += [SOURCES[5], *WINDOWS_TOOLS]
            env["PATH"] = str(work / "llvm-mingw-20261215-ucrt-ubuntu-22.04-x86_64/bin") + ":" + env["PATH"]
        for entry in entries:
            archive = fetch(work, *entry)
            subprocess.run(["tar", "xf", archive.name], cwd=work, check=True)
            archive.unlink()
        subprocess.run(["bash", TOOLS / "build_media.sh", target, arch], env=env, cwd=work, check=True)
        collect(work, target, dest)


def libraries(runtime, mac):
    folder = runtime / "packages" / ("ffpyplayer/.dylibs" if mac else "ffpyplayer.libs")
    paths = []
    for name, version in LIBRARIES.items():
        pattern = f"lib{name}.{version}.dylib" if mac else f"lib{name}-*.so.{version}"
        matches = list(folder.glob(pattern))
        if len(matches) != 1:
            raise ValueError(f"Expected exactly one {pattern} in {folder}")
        paths.append(matches[0])
    return paths


def relocate_macos(binary, libs):
    shared = binary in libs
    prefix = "@loader_path/" if shared else "@loader_path/../packages/ffpyplayer/.dylibs/"
    names = {lib.name: lib.name for lib in libs}
    for name, version in LIBRARIES.items():
        names[f"lib{name}.{version.split('.')[0]}.dylib"] = f"lib{name}.{version}.dylib"
    changes = ["-id", prefix + binary.name] if shared else []
    listing = subprocess.check_output(["otool", "-L", binary], text=True)
    for line in listing.splitlines()[2 if shared else 1:]:
        old = line.strip().split(" (compatibility version", 1)[0]
        new = names.get(Path(old).name)
        if new:
            changes.extend(["-change", old, prefix + new])
    if not changes:
        raise ValueError(f"Missing shared FFmpeg dependencies: {binary}")
    subprocess.run(["install_name_tool", *changes, binary], check=True)


def install_unix(runtime, media, mac):
    libs = libraries(runtime, mac)
    # The wheel also bundles codecs that were only needed by the discarded build.
    for path in libs[0].parent.iterdir():
        if path.is_file() and not path.name.startswith("libSDL2-"):
            path.unlink()
    commands = runtime / "bin"
    commands.mkdir(exist_ok=True)
    mapping = {}
    for (name, version), dest in zip(LIBRARIES.items(), libs):
        major = version.split(".")[0]
        original = f"lib{name}.{major}.dylib" if mac else f"lib{name}.so.{major}"
        shutil.copy2(media / original, dest)
        mapping[original] = dest.name
    for name in ("ffmpeg", "ffprobe"):
        shutil.copy2(media / name, commands / name)
        (commands / name).chmod(0o755)
    for binary in [*libs, commands / "ffmpeg", commands / "ffprobe"]:
        if mac:
            relocate_macos(binary, libs)
        else:
            rpath = "$ORIGIN" if binary in libs else "$ORIGIN/../packages/ffpyplayer.libs"
            args = ["patchelf", "--force-rpath", "--set-rpath", rpath]
            if binary in libs:
                args.extend(["--set-soname", binary.name])
            needed = subprocess.check_output(["patchelf", "--print-needed", binary], text=True)
            for dep in needed.splitlines():
                if dep in mapping:
                    args.extend(["--replace-needed", dep, mapping[dep]])
            subprocess.run([*args, binary], check=True)


def build_frontends(target, runtime):
    for arch in (["arm64", "x64"] if target == "macos" else ["x64"]):
        base = runtime.resolve() / arch
        media = TOOLS.parent / "build/media" / target / arch
        if not (media / "licenses/media-sources.txt").is_file():
            if target == "windows":
                raise RuntimeError("Build Windows media in Linux/WSL first: python3 tools/build_media_cli.py windows x64")
            compile_media(target, arch, media)
        if (media / "licenses/media-sources.txt").read_bytes() != LOCK.read_bytes():
            raise ValueError("Rebuild media for the current lock file")
        shutil.copytree(media / "licenses", base / "media-licenses")
        if target == "windows":
            parent = base / "packages/share/ffpyplayer"
            folder = parent / "ffmpeg"
            shutil.rmtree(folder)
            (folder / "bin").mkdir(parents=True)
            for item in media.iterdir():
                if item.suffix in (".dll", ".exe"):
                    shutil.copy2(item, folder / "bin")
            shutil.copy2(media / "SDL2.dll", parent / "sdl/bin/SDL2.dll")
        else:
            install_unix(base, media, target == "macos")


def verify_frontend(resources):
    arch = "arm64" if platform.machine() == "arm64" else "x64"
    binary = resources / "runtime" / arch / "bin/ffmpeg"
    subprocess.run([binary, "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=0.2",
                    "-f", "lavfi", "-i", "anullsrc=d=0.2", "-c:v", "libx264", "-c:a", "aac",
                    "-f", "null", "-"], check=True, timeout=20, env={**os.environ, "PATH": ""})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("target", choices=("sources", "windows", "linux", "macos"))
    parser.add_argument("arch_or_archive")
    args = parser.parse_args()
    if args.target == "sources":
        sources(args.arch_or_archive)
    else:
        compile_media(args.target, args.arch_or_archive,
                      TOOLS.parent / "build/media" / args.target / args.arch_or_archive)
