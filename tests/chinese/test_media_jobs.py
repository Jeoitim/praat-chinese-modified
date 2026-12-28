"""Offline media conversions using only generated audio and video."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "assets/platform"))
import media_jobs as jobs

FF = os.environ.get("PRAAT_TEST_FFMPEG") or (
    str(ROOT / "assets/tools/ffmpeg.exe") if sys.platform == "win32" else shutil.which("ffmpeg"))


class ExportTests(unittest.TestCase):
    def test_export(self):
        with tempfile.TemporaryDirectory(prefix="中文 & ") as name:
            folder = Path(name)
            source = folder / "双音轨.mkv"
            subprocess.run([FF, "-nostdin", "-v", "error", "-n", "-f", "lavfi", "-i",
                            "testsrc2=size=180x120:rate=25:duration=4", "-f", "lavfi", "-i",
                            "sine=f=440:r=44100:d=4", "-f", "lavfi", "-i", "sine=f=880:r=48000:d=4",
                            "-map", "0:v", "-map", "1:a", "-map", "2:a", "-c:a", "pcm_s16le",
                            "-c:v", "ffv1", str(source)], check=True, timeout=15)
            info = jobs.inspect(FF, source)
            self.assertEqual(info.tracks, 2)
            self.assertTrue(jobs.preview(FF, source, 1).startswith(b"\x89PNG"))
            cut = folder / "剪辑.mp4"
            jobs.trim(FF, source, cut, info, 1, 3)
            trimmed = jobs.inspect(FF, cut)
            self.assertEqual(trimmed.tracks, 2)
            self.assertAlmostEqual(trimmed.seconds, 2, delta=0.06)
            with self.assertRaises(ValueError):
                jobs.trim(FF, source, cut, info, 3, 1)
            muted, = jobs.process(FF, source, folder, "移除声音", "mkv")
            self.assertEqual(jobs.inspect(FF, muted).tracks, 0)
            self.assertEqual(jobs.process(FF, muted, folder, "提取全部音轨", "wav"), [])
            a, b = jobs.process(FF, source, folder, "提取全部音轨", "wav")
            self.assertNotEqual(a.stat().st_size, b.stat().st_size)
            with self.assertRaises(FileExistsError):
                jobs.process(FF, source, folder, "提取全部音轨", "wav")
            flac, = jobs.process(FF, a, folder, "转换格式", "flac")
            self.assertAlmostEqual(jobs.inspect(FF, flac).seconds, 4, delta=0.05)
            bad = folder / "损坏.mp4"
            bad.write_bytes(b"bad")
            with self.assertRaises(ValueError):
                jobs.inspect(FF, bad)
            self.assertEqual(bad.read_bytes(), b"bad")


if __name__ == "__main__":
    unittest.main()
