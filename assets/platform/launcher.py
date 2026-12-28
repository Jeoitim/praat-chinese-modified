"""Entry point for bundled tools. Run with python -I -B, independently of Python settings."""
import os
from pathlib import Path
import site
import subprocess
import sys
import tempfile
import warnings
import time

HERE = Path(__file__).resolve().parent
DLL_DIRS = []


def configure(data):
    data = Path(data).resolve()
    cache = data / ".cache"
    temp = data / ".tmp"
    for directory in (cache, temp):
        directory.mkdir(exist_ok=True, parents=True)
    os.environ.update(TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp),
                      MPLCONFIGDIR=str(cache / "matplotlib"), MPLBACKEND="Agg",
                      XDG_CACHE_HOME=str(cache), PYTHONDONTWRITEBYTECODE="1")
    tempfile.tempdir = str(temp)
    packages = Path(sys.prefix).parent / "packages"
    if packages.is_dir():
        sys.path.append(str(packages))
        site.USER_BASE = None
        if os.name == "nt":
            for folder in (packages / "share/ffpyplayer").glob("*/bin"):
                DLL_DIRS.append(os.add_dll_directory(str(folder)))
    if sys.platform == "darwin":
        os.environ["PATH"] = os.environ.get("PATH", "") + ":/opt/homebrew/bin:/usr/local/bin"
    sys.path.insert(0, str(HERE))
    warnings.filterwarnings("ignore", message=r".*invalid escape sequence.*", category=SyntaxWarning)
    warnings.filterwarnings("ignore", message="pkg_resources is deprecated", module="jieba")
    return data


def load_ui(data):
    # CTk 5.2 writes fonts into ~/.fonts on Linux during import.
    home = os.environ.get("HOME")
    try:
        if sys.platform == "linux":
            os.environ["HOME"] = str(data / ".cache")
        import customtkinter as ctk
        ctk.set_appearance_mode("light")
        return ctk
    finally:
        if home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = home


def main(operation, directory, *args):
    data = configure(directory)
    if operation == "open":
        # Release Praat as soon as the window is ready, without inheriting its pipes.
        with tempfile.TemporaryDirectory(dir=data / ".tmp") as ticket:
            ready = Path(ticket) / "ready"
            proc = subprocess.Popen([sys.executable, "-I", "-B", __file__, "studio", str(data),
                                     args[0], str(ready)], stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for _ in range(400):
                if ready.exists():
                    return
                if proc.poll() is not None:
                    break
                time.sleep(0.05)
            if proc.poll() is None:
                proc.terminate()
                proc.wait()
            raise RuntimeError("无法打开影音工作台，请检查图形环境与内置 Python。")
    elif operation == "studio":
        load_ui(data)
        from studio import Studio
        window = Studio(data, args[0])
        window.update_idletasks()
        if len(args) > 1:
            Path(args[1]).touch()
        window.page.refresh()
        window.mainloop()
    elif operation == "check":
        customtkinter = load_ui(data)
        import capture_system_or_process_audio
        import jieba.posseg
        from wordcloud import WordCloud
        from ffpyplayer.player import MediaPlayer
        print(sys.version, customtkinter.__version__)
    elif operation == "words":
        import word_tools
        word_tools.export(*args)
    elif operation in ("application", "volume"):
        import platform_tools
        getattr(platform_tools, operation)(*args)
    else:
        raise ValueError("未知工具。")


if __name__ == "__main__":
    for stream in (sys.stderr, sys.stdout):
        if stream:
            stream.reconfigure(encoding="utf-8")
    try:
        main(*sys.argv[1:])
    except (OSError, ValueError, ImportError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"增强工具启动失败，请检查完整资源包和便携目录。{error}")
