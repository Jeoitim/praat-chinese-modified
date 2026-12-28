"""Invoke the batch file from an unrelated directory, with a no-device test window."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

package = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory(prefix="独立启动 & ! ") as temp:
    folder = Path(temp)
    launcher = folder / "assets/platform"
    launcher.mkdir(parents=True)
    shutil.copy2(package / "影音工作台.bat", folder)
    shutil.copy2(package / "assets/platform/launcher.py", launcher)
    # Test the real interpreter and ready handshake without scanning devices.
    shutil.copytree(package / "runtime/x64/python", folder / "runtime/x64/python")
    (launcher / "customtkinter.py").write_text("def set_appearance_mode(mode): pass\n", encoding="utf8")
    (launcher / "studio.py").write_text("""
from pathlib import Path
class Studio:
    def __init__(self, data, ffmpeg):
        root = Path(__file__).resolve().parents[2]
        assert data == root / 'data'
        assert Path(ffmpeg) == root / 'runtime/x64/packages/share/ffpyplayer/ffmpeg/bin/ffmpeg.exe'
        self.page = self
        (data / 'ready.txt').write_text('ok')
    def update_idletasks(self): pass
    def refresh(self): pass
    def mainloop(self): pass
""", encoding="utf8")
    result = subprocess.run([os.environ["COMSPEC"], "/d", "/v:off", "/c", "call", str(folder / "影音工作台.bat")],
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert (folder / "data/ready.txt").read_text() == "ok"
print("PASS: standalone launcher, Unicode, spaces, ampersand, portable paths")
