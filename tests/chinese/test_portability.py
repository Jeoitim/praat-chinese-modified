"""Tests for platform contracts and paths, without changing devices or volumes."""
import importlib.util
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


tools = module("platform_tools", ROOT / "assets/platform/platform_tools.py")
words = module("word_tools", ROOT / "assets/platform/word_tools.py")


class PortabilityTests(unittest.TestCase):
    def test_shared_media_frontend(self):
        import tempfile
        from unittest.mock import patch
        cli = module("build_media_cli", ROOT / "tools/build_media_cli.py")
        with tempfile.TemporaryDirectory() as work:
            runtime = Path(work) / "中文 & FFmpeg"
            mac = runtime / "packages/ffpyplayer/.dylibs"
            linux = runtime / "packages/ffpyplayer.libs"
            for folder in (mac, linux):
                folder.mkdir(parents=True)
            for name, version in cli.LIBRARIES.items():
                (mac / f"lib{name}.{version}.dylib").touch()
                (linux / f"lib{name}-1234abcd.so.{version}").touch()
            self.assertEqual(len(cli.libraries(runtime, False)), 8)
            libs = cli.libraries(runtime, True)
            lines = [f"\t/DLC/ffpyplayer/.dylibs/{lib.name} (compatibility version 1.0.0)" for lib in libs]
            listing = "\n".join(["ffmpeg:", *lines, "\t/usr/lib/libSystem.B.dylib (compatibility version 1.0.0)"])
            with patch.object(cli.subprocess, "check_output", return_value=listing), \
                    patch.object(cli.subprocess, "run") as run:
                cli.relocate_macos(runtime / "bin/ffmpeg", libs)
                argv = run.call_args.args[0]
                for lib in libs:
                    self.assertIn("@loader_path/../packages/ffpyplayer/.dylibs/" + lib.name, argv)
                self.assertNotIn("/usr/lib/libSystem.B.dylib", argv)
            libs[0].unlink()
            with self.assertRaises(ValueError):
                cli.libraries(runtime, True)
            invalid = runtime / "wrong.tar.xz"
            invalid.write_bytes(b"not a release archive")
            with patch.dict(cli.os.environ, PRAAT_FFMPEG_ARCHIVE=str(invalid)):
                with self.assertRaises(ValueError):
                    cli.source_archive(runtime)

    def test_reviewed_bundled_scripts_are_current(self):
        trusted = module("build_bundled_trust", ROOT / "tools/build_bundled_trust.py")
        manifest = trusted.render()
        self.assertEqual(trusted.OUTPUT.read_bytes(), manifest)
        for file in (ROOT / "assets/legacy").glob("*.praat"):
            self.assertIn(f'"legacy/{file.name}"'.encode("ascii"), manifest)

    def test_bei_terms_are_current(self):
        generator = module("build_bei_terms", ROOT / "tools/build_bei_terms.py")
        self.assertEqual(generator.OUTPUT.read_bytes(), generator.render())
        terms = json.loads(generator.SOURCE.read_text(encoding="utf-8"))
        for name, label in [("Pitch", "基频"), ("Spectrogram", "语图"), ("Intensity", "音强"),
                            ("Formants", "共振峰"), ("Pulses", "脉冲")]:
            self.assertEqual(terms[name], label)
            self.assertEqual(terms["Show " + name.lower()], "显示" + label)
            self.assertEqual(terms["- Query " + name.lower() + ":"], "- 查询" + label + "：")
        self.assertEqual(terms["Legacy"], "常用")
        self.assertEqual(terms["About Praat Modified Edition..."], "关于 Praat 修改版...")
        self.assertNotIn("Show full credits", terms)
        self.assertEqual(terms["- Edit pitch:"], "- 编辑基频：")
        self.assertEqual(terms["- Edit duration:"], "- 编辑时长：")
        for label in terms.values():
            self.assertNotRegex(label, r"语谱|声谱图|音高|强度|基频频率")
        self.assertNotIn("录制扬声器声音", " ".join(f.name for f in (ROOT/"assets/tools").iterdir()))

    def test_all_supplied_scripts_have_no_windows_shell_or_absolute_deployment(self):
        scripts = list((ROOT / "assets/legacy").glob("*.praat"))
        self.assertEqual(len(scripts), 81)
        for script in scripts:
            code = "\n".join(line for line in script.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#"))
            self.assertNotRegex(code, r"(?im)^\s*(?:nocheck\s+)?(?:system\s|runSystem\s*[:(])", script.name)
            self.assertNotRegex(code, r"(?i)[a-z]:[\\/]|Save as Windows metafile|\.emf|\.bat|\\scrpt", script.name)
            self.assertNotRegex(code, r"'[\w]+\$'\\", script.name)

    def test_volume_actions_with_mock_endpoints(self):
        from unittest.mock import Mock, patch
        api = Mock()
        with patch.object(tools.platform, "system", return_value="Windows"), \
                patch.object(tools, "windows_audio", return_value=api):
            speaker = api.GetSpeakers.return_value.EndpointVolume
            speaker.GetMasterVolumeLevelScalar.return_value = 0.62
            self.assertEqual(tools.endpoint_volume("playback"), 62)
            speaker.SetMasterVolumeLevelScalar.assert_not_called()
            tools.endpoint_volume("playback", 37)
            speaker.SetMasterVolumeLevelScalar.assert_called_once_with(0.37, None)
            api.GetMicrophone.assert_not_called()
            tools.volume("recording", 3)
            api.CreateDevice.assert_called_once_with(api.GetMicrophone())
            api.CreateDevice.return_value.EndpointVolume.SetMasterVolumeLevelScalar.assert_called_once_with(1.0, None)
            tools.volume("playback", 2)
            speaker.SetMasterVolumeLevelScalar.assert_called_with(0.0, None)
            for invalid in (-1, 101, 0.7, True):
                with self.assertRaises(ValueError):
                    tools.endpoint_volume("playback", invalid)

    def test_unix_volume_commands(self):
        from unittest.mock import patch
        with patch.object(tools, "executable", return_value="pactl"), \
                patch.object(tools.subprocess, "check_output", return_value=b"L: 31% R: 44%") as read, \
                patch.object(tools.subprocess, "run") as run:
            with patch.object(tools.platform, "system", return_value="Linux"):
                self.assertEqual(tools.endpoint_volume("recording"), 44)
                run.assert_not_called()
                tools.endpoint_volume("recording", 58)
                self.assertEqual(run.call_args.args[0], ["pactl", "set-source-volume", "@DEFAULT_SOURCE@", "58%"])
            with patch.object(tools.platform, "system", return_value="Darwin"):
                read.return_value = b"64\n"
                self.assertEqual(tools.endpoint_volume("playback"), 64)
                tools.endpoint_volume("playback", 29)
                self.assertEqual(run.call_args.args[0][-1], "set volume output volume 29")

    def test_analysis_scripts_use_portable_data_and_current_functions(self):
        for script in (ROOT / "assets/legacy").glob("*.praat"):
            code = "\n".join(line for line in script.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#"))
            self.assertRegex(script.read_text(encoding="utf-8").splitlines()[0], r"^# (修改|补充实现)：jeoitim", script.name)
            self.assertNotIn('preferencesDirectory$ + "/data"', code, script.name)
            self.assertNotRegex(code, r"hertzToSemitonesRe(?:50|64)", script.name)
            self.assertNotRegex(code, r"(?m)^\s*boolean\s+\S+\s*$", script.name)
            original_normalizers = set("af ar as ay az ba bb be c cd cg d da db dc i l r u".split())
            self.assertEqual('Modified format analysis text: pathFileName$' in code,
                             script.stem in original_normalizers, script.name)
            if script.stem in original_normalizers:
                self.assertLess(code.index('Modified format analysis text:'),
                                code.index('Modified read analysis table:'), script.name)
            self.assertNotIn("'stringsFileName$'", code if script.stem in ("da", "db", "dc") else "", script.name)

    def test_word_frequencies_preserve_part_of_speech(self):
        from collections import namedtuple
        Word = namedtuple("Word", "word flag")
        result = words.analyse("text", lambda text: iter([Word("声音", "n"), Word("声音", "n"), Word("声音", "v"), Word(" ", "x")]))
        self.assertEqual(result, {("声音", "n"): 2, ("声音", "v"): 1})

if __name__ == "__main__":
    unittest.main()
