"""Check only controls owned by a fresh test editor. No global input or audio devices."""

import ctypes as c
import re
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes as w
from pathlib import Path

u = c.WinDLL("user32", use_last_error=True)
P = w.HANDLE
callback = c.WINFUNCTYPE(w.BOOL, P, w.LPARAM)


def api(name, ret, *args):
    f = getattr(u, name)
    f.argtypes = args
    f.restype = ret
    return f


get_menu = api("GetMenu", P, P)
submenu = api("GetSubMenu", P, P, c.c_int)
count = api("GetMenuItemCount", c.c_int, P)
ident = api("GetMenuItemID", w.UINT, P, c.c_int)
state = api("GetMenuState", w.UINT, P, w.UINT, w.UINT)
read = api("GetMenuStringW", c.c_int, P, w.UINT, w.LPWSTR, c.c_int, w.UINT)
send = api("SendMessageW", w.LPARAM, P, w.UINT, w.WPARAM, w.LPARAM)
pid = api("GetWindowThreadProcessId", w.DWORD, P, c.POINTER(w.DWORD))
gettext = api("GetWindowTextW", c.c_int, P, w.LPWSTR, c.c_int)
post = api("PostMessageW", w.BOOL, P, w.UINT, w.WPARAM, w.LPARAM)
visible = api("IsWindowVisible", w.BOOL, P)


def title(h, i=None, full=False):
    s = c.create_unicode_buffer(512)
    if i is None:
        gettext(h, s, 512)
    else:
        read(h, i, s, 512, 1024)
    return s.value if full else s.value.split("\t")[0].replace("&", "").strip()


def windows(proc, parent=None):
    found = []

    @callback
    def visit(h, _):
        owner = w.DWORD()
        pid(h, c.byref(owner))
        if owner.value == proc.pid:
            found.append(h)
        return True

    if parent:
        api("EnumChildWindows", w.BOOL, P, callback, w.LPARAM)(parent, visit, 0)
    else:
        api("EnumWindows", w.BOOL, callback, w.LPARAM)(visit, 0)
    return found


def scan(m):
    for i in range(count(m)):
        sub = submenu(m, i)
        if sub:
            yield from scan(sub)
        else:
            yield title(m, i), (m, i, ident(m, i))


def wait_for(proc, predicate):
    deadline = time.monotonic() + 15
    while proc.poll() is None and time.monotonic() < deadline:
        result = predicate()
        if result:
            return result
        time.sleep(0.05)
    raise AssertionError([title(h) for h in windows(proc) if title(h)])


def find_window(proc, text):
    return next((h for h in windows(proc) if text in title(h)), None)


def labels(proc, parent):
    return [title(h) for h in windows(proc, parent) if title(h)]


def check_about(proc):
    objects = find_window(proc, "修改版 · 对象")
    bar = get_menu(objects)
    studio = [name for i in range(count(bar)) for name, _ in scan(submenu(bar, i))
              if name.lstrip("⁺") == "影音工作台..."]
    assert len(studio) == 1, studio
    items = [
        (title(bar, i), name, item)
        for i in range(count(bar))
        for name, (_, _, item) in scan(submenu(bar, i))
        if "关于 Praat" in name or "修改版信息与更新" in name
    ]
    assert len(items) == 2 and items[0][0] != items[1][0], items
    dialog = find_window(proc, "关于 Praat 修改版")
    assert dialog, "Legacy About command did not open the modern dialog"
    for _, name, item in items:
        assert name == "关于 Praat 修改版...", items
        send(dialog, 0x10, 0, 0)  # WM_CLOSE
        assert not visible(dialog)
        send(objects, 0x111, item, 0)
        assert visible(dialog), "Expected both menu entries to reopen the same window"
        content = "\n".join(labels(proc, dialog))
        for label in (
            "电脑上的语音实验台",
            "jeoitim",
            "贝先明、向柠",
            "KasumiKitsune",
            "Paul Boersma",
            "David Weenink",
            "Anastasia Shchupak",
            "检查更新",
            "项目主页",
            "下载页面",
            "关闭",
        ):
            assert label in content, (label, content)
        assert re.search(r"v\d+\.\d+\.\d+-jeoitim\.\d+", content), content
    send(dialog, 0x10, 0, 0)


def check_analysis(proc, h, m, quick):
    menus = [title(m, i) for i in range(count(m))]
    buttons = {title(b): b for b in windows(proc, h) if title(b)}
    cmds = dict(scan(m))
    assert menus[-1] == "常用", menus
    entries = [title(quick, i, full=True) for i in range(count(quick))]
    assert entries == [
        "Ⓑ 测量幅度积\tAlt+1",
        "Ⓑ 测量频带能量(dB)\tAlt+2",
        "Ⓑ 测量基频\tAlt+3",
        "Ⓑ 测量共振峰\tAlt+4",
    ], entries
    expected = {
        "语图": False,
        "基频": True,
        "音强": False,
        "共振峰": True,
        "脉冲": False,
    }

    def check_all():
        for name, value in expected.items():
            menu, i, _ = cmds["显示" + name]
            flags = state(menu, i, 1024)  # MF_BYPOSITION
            assert flags != 0xFFFFFFFF
            checked = bool(flags & 8)  # MF_CHECKED
            button = bool(send(buttons[name], 0xF0, 0, 0))  # BM_GETCHECK
            assert checked == button == value, (name, checked, button, value)

    check_all()
    for name, initial in expected.items():
        send(h, 0x111, cmds["显示" + name][2], 0)  # WM_COMMAND
        expected[name] = not initial
        check_all()
        send(buttons[name], 0xF5, 0, 0)  # BM_CLICK
        expected[name] = initial
        check_all()


# Each launch ends at the actual script's parameter dialog. Never submit measurements.
def exercise(exe, index, via_key):
    with tempfile.TemporaryDirectory(dir=exe.parent) as d:
        base = Path(d)
        script = base / "check.praat"
        script.write_text(
            """Create TextGrid: 0, 0.5, "words", ""
Rename: "gridCheck"
# The upstream editor warns when a sound-only menu is absent. Silence it only in this fixture.
nowarn View & Edit alone
Create Sound from formula: "check703", 1, 0, 0.5, 44100, "0.4*sin(2*pi*200*x)"
View & Edit
editor Sound check703
Show analyses: "no", "yes", "no", "yes", "no", 10
Select: 0.1, 0.3
endeditor
"""
            + (
                ["About PraatChineseModified\n", "About Chinese Edition...\n"][index]
                if index < 2 and not via_key
                else ""
            )
            + 'writeFileLine: "ready.txt", "ok"\n',
            encoding="utf8",
        )
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = 0
        proc = subprocess.Popen(
            [
                str(exe),
                "--new-send",
                "--no-pref-files",
                "--FULL-TRUST",
                "--pref-dir=" + d,
                str(script),
            ],
            cwd=d,
            startupinfo=startup,
        )
        try:
            wait_for(proc, lambda: (base / "ready.txt").exists())
            h = find_window(proc, "Sound check703")
            grid = find_window(proc, "TextGrid gridCheck")
            assert h and grid, [title(win) for win in windows(proc)]
            m = get_menu(h)
            quick = submenu(m, count(m) - 1)
            if index < 2 and not via_key:
                check_about(proc)
            if index == 0 and not via_key:
                check_analysis(proc, h, m, quick)
            if via_key:
                grid_bar = get_menu(grid)
                assert "常用" not in [
                    title(grid_bar, i) for i in range(count(grid_bar))
                ]
                # Alt context bit, main keyboard digit. No global keyboard simulation.
                key = ord("1") + index
                assert post(grid, 0x104, key, 0x20000001)
                assert post(h, 0x104, key, 0x60000001)  # auto-repeat
                time.sleep(0.2)
                assert not find_window(proc, "Pause:"), "unexpected shortcut"
                assert post(h, 0x104, key, 0x20000001)
            else:
                assert post(h, 0x111, ident(quick, index), 0)
            dialog = wait_for(proc, lambda: find_window(proc, "Pause:"))
            field = ["unit:", "consonant:", "tone:", "vowel:"][index]
            wait_for(
                proc,
                lambda: {field, "继续", "停止", "撤销"}.issubset(labels(proc, dialog)),
            )
            # EnumChildWindows follows z-order, which changes with focus.
            return sorted(labels(proc, dialog))
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    exe = Path(sys.argv[1]).resolve()
    for index in range(4):
        menu_fields = exercise(exe, index, False)
        key_fields = exercise(exe, index, True)
        assert menu_fields == key_fields, (menu_fields, key_fields)
        print(f"PASS: Alt+{index + 1} and menu opened the same measurement form")
    print("PASS: unified About, analysis toggles and TextGrid shortcut isolation")
