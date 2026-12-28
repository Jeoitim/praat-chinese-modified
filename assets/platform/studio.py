"""Praat 影音工作台 · jeoitim. Based on Bei tools by 贝先明、向柠."""
from datetime import datetime
from pathlib import Path
import platform
from queue import Empty, Queue
import sys
import threading
import time
from tkinter import Canvas, filedialog, messagebox

import customtkinter as ct
from PIL import Image

import recorder
import platform_tools

INK = "#172133"
DIM = "#59687D"
LINE = "#DFE5EB"
SOFT = "#F3F6FA"
BLUE = "#2059CA"
RED = "#D33446"
WHITE = "#FFFFFF"
FAMILY = {"Windows": "Microsoft YaHei UI", "Darwin": "PingFang SC"}.get(platform.system(), "sans-serif")
OFF = "关闭"
MODES = {"屏幕": "screen", "摄像头": "camera", "仅声音": "audio"}


def font(size=14, bold=False):
    return ct.CTkFont(family=FAMILY, size=size, weight="bold" if bold else "normal")


def label(parent, text, size=14, color=INK, bold=False, **kwargs):
    return ct.CTkLabel(parent, text=text, text_color=color, font=font(size, bold), anchor="w", **kwargs)


def button(parent, text, command, primary=False, **kwargs):
    return ct.CTkButton(parent, text=text, command=command, font=font(14, True), corner_radius=9,
                        height=38, fg_color=BLUE if primary else SOFT,
                        hover_color="#164BAF" if primary else "#E7EDF6",
                        text_color=WHITE if primary else INK, **kwargs)


def choice(parent, values, command=None):
    return ct.CTkOptionMenu(parent, values=values, command=command, fg_color=SOFT,
                            button_color=SOFT, button_hover_color=LINE, text_color=INK,
                            dropdown_fg_color=WHITE, dropdown_text_color=INK, font=font(),
                            dropdown_font=font(), corner_radius=9, height=38, dynamic_resizing=False)


def entry(parent, hint):
    return ct.CTkEntry(parent, border_width=1, border_color=LINE, corner_radius=9, height=38,
                       font=font(), text_color=INK, fg_color=WHITE, placeholder_text=hint)


def row(parent):
    box = ct.CTkFrame(parent, fg_color="transparent")
    box.pack(fill="x", pady=6)
    return box


def timecode(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}"


class Studio(ct.CTk):
    def __init__(self, data, ffmpeg):
        super().__init__(fg_color=WHITE)
        self.title("影音工作台 · Praat 修改版")
        self.geometry("940x690")
        self.minsize(810, 635)
        self.data, self.ffmpeg = data, ffmpeg
        self.busy = False
        self.close_after_save = False
        self.events = Queue()
        self.page = None
        self.audio_choices = None
        self.last_recording = None
        self.protocol("WM_DELETE_WINDOW", self.close)
        side = ct.CTkFrame(self, width=184, fg_color="#F6F8FB", corner_radius=0)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        logo = Image.open(Path(__file__).resolve().parents[1] / "icon.png")
        label(side, "  Praat", 21, bold=True, image=ct.CTkImage(logo, size=(34, 34)),
              compound="left").pack(padx=22, pady=(31, 32), fill="x")
        self.content = ct.CTkFrame(self, fg_color=WHITE)
        self.content.pack(fill="both", expand=True, padx=32, pady=(24, 18))
        from editor import Editor, Batch
        self.pages = {"录制": Capture, "播放与剪辑": Editor, "批量处理": Batch, "系统音量": Volume}
        self.nav = {}
        for name in self.pages:
            b = button(side, "   " + name, lambda n=name: self.switch(n), anchor="w")
            b.pack(fill="x", padx=12, pady=3)
            self.nav[name] = b
        label(side, "影音工作台", 13, color=DIM).pack(side="bottom", padx=24, pady=22, fill="x")
        self.switch("录制")
        self.after(50, self.poll)

    def switch(self, name):
        if self.busy:
            return
        if self.page:
            self.page.leave()
            self.page.destroy()
        for key, b in self.nav.items():
            b.configure(fg_color="#E5EDFF" if key == name else "transparent",
                        text_color=BLUE if key == name else DIM)
        self.page = self.pages[name](self)
        self.page.pack(fill="both", expand=True)

    def open_saved(self):
        path = self.last_recording
        if path and not self.busy:
            self.switch("播放与剪辑")
            self.page.load_path(path)

    def run(self, work, done, failed):
        if self.busy:
            return
        self.busy = True
        for b in self.nav.values():
            b.configure(state="disabled")

        def finish(callback, result):
            self.busy = False
            for b in self.nav.values():
                b.configure(state="normal")
            callback(result)
            if self.close_after_save:
                self.close_after_save = False
                self.after_idle(self.close)

        def task():
            try:
                result = work()
            except Exception as error:
                self.events.put((finish, (failed, str(error))))
            else:
                self.events.put((finish, (done, result)))
        threading.Thread(target=task, daemon=True).start()

    def poll(self):
        try:
            while True:
                callback, args = self.events.get_nowait()
                callback(*args)
        except Empty:
            pass
        finally:
            self.after(50, self.poll)

    def close(self):
        if self.busy:
            if isinstance(self.page, Capture) and self.page.stop is not None:
                if messagebox.askyesno("录制中", "停止并保存本次录制？", parent=self):
                    if not self.busy:
                        self.close()
                    elif self.page.stop is not None:
                        self.close_after_save = True
                        self.page.finish()
            else:
                messagebox.showinfo("正在处理", "请等待当前操作结束。", parent=self)
            return
        self.page.leave()
        self.destroy()


class Page(ct.CTkFrame):
    def __init__(self, app, title, subtitle):
        super().__init__(app.content, fg_color=WHITE)
        self.app = app
        label(self, title, 25, bold=True).pack(fill="x")
        label(self, subtitle, 13, color=DIM).pack(fill="x", pady=(3, 12))

    def leave(self):
        pass

    def error(self, message):
        messagebox.showerror("未能完成操作", message, parent=self.app)


class LevelBar(ct.CTkFrame):
    """Display the peak of the saved mix, with a short release between polls."""
    def __init__(self, parent):
        super().__init__(parent, fg_color=SOFT, corner_radius=0)
        self.grid_columnconfigure(0, weight=1)
        label(self, "录音电平", 12, color=DIM).grid(row=0, column=0, sticky="w")
        self.value = label(self, "—", 12, color=DIM)
        self.value.grid(row=0, column=1, sticky="e")
        self.bar = Canvas(self, width=1, height=12, background=SOFT, highlightthickness=0)
        self.bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 6))
        self.db = -60
        self.bar.bind("<Configure>", self.draw)

    def update_level(self, level=None, idle="—"):
        self.db = -60 if level is None else max(level, self.db - 5, -60)
        text = idle if level is None else ("静音" if self.db <= -60 else f"{self.db:.0f} dBFS")
        if self.value.cget("text") != text:
            self.value.configure(text=text, text_color=RED if self.db >= -3 else DIM)
        self.draw()

    def draw(self, event=None):
        self.bar.delete("all")
        width = self.bar.winfo_width()
        count = max(1, min(30, width // 6))
        for i in range(count):
            threshold = -60 + i * 60 / count
            color = RED if threshold >= -4 else "#E89C20" if threshold >= -12 else "#149D76"
            self.bar.create_rectangle(i * width / count, 0, (i + 1) * width / count - 2, 12,
                                      fill=color if self.db > threshold else "#D9E1EB", outline="")


class Capture(Page):
    def __init__(self, app):
        super().__init__(app, "录制", "选择画面和声音来源，点击停止后保存。")
        self.stop = self.start = None
        self.font_file = None
        self.destination = app.data
        self.devices = [{}, {}, {}]
        self.mode = ct.CTkSegmentedButton(self, values=list(MODES), command=self.select_mode,
                                           font=font(14, True), height=42, selected_color=BLUE,
                                           unselected_color=SOFT, unselected_hover_color=LINE,
                                           fg_color=SOFT, text_color=INK, selected_hover_color=BLUE)
        self.mode.pack(fill="x", pady=(0, 12))
        self.mode.configure(selected_color="#CFDFFF", selected_hover_color="#C2D6FF")
        self.mode.set("屏幕")
        head = row(self)
        label(head, "输入设备", 16, bold=True).pack(side="left")
        self.refresh_button = button(head, "刷新设备", self.refresh, width=96)
        self.refresh_button.pack(side="right")
        sources = ct.CTkFrame(self, fg_color="transparent")
        sources.pack(fill="x")
        self.preview = self.preview_image = None
        self.monitor = ct.CTkLabel(sources, width=192, height=108, fg_color=SOFT, corner_radius=10,
                                    text="画面预览\n开始录制后显示", text_color=DIM, font=font(13))
        self.monitor.pack(side="right", padx=(16, 0))
        inputs = ct.CTkFrame(sources, fg_color="transparent")
        inputs.pack(side="left", fill="x", expand=True)
        self.boxes = []
        for title in ("画面", "麦克风", "系统声音"):
            line = row(inputs)
            label(line, title, width=100).pack(side="left")
            box = choice(line, [OFF])
            box.pack(fill="x", expand=True)
            self.boxes.append(box)
        self.mark_row = row(self)
        label(self.mark_row, "水印", width=100).pack(side="left")
        self.font_button = button(self.mark_row, "选择字体", self.pick_font, width=96)
        self.font_button.pack(side="right", padx=(10, 0))
        self.mark = entry(self.mark_row, "留空不添加 · 右下角半透明黑体")
        self.mark.pack(fill="x", expand=True)
        save = row(self)
        label(save, "保存到", width=100).pack(side="left")
        self.browse = button(save, "更改目录", self.change_dir, width=96)
        self.browse.pack(side="right")
        self.dir_name = label(save, "程序旁的 data 文件夹", color=DIM)
        self.dir_name.pack(side="left", fill="x", expand=True)
        foot = ct.CTkFrame(self, fg_color=SOFT, corner_radius=15)
        foot.pack(side="bottom", fill="x", pady=(12, 4))
        foot.grid_columnconfigure(1, weight=1)
        timer = ct.CTkFrame(foot, fg_color="transparent")
        timer.grid(row=0, column=0, padx=(16, 0), pady=12, sticky="w")
        self.clock = label(timer, "00:00:00", 24, bold=True)
        self.clock.pack(anchor="w")
        self.status = label(timer, "准备就绪", 13, color=DIM)
        self.status.pack(anchor="w")
        self.meter = self.tick_id = None
        self.level = LevelBar(foot)
        self.level.grid(row=0, column=1, padx=20, sticky="ew")
        self.open_file = button(foot, "打开成品", self.app.open_saved, width=96, border_width=1, border_color=LINE)
        self.open_file.configure(fg_color=WHITE, text_color=BLUE)
        self.open_file.grid(row=0, column=2, padx=(0, 10))
        if not self.app.last_recording:
            self.open_file.grid_remove()
        self.action = button(foot, "开始录制", self.toggle, True, width=120)
        self.action.grid(row=0, column=3, padx=(0, 16))
        self.hint = label(self, "点击“刷新设备”列出声音输入与播放设备。", 13, color=DIM,
                          wraplength=520, justify="left")
        self.hint.pack(fill="x", pady=4)
        self.mode_changed("屏幕")
        if app.audio_choices is not None:
            self.populate(app.audio_choices, [])

    def select_mode(self, mode):
        self.mode_changed(mode)
        if mode == "摄像头" and not self.devices[0]:
            self.refresh()

    def mode_changed(self, mode):
        camera = mode == "摄像头" or (mode == "屏幕" and sys.platform == "darwin")
        if mode == "仅声音":
            self.monitor.pack_forget()
        elif not self.monitor.winfo_manager():
            self.monitor.pack(side="right", padx=(16, 0))
        box = self.boxes[0]
        values = ["请选择设备", *self.devices[0]] if camera else [OFF if mode == "仅声音" else "整个桌面"]
        box.configure(values=values, state="normal" if camera else "disabled")
        box.set(values[0])
        for item in (self.mark, self.font_button):
            item.configure(state="disabled" if mode == "仅声音" else "normal")

    def change_dir(self):
        folder = filedialog.askdirectory(parent=self.app, initialdir=str(self.destination))
        if folder:
            self.destination = Path(folder)
            self.dir_name.configure(text=folder if len(folder) < 36 else "…" + folder[-34:])

    def pick_font(self):
        path = filedialog.askopenfilename(parent=self.app, title="选择水印字体",
                                          filetypes=[("字体", "*.ttf *.ttc *.otf")])
        if path:
            self.font_file = path
            self.hint.configure(text="水印字体 · " + Path(path).name)

    def refresh(self):
        if self.app.busy:
            return
        self.hint.configure(text="正在读取设备列表…")
        self.refresh_button.configure(state="disabled")
        self.mode.configure(state="disabled")
        want_video = self.mode.get() == "摄像头" or sys.platform == "darwin"

        def scan():
            choices = [{}, {}, {}]
            issues = []
            if want_video:
                try:
                    for i, d in enumerate(recorder.cameras(self.app.ffmpeg, platform.system()), 1):
                        choices[0][f"{i}  {d.label}"] = d
                except Exception:
                    issues.append("无法列出画面设备")
            for index, kind in [(1, "麦克风"), (2, "系统声音")]:
                try:
                    import capture_system_or_process_audio as api
                    choices[index] = recorder.audio_devices(api, index == 2)
                except Exception:
                    pass
                if not choices[index]:
                    issues.append("未找到" + kind)
            return choices, issues

        def update(result):
            self.mode.configure(state="normal")
            self.refresh_button.configure(state="normal")
            self.populate(*result)

        def failure(message):
            self.mode.configure(state="normal")
            self.refresh_button.configure(state="normal")
            self.hint.configure(text="设备列表读取失败。")
            self.error(message)
        self.app.run(scan, update, failure)

    def populate(self, choices, issues):
        old = [devices.get(box.get()) for box, devices in zip(self.boxes, self.devices)]
        self.devices = self.app.audio_choices = choices
        self.mode_changed(self.mode.get())
        for box, values, prior in zip(self.boxes[1:], self.devices[1:], old[1:]):
            box.configure(values=[OFF, *values])
            # A refresh may change indexes. Only retain a stable device, never its old slot.
            retained = next((label for label, device in values.items()
                             if prior is not None and device.device_id == prior.device_id), OFF)
            box.set(retained)
        self.hint.configure(text="，".join(issues) or "请选择要录制的设备。系统声音包括所选设备的通知声。")

    def toggle(self):
        if self.stop is not None:
            self.finish()
            return
        if self.app.busy:
            return
        mode = MODES[self.mode.get()]
        camera, mic, system = [items.get(box.get()) for box, items in zip(self.boxes, self.devices)]
        if mode != "audio" and (mode == "camera" or sys.platform == "darwin") and not camera:
            self.error("请刷新设备并选择画面来源。")
            return
        targets = [dev for dev in (mic, system) if dev is not None]
        if not targets and mode == "audio":
            self.error("请刷新设备，选择麦克风或系统声音。")
            return
        if not targets and not messagebox.askyesno("无声录像", "两个声音来源都已关闭。继续录制无声视频？", parent=self.app):
            return
        ext = ".wav" if mode == "audio" else ".mp4"
        path = self.destination / (datetime.now().strftime("录制-%Y%m%d-%H%M%S-%f") + ext)
        text = self.mark.get()
        self.open_file.grid_remove()
        self.meter = recorder.PeakMeter() if targets else None
        self.preview = recorder.Preview() if mode != "audio" else None
        self.level.update_level(idle="等待输入" if targets else "未启用")
        self.stop = threading.Event()
        self.clock.configure(text="00:00:00")
        self.status.configure(text="正在打开所选设备…")
        self.action.configure(text="停止并保存", fg_color=RED, hover_color="#BD2440")
        self.hint.configure(text=Path(path).name)
        for item in (*self.boxes, self.browse, self.refresh_button, self.mark, self.mode, self.font_button):
            item.configure(state="disabled")

        def notify(state):
            self.app.events.put((self.transition, (state,)))

        self.app.run(lambda: recorder.record(self.app.data, self.app.ffmpeg, path, mode, camera, targets,
                                            text, self.font_file, self.stop, notify, meter=self.meter,
                                            preview=self.preview),
                     lambda _: self.reset(path), lambda error: self.reset(None, error))

    def transition(self, state):
        if state == "recording" and not self.stop.is_set():
            self.start = time.monotonic()
            self.status.configure(text="正在录制", text_color=RED)
            self.tick()
        else:
            self.finish()

    def tick(self):
        if self.start is not None:
            current = timecode(time.monotonic() - self.start)
            if self.clock.cget("text") != current:
                self.clock.configure(text=current)
            if self.meter:
                self.level.update_level(self.meter.read_db())
            if self.preview is not None:
                frame = self.preview.take()
                if frame:
                    image = Image.frombytes("RGB", recorder.PREVIEW_SIZE, frame)
                    if self.preview_image is None:
                        self.preview_image = ct.CTkImage(light_image=image, size=recorder.PREVIEW_SIZE)
                        # Destroy this widget before releasing its Tk image. CTkLabel's
                        # image=None leaves a stale image name in its internal label.
                        self.preview_label = ct.CTkLabel(self.monitor, text="", image=self.preview_image)
                        self.preview_label.place(relx=0.5, rely=0.5, anchor="center")
                    else:
                        self.preview_image.configure(light_image=image)
            self.tick_id = self.after(60 if self.meter else 100, self.tick)

    def stop_timer(self):
        self.start = None
        if self.tick_id is not None:
            self.after_cancel(self.tick_id)
            self.tick_id = None
        self.level.update_level()
        if self.preview_image is not None:
            self.preview_label.destroy()
            self.preview_label = None
            self.preview_image = None

    def finish(self):
        if self.stop is None:
            return
        self.stop.set()
        self.stop_timer()
        self.status.configure(text="正在保存…", text_color=DIM)
        self.action.configure(state="disabled")

    def reset(self, path, error=None):
        self.stop_timer()
        self.stop = self.meter = self.preview = None
        if path:
            self.app.last_recording = path
        if self.app.last_recording:
            self.open_file.grid()
        self.status.configure(text="已保存" if path else "未保存", text_color=DIM)
        self.action.configure(text="开始录制", fg_color=BLUE, hover_color="#164BAF", state="normal")
        for item in (*self.boxes[1:], self.browse, self.mode, self.refresh_button):
            item.configure(state="normal")
        selected = self.boxes[0].get()
        self.mode_changed(self.mode.get())
        self.boxes[0].set(selected)
        self.hint.configure(text=("已保存 · " + path.name) if path else "请检查输入和保存位置。")
        if error:
            self.error(error)


class VolumeControl(ct.CTkFrame):
    def __init__(self, parent, name, kind):
        super().__init__(parent, fg_color=SOFT, corner_radius=15)
        self.page, self.kind = parent, kind
        self.grid_columnconfigure(0, weight=1)
        label(self, name, 16, bold=True).grid(row=0, column=0, sticky="w", padx=20, pady=(16, 0))
        self.value = label(self, "—", 18, color=BLUE, bold=True)
        self.value.grid(row=0, column=1, sticky="e", padx=20, pady=(16, 0))
        self.slider = ct.CTkSlider(self, from_=0, to=100, number_of_steps=100, command=self.change,
                                   fg_color="#D9E1EB", progress_color=BLUE, button_color=BLUE)
        self.slider.grid(row=1, column=0, padx=(16, 8), sticky="ew", pady=12)
        self.confirm = button(self, "确认调整", self.apply, True, width=100, state="disabled")
        self.confirm.grid(row=1, column=1, padx=(12, 20))
        self.note = label(self, "", 13, color=DIM)
        self.note.grid(row=2, column=0, columnspan=2, sticky="w", padx=20, pady=(0, 12))
        try:
            self.current = platform_tools.endpoint_volume(kind)
        except Exception:
            self.current = None
            self.note.configure(text="无法读取当前音量，拖动滑条选择目标值。")
        else:
            self.slider.set(min(100, self.current))
            self.value.configure(text=f"{self.current}%")
            self.note.configure(text="拖动滑条后点击确认调整。")

    def change(self, value):
        target = round(value)
        self.value.configure(text=f"{target}%")
        self.confirm.configure(state="normal" if target != self.current else "disabled")
        self.note.configure(text="尚未应用" if self.current is None else f"当前音量 {self.current}%")

    def apply(self):
        target = round(self.slider.get())
        if target == self.current:
            return
        try:
            platform_tools.endpoint_volume(self.kind, target)
        except Exception:
            self.page.error("无法设置音量，请检查默认设备与系统音频组件。")
            return
        self.current = target
        self.note.configure(text=f"已设置为 {target}%")
        self.confirm.configure(state="disabled")


class Volume(Page):
    def __init__(self, app):
        super().__init__(app, "系统音量", "分别调整系统默认设备的音量。拖动滑条不会改变音量。")
        self.controls = {}
        for name, kind in (("播放音量", "playback"), ("录音音量", "recording")):
            control = VolumeControl(self, name, kind)
            control.pack(fill="x", pady=(16, 0))
            self.controls[kind] = control
        button(self, "打开系统设置", self.settings).pack(anchor="w", pady=20)

    def settings(self):
        try:
            platform_tools.volume("playback", 1)
        except Exception:
            self.error("无法打开系统声音设置。")
