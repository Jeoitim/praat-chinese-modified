"""Entry point for bundled tools. Run with python -I -B, independently of Python settings."""
import os
from pathlib import Path
import site
import subprocess
import sys
import tempfile
import warnings

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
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
    sys.path.insert(0, str(HERE))
    warnings.filterwarnings("ignore", category=SyntaxWarning, module="jieba")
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
    if operation == "check":
        customtkinter = load_ui(data)
        import capture_system_or_process_audio
        import jieba.posseg
        from wordcloud import WordCloud
        from ffpyplayer.player import MediaPlayer
        print(sys.version, customtkinter.__version__)
    elif operation == "words":
        import word_tools
        sys.argv = [operation, *args]
        word_tools.main()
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
