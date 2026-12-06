"""run_p1.py — P1 单轮：attach 探针 + 入口/协程/前5 reader 观测

  python run_p1.py --tag P1 --delay 0.4 --secs 70

产物：
  work/logs/<tag>_probe.log   frida 全部事件
  work/logs/<tag>_all.log     logcat
  work/logs/<tag>_summary.txt 摘要
"""
import argparse, json, subprocess, sys, time
from pathlib import Path

ADB = r"C:\Program Files\MuMuPlayer\nx_main\adb.exe"
SERIAL = "127.0.0.1:7555"
PKG = "com.miHoYo.bh3rdJP"
ROOT = Path(r"D:\BH3\2.9\BH2029")
LOGS = ROOT / "work" / "logs"


def sh(c, t=90):
    return subprocess.run([ADB, "-s", SERIAL, "shell", c], capture_output=True,
                          encoding="utf-8", errors="replace", timeout=t).stdout or ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="P1")
    ap.add_argument("--delay", type=float, default=0.4)
    ap.add_argument("--secs", type=int, default=70)
    ap.add_argument("--script", default=str(ROOT / "tools" / "probe_p1.js"))
    ap.add_argument("--sel", default="", help="逗号分隔: 只挂名字含这些关键词的钩子")
    a = ap.parse_args()
    LOGS.mkdir(parents=True, exist_ok=True)

    subprocess.run([ADB, "connect", SERIAL], capture_output=True, timeout=30)
    sh("am force-stop " + PKG); time.sleep(1)
    sh("logcat -c")
    sh("monkey -p %s -c android.intent.category.LAUNCHER 1" % PKG)

    pid = None
    t_launch = time.time()
    while time.time() - t_launch < a.delay + 6:
        p = sh("pidof " + PKG).strip()
        if p:
            pid = int(p.split()[0]); break
        time.sleep(0.1)
    if not pid:
        print("[ERR] pid not found"); return 2
    dt = time.time() - t_launch
    print("[attach] pid=%d at +%.2fs" % (pid, dt))

    import frida
    dev = frida.get_device_manager().add_remote_device(SERIAL) if False else frida.get_usb_device(timeout=10)
    sess = dev.attach(pid)
    lines = []
    stats = {}

    def on_msg(m, d):
        if m.get("type") == "send":
            p = m["payload"]; t = p.get("tag"); dd = p.get("data", {})
            stats[t] = stats.get(t, 0) + 1
            s = "[%s] %s" % (t, json.dumps(dd, ensure_ascii=False))
            lines.append(s)
            if t in ("HOOK", "READY", "ERR", "FAIL", "FUNCS", "RD", "EN", "C0"):
                print(s)
        elif m.get("type") == "error":
            s = "[JS-ERR] " + str(m.get("description"))
            lines.append(s); print(s)

    src = Path(a.script).read_text(encoding="utf-8")
    if a.sel:
        sel = [x.strip() for x in a.sel.split(",") if x.strip()]
        src = "var P1_SEL=" + json.dumps(sel, ensure_ascii=False) + ";" + chr(10) + src
    sc = sess.create_script(src)
    sc.on("message", on_msg); sc.load()

    t0 = time.time()
    while time.time() - t0 < a.secs:
        time.sleep(1)
        if not sh("pidof " + PKG).strip():
            print("[warn] process gone at +%.1fs" % (time.time() - t0)); break

    print("[done] %s  stats=%s" % (time.strftime("%H:%M:%S"), stats))
    lc = subprocess.run([ADB, "-s", SERIAL, "logcat", "-d", "-b", "all"], capture_output=True,
                        encoding="utf-8", errors="replace", timeout=180).stdout or ""
    (LOGS / ("%s_all.log" % a.tag)).write_text(lc, encoding="utf-8", errors="replace")
    (LOGS / ("%s_probe.log" % a.tag)).write_text("\n".join(lines), encoding="utf-8", errors="replace")

    je = lc.count("Error during loading json config")
    pu = lc.count("PreloadUIViews")
    summ = {
        "tag": a.tag, "pid": pid, "attach_delay": round(dt, 2), "secs": a.secs,
        "stats": stats, "json_err": je, "PreloadUIViews": pu,
        "readers": [json.loads(s[5:]) for s in lines if s.startswith("[RD] ")],
    }
    (LOGS / ("%s_summary.txt" % a.tag)).write_text(json.dumps(summ, ensure_ascii=False, indent=1),
                                                   encoding="utf-8")
    print("[anchor] json_err=%d  PreloadUIViews=%d" % (je, pu))
    print("[readers]", summ["readers"])
    try: sess.detach()
    except Exception: pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
