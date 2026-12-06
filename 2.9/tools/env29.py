"""env29.py — 每轮冷启前的环境恢复/自检（模拟器重启后必跑）

  python env29.py            # 恢复 + 自检
  python env29.py --check    # 只自检，不改
  python env29.py --grant    # 顺带补授权（重装后需要）

做的事（顺序）：
  1) adb connect / root（root 会让 adbd 重启，需重连）
  2) mount -o rw,remount /  → tmpfs 覆盖 /system/etc/security/cacerts → 装入 3 张 CA
  3) bind /data/local/tmp/bh3/hosts → /system/etc/hosts
  4) settings put global http_proxy 10.0.2.2:8899
  5) 自检：uid / CA 三张 / hosts 两行 / proxy / 宿主四端口
不做的：mock29 的启动（另跑）
"""
import argparse
import subprocess
import sys
import time

ADB = r"C:\Program Files\MuMuPlayer\nx_main\adb.exe"
SERIAL = "127.0.0.1:7555"
CAs = ["db42bb6c.0", "e1d8e96c.0", "f33f9e3b.0"]
PORTS = [80, 443, 8899, 21019]
PKG = "com.miHoYo.bh3rdJP"
PERMS = [
    "android.permission.READ_EXTERNAL_STORAGE",
    "android.permission.WRITE_EXTERNAL_STORAGE",
    "android.permission.READ_PHONE_STATE",
    "android.permission.RECORD_AUDIO",
]


def adb(args, serial=True, timeout=60):
    cmd = [ADB] + (["-s", SERIAL] if serial else []) + args
    return subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)


def sh(cmd, **kw):
    return adb(["shell", cmd], **kw)


def restore():
    adb(["connect", SERIAL], serial=False)
    r = sh("id")
    if "uid=0" not in (r.stdout or ""):
        print("→ adb root")
        adb(["root"], serial=False)
        for _ in range(12):
            time.sleep(2)
            adb(["connect", SERIAL], serial=False)
            if "uid=0" in (sh("id").stdout or ""):
                break
        print("   root:", "ok" if "uid=0" in (sh("id").stdout or "") else "FAILED")
    mount = (
        "mount -o rw,remount / ; "
        "mount -t tmpfs tmpfs /system/etc/security/cacerts ; "
        "cp /data/local/tmp/bh3/ca/*.0 /system/etc/security/cacerts/ ; "
        "chmod 644 /system/etc/security/cacerts/*.0 ; "
        "mount --bind /data/local/tmp/bh3/hosts /system/etc/hosts"
    )
    print("→ 挂载 CA / hosts")
    r = sh(mount)
    if r.returncode:
        print("   mount stderr:", (r.stderr or "").strip()[:200])
    print("→ 设置代理")
    sh("settings put global http_proxy 10.0.2.2:8899")


def check():
    ok = True
    uid = (sh("id").stdout or "").strip().split()[0] if sh("id").stdout else "?"
    print("uid      :", uid)
    ok &= "uid=0" in uid

    ca = sh("ls /system/etc/security/cacerts").stdout or ""
    have = [c for c in CAs if c in ca]
    print("cacerts  :", have, "(%d/%d)" % (len(have), len(CAs)))
    ok &= len(have) == len(CAs)

    hosts = sh("tail -3 /system/etc/hosts").stdout or ""
    hok = "global1.houkai3rd.com" in hosts and "elb.amazonaws.com" in hosts
    print("hosts    :", "ok" if hok else "MISSING", "|", hosts.replace("\n", " ").strip()[:80])
    ok &= hok

    proxy = (sh("settings get global http_proxy").stdout or "").strip()
    print("proxy    :", proxy)
    ok &= proxy == "10.0.2.2:8899"

    pkg = sh("dumpsys package %s | grep versionCode" % PKG).stdout or ""
    print("package  :", pkg.strip()[:60] or "NOT INSTALLED")
    ok &= "versionCode" in pkg

    port_ok = True
    try:
        out = subprocess.run(["netstat", "-ano"], capture_output=True, encoding="utf-8", errors="replace", timeout=30).stdout or ""
        for p in PORTS:
            hit = any((":%d " % p) in ln and "LISTENING" in ln for ln in out.splitlines())
            print("port %5d: %s" % (p, "LISTEN" if hit else "DOWN"))
            port_ok &= hit
    except Exception as e:  # noqa: BLE001
        print("ports    : check failed", e)
        port_ok = False
    ok &= port_ok

    print("RESULT   :", "OK" if ok else "NOT READY")
    return 0 if ok else 1


def grant():
    for p in PERMS:
        sh("pm grant %s %s" % (PKG, p))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--grant", action="store_true")
    a = ap.parse_args()
    if not a.check:
        restore()
    if a.grant:
        grant()
    sys.exit(check())


if __name__ == "__main__":
    main()
