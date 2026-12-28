"""Install pinned native FFmpeg files from Bytedeco. No Java, Conda or compilation."""
import argparse
import hashlib
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
import zipfile

TOOLS = Path(__file__).resolve().parent
LOCK = TOOLS / "runtime/media-sources.txt"
SOURCES = [line.split() for line in LOCK.read_text().splitlines() if line]
VERSION = "6.1.1-1.5.10"
BASE = "https://repo.maven.apache.org/maven2/org/bytedeco/ffmpeg/" + VERSION
NATIVE = {
    ("windows", "x64"): ("windows-x86_64", "235553b704017b427acec6f5acb4a07983fdc0392b32f804fa87f220bc0ed307"),
    ("linux", "x64"): ("linux-x86_64", "f4c864fa521fde7bce86440d2fff63153c2e23132b6f67d7b335e87893d1500e"),
    ("macos", "arm64"): ("macosx-arm64", "db93cc12fb6e71de0b949677a545c415f783d6d673a433567055e3cfc408c94b"),
    ("macos", "x64"): ("macosx-x86_64", "47503f060173b03828ae18273884b153e3e8954c8fca01608e2a074f6cda9c72"),
}
# Original dependency names embedded in ffpyplayer 4.5.4, retained for ABI-compatible 6.1.
LIBRARIES = {
    "avdevice": "60.1.100", "avfilter": "9.3.100", "avformat": "60.3.100",
    "avcodec": "60.3.100", "swresample": "4.10.100", "swscale": "7.1.100",
    "avutil": "58.2.100", "postproc": "57.1.100",
}


def fetch(folder, digest, url, name=None):
    archive = folder / (name or url.rsplit("/", 1)[-1])
    cache = os.environ.get("PRAAT_MEDIA_CACHE")
    if cache and (Path(cache) / archive.name).is_file():
        archive = Path(cache) / archive.name
    if not archive.exists():
        subprocess.run(["curl", "-fLsS", "--retry", "4", "--max-time", "300",
                        "-o", str(archive), url], check=True)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Unexpected archive checksum: {archive.name}")
    return archive


def sources(destination):
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(4) as pool:
        paths = list(pool.map(lambda entry: fetch(Path(folder), *entry), SOURCES))
        with zipfile.ZipFile(destination, "x") as bundle:
            for path in paths:
                bundle.write(path, path.name)
            for path in (LOCK, LOCK.with_name("media-licenses.txt"), TOOLS / "build_media_cli.py",
                         TOOLS.parent / "THIRD_PARTY_NOTICES.md"):
                bundle.write(path, str(path.relative_to(TOOLS.parent)))


def unpack_native(target, arch, work):
    platform_id, digest = NATIVE[target, arch]
    url = f"{BASE}/ffmpeg-{VERSION}-{platform_id}-gpl.jar"
    windows = target == "windows"
    names = ["ffmpeg.exe", "ffprobe.exe"] if windows else ["ffmpeg", "ffprobe"]
    for name, version in LIBRARIES.items():
        major = version.split(".")[0]
        names.append(f"{name}-{major}.dll" if windows else
                     f"lib{name}.{major}.dylib" if target == "macos" else f"lib{name}.so.{major}")
    with zipfile.ZipFile(fetch(work, digest, url)) as archive:
        for name in names:
            entry, = [item for item in archive.namelist() if item.endswith("/" + name)]
            content = archive.read(entry)
            if b"--enable-nonfree" in content:
                raise ValueError(f"Non-redistributable FFmpeg: {name}")
            (work / name).write_bytes(content)
    return names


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
        shutil.copy2(LOCK, base / "media-sources.txt")
        shutil.copy2(LOCK.with_name("media-licenses.txt"), base / "media-licenses.txt")
        with tempfile.TemporaryDirectory(prefix="praat-media-") as folder:
            media = Path(folder)
            files = unpack_native(target, arch, media)
            if target == "windows":
                dest = base / "packages/share/ffpyplayer/ffmpeg"
                shutil.rmtree(dest)
                (dest / "bin").mkdir(parents=True)
                for name in files:
                    shutil.copy2(media / name, dest / "bin")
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
    parser.add_argument("archive")
    sources(parser.parse_args().archive)
