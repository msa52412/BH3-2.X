"""attach 模式探针：先 monkey 启动，等 N 秒后 attach（避免 spawn 改变启动路径）"""
import subprocess, sys, time, frida, argparse

PKG="com.miHoYo.bh3rdJP"
ADB=r"C:/Program Files/MuMuPlayer/nx_main/adb.exe"
S="127.0.0.1:7555"

def sh(c):
    return subprocess.run([ADB,"-s",S,"shell",c],capture_output=True,text=True).stdout.strip()

ap=argparse.ArgumentParser(); ap.add_argument("--delay",type=float,default=6); ap.add_argument("--secs",type=int,default=45); ap.add_argument("--script",default=r"D:\BH3\2.9\BH2029\tools\probe_ltf2.js")
a=ap.parse_args()

sh("am force-stop %s"%PKG); time.sleep(1)
sh("monkey -p %s -c android.intent.category.LAUNCHER 1"%PKG)
time.sleep(a.delay)
pid=sh("pidof %s"%PKG)
if not pid: print("[ERR] no pid"); sys.exit(1)
pid=int(pid.split()[0]); print("[attach] pid",pid)

dev=frida.get_usb_device(timeout=8)
sess=dev.attach(pid)
HITS=[0]
def on_msg(m,d):
    if m.get("type")=="send":
        p=m["payload"]; t=p.get("tag"); dd=p.get("data",{})
        if t in ("EN","LV","LOAD","LOADRET","ALLNAMES","TRY","M","ALLASSETS","HIT","CAP","PRE","POST","H","HR","KLASS","AA","PERR","LA","TRY","RL","A","READER","HOOKR","R","HOOKED","FAIL"):
            HITS[0]+=1; print("[%s]"%t, dd)
        elif t in ("HOOK","READY","ERR"):
            print("[%s]"%t, dd)
    elif m.get("type")=="error":
        print("[JS-ERR]", m.get("description"))
sc=sess.create_script(open(a.script,encoding="utf-8").read())
sc.on("message",on_msg); sc.load()

t0=time.time()
while time.time()-t0<a.secs: time.sleep(1)
print("[done] HITS=%d  wall=%s"%(HITS[0], time.strftime("%H:%M:%S")))
print("[anchor] json_err =", sh("logcat -d -b all | grep -cE 'Error during loading json config'"))
try: sess.detach()
except Exception: pass
