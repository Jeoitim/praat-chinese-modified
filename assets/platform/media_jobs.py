"""Local media inspection and export. No playback and no device access."""
from dataclasses import dataclass
import math
from pathlib import Path
import re
import subprocess
import tempfile

from media_io import HIDDEN, executable, ffmpeg_error, output_file

TYPES = ("mp4", "mkv", "mov", "webm", "avi", "wmv", "flv", "mpg", "mpeg", "m4v", "3gp",
         "wav", "aiff", "m4a", "mp3", "ogg", "flac", "aac", "opus", "wma")
AUDIO = TYPES[11:]


@dataclass
class Info:
    seconds: float
    video: bool
    tracks: int
    origin: float = 0.0


def inspect(ffmpeg, path):
    path = Path(path).resolve(strict=True)
    if not path.is_file():
        raise ValueError("请选择本地文件。")
    result = subprocess.run([executable(ffmpeg), "-hide_banner", "-nostdin", "-protocol_whitelist",
                             "file,pipe", "-i", str(path)], capture_output=True, timeout=15,
                            creationflags=HIDDEN)
    log = result.stderr.decode("utf-8", "replace")
    duration = re.search(r"Duration:\s+(\d+):(\d+):([\d.]+)", log)
    streams = re.findall(r"Stream #0:(\d+)[^:\n]*: (Audio|Video):([^\n]*)", log)
    video = any(kind == "Video" and "attached pic" not in detail for _, kind, detail in streams)
    tracks = len({index for index, kind, _ in streams if kind == "Audio"})
    if not duration or not (video or tracks):
        raise ValueError("无法读取时长或音视频轨道，请检查所选媒体。")
    seconds = int(duration[1]) * 3600 + int(duration[2]) * 60 + float(duration[3])
    if seconds <= 0:
        raise ValueError("文件时长为零。")
    start = re.search(r"Duration:[^\n]*?start:\s*(-?[\d.]+)", log)
    return Info(seconds, video, tracks, float(start[1]) if start else 0.0)


def preview(ffmpeg, source, position):
    p = subprocess.run([executable(ffmpeg), "-v", "error", "-nostdin", "-ss", str(position),
                        "-i", str(source), "-an", "-frames:v", "1", "-vf",
                        "scale=860:440:force_original_aspect_ratio=decrease", "-f", "image2pipe",
                        "-vcodec", "png", "-"], capture_output=True, timeout=10, creationflags=HIDDEN)
    return p.stdout


def export(ffmpeg, source, destination, options, progress=None, duration=0):
    with output_file(destination) as temp:
        args = [executable(ffmpeg), "-nostdin", "-hide_banner", "-n", "-loglevel", "error",
                "-progress", "pipe:1", "-nostats", "-i", str(source), *options, str(temp)]
        # Read both streams without filling a pipe if a corrupt input floods stderr.
        with tempfile.TemporaryFile() as log:
            with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=log, creationflags=HIDDEN) as proc:
                for line in proc.stdout:
                    if progress and duration and line.startswith(b"out_time_us="):
                        value = line.split(b"=")[1].strip()
                        if value.isdigit():
                            progress(min(1, int(value) / 1e6 / duration))
                if proc.wait():
                    log.seek(0)
                    raise ValueError(ffmpeg_error(log.read(8192).decode(errors="replace")))
        inspect(ffmpeg, temp)


def trim(ffmpeg, source, destination, info, start, end, progress=None):
    if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= info.seconds):
        raise ValueError("请在文件时长内选择区间，终点要晚于起点。")
    args = ["-ss", str(start), "-t", str(end - start)]
    if info.video:
        args += ["-map", "0:V:0", "-map", "0:a?", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                 "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:a", "aac"]
    else:
        args += ["-map", "0:a:0", "-c:a", "pcm_s16le"]
    export(ffmpeg, source, destination, args, progress, end - start)


def process(ffmpeg, source, folder, operation, extension, progress=None):
    info = inspect(ffmpeg, source)
    if operation == "提取全部音轨":
        if not info.tracks:
            return []
        jobs = [(folder / (source.stem + (f"-音轨{i + 1:02}" if info.tracks > 1 else "") + ".wav"),
                 ["-map", f"0:a:{i}", "-c:a", "pcm_s16le"]) for i in range(info.tracks)]
    elif operation == "移除声音":
        if not info.video:
            return []
        jobs = [(folder / f"{source.stem}-无声.mkv", ["-map", "0:V", "-an", "-c:v", "copy"])]
    else:
        if extension not in TYPES:
            raise ValueError("不支持此输出格式。")
        if extension in AUDIO and not info.tracks:
            return []
        if not info.video and extension not in AUDIO:
            raise ValueError("音频文件请选择音频格式。")
        maps = ["-map", "0:a:0"] if extension in AUDIO else ["-map", "0:V:0", "-map", "0:a?"]
        jobs = [(folder / f"{source.stem}.{extension}", maps)]
    for out, _ in jobs:
        if out.exists():
            raise FileExistsError(f"{out.name} 已存在")
    for i, (out, options) in enumerate(jobs):
        export(ffmpeg, source, out, options,
               (lambda fraction: progress((i + fraction) / len(jobs))) if progress else None,
               info.seconds)
    return [path for path, _ in jobs]
