"""Report FFmpeg features in the current bundled interpreter, without opening devices."""
import ctypes
import json
from pathlib import Path
import sys
import os


def probe():
    packages = Path(sys.prefix).parent / "packages"
    folder, inputs = {
        "win32": ("share/ffpyplayer/ffmpeg/bin", ["gdigrab", "dshow"]),
        "darwin": ("ffpyplayer/.dylibs", ["avfoundation"]),
        "linux": ("ffpyplayer.libs", ["x11grab", "video4linux2"]),
    }[sys.platform]
    root = packages / folder

    def load(name):
        prefix = "" if sys.platform == "win32" else "lib"
        path, = root.glob(prefix + name + "*")
        return ctypes.CDLL(str(path))

    def lookup(function, names):
        function.argtypes = [ctypes.c_char_p]
        function.restype = ctypes.c_void_p
        return {name: bool(function(name.encode("ascii"))) for name in names}

    # Register device formats only. No enumeration, permissions or capture.
    devices = load("avdevice")
    devices.avdevice_register_all.argtypes = []
    devices.avdevice_register_all.restype = None
    devices.avdevice_register_all()
    codec = load("avcodec")
    codec.avcodec_license.restype = ctypes.c_char_p
    cli = root / "ffmpeg.exe" if sys.platform == "win32" else packages.parent / "bin/ffmpeg"
    return {
        "directory": str(root),
        "license": codec.avcodec_license().decode(),
        "cli": cli.is_file(),
        "inputs": lookup(load("avformat").av_find_input_format, inputs),
        "encoders": lookup(codec.avcodec_find_encoder_by_name,
                           ["libx264", "aac", "pcm_s16le", "libmp3lame", "png"]),
        "filters": lookup(load("avfilter").avfilter_get_by_name,
                          ["showinfo", "settb", "scale", "fps", "pad", "movie", "overlay", "scale2ref", "trim", "atrim", "adelay", "apad",
                           "asetrate", "aresample", "asetpts", "setpts"]),
    }


if __name__ == "__main__":
    os.environ.update(SDL_AUDIODRIVER="dummy", SDL_VIDEODRIVER="dummy")
    packages = Path(sys.prefix).parent / "packages"
    sys.path.insert(0, str(packages))
    dirs = [os.add_dll_directory(str(p)) for p in (packages / "share/ffpyplayer").glob("*/bin")] if os.name == "nt" else []
    from ffpyplayer.player import MediaPlayer
    result = probe()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["license"].startswith("GPL") or not result["cli"] or not all(
            all(result[category].values()) for category in ("filters", "encoders", "inputs")):
        raise SystemExit("Unexpected FFmpeg license or missing media features")
