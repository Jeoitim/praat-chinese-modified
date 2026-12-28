"""Platform adapters for scripts by 贝先明、向柠; adaptations by jeoitim.

All child processes receive an argument list, never a shell command.
"""
import os
import platform
import shutil
import subprocess
import sys


def executable(name):
    found = shutil.which(name)
    if not found:
        raise ValueError(f"缺少系统工具 {name}。")
    return found


def set_windows_volume(api, kind, action):
    # pycaw returns a wrapped speaker and a raw microphone IMMDevice.
    endpoint = (api.GetSpeakers() if kind == "playback"
                else api.CreateDevice(api.GetMicrophone()))
    if endpoint is None:
        raise ValueError("找不到默认音频设备。")
    endpoint.EndpointVolume.SetMasterVolumeLevelScalar(0.0 if action == 2 else 1.0, None)


def volume(kind, action, resources=None):
    system = platform.system()
    action = int(float(action))
    if action not in (1, 2, 3) or kind not in ("recording", "playback"):
        raise ValueError("无效的音量操作。")
    if system == "Windows":
        if action == 1:
            os.startfile("ms-settings:sound")
        else:
            # Redirect comtypes generated bindings away from the application and AppData.
            import comtypes
            import types
            from pathlib import Path
            if "comtypes.gen" not in sys.modules:
                cache = Path(os.environ["XDG_CACHE_HOME"]) / "comtypes"
                cache.mkdir(parents=True, exist_ok=True)
                gen = types.ModuleType("comtypes.gen")
                gen.__path__ = [str(cache)]
                sys.modules[gen.__name__] = comtypes.gen = gen
            from pycaw.utils import AudioUtilities
            set_windows_volume(AudioUtilities, kind, action)
    elif system == "Darwin":
        if action == 1:
            subprocess.run(["open", "x-apple.systempreferences:com.apple.Sound-Settings.extension"], check=True)
        else:
            channel = "output" if kind == "playback" else "input"
            subprocess.run(["osascript", "-e", f"set volume {channel} volume {0 if action == 2 else 100}"], check=True)
    elif system == "Linux":
        if action == 1:
            subprocess.Popen([executable("pavucontrol")])
        else:
            channel = "sink" if kind == "playback" else "source"
            default = "@DEFAULT_SINK@" if kind == "playback" else "@DEFAULT_SOURCE@"
            subprocess.run([executable("pactl"), f"set-{channel}-volume", default, "0%" if action == 2 else "100%"], check=True)
    else:
        raise ValueError("此平台尚无系统音量适配。")


def application(number):
    number = int(float(number)) - 1
    names = {
        "Windows": ["notepad", "winword", "excel", "powerpnt", "cmd", "msedge"],
        "Darwin": ["TextEdit", "Pages", "Numbers", "Keynote", "Terminal", "Safari"],
        "Linux": ["gedit", "libreoffice", "libreoffice", "libreoffice", "x-terminal-emulator", "xdg-open"],
    }
    system = platform.system()
    name = names[system][number]
    if system == "Darwin":
        subprocess.run(["open", "-a", name], check=True)
    elif system == "Windows":
        if number == 5:
            os.startfile("https://praat.org")
        else:
            # ShellExecute resolves Windows App Paths such as winword.exe.
            import ctypes
            result = ctypes.windll.shell32.ShellExecuteW(None, "open", name, None, None, 1)
            if result <= 32:
                raise ValueError(f"未找到 {name}，请安装相应程序。")
    else:
        candidates = [name]
        if number == 0:
            candidates += ["gnome-text-editor", "mousepad", "kate", "xed"]
        if number == 4:
            candidates += ["gnome-terminal", "konsole", "xterm"]
        found = next((shutil.which(n) for n in candidates if shutil.which(n)), None)
        if not found:
            raise ValueError("未找到相应应用，请安装桌面编辑器、LibreOffice 或终端。")
        args = [found]
        if number in (1, 2, 3):
            args += [{1: "--writer", 2: "--calc", 3: "--impress"}[number]]
        if number == 5:
            args += ["https://praat.org"]
        subprocess.Popen(args)


def main():
    operation, *args = sys.argv[1:]
    if operation == "volume":
        volume(*args)
    elif operation == "application":
        application(*args)
    else:
        raise ValueError("未知操作。")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
