# -*- coding: utf-8 -*-
"""动态定位：attach 2.9 客户端，hook StigmataDataItem..ctor，触发装备页 rsp，记录 uid → meta==null。"""
import subprocess, sys, time
import frida

ADB = r"C:\Program Files\MuMuPlayer\nx_main\adb.exe"
SERIAL = "127.0.0.1:7555"
PKG = "com.miHoYo.bh3rdJP"
JS = r"D:\BH3\2.9\BH2029\tools\probe_stig_ctor.js"


def adb(*args, timeout=90):
    return subprocess.run([ADB, "-s", SERIAL] + list(args), capture_output=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def tap(x, y):
    adb("shell", "input tap %d %d" % (x, y))


dev = frida.get_device_manager().add_remote_device("127.0.0.1:27042")
print("device:", dev)

out = adb("shell", "pidof " + PKG).stdout.strip()
print("game pid:", out)
pid = int(out.split()[0])
sess = dev.attach(pid)

msgs = []


def on_message(m, data):
    msgs.append(m)


script = sess.create_script(open(JS, encoding="utf-8").read())
script.on("message", on_message)
script.load()
for _ in range(20):
    if any(m.get("payload", {}).get("tag") == "BASE" for m in msgs if m.get("type") == "send"):
        break
    time.sleep(0.5)
print("hook 状态:", [m.get("payload") for m in msgs if m.get("type") == "send"][:3])

# 回主界面 → 重新进装备 → 圣痕，触发 cmd 27 rsp
tap(95, 62)
time.sleep(2)
tap(95, 62)
time.sleep(3)
tap(2342, 653)      # 装备
time.sleep(5)
tap(2320, 400)      # 圣痕
time.sleep(8)

sends = [m["payload"] for m in msgs if m.get("type") == "send"]
print("--- 汇总 ---")
print("CTOR 调用次数(样本):", sum(1 for p in sends if p.get("tag") == "CTOR"))
nulls = [p for p in sends if p.get("tag") == "NULLMETA"]
print("NULLMETA 次数:", len(nulls))
for p in nulls[:5]:
    print("  第一个空 meta uid:", p["uid"], "累计 ctor:", p["ctr"])
errs = [m for m in msgs if m.get("type") == "error"]
if errs:
    print("script error:", errs[:2])
script.unload()
sess.detach()
