"""Package the complete modified edition, without Windows tools on Unix."""
import argparse
from bundle_runtime import bundle
from build_media_cli import build_frontends, verify_frontend
import plistlib
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def copy_resources(target):
    target.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / "assets", target / "assets", dirs_exist_ok=True,
                    ignore=lambda path, names: [name for name in names if name == "tools" or name == "__pycache__"])
    for name in ["README.md", "THIRD_PARTY_NOTICES.md"]:
        shutil.copyfile(ROOT / name, target / name)
    shutil.copyfile(ROOT / "main/gpl-3.0.txt", target / "gpl-3.0.txt")
    (target / "docs").mkdir(exist_ok=True)
    for name in ["maintenance-and-release.zh.md", "cross-platform.zh.md", "enhanced-script-design.zh.md"]:
        shutil.copyfile(ROOT / "docs" / name, target / "docs" / name)
    for name in ["docs/pictures/icon.png", "docs/screenshots/praat-windows.png"]:
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, destination)
    assert len(list((target / "assets/legacy").glob("*.praat"))) == 81
    assert (target / "assets/platform/media.praat").is_file()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("platform", choices=["linux", "macos", "windows"])
    parser.add_argument("executable", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    if args.destination.exists():
        raise ValueError("Package destination already exists; choose a new build folder.")
    if args.platform == "macos":
        shutil.copytree(args.executable, args.destination)
        resources = args.destination / "Contents/Resources"
        copy_resources(resources)
        bundle(args.platform, resources)
        build_frontends(args.platform, resources / "runtime")
        info_file = args.destination / "Contents/Info.plist"
        info = plistlib.loads(info_file.read_bytes())
        original_binary = args.destination / "Contents/MacOS/Praat"
        original_binary.rename(args.destination / "Contents/MacOS/PraatChineseModified")
        info.update(CFBundleExecutable="PraatChineseModified", CFBundleName="Praat 修改版", CFBundleDisplayName="Praat 修改版",
                    CFBundleIdentifier="io.github.jeoitim.PraatChineseModified",
                    NSMicrophoneUsageDescription="录制和分析语音。",
                    NSAudioCaptureUsageDescription="录制所选设备的系统声音。",
                    NSCameraUsageDescription="录制语音实验视频。",
                    CFBundleIconFile="PraatChineseModified.icns")
        iconset = ROOT / "build/modified.iconset"
        iconset.mkdir(parents=True, exist_ok=True)
        for size in [16, 32, 128, 256, 512]:
            for scale in [1, 2]:
                name = f"icon_{size}x{size}" + ("@2x" if scale == 2 else "") + ".png"
                subprocess.run(["sips", "-z", str(size*scale), str(size*scale), str(ROOT/"assets/icon.png"), "--out", str(iconset/name)],check=True)
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(resources/"PraatChineseModified.icns")],check=True)
        info_file.write_bytes(plistlib.dumps(info))
        # Sign nested interpreter binaries and extension modules before the outer app.
        for binary in (resources / "runtime").rglob("*"):
            if binary.is_symlink() or not binary.is_file():
                continue
            program = binary.parent.name == "bin" and (binary.name.startswith("python3") or binary.name in ("ffmpeg", "ffprobe"))
            if binary.suffix in (".so", ".dylib") or program:
                if subprocess.check_output(["file", "-b", binary]).startswith(b"Mach-O"):
                    subprocess.run(["codesign", "--force", "--sign", "-", binary], check=True)
        verify_frontend(resources)
        # Resources and Info.plist must be final before signing.
        subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(args.destination)],check=True)
    else:
        copy_resources(args.destination)
        bundle(args.platform, args.destination)
        build_frontends(args.platform, args.destination / "runtime")
        name = "PraatChineseModified.exe" if args.platform == "windows" else "PraatChineseModified"
        shutil.copy2(args.executable, args.destination/name)
        if args.platform == "windows":
            shutil.copy2(ROOT / "assets/tools/libwinpthread-1.dll", args.destination)
            shutil.copy2(ROOT / "tools/影音工作台.bat", args.destination)
            media = args.destination / "runtime/x64/packages/share/ffpyplayer/ffmpeg/bin"
            for tool in ("ffmpeg.exe", "ffprobe.exe"):
                if not (media / tool).is_file():
                    raise FileNotFoundError(media / tool)
            subprocess.run([str(media / "ffmpeg.exe"), "-version"], check=True, stdout=subprocess.DEVNULL)
        else:
            (args.destination/name).chmod(0o755)
            verify_frontend(args.destination)
    print(f"Complete {args.platform} package: {args.destination}")


if __name__ == "__main__":
    main()
