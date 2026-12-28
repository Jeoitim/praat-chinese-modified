"""Hidden UI, fake devices and a synthetic video decoded with dummy SDL drivers."""
import os
import subprocess
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import time
import wave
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
         patch.object(studio.platform_tools, "endpoint_volume", return_value=46) as levels, \
         patch.object(recorder, "audio_devices", side_effect=lambda api, output:
                      {"扬声器": Obj(device_id="speaker")} if output else {"麦克风": Obj(device_id="microphone")}), \
         patch.object(recorder, "cameras", return_value=[recorder.Device("相机", "0")]):
        view = app.page
        assert view.mark.get() == ""
        view.refresh()
        wait(app, lambda: not app.busy)
        assert view.boxes[1].get() == view.boxes[2].get() == "关闭"

        def simulate(data, ffmpeg, path, mode, camera, targets, text, font, stop, notify, *, meter, preview):
            assert preview is None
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

        audio_path = app.last_recording

        def synthetic_screen(*args, meter, preview):
            frame = bytes([25, 95, 180]) * (192 * 108)
            preview.read_frames(BytesIO(frame))
            args[-1]("recording")
            assert args[-2].wait(4)
            args[-1]("saving")

        with patch.object(recorder, "record", side_effect=synthetic_screen):
            assert not view.monitor.winfo_manager()
            view.mode.set("屏幕")
            view.mode_changed("屏幕")
            for _ in range(5):
                view.toggle()
                wait(app, lambda: view.preview_image is not None)
                assert view.preview_image.cget("light_image").getpixel((0, 0)) == (25, 95, 180)
                view.toggle()
                wait(app, lambda: not app.busy)
                assert view.preview is view.preview_image is None
                assert not errors, errors
        app.last_recording = audio_path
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
            editor.toggle()
            wait(app, lambda: player.set_pause.called)
            assert fake.call_args.kwargs["ff_opts"]["ss"] == 1
            player.seek.assert_not_called()
            player.set_pause.assert_called_with(False)
            editor.pause()
            player.set_pause.assert_called_with(True)
            editor.leave()
            player.close_player.assert_called_once()

        tool = "packages/share/ffpyplayer/ffmpeg/bin/ffmpeg.exe" if sys.platform == "win32" else "bin/ffmpeg"
        ffmpeg = str(Path(sys.prefix).parent / tool)
        source = data / "合成 & 静音.mp4"
        subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=378x216:rate=25:duration=10,"
                        "drawbox=x=0:y=0:w=96:h=96:color=red:t=fill,"
                        "drawbox=x=0:y=0:w=96:h=96:color=blue:t=fill:enable='gte(t,8)'", "-f", "lavfi", "-i",
                        "anullsrc=r=48000:cl=stereo:d=10", "-c:v", "libx264", "-g", "250", "-sc_threshold", "0", "-c:a", "aac",
                        str(source)], check=True, timeout=15)
        # Exercise the same native decoder path as the play button. Both
        # SDL drivers are dummy and the synthetic audio track is silent.
        with patch.object(media_jobs, "preview", return_value=b""):
            editor.loaded(str(source), media_jobs.Info(10, True, 1))
            for pos in (0, 8.25, 0.8, 5.3):
                editor.image = None
                editor.seek(pos)
                editor.toggle()
                wait(app, lambda: editor.image is not None)
                red, _, blue = editor.image.getpixel((40, 40))
                assert (blue > red) == (pos >= 8), "visible keyframe preroll"
                assert pos <= editor.timeline.cursor < pos + 0.4, editor.timeline.cursor
                wait(app, lambda: editor.timeline.cursor >= pos + 0.12)
                editor.pause()
                assert editor.image.width == 900
            editor.leave()

        # Use the exact PCM header produced by the recorder and the Open Saved route.
        app.ffmpeg = ffmpeg
        with wave.open(str(app.last_recording), "wb") as out:
            out.setparams((2, 2, 48000, 0, "NONE", ""))
            out.writeframes(bytes(48000 * 4 * 10))
        app.switch("录制")
        app.page.open_file.invoke()
        wait(app, lambda: not app.busy)
        editor = app.page
        assert editor.path == app.last_recording
        for pos in (6.7, 0, 4.25):
            editor.timeline.cursor = pos
            editor.change("cursor", True)
            editor.toggle()
            wait(app, lambda: editor.timeline.cursor > pos + 0.15)
            assert editor.timeline.cursor < pos + 1
            editor.pause()
        editor.leave()
        app.switch("批量处理")
        app.switch("系统音量")
        assert [c.args for c in levels.call_args_list] == [("playback",), ("recording",)]
        for kind, target in (("playback", 37), ("recording", 74)):
            control = app.page.controls[kind]
            assert control.slider.get() == 46
            levels.reset_mock()
            control.slider.set(target)
            control.change(target)
            assert control.value.cget("text") == f"{target}%"
            levels.assert_not_called()
            control.confirm.invoke()
            levels.assert_called_once_with(kind, target)
            assert control.confirm.cget("state") == "disabled"
        app.switch("录制")
        view = app.page
        view.boxes[2].set("扬声器")
        with (
            patch.object(recorder, "record", side_effect=synthetic_screen),
            patch.object(studio.messagebox, "askyesno", side_effect=(False, True)),
            patch.object(app, "destroy") as destroy,
        ):
            view.toggle()
            wait(app, lambda: view.preview_image is not None)
            app.close()
            assert not view.stop.is_set() and app.busy
            app.close()
            assert view.stop.is_set()
            wait(app, lambda: destroy.called)
            destroy.assert_called_once()
            assert not app.busy and view.stop is None
            assert view.preview_image is None and app.last_recording.suffix == ".mp4"
        assert not errors, errors
        app.close()
print("PASS: hidden studio, mocked devices, meter, repeated start/stop, close after save, selection, long GOP seek, recorded WAV, volume confirmation, page cleanup")
