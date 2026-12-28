"""Screen, camera and audio recorder by jeoitim. Original workflows by 贝先明、向柠."""
from contextlib import ExitStack
from dataclasses import dataclass
import math
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile
import threading
import time
import wave

from media_io import HIDDEN, executable, ffmpeg_error, output_file

RATE = 48000
FPS = 25
PREVIEW_SIZE = (192, 108)


@dataclass(frozen=True)
class Device:
    label: str
    key: str
    number: int = 0


def audio_devices(api, playback=False):
    values = api.output_devices() if playback else api.input_devices()
    result = {}
    for target in values:
        if not target.device_id:
            continue
        name = target.name or ("播放设备" if playback else "音频输入")
        label = f"{len(result) + 1}  {name}"
        result[label] = target
    return result


def video_devices(log, system):
    result = []
    section = None
    for line in log.splitlines():
        if system == "Darwin":
            if "AVFoundation video devices" in line:
                section = "video"
            if "AVFoundation audio devices" in line:
                section = "audio"
            match = re.search(r"\[(\d+)\]\s+(.+)$", line)
            if section == "video" and match:
                result.append(Device(match[2].strip(), match[1]))
            continue
        if "DirectShow video devices" in line:
            section = "video"
        if "DirectShow audio devices" in line:
            section = "audio"
        if "Alternative name" in line:
            continue
        match = re.search(r'"(.+)"\s*(?:\((audio|video)\))?\s*$', line)
        if match and (match[2] or section) == "video":
            name = match[1]
            result.append(Device(name, name, sum(d.key == name for d in result)))
    return result


def cameras(ffmpeg, system):
    if system == "Linux":
        return [Device(p.name, str(p)) for p in sorted(Path("/dev").glob("video[0-9]*"))]
    if system not in ("Windows", "Darwin"):
        raise ValueError("当前平台不支持视频采集。")
    backend, dummy = ("dshow", "dummy") if system == "Windows" else ("avfoundation", "")
    p = subprocess.run([executable(ffmpeg), "-hide_banner", "-nostdin", "-f", backend,
                        "-list_devices", "true", "-i", dummy], stdout=subprocess.DEVNULL,
                       stderr=subprocess.PIPE, timeout=10, creationflags=HIDDEN)
    log = p.stderr.decode("utf-8", "replace")
    devices = video_devices(log, system)
    if p.returncode and not (devices and (system == "Darwin" or "Immediate exit requested" in log
                                         or "Error opening input" in log)):
        raise ValueError("无法读取摄像头列表，请检查设备、访问权限和 FFmpeg。")
    return devices


def video_input(system, source, camera, env):
    if source not in ("screen", "camera"):
        raise ValueError("请选择画面来源。")
    if (source == "camera" or system == "Darwin") and not camera:
        raise ValueError("请先选择摄像头或屏幕。")
    if system == "Windows":
        if source == "camera":
            return ["-f", "dshow", "-video_device_number", str(camera.number),
                    "-i", "video=" + camera.key]
        return ["-f", "gdigrab", "-framerate", str(FPS), "-i", "desktop"]
    if system == "Darwin":
        return ["-f", "avfoundation", "-framerate", "30", "-i", camera.key + ":none"]
    if system == "Linux":
        if source == "camera":
            return ["-f", "v4l2", "-i", camera.key]
        if env.get("XDG_SESSION_TYPE") == "wayland" or not env.get("DISPLAY"):
            raise ValueError("屏幕录制需要 X11 会话，暂不支持原生 Wayland。")
        return ["-f", "x11grab", "-framerate", str(FPS), "-i", env["DISPLAY"]]
    raise ValueError("当前平台不支持视频录制。")


def system_font():
    fonts = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / name
             for name in ("simhei.ttf", "msyh.ttc", "msyh.ttf")]
    fonts += [Path("/System/Library/Fonts/PingFang.ttc"),
              Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")]
    for font in fonts:
        if font.is_file():
            return font
    return None


def video_filters(folder, text, font=None):
    filters = ["setpts=PTS-STARTPTS", "pad=ceil(iw/2)*2:ceil(ih/2)*2", f"fps={FPS}"]
    if text:
        font = Path(font) if font else system_font()
        if not font or not font.is_file():
            raise ValueError("未找到中文黑体，请选择字体或留空水印。")
        # Rasterize once. Keep text and font paths out of FFmpeg filter syntax.
        from PIL import Image, ImageDraw, ImageFont
        if len(text) > 256:
            raise ValueError("水印请限制在 256 个字符以内。")
        face = ImageFont.truetype(str(font), 64)
        left, top, right, bottom = face.getbbox(text)
        canvas = Image.new("RGBA", (right - left + 6, bottom - top + 6))
        draw = ImageDraw.Draw(canvas)
        draw.text((4 - left, 4 - top), text, font=face, fill=(0, 0, 0, 56))
        draw.text((1 - left, 1 - top), text, font=face, fill=(255, 255, 255, 148))
        canvas.save(folder / "stamp.png")
        filters[-1] += ("[base];movie=stamp.png:dec_threads=1[stamp];"
                        "[stamp][base]scale2ref=w='min(iw*0.9,max(14,ih/32)*main_a)':h=-1[mark][bg];"
                        "[bg][mark]overlay=x=W-w-W/40:y=H-h-H/24:repeatlast=1")
    return ",".join(filters)


class PeakMeter:
    """Peak of the actual little-endian 16-bit stereo mix since the last UI poll."""
    def __init__(self):
        self.lock = threading.Lock()
        self.peak = 0

    def feed(self, pcm):
        if pcm:
            samples = memoryview(pcm).cast("h")
            peak = max(max(samples), -min(samples))
            with self.lock:
                self.peak = max(self.peak, peak)

    def read_db(self):
        with self.lock:
            peak, self.peak = self.peak, 0
        return 20 * math.log10(peak / 32768) if peak else -math.inf


def consume(stream, audio, stop, on_data, clock=time.monotonic, meter=None):
    audio.setparams((2, 2, RATE, 0, "NONE", ""))
    last = clock()
    while not stop.is_set():
        outcome = stream.read(frames=960, timeout_ms=150)
        if outcome.failure or outcome.reason.value in ("failure", "eof"):
            raise ValueError("声音输入已断开，请检查设备和共享模式。")
        if outcome.mixed_metadata and outcome.mixed_metadata.failed_inputs:
            raise ValueError("混录中的声音输入已失效。")
        received = clock()
        for block in outcome.blocks:
            if block.rate != RATE or block.channels != 2 or block.sample_format.value != "i16":
                raise ValueError("声音格式发生变化，请重新录制。")
            if audio.tell() + block.frames >= (2**32 - 44) // 4:
                raise ValueError("WAV 即将达到 4 GB，请分段录制。")
            pcm = block.to_bytes()
            audio.writeframesraw(pcm)
            if meter is not None:
                meter.feed(pcm)
            last = received
        if clock() - last > 4:
            raise ValueError("持续未收到声音数据，请检查回环设备和权限。")
        on_data(audio.tell(), last)


def open_audio(api, sources):
    if len(sources) == 2 and sources[0].device_id == sources[1].device_id:
        raise ValueError("不能重复选择同一输入。")
    inputs = [t.with_gain(1 / len(sources)) for t in sources]
    converter = api.OutputConverter(rate=RATE, channels=2, sample_format="i16", byte_order="little")
    return api.capture(inputs if len(inputs) > 1 else inputs[0], output_converter=converter,
                       silence_on_idle=True, allow_reroute=False, on_input_failure="fail",
                       on_format_change="fail", overflow="fail", cleanup_timeout_ms=2000)


class Preview:
    """A single replaceable RGB frame. The encoder never waits for Tk."""
    def __init__(self):
        self.lock = threading.Lock()
        self.latest = None

    def read_frames(self, pipe):
        size = PREVIEW_SIZE[0] * PREVIEW_SIZE[1] * 3
        with pipe:
            while len(frame := pipe.read(size)) == size:
                with self.lock:
                    self.latest = frame

    def take(self):
        with self.lock:
            frame, self.latest = self.latest, None
        return frame


def video_outputs(filters, preview):
    if preview is None:
        mapping = ["-vf", filters]
    else:
        width, height = PREVIEW_SIZE
        # Both outputs share capture, timestamps, padding and any watermark.
        graph = (f"[0:v:0]{filters},split[main][view];[view]fps=5,"
                 f"scale={width}:{height}:force_original_aspect_ratio=decrease:flags=fast_bilinear,"
                 f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1[thumb]")
        mapping = ["-filter_complex", graph, "-map", "[main]"]
    args = ["-an", *mapping, "-c:v", "libx264", "-preset", "veryfast", "-tune", "zerolatency",
            "-pix_fmt", "yuv420p", "video.mkv"]
    if preview is not None:
        args += ["-map", "[thumb]", "-c:v", "rawvideo", "-threads:v", "1", "-pix_fmt", "rgb24",
                 "-f", "rawvideo", "pipe:1"]
    return args


class Video:
    def __init__(self, args, folder, preview):
        self.folder = folder
        self.frames = 0
        self.origin = None
        self.started = time.monotonic()
        self.epoch = time.time() - self.started
        self.process = subprocess.Popen(args, cwd=folder, creationflags=HIDDEN,
                                        stdin=subprocess.PIPE, stderr=subprocess.PIPE,
                                        stdout=subprocess.PIPE if preview else subprocess.DEVNULL)
        self.reader = threading.Thread(target=self.read_progress, daemon=True)
        self.reader.start()
        self.preview_reader = None
        if preview is not None:
            self.preview_reader = threading.Thread(target=preview.read_frames,
                                                   args=(self.process.stdout,), daemon=True)
            self.preview_reader.start()

    def read_progress(self):
        # FFmpeg reports the first output's frame count. Keep diagnostics
        # separate from progress lines without filling the disk on long takes.
        with self.process.stderr as progress, (self.folder / "video.log").open("wb") as log:
            for line in progress:
                if line.startswith(b"frame="):
                    count = line.partition(b"=")[2].strip()
                    if count.isdigit():
                        self.frames = int(count)
                elif b"capture @" in line:
                    # Integer microseconds stamped at the input, before fps, preview,
                    # encoder buffering and asynchronous progress reporting.
                    if self.origin is None:
                        match = re.search(rb"\bn:\s*0\s+pts:\s*(\d+)", line)
                        if match:
                            stamp = int(match[1]) / 1_000_000 - self.epoch
                            if self.started - 0.1 <= stamp <= time.monotonic() + 0.1:
                                self.origin = stamp
                elif not re.match(rb"^\w+=", line) and log.tell() < 65536:
                    log.write(line)
                    log.flush()

    def check(self):
        if self.process.poll() is not None:
            log = (self.folder / "video.log").read_text(errors="replace")
            raise ValueError("画面采集意外停止。" + ffmpeg_error(log))
        if (not self.frames or self.origin is None) and time.monotonic() - self.started > 12:
            raise ValueError("未收到画面，请检查设备权限、占用或视频格式。")

    def close(self):
        try:
            if self.process.poll() is None:
                try:
                    self.process.stdin.write(b"q\n")
                    self.process.stdin.flush()
                except BrokenPipeError:
                    pass
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
            raise ValueError("画面采集未能正常结束。")
        finally:
            self.process.stdin.close()
            self.reader.join(timeout=2)
            if self.preview_reader is not None:
                self.preview_reader.join(timeout=2)


def estimated_rate(samples, elapsed):
    # A PCM block has no absolute PTS. Only compensate small sustained differences
    # observed over a long window, not short read/queue jitter or missing devices.
    if elapsed < 60 or abs(samples / RATE - elapsed) < 0.03:
        return RATE
    measured = samples / elapsed
    if abs(measured / RATE - 1) > 0.001:
        # A large discontinuity is not oscillator drift. Keep the pitch and
        # let the common timeline handle the missing or surplus samples.
        return RATE
    return round(measured)


def audio_alignment(frames, offset, samples, elapsed):
    """Match the 25 fps recording timeline in exact 48 kHz sample units."""
    if samples <= 0:
        raise ValueError("未收到声音，请检查设备后重试。")
    length = round(frames * RATE / FPS)
    rate = estimated_rate(samples, elapsed)
    shift = round(offset * RATE)
    # Progress and first audio arrivals are estimates. If they imply *no*
    # overlap, keep the real audio from its beginning rather than discarding it.
    if shift >= round(samples * RATE / rate) or -shift >= length:
        shift = 0
    filters = [f"asetrate={rate}", f"aresample={RATE}"]
    if shift > 0:
        filters.extend([f"atrim=start_sample={shift}", "asetpts=PTS-STARTPTS"])
    elif shift < 0:
        filters.append(f"adelay={-shift}S:all=1")
    filters.extend([f"apad=whole_len={length}", f"atrim=end_sample={length}", "asetpts=N/SR/TB"])
    return ",".join(filters)


def mux(ffmpeg, folder, destination, video, audio_start, samples, elapsed):
    if video.process.returncode or not video.frames:
        raise ValueError("视频为空或未能正常收尾，请检查录制权限。")
    args = [ffmpeg, "-nostdin", "-v", "error", "-n", "-i", "video.mkv"]
    if audio_start is not None:
        offset = (video.origin or video.started) - audio_start
        align = audio_alignment(video.frames, offset, samples, elapsed)
        args += ["-i", "audio.wav", "-map", "0:v", "-map", "1:a", "-af", align,
                 "-c:a", "aac", "-b:a", "192k"]
    args += ["-c:v", "copy", "-movflags", "+faststart", str(destination)]
    p = subprocess.run(args, cwd=folder, capture_output=True, creationflags=HIDDEN,
                       timeout=max(60, video.frames / FPS))
    if p.returncode:
        raise ValueError("封装失败。" + ffmpeg_error(p.stderr.decode(errors="replace")))


def record(data, ffmpeg, output, source, camera, targets, text, font, stop, notify,
           *, api=None, inputs=video_input, meter=None, preview=None):
    """Caller must explicitly approve capture. No devices opened by importing this module."""
    output = Path(output).absolute()
    if source == "audio" and not targets:
        raise ValueError("请选择声音来源。")
    if output.suffix.lower() != (".wav" if source == "audio" else ".mp4"):
        raise ValueError("请选择正确的文件扩展名。")
    if source != "audio":
        ffmpeg = executable(ffmpeg)
    if api is None:
        if camera and camera not in cameras(ffmpeg, platform.system()):
            raise ValueError("画面设备已更改，请刷新后重新选择。")
        if targets:
            import capture_system_or_process_audio as api
    with output_file(output) as partial:
        folder = Path(tempfile.mkdtemp(prefix="record-", dir=data / ".tmp"))
        video = audio_start = None
        samples = 0
        elapsed = 0
        try:
            if any(shutil.disk_usage(p).free < 16 * 1024 * 1024 for p in (folder, output.parent)):
                raise ValueError("临时目录或输出目录空间不足。")
            if source != "audio":
                filters = "settb=AVTB,showinfo@capture=checksum=0," + video_filters(folder, text, font)
                video_args = [ffmpeg, "-hide_banner", "-nostats", "-stdin", "-n",
                              "-progress", "pipe:2", "-stats_period", "0.1",
                              "-copyts", "-use_wallclock_as_timestamps", "1",
                              *inputs(platform.system(), source, camera, os.environ),
                              *video_outputs(filters, preview)]
            if stop.is_set():
                raise ValueError("已取消录制。")
            with ExitStack() as stack:
                if targets:
                    audio = stack.enter_context(wave.open(str(folder / "audio.wav"), "wb"))
                    try:
                        stream = stack.enter_context(open_audio(api, targets))
                    except Exception:
                        raise ValueError("无法打开声音输入，请检查设备、共享模式或系统权限。") from None
                ready = False

                def progress(count, now):
                    nonlocal video, audio_start, samples, ready, elapsed
                    if count > samples:
                        # PCM has no hardware PTS. During warm-up the least delayed
                        # read gives the best estimate of sample zero on this clock.
                        start = now - count / RATE
                        if audio_start is None:
                            audio_start = start
                        elif not ready:
                            audio_start = min(audio_start, start)
                        elapsed = now - audio_start
                    samples = count
                    if source != "audio" and video is None:
                        if targets and count < RATE // 10:
                            return
                        if stop.is_set():
                            return
                        video = Video(video_args, folder, preview)
                        stack.callback(video.close)
                    if video:
                        video.check()
                        if not video.frames or video.origin is None:
                            return
                        if targets and audio_start + samples / RATE <= video.origin:
                            return
                    if not ready and (not targets or count) and not stop.is_set():
                        notify("recording")
                        ready = True

                if targets:
                    consume(stream, audio, stop, progress, meter=meter)
                else:
                    while not stop.wait(0.05):
                        progress(0, time.monotonic())
                notify("saving")
            if source != "audio" and not ready:
                raise ValueError("画面与所选声音尚未就绪，录制已停止。")
            if targets and not samples:
                raise ValueError("未收到声音，请检查设备后重试。")
            if video:
                mux(ffmpeg, folder, partial, video, audio_start, samples, elapsed)
            else:
                shutil.copyfile(folder / "audio.wav", partial)
        except Exception as error:
            recover = any(f.is_file() and f.stat().st_size > 44 for f in
                          (folder / "audio.wav", folder / "video.mkv"))
            if not recover:
                shutil.rmtree(folder)
            hint = str(error) if isinstance(error, (OSError, ValueError)) else "请检查所选设备及权限。"
            if recover:
                hint += f"\n临时分轨保存在 {folder}"
            raise ValueError(hint) from None
    shutil.rmtree(folder)
