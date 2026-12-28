"""Platform adapters for scripts by 贝先明、向柠; adaptations by jeoitim.

All child processes receive an argument list, never a shell command.
"""
import os
import platform
import re
import shutil
import subprocess
import sys


def executable(name):
    found = shutil.which(name)
    if not found:
        raise ValueError(f"缺少系统工具 {name}。")
    return found


def windows_audio():
    # Keep comtypes generated bindings in the portable cache.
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
    return AudioUtilities


def endpoint_volume(kind, percent=None):
    """Read the default endpoint, or apply an explicitly confirmed integer level."""
    if kind not in ("recording", "playback"):
        raise ValueError("无效的音频设备。")
    if percent is not None and (type(percent) is not int or not 0 <= percent <= 100):
        raise ValueError("音量必须是 0 到 100 之间的整数。")
    system = platform.system()
    playback = kind == "playback"
    if system == "Windows":
        api = windows_audio()
        # pycaw returns a wrapped speaker and a raw microphone IMMDevice.
        endpoint = api.GetSpeakers() if playback else api.CreateDevice(api.GetMicrophone())
        if endpoint is None:
            raise ValueError("找不到默认音频设备。")
        if percent is None:
            return round(endpoint.EndpointVolume.GetMasterVolumeLevelScalar() * 100)
        endpoint.EndpointVolume.SetMasterVolumeLevelScalar(percent / 100, None)
    elif system == "Darwin":
        channel = "output" if playback else "input"
        if percent is None:
            return int(subprocess.check_output(["osascript", "-e",
                       f"{channel} volume of (get volume settings)"], timeout=3))
        subprocess.run(["osascript", "-e", f"set volume {channel} volume {percent}"], check=True, timeout=3)
    elif system == "Linux":
        channel = "sink" if playback else "source"
        default = "@DEFAULT_SINK@" if playback else "@DEFAULT_SOURCE@"
        pactl = executable("pactl")
        if percent is None:
            raw = subprocess.check_output([pactl, f"get-{channel}-volume", default], timeout=3)
            levels = re.findall(rb"(\d+)%", raw)
            if not levels:
                raise ValueError("无法读取音量。")
            return max(map(int, levels))
        subprocess.run([pactl, f"set-{channel}-volume", default, f"{percent}%"], check=True, timeout=3)
    else:
        raise ValueError("此平台尚无系统音量适配。")


def volume(kind, action, resources=None):
    # Preserve legacy launcher actions for callers outside the studio.
    action = int(float(action))
    if kind not in ("recording", "playback") or action not in (1, 2, 3):
        raise ValueError("无效的音量操作。")
    if action != 1:
        return endpoint_volume(kind, 0 if action == 2 else 100)
    system = platform.system()
    if system == "Windows":
        os.startfile("ms-settings:sound")
    elif system == "Darwin":
        subprocess.run(["open", "x-apple.systempreferences:com.apple.Sound-Settings.extension"], check=True)
    elif system == "Linux":
        subprocess.Popen([executable("pavucontrol")])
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
