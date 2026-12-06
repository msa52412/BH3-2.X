# -*- coding: utf-8 -*-
"""启动 2.9 客户端（am start）→ attach → 挂聚合探针 → 统计 LOOKNULL 与 CTOR 总数。"""
import subprocess, time
import frida

ADB = r"C:\Program Files\MuMuPlayer\nx_main\adb.exe"
SERIAL = "127.0.0.1:7555"
PKG = "com.miHoYo.bh3rdJP"
ACT = "com.miHoYo.overridenativeactivity.OverrideNativeActivity"
JS = r"D:\BH3\2.9\BH2029\tools\probe_stig_lookup.js"


def adb(*a, timeout=60):
    return subprocess.run([ADB, "-s", SERIAL] + list(a), capture_output=True, text=True, timeout=timeout)


def tap(x, y):
    adb("shell", "input tap %d %d" % (x, y))


adb("shell", "am force-stop " + PKG)
time.sleep(2)
adb("shell", "am start -n %s/%s" % (PKG, ACT))
pid = None
for _ in range(30):
    time.sleep(2)
    out = adb("shell", "pidof " + PKG).stdout.strip()
    if out:
        pid = int(out.split()[0])
        break
print("pid", pid, flush=True)
if pid is None:
    raise SystemExit("app 未起来")

dev = frida.get_device_manager().add_remote_device("127.0.0.1:27042")
sess = dev.attach(pid, persist_timeout=0)
msgs = []
script = sess.create_script(open(JS, encoding="utf-8").read())
script.on("message", lambda m, d: msgs.append(m))
script.load()
print("script loaded", flush=True)

t0 = time.time()
tapped = False
last_ctr, stable_since = 0, None
while time.time() - t0 < 200:
    time.sleep(3)
    sends = [m["payload"] for m in msgs if m.get("type") == "send"]
    ctr = max([p.get("ctr", 0) for p in sends if p.get("tag") in ("PROG", "CTORNULLMETA")] or [0])
    if not tapped and time.time() - t0 > 20:
        tap(1280, 1058)
        tapped = True
        print("tapped title", int(time.time() - t0), flush=True)
    if ctr != last_ctr:
        last_ctr, stable_since = ctr, time.time()
    elif stable_since and time.time() - stable_since > 40 and ctr > 0:
        break
    if int(time.time() - t0) % 12 < 3:
        print("t=%d ctr=%d tags=%s" % (int(time.time() - t0), ctr, [p.get('tag') for p in sends][-3:]), flush=True)

sends = [m["payload"] for m in msgs if m.get("type") == "send"]
print("=== 结果 ===")
print("BASE/HOOKED:", [p for p in sends if p.get("tag") in ("BASE", "HOOKED", "ERR")])
print("PROG 末两档:", [p for p in sends if p.get("tag") == "PROG"][-2:])
ln = [p for p in sends if p.get("tag") == "LOOKNULL"]
print("LOOKNULL 次数:", len(ln), ln[:5])
print("CTORNULLMETA:", [p for p in sends if p.get("tag") == "CTORNULLMETA"][:5])
print("err:", [m for m in msgs if m.get("type") == "error"][:2])
try:
    script.unload(); sess.detach()
except Exception:
    pass
