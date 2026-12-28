"""Run with the package's interpreter. No native streams, desktop capture or playback."""
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace as Obj
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(sys.argv[1]).resolve() / "assets/platform"))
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

        def simulate(data, ffmpeg, path, mode, camera, targets, text, font, stop, notify):
            assert mode == "audio" and [t.device_id for t in targets] == ["speaker"] and text == ""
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
            view.toggle()
            wait(app, lambda: not app.busy)
            recording.assert_called_once()
            assert view.stop is None and app.last_recording.suffix == ".wav"

        app.switch("播放与剪辑")
        player = Mock()
        player.get_frame.return_value = (None, "paused")
        player.get_pts.return_value = 1
        with patch.object(ffpyplayer.player, "MediaPlayer", return_value=player) as fake:
            editor = app.page
            editor.loaded("合成.wav", media_jobs.Info(5, False, 1))
            editor.timeline.start, editor.timeline.end = 1, 3
            editor.show_times()
            fake.assert_not_called()
            editor.play_range()
            player.seek.assert_called_once_with(1.0, relative=False, accurate=True)
            editor.pause()
            player.set_pause.assert_called_with(True)
            app.switch("批量处理")
            player.close_player.assert_called_once()
        app.switch("系统音量")
        app.update()
        assert not errors, errors
        app.close()
print("PASS: hidden studio, mocked devices, start/stop, selection, playback controls, page cleanup")
