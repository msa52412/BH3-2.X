"""ggm_ms_dump_all.py — 一次性把所有 MonoScript 原始载荷落盘到 work/ms_<cls>.bin"""
import io, json, struct, zipfile
from pathlib import Path
import UnityPy

APK = Path(r"D:\BH3\2.9\com.miHoYo.bh3rdJP.apk")
A = "assets/bin/Data/globalgamemanagers.assets.split0"
B = "assets/bin/Data/globalgamemanagers.assets.split1"
WORK = Path(__file__).resolve().parent.parent / "work"

z = zipfile.ZipFile(APK)
env = UnityPy.load(io.BytesIO(z.read(A) + z.read(B)))
n = 0
for o in env.objects:
    if o.type.name != "MonoScript":
        continue
    try:
        m = o.read()
        cls = getattr(m, "m_ClassName", "") or ""
        if not cls:
            continue
        p = WORK / ("ms_%s.bin" % cls)
        if p.exists():
            continue
        p.write_bytes(o.get_raw_data())
        n += 1
    except Exception:
        continue
print("dumped", n, "total ms files", len(list(WORK.glob("ms_*.bin"))))
