"""No devices. Replace both the native audio API and the video input."""
import math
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

FF = str(ROOT / "assets/tools/ffmpeg.exe") if sys.platform == "win32" else shutil.which("ffmpeg")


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
    return ["-re", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=25:duration=8"]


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
        with self.assertRaises(ValueError):
            rec.estimated_rate(1780 * rec.RATE, 1800)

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
                    rec.record(data, FF, out, mode, None, list(map(target, sources)), text,
                               None, stop, notify, api=api, inputs=synthetic)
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
