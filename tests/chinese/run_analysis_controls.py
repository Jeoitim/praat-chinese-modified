"""Check only controls owned by a fresh test editor. No global input or audio devices."""

import ctypes as c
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


def title(h, i=None):
    s = c.create_unicode_buffer(512)
    if i is None:
        gettext(h, s, 512)
    else:
        read(h, i, s, 512, 1024)
    return s.value.split("\t")[0].replace("&", "").strip()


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


exe = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory(dir=exe.parent) as d:
    base = Path(d)
    script = base / "check.praat"
    script.write_text(
        'Create Sound from formula: "check703", 1, 0, 0.5, 44100, "0.4*sin(2*pi*200*x)"\nView & Edit\neditor Sound check703\nShow analyses: "no", "yes", "no", "yes", "no", 10\nendeditor\n',
        encoding="utf8",
    )
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    proc = subprocess.Popen(
        [str(exe), "--new-send", "--no-pref-files", "--pref-dir=" + d, str(script)],
        cwd=d,
        startupinfo=startup,
    )
    try:
        for _ in range(100):
            editors = [
                h for h in windows(proc) if "check703" in title(h) and get_menu(h)
            ]
            if editors:
                break
            time.sleep(0.1)
        assert editors, [(title(h), get_menu(h)) for h in windows(proc)]
        time.sleep(0.4)
        h = editors[0]
        m = get_menu(h)
        menus = [title(m, i) for i in range(count(m))]
        buttons = {title(b): b for b in windows(proc, h) if title(b)}
        cmds = dict(scan(m))
        assert menus[-1] == "常用", menus
        quick = submenu(m, len(menus) - 1)
        entries = [title(quick, i) for i in range(count(quick))]
        assert entries == [
            "Ⓑ 测量幅度积",
            "Ⓑ 测量频带能量(dB)",
            "Ⓑ 测量基频",
            "Ⓑ 测量共振峰",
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
                menu, i, item = cmds["显示" + name]
                flags = state(menu, i, 1024)  # MF_BYPOSITION
                assert flags != 0xFFFFFFFF
                checked = bool(flags & 8)  # MF_CHECKED
                button = bool(send(buttons[name], 0xF0, 0, 0))  # BM_GETCHECK
                assert checked == button == value, (name, checked, button, value)

        check_all()
        for name in expected:
            send(h, 0x111, cmds["显示" + name][2], 0)  # WM_COMMAND
            expected[name] = not expected[name]
            check_all()
            send(buttons[name], 0xF5, 0, 0)  # BM_CLICK
            expected[name] = not expected[name]
            check_all()
        print(
            "PASS: Show analyses, five bidirectional toggles and four rightmost 常用 commands"
        )
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=5)
