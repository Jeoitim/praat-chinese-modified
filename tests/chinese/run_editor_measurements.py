"""Run real pitch, amplitude and affricate scripts in a separate GUI instance, with no devices."""
import argparse
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("executable", type=Path)
    executable = parser.parse_args().executable.resolve()
    runtime = executable.parent
    if runtime.name == "MacOS": runtime = runtime.parent.parent.parent
    data = runtime / "data"
    data.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="editor_check_", dir=data) as temporary:
        base = Path(temporary)
        for name, label in [("a", "tone"), ("p", "unit")]:
            code = (ROOT / f"assets/legacy/{name}.praat").read_text(encoding="utf-8")
            start = code.index("beginPause:")
            end = code.index("\n", code.index("clicked = endPause:", start))
            code = code[:start] + f'print_title_of_data = 1\n{label}$ = "portable_test"' + code[end:]
            (base / f"{name}.praat").write_text(code, encoding="utf-8")
        # Run both output modes on identical selections. All writes stay inside this fixture.
        cf = (ROOT / "assets/legacy/cf.praat").read_text(encoding="utf-8")
        cf = cf.replace('legacyDataDirectory$ = dataDirectory$', f'legacyDataDirectory$ = "{base}"')
        cf = cf.replace("pause 请选择摩擦段区间，然后点击Continue", "Select: 0.14, 0.23")
        for mode in [0, 1]:
            params = f'print_title_of_data = 1\nerase_all = 0\ndraw = 0\ninclude_metadata = {mode}\naffricate$ = "ts"\n'
            fixture = cf[:cf.index("beginPause:")] + params + cf[cf.index("affricate$ = backslash"):]
            (base / f"cf{mode}.praat").write_text(fixture, encoding="utf-8")
        result = base / "result.txt"
        code = '''Create Sound from formula: "gui_portable", 1, 0, 0.5, 22050, "0.5*sin(2*pi*200*x)"
View & Edit
editor Sound gui_portable
Show analyses: "yes", "yes", "yes", "yes", "yes", 10
Select: 0.1, 0.3
'''
        for name in ["a", "p"]: code += f'runScript: "{base/name}.praat"\n'
        code += 'endeditor\nCreate Sound from formula: "测量样本", 1, 0, 0.5, 44100, "0.4*sin(2*pi*200*x)+0.2*sin(2*pi*3333*x)"\nView & Edit\neditor Sound 测量样本\n'
        for mode in [0, 1, 1]:
            fixture_path = base / f"cf{mode}.praat"
            code += f'Select: 0.10, 0.14\nrunScript: "{fixture_path}"\n'
        code += '''endeditor
assert fileReadable(dataDirectory$ + "/tone.txt")
assert fileReadable(dataDirectory$ + "/amplitude.txt")
# A longer TextGrid can move completely outside the Sound and back again.
shortSound = Create Sound from formula: "shortSound", 1, 0, 0.5, 22050, "0.5*sin(2*pi*200*x)"
longGrid = Create TextGrid: 0, 2, "words", ""
Rename: "longGrid"
plusObject: shortSound
View & Edit
editor TextGrid longGrid
Show analyses: "yes", "no", "no", "no", "no", 10
Zoom: 1.1, 1.5
asserterror not defined at the edge of the sound
Extract visible spectrogram
Zoom: 0.1, 0.3
Extract visible spectrogram
endeditor
assert numberOfSelected ("Spectrogram") = 1
'''
        code += f'writeFileLine: "{result}", "PASS: editor pitch and amplitude saved"\n'
        code += "select all\nRemove\nQuit\n"
        script = base / "test.praat"
        script.write_text(code, encoding="utf-8")
        options = {}
        if hasattr(subprocess, "STARTUPINFO"):
            info = subprocess.STARTUPINFO()
            info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            info.wShowWindow = 0
            options["startupinfo"] = info
        subprocess.run([str(executable), "--new-send", "--FULL-TRUST", str(script)],
                       cwd=base, timeout=60, check=True, **options)
        assert "PASS" in result.read_text(encoding="utf-8-sig")
        assert (runtime / "settings" / "Preferences.txt").is_file()
        for filename in ["tone.txt", "amplitude.txt"]:
            assert "portable_test" in (data / filename).read_text(encoding="utf-8-sig")
        def rows(name):
            raw = (base / name).read_bytes()
            text = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
            return [line.split("\t") for line in text.splitlines()]

        old, = rows("affricate.txt")
        first, second = rows("affricate-13.txt")
        assert len(old) == 8 and first[:8] == old and first == second, (old, first, second)
        assert first[0] == "ts" and list(map(float, first[1:3])) == [0.04, 0.09], first
        assert first[8:] == ["测量样本", "0.100", "0.140", "0.140", "0.230"], first
        print("PASS: editor pitch, amplitude, affricate 8/13 columns, out-of-range TextGrid, portable data and settings")

if __name__ == "__main__": main()
