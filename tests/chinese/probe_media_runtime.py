"""Report FFmpeg features in the current bundled interpreter, without opening devices."""
import ctypes
import json
from pathlib import Path
import sys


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
                          ["scale", "fps", "pad", "drawtext", "trim", "atrim", "adelay", "apad",
                           "asetrate", "aresample", "asetpts", "setpts"]),
    }


if __name__ == "__main__":
    print(json.dumps(probe(), ensure_ascii=False, indent=2))
