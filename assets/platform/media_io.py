"""Private staging and FFmpeg I/O shared by the media tools (jeoitim)."""
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def publish(source, destination):
    """Commit a complete file on the destination volume, without overwriting a race winner."""
    if os.name == "nt":
        os.rename(source, destination)
    else:
        try:
            os.link(source, destination)
        except FileExistsError:
            raise
        except OSError:
            # Volumes without hard links still require exclusive creation.
            with destination.open("xb") as out:
                try:
                    with source.open("rb") as original:
                        shutil.copyfileobj(original, out)
                    out.flush()
                except OSError:
                    destination.unlink(missing_ok=True)
                    raise
        source.unlink()


@contextmanager
def output_file(destination):
    destination = Path(destination).absolute()
    if destination.exists():
        raise FileExistsError(f"文件已存在，请换一个文件名。{destination.name}")
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".praat-") as folder:
        partial = Path(folder) / ("result" + destination.suffix)
        yield partial
        if not partial.is_file() or partial.stat().st_size < 1:
            raise ValueError("没有生成有效文件。")
        publish(partial, destination)


def executable(path):
    found = shutil.which(str(path))
    if not found:
        raise ValueError("找不到 FFmpeg，请检查发行包或系统安装路径。")
    return str(Path(found).resolve())


def ffmpeg_error(log):
    text = log.lower()
    for marker, hint in [
        ("permission denied", "请检查设备权限和输出目录写入权限。"),
        ("access is denied", "请检查系统隐私设置及设备权限。"),
        ("no space left", "磁盘剩余空间不足。"),
        ("busy", "设备正在使用中，请关闭占用它的程序后重试。"),
        ("unknown encoder", "当前 FFmpeg 缺少所需编码器。"),
        ("no such filter", "当前 FFmpeg 缺少指定滤镜。"),
        ("invalid data", "无法解码文件，请检查格式和文件完整性。"),
        ("not currently supported in container", "目标容器不支持此编码，请尝试 MKV。"),
        ("does not contain any stream", "找不到要导出的音轨或画面。"),
    ]:
        if marker in text:
            return hint
    return "请检查输入源、格式和 FFmpeg 的可用组件。"
