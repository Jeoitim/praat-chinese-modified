"""Verify only isolated Windows menu commands. No trust confirmations or real tools."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager

from run_analysis_controls import (find_window, get_menu, post, scan, title, visible, wait_for, windows)


@contextmanager
def instance(root, script):
    script_file = root / "test.praat"
    script_file.write_text(script, encoding="utf8")
    marker = root / "invoked"
    marker.unlink(missing_ok=True)
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    proc = subprocess.Popen([str(root / "PraatChineseModified.exe"), "--new-send", "--no-pref-files",
                             "--pref-dir=" + str(root / "settings"), str(script_file)], cwd=root,
                            env={**os.environ, "MENU_TEST_MARKER": str(marker)}, startupinfo=startup)
    try:
        yield proc, marker
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=5)


def invoke(proc, window, command):
    handle = wait_for(proc, lambda: find_window(proc, window))
    entries = wait_for(proc, lambda: [(name, item) for name, (_, _, item) in scan(get_menu(handle))
                                      if command == name])
    assert post(handle, 0x111, entries[-1][1], 0)


def button(proc, dialog, names):
    hwnd = wait_for(proc, lambda: find_window(proc, dialog))
    control = wait_for(proc, lambda: next((h for h in windows(proc, hwnd)
                                          if title(h) in names and visible(h)), None))
    assert post(control, 0xF5, 0, 0)


def expect(proc, marker, trusted):
    state = wait_for(proc, lambda: "prompt" if find_window(proc, "信任窗口") else
                     "ran" if marker.exists() else None)
    assert state == ("ran" if trusted else "prompt"), (state, marker)


def main(exe):
    with tempfile.TemporaryDirectory(prefix="菜单验证 & ") as d:
        root = Path(d)
        for name in ("PraatChineseModified.exe", "libwinpthread-1.dll"):
            shutil.copy2(exe.parent / name, root / name)
        shutil.copytree(exe.parent / "assets", root / "assets")
        (root / "settings").mkdir()
        # Replace the whole runtime with a marker writer, never start any real application.
        fake = root / "runtime/x64/python/python.exe"
        fake.parent.mkdir(parents=True)
        subprocess.run([shutil.which("gcc") or "clang", "-x", "c", "-", "-o", fake.name], cwd=fake.parent,
                       input=b'#include <stdio.h>\n#include <stdlib.h>\n'
                             b'int main(void) {return fclose(_wfopen(_wgetenv(L"MENU_TEST_MARKER"), L"wb"));}',
                       check=True)
        init = 'Create Sound from formula: "verify", 1, 0, 0.5, 22050, "0"\n'
        studio = root / "assets/platform/media.praat"
        helper = root / "assets/platform/studio.py"
        with instance(root, init) as (proc, marker):
            invoke(proc, "修改版 · 对象", "影音工作台")
            expect(proc, marker, True)
            # A session must not remember the old content after a successful invocation.
            original = studio.read_bytes()
            studio.write_bytes(original + b"\n# edited\n")
            marker.unlink()
            invoke(proc, "修改版 · 对象", "影音工作台")
            expect(proc, marker, False)
        studio.write_bytes(original)
        original = helper.read_bytes()
        helper.write_bytes(original + b"\n# edited\n")
        with instance(root, init) as (proc, marker):
            invoke(proc, "修改版 · 对象", "影音工作台")
            expect(proc, marker, False)
        helper.write_bytes(original)
        for edited in (False, True):
            with instance(root, init) as (proc, marker):
                invoke(proc, "修改版 · 对象", "Ⓑ 打开常见的程序")
                wait_for(proc, lambda: find_window(proc, "打开常用程序"))
                if edited:
                    program = root / "assets/legacy/cb.praat"
                    program.write_bytes(program.read_bytes() + b"\n# edited after opening the dialog\n")
                button(proc, "打开常用程序", ("确定", "OK"))
                expect(proc, marker, not edited)
        with instance(root, init + 'View & Edit\neditor Sound verify\nSelect: 0.1, 0.2\nendeditor\n') as (proc, _):
            invoke(proc, "Sound verify", "Ⓑ 测量幅度积")
            button(proc, "Pause:", ("继续",))
            expect(proc, root / "data/amplitude.txt", True)
        with instance(root, studio.read_text(encoding="utf8")) as (proc, marker):
            expect(proc, marker, False)
        print("PASS: menu, form recheck, editor, edited script/helper and external copy")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
