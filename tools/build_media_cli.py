"""Build FFmpeg's command-line frontend only, using ffpyplayer's pinned Unix libraries."""
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request

URL = "https://ffmpeg.org/releases/ffmpeg-6.0.tar.xz"
SHA256 = "57be87c22d9b49c112b6d24bc67d42508660e6b718b3db89c44e47e289137082"
# Exact FFmpeg 6.0 ABI and header versions. Recheck on every ffpyplayer update.
LIBRARIES = {
    "avdevice": "60.1.100", "avfilter": "9.3.100", "avformat": "60.3.100",
    "avcodec": "60.3.100", "swresample": "4.10.100", "swscale": "7.1.100",
    "avutil": "58.2.100", "postproc": "57.1.100",
}


def source_archive(folder):
    local = os.environ.get("PRAAT_FFMPEG_ARCHIVE")
    if local:
        archive = Path(local).resolve(strict=True)
    else:
        archive = folder / "ffmpeg-6.0.tar.xz"
        with urllib.request.urlopen(URL, timeout=120) as response, archive.open("wb") as stream:
            shutil.copyfileobj(response, stream)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Unexpected FFmpeg source archive checksum")
    return archive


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
    # Wheels can have absolute /DLC/... install names even though dependencies
    # between the dylibs already use @loader_path.
    names = {lib.name for lib in libs}
    listing = subprocess.check_output(["otool", "-L", binary], text=True)
    changes = []
    for line in listing.splitlines()[1:]:
        old = line.strip().split(" (compatibility version", 1)[0]
        name = Path(old).name
        if name in names:
            changes.extend(["-change", old, "@loader_path/../packages/ffpyplayer/.dylibs/" + name])
            names.remove(name)
    if names:
        raise RuntimeError(f"Missing FFmpeg load commands: {sorted(names)}")
    subprocess.run(["install_name_tool", *changes, binary], check=True)


def compile_cli(runtime, arch, mac, archive, work):
    libs = libraries(runtime, mac)
    output = runtime / "bin/ffmpeg"
    output.parent.mkdir(exist_ok=True)
    src = work / arch / "ffmpeg-6.0"
    with tarfile.open(archive, "r:xz") as tar:
        # Only extract the verified upstream release, never an arbitrary archive.
        if hasattr(tarfile, "data_filter"):
            tar.extractall(src.parent, filter="data")
        else:  # Older Xcode Python, same pinned archive.
            tar.extractall(src.parent)
    options = ["--disable-everything", "--disable-doc", "--disable-x86asm", "--disable-autodetect",
               "--disable-static", "--enable-shared", "--disable-ffprobe", "--disable-ffplay",
               "--disable-debug", "--enable-gpl"]
    # Reflect the license reported by the linked libraries in the CLI too.
    codec = next(path for path in libs if path.name.startswith("libavcodec"))
    if b"--enable-nonfree" in codec.read_bytes():
        print(f"WARNING: {arch} ffpyplayer includes non-redistributable FFmpeg libraries. Local use only.")
        options.append("--enable-nonfree")
    if mac:
        cpu = "arm64" if arch == "arm64" else "x86_64"
        flags = ["-arch", cpu, "-mmacosx-version-min=14.0"]
        options += ["--cc=clang", "--target-os=darwin", "--arch=" + ("aarch64" if arch == "arm64" else cpu),
                    "--extra-cflags=" + " ".join(flags), "--extra-ldflags=" + " ".join(flags)]
        if cpu != platform.machine():
            options.append("--enable-cross-compile")
        link = ["clang", *flags, "-Wl,-headerpad_max_install_names"]
    else:
        # DT_RPATH also covers the wheel's indirect dependencies (e.g. libass).
        link = ["cc", "-Wl,--disable-new-dtags,-rpath,$ORIGIN/../packages/ffpyplayer.libs",
                "-Xlinker", "-rpath-link", "-Xlinker", str(libs[0].parent)]
    subprocess.run(["./configure", *options], cwd=src, check=True, stdout=subprocess.DEVNULL)
    # Ask the upstream Makefile for the frontend objects. Do not build libav*.
    subprocess.run(["make", "-f", "Makefile", "-f", "-", "-j4", "praat-cli"], cwd=src,
                   input=b"praat-cli: $(OBJS-ffmpeg)\n", check=True)
    objects = sorted((src / "fftools").glob("*.o"))
    subprocess.run([*link, *objects, *libs, "-lm", "-pthread", "-o", output], check=True)
    if mac:
        relocate_macos(output, libs)
    else:
        subprocess.run(["strip", output], check=True)
    print(f"FFmpeg frontend: {arch}, {output.stat().st_size:,} bytes")


def build_frontends(target, runtime):
    with tempfile.TemporaryDirectory(prefix="praat-ffmpeg-") as name:
        work = Path(name)
        archive = source_archive(work)
        for arch in (["arm64", "x64"] if target == "macos" else ["x64"]):
            compile_cli(runtime.resolve() / arch, arch, target == "macos", archive, work)


def verify_frontend(resources):
    arch = "arm64" if platform.machine() == "arm64" else "x64"
    binary = resources / "runtime" / arch / "bin/ffmpeg"
    # No device access. Exercise the installed copy with no system CLI on PATH.
    subprocess.run([binary, "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:d=0.2",
                    "-f", "lavfi", "-i", "anullsrc=d=0.2", "-c:v", "libx264", "-c:a", "aac",
                    "-f", "null", "-"], check=True, timeout=20, env={**os.environ, "PATH": ""})
