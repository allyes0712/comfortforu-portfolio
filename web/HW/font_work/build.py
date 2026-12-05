from pathlib import Path
import os
import subprocess

ROOT = Path(r"C:\Users\c\Documents\GitHub\comfortforu\HW\font_work")

OTF2BDF = ROOT / "otf2bdf.exe"
BDFCONV = ROOT / "bdfconv.exe"

F="cm"

TTF = ROOT / f"{F}.ttf"
BDF = ROOT / f"{F}.bdf"

SIZE = "10"
DPI = "72"
NAME = f"font_{SIZE}"

MAP = ROOT / "map_cmd.txt"
OUT = ROOT / f"{F}_{NAME}.c"


tmpdir = ROOT / "_tmp"
tmpdir.mkdir(exist_ok=True)

env = os.environ.copy()
env["TMPDIR"] = str(tmpdir)

# ✅ MSYS2 DLL 경로를 PATH 맨 앞에 추가 (이게 핵심)
MSYS2_ROOT = Path(r"C:\msys64")
env["PATH"] = str(MSYS2_ROOT / "mingw64" / "bin") + os.pathsep + env.get("PATH", "")
env["PATH"] = str(MSYS2_ROOT / "usr" / "bin") + os.pathsep + env["PATH"]

def run(cmd):
    print(">", " ".join(map(str, cmd)))
    p = subprocess.run(cmd, cwd=str(ROOT), env=env, text=True, capture_output=True)
    if p.returncode != 0:
        print(p.stdout)
        print(p.stderr)
        raise SystemExit(p.returncode)

# 1) TTF -> BDF
run([str(OTF2BDF), "-p", SIZE, "-r", DPI, "-o", str(BDF), str(TTF)])

# 2) BDF -> C
run([str(BDFCONV), "-v", "-f", "1", "-M", str(MAP), "-n", NAME, "-o", str(OUT), str(BDF)])

print("*****OK:", OUT)
