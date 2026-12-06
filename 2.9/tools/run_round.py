"""run_round.py — 单轮冷启的唯一入口（把前置检查、20s 硬窗口、采样、登记合成一步）

  python run_round.py --tag G2 --secs 75 [--extra "bundle=stringmap_ta_probe"]

行为：
  1) adb connect + env29 --check（不 OK 直接退出，不产生轮次）
  2) 清 logcat、force-stop、起跑
  3) **20 秒硬窗口**：mock 必须出现 query_dispatch 且至少 1 条 AB hit，否则判无效并退出
  4) 设备侧 0.2s 轮询 files/Data（单次 adb shell 循环，避免逐次往返）
  5) 落盘 logcat -b all + 轮询日志 + 追加一行到 rounds.csv
退出码：0 有效 / 2 环境不就绪 / 3 20s 窗口未通过
"""
import argparse
import csv
import subprocess
import sys
import time
from pathlib import Path

ADB = r"C:\Program Files\MuMuPlayer\nx_main\adb.exe"
SERIAL = "127.0.0.1:7555"
PKG = "com.miHoYo.bh3rdJP"
ACT = "com.miHoYo.overridenativeactivity.OverrideNativeActivity"
ROOT = Path(r"D:\BH3\2.9\BH2029")
MOCK = ROOT / "server29" / "mock29.log"
DATA = "/sdcard/Android/data/com.miHoYo.bh3rdJP/files/Data"
CSV = ROOT / "work" / "rounds.csv"
LOGS = ROOT / "work" / "logs"
PORTS = [80, 443, 8899, 21019]


def adb(args, timeout=90):
    return subprocess.run([ADB, "-s", SERIAL] + args, capture_output=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def sh(cmd, timeout=90):
    return adb(["shell", cmd], timeout=timeout)


def ports_ok():
    out = subprocess.run(["netstat", "-ano"], capture_output=True,
                         encoding="utf-8", errors="replace").stdout or ""
    return all(any((":%d " % p) in ln and "LISTENING" in ln for ln in out.splitlines())
               for p in PORTS)


def mock_lines():
    if not MOCK.exists():
        return []
    return MOCK.read_text(encoding="utf-8", errors="replace").splitlines()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--secs", type=int, default=75)
    ap.add_argument("--extra", default="")
    ap.add_argument("--expect", default="", help="日志中必须出现的锚点(如 PreloadUIViews)，否则判 INVALID")
    a = ap.parse_args()
    LOGS.mkdir(parents=True, exist_ok=True)
    t0 = time.strftime("%H:%M:%S")

    adb(["connect", SERIAL], timeout=30)
    # 1) 环境自检
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "env29.py"), "--check"],
                       capture_output=True, encoding="utf-8", errors="replace")
    if "RESULT   : OK" not in (r.stdout or ""):
        print("环境不就绪：\n" + (r.stdout or "")[-600:])
        return 2
    if not ports_ok():
        print("mock 端口不全")
        return 2

    before = len(mock_lines())
    sh("logcat -c")
    sh("am force-stop " + PKG)
    sh("am start -n %s/%s" % (PKG, ACT))

    # 2) 20s 硬窗口
    ok = False
    deadline = time.time() + 20
    while time.time() < deadline:
        time.sleep(2)
        new = mock_lines()[before:]
        has_disp = any("query_dispatch" in ln for ln in new)
        hits = [ln for ln in new if "AB hit" in ln]
        if has_disp and hits:
            ok = True
            break
    if not ok:
        print("20s 窗口未通过（dispatch/AB hit 缺失）→ 本轮判无效")
        sh("am force-stop " + PKG)
        return 3

    # 3) 采样（设备侧循环）
    dev_log = "/data/local/tmp/poll_%s.log" % a.tag
    n = max(int(a.secs / 0.2), 1)
    sh("(for i in $(seq 1 %d); do date +%%H:%%M:%%S.%%3N; stat -c '%%n %%s' %s/* 2>/dev/null; echo ---; sleep 0.2; done) > %s 2>&1" %
       (n, DATA, dev_log), timeout=a.secs + 120)
    poll = sh("cat " + dev_log).stdout or ""
    (LOGS / ("poll_%s.log" % a.tag)).write_text(poll, encoding="utf-8", errors="replace")

    # 4) logcat + 目录现状
    lc = adb(["logcat", "-d", "-b", "all"], timeout=180).stdout or ""
    (LOGS / ("%s_all.log" % a.tag)).write_text(lc, encoding="utf-8", errors="replace")
    listing = (sh("ls -l " + DATA).stdout or "").strip()

    # 5) 登记
    new = mock_lines()[before:]
    hits = [ln for ln in new if "AB hit" in ln]
    seen = sorted({p.split("/")[-1].split("?")[0] for p in poll.split() if p.endswith(".unity3d")})
    row = {
        "tag": a.tag, "time": t0, "secs": a.secs, "extra": a.extra,
        "ab_hits": len(hits), "poll_samples": poll.count("---"),
        "files_seen": ";".join(seen), "final_dir": listing.replace("\n", " | ")[:300],
        "logcat_bytes": len(lc),
    }
    new_file = not CSV.exists()
    with CSV.open("a", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new_file:
            w.writeheader()
        w.writerow(row)
    if a.expect:
        if a.expect not in lc:
            print("INVALID %s：日志中未见锚点 %r（未到达）" % (a.tag, a.expect))
            return 2
    print("有效轮 %s：AB hit=%d 采样=%d 见到的文件=%s" %
          (a.tag, len(hits), row["poll_samples"], row["files_seen"] or "（无）"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
