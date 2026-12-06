"""run_case29.py — 2.9 冷启单轮取证（一次一个变量）。

  python run_case29.py <case_name> [secs]

流程: 清 logcat -> force-stop -> am start -> 等待 -> 落盘 logcat -> 提取关键行。
只读设备日志/启动应用；不写 APK/OBB。判据来自路线 §8：日志为准。
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ADB = r"C:\Program Files\MuMuPlayer\nx_main\adb.exe"
PKG = "com.miHoYo.bh3rdJP"
SERIAL = "127.0.0.1:7555"
ACT = "com.miHoYo.bh3rdJP/com.miHoYo.overridenativeactivity.OverrideNativeActivity"
OUT = Path(r"D:\BH3\2.9\BH2029\work\logs")

KEYS = ("NullReference", "ArgumentException", "ArgEx", "SIGABRT", "lseek", "fatal",
        "Unity", "il2cpp", "AssetBundle", "SetupBakedDataRead", "StreamingAsb",
        "PSM29_PROBE", "http://", "https://", "crash", "ANR", "ParseVersion")


def sh(args, timeout=180):
    env = dict(os.environ, MSYS_NO_PATHCONV="1")
    return subprocess.run([ADB, "-s", SERIAL] + args, capture_output=True, text=True,
                          env=env, timeout=timeout, errors="replace")


def main():
    name = sys.argv[1]
    secs = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    OUT.mkdir(parents=True, exist_ok=True)
    sh(["logcat", "-c"])
    sh(["shell", "am", "force-stop", PKG])
    start = sh(["shell", "am", "start", "-n", ACT])
    time.sleep(secs)
    dump = sh(["logcat", "-d", "-v", "brief"], timeout=240).stdout
    p = OUT / f"{name}.log"
    p.write_text(dump, encoding="utf-8", errors="replace")
    lines = dump.splitlines()
    hits = [l for l in lines if any(k in l for k in KEYS)]
    errs = [l for l in lines if any(k in l for k in
            ("NullReference", "ArgumentException", "SIGABRT", "fatal", "ANR", "lseek"))]
    res = {"case": name, "start": start.stdout.strip() or start.stderr.strip(),
           "log_lines": len(lines), "key_lines": len(hits), "err_lines": len(errs),
           "log": str(p), "err_head": errs[:12], "unity_head": [l for l in hits if "Unity" in l][:6]}
    print(json.dumps(res, ensure_ascii=False, indent=1))
    (OUT / f"{name}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
