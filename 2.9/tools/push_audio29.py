"""push_audio29.py — 把官方 OBB 里的 Wwise bank 推到设备 persistentDataPath。

为什么是这个目录（全部来自 2.9 反编译，非猜测）：
  AkInitializer.Initialize 0x2C11607
    ValidBasePath = AkBasePathGetter.GetValidBasePath()
                  = Path.Combine(AkInitializer.GetBasePath(), GetPlatformName())
    GetBasePath 0x2C04E0F  -> static c_DefaultBasePath
    .cctor 0x2C13160       -> Path.Combine("Audio", "GeneratedSoundBanks")
    => 基础路径是 "Audio/GeneratedSoundBanks/Android"（相对路径 = Wwise 走 APK assets）
    随后 Initialize 还有第二条：
      v17 = persistentDataPath + "/assets/Audio/GeneratedSoundBanks/Android/"
      Directory.Create(v17) ; AkSoundEngine.AddBasePath(v17)
    所以把 bank 放到 persistentDataPath 下的这个目录，Wwise 的第二条 base path 就能读到，
    不需要往 APK 塞 262 MB，也不走 DataVersion。

字面量编号与 stringliteral.json 的对应是 -1：dump 里的 StringLiteral_N = json[N-1]。
（LoadFilePackage 的 StringLiteral_4305 = "AUDIO_Default.pck"、LoadBank 的 4306 = "Init.bnk" 均按此核对）
"""
import argparse
import subprocess
import sys
import zipfile
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OBB = Path(r"D:\BH3\2.9\main.190.com.miHoYo.bh3rdJP.obb")
CACHE = ROOT / "work" / "audio_out"
ADB = r"C:\Program Files\MuMuPlayer\nx_main\adb.exe"
SERIAL = "127.0.0.1:7555"
DEV_DIR = "/storage/emulated/0/Android/data/com.miHoYo.bh3rdJP/files/assets/Audio/GeneratedSoundBanks/Android"
FILES = ("Init.bnk", "AUDIO_Default.pck")
SRC = "assets/Audio/GeneratedSoundBanks/Android/"


def extract():
    CACHE.mkdir(parents=True, exist_ok=True)
    z = zipfile.ZipFile(OBB)
    for name in FILES:
        dst = CACHE / name
        want = z.getinfo(SRC + name).file_size
        if dst.exists() and dst.stat().st_size == want:
            print("[cache] %s %d" % (name, want))
            continue
        with z.open(SRC + name) as f, open(dst, "wb") as g:
            while True:
                b = f.read(1 << 20)
                if not b:
                    break
                g.write(b)
        print("[extract] %s %d -> %s" % (name, want, dst))


def adb(*args):
    return subprocess.run([ADB, "-s", SERIAL] + list(args), capture_output=True,
                          encoding="utf-8", errors="replace")


def push():
    adb("shell", "mkdir -p " + DEV_DIR)
    for name in FILES:
        r = adb("push", str(CACHE / name), DEV_DIR + "/" + name)
        print((r.stdout or r.stderr).strip().splitlines()[-1])
    r = adb("shell", "ls -l " + DEV_DIR)
    print(r.stdout)
    sizes = {}
    for ln in r.stdout.splitlines():
        p = ln.split()
        if len(p) >= 8 and p[0][0] in "-d" and p[4].isdigit():
            sizes[p[-1]] = int(p[4])
    ok = all(sizes.get(n) == (CACHE / n).stat().st_size for n in FILES)
    print("[RESULT]", "OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-push", action="store_true")
    a = ap.parse_args()
    extract()
    if a.no_push:
        sys.exit(0)
    sys.exit(push())
