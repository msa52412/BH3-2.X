"""ggm_ms29.py — 从 2.9 APK 的 globalgamemanagers.assets 取指定类的 MonoScript 原始载荷

  python ggm_ms29.py PackedIndexConfigContainer PackedConfigContainer
  -> work/ms_<ClassName>.bin   (105/113 字节左右的权威拷贝, 可直接给 build_baked29 --ms-raw)

同时打印 pid / 16 字节 propertiesHash / namespace / assembly, 便于核对。
"""
import io
import json
import sys
import zipfile
from pathlib import Path

import UnityPy

APK = Path(r"D:\BH3\2.9\com.miHoYo.bh3rdJP.apk")
GGA0 = "assets/bin/Data/globalgamemanagers.assets.split0"
GGA1 = "assets/bin/Data/globalgamemanagers.assets.split1"
WORK = Path(__file__).resolve().parent.parent / "work"


def main():
    want = sys.argv[1:] or ["PackedIndexConfigContainer", "PackedConfigContainer"]
    z = zipfile.ZipFile(APK)
    env = UnityPy.load(io.BytesIO(z.read(GGA0) + z.read(GGA1)))
    found = {}
    for o in env.objects:
        if o.type.name != "MonoScript":
            continue
        try:
            m = o.read()
        except Exception:
            continue
        cls = getattr(m, "m_ClassName", "") or ""
        if cls in want and cls not in found:
            raw = o.get_raw_data()
            found[cls] = {"pid": o.path_id, "len": len(raw),
                          "ns": getattr(m, "m_Namespace", ""),
                          "asm": getattr(m, "m_AssemblyName", ""),
                          "name": getattr(m, "m_Name", "")}
            # 按 R62 通则取 hash: align4(4+len(name)) + 4
            import struct
            n = struct.unpack_from("<i", raw, 0)[0]
            off = (4 + n + 3) // 4 * 4 + 4
            found[cls]["hash_off"] = off
            found[cls]["hash"] = raw[off:off + 16].hex()
            (WORK / ("ms_%s.bin" % cls)).write_bytes(raw)
    print(json.dumps(found, ensure_ascii=False, indent=1))
    missing = [w for w in want if w not in found]
    if missing:
        print("MISSING:", missing)


if __name__ == "__main__":
    main()
