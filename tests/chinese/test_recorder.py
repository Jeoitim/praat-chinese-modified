"""No devices. Replace both the native audio API and the video input."""
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace as Obj
import unittest
import wave

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "assets/platform"))
import recorder as rec

packages = Path(sys.prefix).parent / "packages"
if packages.is_dir():
    sys.path.insert(0, str(packages))

FF = os.environ.get("PRAAT_TEST_FFMPEG") or (
    str(ROOT / "assets/tools/ffmpeg.exe") if sys.platform == "win32" else shutil.which("ffmpeg"))


class FakeStream:
    def __init__(self, stop, blocks, wall_clock=False):
        self.stop = stop
        self.blocks = blocks
        self.wall_clock = wall_clock
        self.count = 0

    def __enter__(self):
        self.start = time.monotonic()
        return self

    def __exit__(self, *exc):
        self.closed = True

    def read(self, frames, timeout_ms):
        offset = self.count * frames
        self.count += 1
        if self.wall_clock:
            time.sleep(max(0, self.start + self.count * frames / rec.RATE - time.monotonic()))
        if self.count == self.blocks:
            self.stop.set()
        data = b"".join(struct.pack("<hh", *(round(6000 * math.sin(n * f * math.tau / rec.RATE))
                                             for f in (440, 880))) for n in range(offset, offset + frames))
        return Obj(blocks=[Obj(rate=rec.RATE, channels=2, sample_format=Obj(value="i16"),
                               frames=frames, to_bytes=lambda: data)],
                   reason=Obj(value="complete"), failure=None, mixed_metadata=None)

    def capture(self, *args, **kwargs):
        assert kwargs["silence_on_idle"] and not kwargs["allow_reroute"]
        return self

    def OutputConverter(self, **kwargs):
        return kwargs


def target(name):
    return Obj(device_id=name, with_gain=lambda gain: (name, gain))


def synthetic(*args):
    return ["-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25:duration=8,realtime"]


class RecorderTests(unittest.TestCase):
    def test_lists(self):
        log = 'DirectShow video devices\n "相机"\n Alternative name "x"\n "相机"\nDirectShow audio devices\n "耳机"'
        self.assertEqual([d.number for d in rec.video_devices(log, "Windows")], [0, 1])
        self.assertEqual(rec.video_devices('"摄像头 & 2" (video)\n"声卡" (audio)', "Windows")[0].label, "摄像头 & 2")
        self.assertEqual(rec.video_devices('AVFoundation video devices:\n[a] [3] Lens', "Darwin")[0].key, "3")
        with self.assertRaises(ValueError):
            rec.video_input("Linux", "screen", None, {"XDG_SESSION_TYPE": "wayland"})
        with self.assertRaises(ValueError):
            rec.video_input("Windows", "camera", None, {})
        with self.assertRaises(ValueError):
            rec.open_audio(None, [target("duplicate")] * 2)

    def test_drift(self):
        for ppm in (-100, 0, 100):
            samples = round(1800 * rec.RATE * (1 + ppm / 1e6))
            rate = rec.estimated_rate(samples, 1800)
            self.assertAlmostEqual(samples / rate, 1800, delta=0.04)
        self.assertEqual(rec.estimated_rate(1780 * rec.RATE, 1800), rec.RATE)

    def test_meter(self):
        meter = rec.PeakMeter()
        meter.feed(bytes(40))
        self.assertEqual(meter.read_db(), -math.inf)
        meter.feed(struct.pack("<hh", 0, -16384))
        meter.feed(struct.pack("<hh", 250, 0))
        self.assertAlmostEqual(meter.read_db(), -6.02, places=2)
        self.assertEqual(meter.read_db(), -math.inf)
        meter.feed(struct.pack("<hh", -32768, 0))
        self.assertEqual(meter.read_db(), 0)

    def test_alignment(self):
        with tempfile.TemporaryDirectory(prefix="对齐 & ") as name:
            folder = Path(name)
            def generate(*args):
                subprocess.run([FF, "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", *args],
                               cwd=folder, check=True, timeout=10)
            generate("testsrc2=size=160x90:rate=25:duration=3", "-c:v", "libx264",
                     "-tune", "zerolatency", "video.mkv")
            video = Obj(frames=75, origin=10, process=Obj(returncode=0))
            for i, (offset, seconds) in enumerate([(0.7, 3), (-0.8, 4), (0, 1.5), (0, 5), (6, 3)]):
                with self.subTest(offset=offset, seconds=seconds):
                    generate(f"sine=f=440:r=48000:d={seconds}", "-ac", "2", "audio.wav")
                    dest = folder / f"合成{i}.mp4"
                    rec.mux(FF, folder, dest, video, 10 - offset, int(seconds * rec.RATE), seconds)
                    probe = Path(FF).with_name("ffprobe.exe" if sys.platform == "win32" else "ffprobe")
                    if probe.is_file():
                        streams = json.loads(subprocess.check_output([
                            str(probe), "-v", "error", "-show_entries", "stream=codec_type,start_time,duration",
                            "-of", "json", str(dest)], timeout=10))["streams"]
                        self.assertEqual([s["codec_type"] for s in streams], ["video", "audio"])
                        for stream in streams:
                            self.assertAlmostEqual(float(stream["start_time"]), 0, delta=1 / rec.RATE)
                            self.assertAlmostEqual(float(stream["duration"]), 3, delta=1 / rec.RATE)
                    pcm = subprocess.check_output([FF, "-v", "error", "-i", str(dest), "-map",
                                                   "0:a", "-f", "s16le", "-"], timeout=10)
                    # AAC packet padding can add less than one frame of decoded audio.
                    self.assertAlmostEqual(len(pcm) / 4, 3 * rec.RATE, delta=1023)
                    def audible(at):
                        start = int(at * rec.RATE * 4)
                        return max(memoryview(pcm[start:start + 9600]).cast("h")) > 500
                    self.assertEqual(audible(0.2), offset >= 0)
                    self.assertTrue(audible(1.0))
                    self.assertEqual(audible(2.8), offset > seconds or seconds - offset > 2.8)
            with self.assertRaises(ValueError):
                rec.audio_alignment(75, 0, 0, 0)

    def test_flash_and_pulse(self):
        # Both sources are driven by one deadline. The video opens deliberately
        # late, and the encoded frame counter is not the capture timestamp.
        class Pulse(FakeStream):
            def read(self, frames, timeout_ms):
                outcome = super().read(frames, timeout_ms)
                value = 12000 if 75 < self.count <= 85 else 0
                outcome.blocks[0].to_bytes = lambda: struct.pack("<hh", value, value) * frames
                return outcome

        with tempfile.TemporaryDirectory(prefix="同步 & ") as name:
            data = Path(name)
            (data / ".tmp").mkdir()
            stop = threading.Event()
            audio = Pulse(stop, 125, True)
            out = data / "同步.mp4"
            def source(*args):
                deadline = time.time() + 1.5
                return ["-f", "lavfi", "-i", "color=black:s=160x90:r=25:d=5,realtime,"
                        f"drawbox=color=white:t=fill:enable='gte(time(0),{deadline})'"]
            def notify(state):
                if state == "recording":
                    self.assertGreaterEqual(audio.count, 5)
            rec.record(data, FF, out, "screen", None, [target("out")], "", None, stop, notify,
                       inputs=source, api=audio, preview=rec.Preview())
            def decode(*args):
                return subprocess.check_output([FF, "-nostdin", "-v", "error", "-i", str(out),
                                                *args, "-"], timeout=10)
            pixels = decode("-an", "-vf", "scale=1:1", "-pix_fmt", "gray", "-f", "rawvideo")
            pcm = decode("-vn", "-ac", "1", "-f", "s16le")
            flash = next(i for i, v in enumerate(pixels) if v > 128) / rec.FPS
            pulse = next(i for i, (v,) in enumerate(struct.iter_unpack("<h", pcm))
                         if abs(v) > 3000) / rec.RATE
            print(f"Flash {flash:.3f}s / pulse {pulse:.3f}s")
            self.assertGreater(flash, 0)
            self.assertAlmostEqual(flash, pulse, delta=0.080)

    def test_record(self):
        with tempfile.TemporaryDirectory(prefix="混录 & ") as name:
            data = Path(name)
            (data / ".tmp").mkdir()
            for mode, sources in [("audio", ["out"]), ("screen", ["mic"]),
                                  ("screen", ["mic", "out"]), ("camera", ["mic", "out"])]:
                with self.subTest(mode=mode, sources=sources):
                    stop = threading.Event()
                    states = []
                    video = mode != "audio"
                    out = data / (mode + str(len(sources)) + (".mp4" if video else ".wav"))
                    api = FakeStream(stop, 300 if video else 75, video)

                    def notify(state):
                        states.append(state)
                        if video and state == "recording":
                            # Simulate clicking Stop after the first video progress, not
                            # while FFmpeg is still starting on a busy CI runner.
                            api.blocks = api.count + 75
                    text = "汉字 : % ' &" if rec.system_font() and video else ""
                    meter = rec.PeakMeter()
                    preview = rec.Preview() if video else None
                    rec.record(data, FF, out, mode, None, list(map(target, sources)), text,
                               None, stop, notify, api=api, inputs=synthetic, meter=meter, preview=preview)
                    if preview is not None:
                        image = preview.take()
                        self.assertEqual(len(image), math.prod(rec.PREVIEW_SIZE) * 3)
                        self.assertGreater(len(set(image)), 10)
                        self.assertIsNone(preview.take())
                    self.assertAlmostEqual(meter.read_db(), -14.75, places=2)
                    self.assertTrue(api.closed)
                    self.assertEqual(states, ["recording", "saving"])
                    if video:
                        raw = subprocess.check_output([FF, "-v", "error", "-i", str(out), "-map",
                                                       "0:a", "-f", "s16le", "-"], timeout=10)
                        self.assertGreater(len(raw), 48000 * 4)
                        for window in (raw[4800:52800], raw[-52800:-4800]):
                            pairs = list(struct.iter_unpack("<hh", window))
                            for channel, hz in enumerate((440, 880)):
                                energy = sum(pair[channel] * math.sin(i * hz * math.tau / rec.RATE)
                                             for i, pair in enumerate(pairs))
                                quadrature = sum(pair[channel] * math.cos(i * hz * math.tau / rec.RATE)
                                                 for i, pair in enumerate(pairs))
                                self.assertGreater(math.hypot(energy, quadrature) / len(pairs), 500)
                    else:
                        with wave.open(str(out)) as wav:
                            self.assertEqual(wav.getnframes(), 72000)
                            self.assertEqual(wav.getnchannels(), 2)
                    with self.assertRaises(FileExistsError):
                        with rec.output_file(out):
                            self.fail("overwrite")
            self.assertFalse(list((data / ".tmp").iterdir()))


if __name__ == "__main__":
    unittest.main()
