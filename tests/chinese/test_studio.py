"""Hidden UI, fake devices and a synthetic video decoded with dummy SDL drivers."""
import os
import shutil
import subprocess
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace as Obj
from unittest.mock import Mock, patch

os.environ.update(SDL_AUDIODRIVER="dummy", SDL_VIDEODRIVER="dummy")
root = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(root / "assets/platform"))
import launcher


def wait(app, predicate):
    deadline = time.monotonic() + 6
    while not predicate() and time.monotonic() < deadline:
        app.update()
        time.sleep(0.02)
    assert predicate()


with tempfile.TemporaryDirectory(prefix="界面 & ") as folder:
    data = launcher.configure(folder)
    launcher.load_ui(data)
    import studio
    import media_jobs
    import recorder
    import ffpyplayer.player

    app = studio.Studio(data, "no-real-ffmpeg")
    app.withdraw()
    errors = []
    app.report_callback_exception = lambda *error: errors.append(error)
    with patch.object(studio.Page, "error", lambda self, msg: errors.append(msg)), \
         patch.object(studio.platform_tools, "volume", side_effect=AssertionError), \
         patch.object(recorder, "audio_devices", side_effect=lambda api, output:
                      {"扬声器": Obj(device_id="speaker")} if output else {"麦克风": Obj(device_id="microphone")}), \
         patch.object(recorder, "cameras", return_value=[recorder.Device("相机", "0")]):
        view = app.page
        assert view.mark.get() == ""
        view.refresh()
        wait(app, lambda: not app.busy)
        assert view.boxes[1].get() == view.boxes[2].get() == "关闭"

        def simulate(data, ffmpeg, path, mode, camera, targets, text, font, stop, notify, *, meter):
            assert mode == "audio" and [t.device_id for t in targets] == ["speaker"] and text == ""
            meter.feed(b"\x00\x40" * 40)
            notify("recording")
            assert stop.wait(4)
            notify("saving")

        with patch.object(recorder, "record", side_effect=simulate) as recording:
            view.mode.set("仅声音")
            view.mode_changed("仅声音")
            view.boxes[2].set("扬声器")
            recording.assert_not_called()
            view.toggle()
            wait(app, lambda: view.start is not None)
            assert view.level.value.cget("text") == "-6 dBFS"
            assert not view.open_file.grid_info()
            wait(app, lambda: view.level.value.cget("text") == "静音")
            view.toggle()
            wait(app, lambda: not app.busy)
            recording.assert_called_once()
            assert view.level.value.cget("text") == "—"
            for col, item in enumerate((view.clock.master, view.level, view.open_file, view.action)):
                assert item.grid_info()["row"] == 0 and item.grid_info()["column"] == col
            assert view.stop is None and app.last_recording.suffix == ".wav"

        app.switch("播放与剪辑")
        player = Mock()
        player.get_frame.return_value = (None, "paused")
        player.get_pts.return_value = 1
        player.get_metadata.return_value = {"duration": None}
        with patch.object(ffpyplayer.player, "MediaPlayer", return_value=player) as fake:
            editor = app.page
            editor.loaded("合成.wav", media_jobs.Info(5, False, 1))
            editor.timeline.start, editor.timeline.end = 1, 3
            editor.show_times()
            fake.assert_not_called()
            editor.play_range()
            wait(app, lambda: player.get_metadata.called)
            editor.toggle()
            player.set_pause.assert_not_called()
            player.get_pts.assert_not_called()
            player.seek.assert_not_called()
            player.get_frame.assert_not_called()
            player.get_metadata.return_value = {"duration": 5}
            editor.play_range()
            wait(app, lambda: player.seek.called)
            player.seek.assert_called_once_with(1.0, relative=False, accurate=True)
            editor.pause()
            player.set_pause.assert_called_with(True)
            editor.leave()
            player.close_player.assert_called_once()

        ffmpeg = os.environ.get("PRAAT_TEST_FFMPEG") or shutil.which("ffmpeg")
        if sys.platform == "win32":
            binary = Path(sys.prefix).parent / "packages/share/ffpyplayer/ffmpeg/bin/ffmpeg.exe"
            ffmpeg = str(binary)
        source = data / "合成 & 静音.mp4"
        subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=378x216:rate=25:duration=2", "-f", "lavfi", "-i",
                        "anullsrc=r=48000:cl=stereo:d=2", "-c:v", "libx264", "-c:a", "aac",
                        str(source)], check=True, timeout=15)
        # Exercise the same native decoder path as the play button. Both
        # SDL drivers are dummy and the synthetic audio track is silent.
        with patch.object(media_jobs, "preview", return_value=b""):
            for pos in (0, 0.8, 0, 1.3):
                editor.loaded(str(source), media_jobs.Info(2, True, 1))
                if pos:
                    editor.seek(pos)
                editor.toggle()
                wait(app, lambda: editor.image is not None)
                wait(app, lambda: editor.timeline.cursor >= pos + 0.08)
                editor.pause()
                assert editor.image.width == 900
                editor.leave()
        app.switch("批量处理")
        app.switch("系统音量")
        app.update()
        assert not errors, errors
        app.close()
print("PASS: hidden studio, mocked devices, meter, start/stop, selection, silent video decoding, page cleanup")
