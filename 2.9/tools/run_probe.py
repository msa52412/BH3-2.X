"""run_probe.py — 冷启 BH3 并在 LoadTextFileToString 上取 res / m_CachedPtr

用法: python run_probe.py [--secs 60]
输出: ENTER/LEAVE 消息 + 判定结论（res==0 / C4 / C8内容层）
"""
import argparse
import json
import sys
import time

import frida

PKG = "com.miHoYo.bh3rdJP"
SCRIPT = r"D:/BH3/2.9/BH2029/tools/probe_allreaders.js"


HITS = 0
ALLNAMES_SEEN = False
T0 = None


def on_message(msg, data):
    if msg.get("type") == "send":
        p = msg.get("payload", {})
        tag = p.get("tag")
        d = p.get("data", {})
        if tag == "HOOK":
            print("[HOOK]", d)
        elif tag == "ENTER":
            print("[ENTER]", d.get("path"), "a1=", d.get("a1"))
        elif tag == "LOAD":
            print("[LOAD]", d.get("name"), "bundle=", d.get("bundle"), "this=", d.get("this"))
        elif tag == "ALLNAMES":
            print("[ALLNAMES]", d)
        elif tag == "METH":
            print("[METH]", d)
        elif tag == "TRY":
            print("[TRY]", d.get("name"), "-> ret=", d.get("ret"))
        elif tag == "BUNDLE":
            print("[BUNDLE]", d.get("bundle"))
        elif tag == "DELEG":
            print("[DELEG]", d.get("holder"), d.get("fnp"))
        elif tag == "CALLERR":
            print("[CALLERR]", d.get("e"))
        elif tag == "LOADRET":
            print("[LOADRET] ret=", d.get("ret"), "bundleAfter=", d.get("bundleAfter"), "cached=", d.get("cached"))
        elif tag == "R":
            print("[R]", d.get("name"), "n=", d.get("n"))
        elif tag == "HOOKED":
            print("[HOOKED]", d)
        elif tag == "LEAVE":
            head = d.get("head")
            hexs = ""
            if isinstance(head, (bytes, bytearray)):
                hexs = bytes(head).hex(" ")
            print("[LEAVE] ret=", d.get("ret"), "head=", hexs)
        elif tag in ("READY", "ERR"):
            print("[%s]" % tag, d)
    elif msg.get("type") == "error":
        print("[JS-ERR]", msg.get("description"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--secs", type=int, default=60)
    a = ap.parse_args()

    dev = frida.get_usb_device(timeout=8)
    pid = dev.spawn([PKG])
    print("[spawn] pid=", pid)
    session = dev.attach(pid)
    script = session.create_script(open(SCRIPT, encoding="utf-8").read())
    script.on("message", on_message)
    script.load()
    time.sleep(1)
    dev.resume(pid)
    print("[resume] waiting %ds ..." % a.secs)

    t0 = time.time()
    hits = []
    while time.time() - t0 < a.secs:
        time.sleep(1)
    try:
        session.detach()
    except Exception:
        pass
    print("[done]  HITS=%d" % HITS)
    global ALLNAMES_SEEN
    if HITS == 0:
        print("[INVALID] 无任何命中 => 探针未挂上/未触发, 结果不可解读, 不写入 rounds.csv")
    elif not ALLNAMES_SEEN:
        print("[PARTIAL] 有命中但未取得 ALLNAMES => 仅部分可用, 判读需降级")


if __name__ == "__main__":
    main()
