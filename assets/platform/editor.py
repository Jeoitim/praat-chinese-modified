"""Playback, trim and batch export views of 影音工作台."""
from io import BytesIO
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox
import threading
import time
import wave

import customtkinter as ct
from PIL import Image, ImageTk

import media_jobs as jobs
from studio import Page, button, label, choice, entry, row, timecode, BLUE, SOFT, INK, DIM, LINE


class Timeline(tk.Canvas):
    def __init__(self, parent, change):
        super().__init__(parent, height=43, bg="white", highlightthickness=0)
        self.change = change
        self.duration = 1
        self.start, self.end, self.cursor = 0, 1, 0
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Button-1>", self.press)
        self.bind("<B1-Motion>", self.move)
        self.bind("<ButtonRelease-1>", lambda e: self.move(e, True))

    def x(self, seconds):
        return 10 + seconds / self.duration * max(1, self.winfo_width() - 20)

    def draw(self):
        self.delete("all")
        left, right, mark = map(self.x, (self.start, self.end, self.cursor))
        self.create_rectangle(10, 14, self.winfo_width() - 10, 32, fill=SOFT, width=0)
        self.create_rectangle(left, 14, right, 32, fill="#CDDEFF", width=0)
        for x in (left, right):
            self.create_line(x, 11, x, 35, width=9, fill=BLUE, capstyle="round")
            self.create_line(x, 19, x, 27, width=1, fill="white")
        self.create_line(mark, 5, mark, 40, width=2, fill=INK)
        self.create_polygon(mark - 5, 2, mark + 5, 2, mark, 10, fill=INK)

    def press(self, event):
        self.handle = "cursor"
        if event.y > 9:
            for handle in ("start", "end"):
                if abs(event.x - self.x(getattr(self, handle))) < 9:
                    self.handle = handle
        self.move(event)

    def move(self, event, final=False):
        value = self.duration * (event.x - 10) / max(1, self.winfo_width() - 20)
        value = min(self.duration, max(0, value))
        if self.handle == "start":
            self.start = min(value, max(0, self.end - 0.04))
        elif self.handle == "end":
            self.end = max(value, min(self.duration, self.start + 0.04))
        else:
            self.cursor = value
        self.draw()
        self.change(self.handle, final)


def playback_options(path, info, position):
    options = {"paused": True, "out_fmt": "rgb24"}
    lib = {}
    if info.video:
        options.update(x=900, y=-1, framedrop=True)
    if path.suffix.lower() == ".wav":
        # Classic PCM WAV headers specify the channel count but no speaker mask.
        # ffpyplayer 4.5.4 otherwise fails with "Channel layout change is not supported".
        try:
            with wave.open(str(path), "rb") as wav:
                layout = {1: "mono", 2: "stereo"}.get(wav.getnchannels())
                if layout:
                    lib["channel_layout"] = layout
        except (OSError, EOFError, wave.Error):
            pass  # Let FFmpeg handle other WAV codecs.
    if position > 0:
        # Seek the demuxer first, then drop keyframe preroll in both decoded
        # streams before they reach SDL or Tk. Keep the original PTS for the UI.
        options["ss"] = position
        start = f"{position + info.origin:.6f}"
        if info.video:
            options["vf"] = [f"trim=start={start}"]
        if info.tracks:
            options["af"] = f"atrim=start={start}"
    return options, lib


class Editor(Page):
    def __init__(self, app):
        super().__init__(app, "播放与剪辑", "拖动进度线定位，拖动蓝色手柄选择片段。时间单位为秒。")
        self.path = self.player = self.image = self.info = None
        self.playing = False
        self.seek_id = 0
        self.limit = None
        self.opening = None
        self.reposition = False
        controls = row(self)
        button(controls, "打开文件", self.open, width=105).pack(side="left", padx=(0, 10))
        self.name = label(controls, "尚未打开媒体", color=DIM)
        self.name.pack(side="left", fill="x", expand=True)
        foot = ct.CTkFrame(self, fg_color="transparent")
        foot.pack(side="bottom", fill="x")
        bar = row(foot)
        self.play = button(bar, "播放", self.toggle, True, width=86)
        self.play.pack(side="left")
        button(bar, "播放选区", self.play_range, width=105).pack(side="left", padx=8)
        self.elapsed = label(bar, "00:00:00  /  00:00:00", color=DIM)
        self.elapsed.pack(side="right")
        self.timeline = Timeline(foot, self.change)
        self.timeline.pack(fill="x")
        edit = row(foot)
        self.fields = []
        for title in ("起点", "终点"):
            label(edit, title).pack(side="left", padx=(0, 6))
            field = entry(edit, "0.000")
            field.configure(width=95)
            field.pack(side="left", padx=(0, 8))
            field.bind("<Return>", self.apply)
            field.bind("<FocusOut>", self.apply)
            self.fields.append(field)
        self.cut = button(edit, "导出片段", self.save, True, width=110)
        self.cut.pack(side="right")
        self.progress = ct.CTkProgressBar(foot, height=5, progress_color=BLUE, fg_color=LINE)
        self.progress.pack(fill="x", pady=4)
        self.progress.set(0)
        self.canvas = tk.Canvas(self, bg="#131C2B", highlightthickness=0, height=180, width=240)
        self.canvas.pack(fill="both", expand=True, pady=(4, 8))
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.after(40, self.update_frame)

    def draw(self):
        canvas = self.canvas
        canvas.delete("all")
        w, h = canvas.winfo_width(), canvas.winfo_height()
        if self.image is None:
            canvas.create_text(w / 2, h / 2, fill="#C9D5ED", font=("TkDefaultFont", 13),
                               text="视频预览" if not self.path else "音频" if not self.info.video else "正在加载画面…")
            return
        image = self.image.copy()
        image.thumbnail((max(w, 1), max(h, 1)), Image.Resampling.BILINEAR)
        self.photo = ImageTk.PhotoImage(image)
        canvas.create_image(w / 2, h / 2, image=self.photo)

    def open(self):
        if self.app.busy:
            return
        self.pause()
        path = filedialog.askopenfilename(parent=self.app, title="选择音频或视频")
        if not path:
            return
        self.load_path(path)

    def load_path(self, path):
        self.leave()
        self.app.run(lambda: jobs.inspect(self.app.ffmpeg, path), lambda info: self.loaded(path, info), self.error)

    def loaded(self, path, info):
        self.path, self.info = Path(path), info
        self.name.configure(text=self.path.name)
        self.timeline.duration = self.timeline.end = info.seconds
        self.timeline.cursor = self.timeline.start = 0
        self.progress.set(0)
        self.image = None
        self.draw()
        self.show_times()
        self.seek(0)

    def show_times(self):
        t = self.timeline
        for widget, value in zip(self.fields, (t.start, t.end)):
            widget.delete(0, "end")
            widget.insert(0, f"{value:.3f}")
        self.position(t.cursor)

    def position(self, pos):
        t = self.timeline
        t.cursor = min(t.duration, max(0, pos))
        t.draw()
        self.elapsed.configure(text=timecode(t.cursor) + "  /  " + timecode(t.duration))

    def apply(self, event=None):
        if not self.info:
            return False
        try:
            start, end = (float(field.get()) for field in self.fields)
            if 0 <= start < end <= self.info.seconds:
                self.timeline.start, self.timeline.end = start, end
                self.timeline.draw()
                return True
        except ValueError:
            pass
        if event is None or event.keysym == "Return":
            self.error("起点需早于终点，且两者都在文件时长以内。")
        return False

    def change(self, handle, final):
        if not self.path or self.app.busy:
            return
        self.pause()
        self.show_times()
        if final:
            self.seek(getattr(self.timeline, handle))

    def seek(self, pos):
        self.position(pos)
        self.seek_id += 1
        request, path = self.seek_id, self.path
        # While paused or loading, scrubbing only updates the preview. The
        # decoder gets the last requested position when playback resumes.
        self.reposition = True
        if self.info.video and not self.playing:
            at = min(pos, max(0, self.info.seconds - 0.05))

            def still():
                try:
                    raw = jobs.preview(self.app.ffmpeg, path, at)
                    if raw:
                        self.app.events.put((self.render, (request, Image.open(BytesIO(raw)).convert("RGB"))))
                except Exception:
                    pass
            threading.Thread(target=still, daemon=True).start()

    def render(self, request, image):
        if request == self.seek_id and not self.playing:
            self.image = image
            self.draw()

    def toggle(self):
        if self.playing:
            self.pause()
        elif self.path and not self.app.busy:
            self.begin(self.timeline.cursor if self.timeline.cursor < self.info.seconds else 0, None)

    def play_range(self):
        if not self.app.busy and self.apply():
            self.begin(self.timeline.start, self.timeline.end)

    def begin(self, position, limit):
        try:
            from ffpyplayer.player import MediaPlayer
            if self.player is None or self.reposition or limit is not None or self.timeline.cursor != position:
                self.leave()
                opts, lib = playback_options(self.path, self.info, position)
                failed = self.failed = threading.Event()

                def callback(selector, value):
                    # No Tk calls on decoder threads. Events from a closed
                    # player must not interrupt playback after a new seek.
                    if selector in ("audio:error", "video:error", "read:error"):
                        failed.set()

                self.player = MediaPlayer(str(self.path), ff_opts=opts, lib_opts=lib, callback=callback)
                self.opening = time.monotonic()
            self.position(position)
            self.seek_id += 1
            self.limit = limit
            self.playing = True
            self.play.configure(text="暂停")
            if self.opening is None:
                self.player.set_pause(False)
        except Exception:
            self.leave()
            self.error("无法播放，请检查媒体格式和音频输出。")

    def ready(self):
        # ffpyplayer 4.5.4 opens the demuxer asynchronously. Both seek() and
        # get_pts() dereference its native format context without a null check.
        if self.opening is not None:
            if self.player.get_metadata().get("duration") is None:
                if time.monotonic() - self.opening > 10:
                    raise TimeoutError("等待媒体加载超时")
                return False
            self.opening = None
            self.player.set_pause(False)
        return True

    def update_frame(self):
        wait = 35
        if self.playing:
            try:
                if self.failed.is_set():
                    raise RuntimeError("解码失败")
                if not self.ready():
                    self.after(15, self.update_frame)
                    return
                started = time.monotonic()
                frame, delay = self.player.get_frame()
                if delay == "eof":
                    self.leave()
                    self.position(self.info.seconds)
                else:
                    if frame:
                        image, pts = frame
                        self.image = Image.frombytes("RGB", image.get_size(), bytes(image.to_bytearray()[0]))
                        self.draw()
                    else:
                        pts = None if self.info.video else self.player.get_pts()
                    if pts is not None:
                        # The audio clock reports zero until SDL gets its first buffer.
                        pts = max(self.timeline.cursor, pts - self.info.origin)
                        self.position(pts)
                        if self.limit is not None and pts >= self.limit:
                            self.pause()
                            self.position(self.limit)
                    if frame and isinstance(delay, float):
                        # Rendering time is already part of the frame interval.
                        wait = max(1, min(100, round(1000 * (delay - (time.monotonic() - started)))))
                    elif self.info.video:
                        wait = 8
            except Exception:
                self.leave()
                self.error("播放中断，请检查媒体格式和音频输出设备。")
        self.after(wait, self.update_frame)

    def pause(self):
        if self.player and self.playing and self.opening is None:
            self.player.set_pause(True)
        self.playing = False
        self.play.configure(text="播放")

    def leave(self):
        self.seek_id += 1
        self.playing = False
        self.play.configure(text="播放")
        self.opening = None
        self.reposition = False
        if self.player:
            old, self.player = self.player, None
            old.close_player()

    def save(self):
        if self.app.busy or not self.apply():
            return
        self.pause()
        ext = ".mp4" if self.info.video else ".wav"
        out = filedialog.asksaveasfilename(parent=self.app, initialdir=str(self.app.data),
                                           initialfile=self.path.stem + "-片段" + ext,
                                           defaultextension=ext, filetypes=[("片段", "*" + ext)])
        if not out:
            return
        if Path(out).suffix.lower() != ext:
            self.error("请使用 " + ext + " 扩展名。")
            return
        start, end = self.timeline.start, self.timeline.end
        self.progress.set(0)

        def progress(value):
            self.app.events.put((self.progress.set, (value,)))

        def done(_):
            self.progress.set(1)
            messagebox.showinfo("已导出片段", out, parent=self.app)
        self.app.run(lambda: jobs.trim(self.app.ffmpeg, self.path, out, self.info, start, end, progress),
                     done, self.error)


class Batch(Page):
    def __init__(self, app):
        super().__init__(app, "批量处理", "提取每条音轨为 WAV，或将无声画面无损复制到 MKV。已有文件不会被覆盖。")
        self.paths = []
        self.folder = app.data
        controls = row(self)
        button(controls, "选择文件", self.files, width=104).pack(side="left")
        button(controls, "选择文件夹", self.directory, width=120).pack(side="left", padx=8)
        self.total = label(controls, "未选文件", color=DIM)
        self.total.pack(side="right")
        options = row(self)
        self.operation = choice(options, ["提取全部音轨", "移除声音", "转换格式"], self.select)
        self.operation.pack(side="left", fill="x", expand=True)
        self.extension = choice(options, ["wav", "flac", "mp3", "m4a", "ogg", "opus", "aiff",
                                          "mp4", "mkv", "mov", "webm", "avi"])
        self.extension.pack(side="right", padx=(8, 0))
        self.select(self.operation.get())
        output = row(self)
        button(output, "输出目录", self.destination, width=104).pack(side="left")
        self.path = label(output, str(self.folder), color=DIM, wraplength=430, justify="left")
        self.path.pack(side="left", padx=10)
        button(self, "开始处理", self.execute, True).pack(side="bottom", anchor="e", pady=10)
        self.progress = ct.CTkProgressBar(self, height=6, progress_color=BLUE, fg_color=LINE)
        self.progress.pack(side="bottom", fill="x", pady=8)
        self.progress.set(0)
        self.log = ct.CTkTextbox(self, fg_color=SOFT, text_color=INK, corner_radius=12, wrap="word")
        self.log.pack(fill="both", expand=True, pady=8)

    def select(self, mode):
        self.extension.configure(state="normal" if mode == "转换格式" else "disabled")
        self.extension.set("mkv" if mode == "移除声音" else "wav")

    def files(self):
        if not self.app.busy:
            self.populate(list(map(Path, filedialog.askopenfilenames(parent=self.app))))

    def directory(self):
        if self.app.busy:
            return
        folder = filedialog.askdirectory(parent=self.app)
        if folder:
            self.populate(sorted(p for p in Path(folder).iterdir()
                                 if p.is_file() and p.suffix.lower()[1:] in jobs.TYPES))

    def populate(self, paths):
        if not paths:
            return
        self.paths = paths
        self.log.delete("1.0", "end")
        self.log.insert("end", "\n".join(p.name for p in paths))
        self.total.configure(text=f"{len(paths)} 个文件")
        self.progress.set(0)

    def destination(self):
        if self.app.busy:
            return
        destination = filedialog.askdirectory(parent=self.app, initialdir=str(self.folder))
        if destination:
            self.folder = Path(destination)
            self.path.configure(text=destination)

    def execute(self):
        if self.app.busy:
            return
        if not self.paths:
            self.error("请先选择要处理的文件。")
            return
        op, ext = self.operation.get(), self.extension.get()
        self.log.delete("1.0", "end")
        self.progress.set(0)

        def work():
            success = 0
            for i, source in enumerate(self.paths):
                def progress(fraction):
                    self.app.events.put((self.progress.set, ((i + fraction) / len(self.paths),)))
                try:
                    outputs = jobs.process(self.app.ffmpeg, source, self.folder, op, ext, progress)
                    success += int(bool(outputs))
                    result = "已生成 " + "、".join(p.name for p in outputs) if outputs else "跳过，缺少对应轨道"
                except Exception as error:
                    result = "未处理 · " + str(error)
                self.app.events.put((self.log.insert, ("end", f"{source.name}    {result}\n")))
                progress(1)
            return success

        self.operation.configure(state="disabled")
        self.extension.configure(state="disabled")

        def complete(count):
            self.operation.configure(state="normal")
            self.extension.configure(state="normal" if op == "转换格式" else "disabled")
            self.total.configure(text=f"成功 {count} / {len(self.paths)}")

        def failed(message):
            complete(0)
            self.error(message)
        self.app.run(work, complete, failed)
