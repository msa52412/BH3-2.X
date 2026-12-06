"""class_hash29.py — 由 ggm MonoScript 的 16B propertiesHash 反查 2.9 类名

用途: 2.4 donor 的 SerializedFile 只给 (sid, oth); oth == 2.9 同名类的 propertiesHash(已证)。
所以 oth -> 类名 是一张确定性的表, 可以把 donor 资产映射到 2.9 类, 不靠命名猜测。

  python class_hash29.py
  -> work/class_hash29.json     {hash: {cls, ns, asm, pid}}
  -> work/donor_class_map.json  {asset: {cls, sid, oth}}
"""
import io
import json
import struct
import zipfile
from pathlib import Path

import UnityPy

APK = Path(r"D:\BH3\2.9\com.miHoYo.bh3rdJP.apk")
GGA0 = "assets/bin/Data/globalgamemanagers.assets.split0"
GGA1 = "assets/bin/Data/globalgamemanagers.assets.split1"
WORK = Path(__file__).resolve().parent.parent / "work"


def main():
    z = zipfile.ZipFile(APK)
    env = UnityPy.load(io.BytesIO(z.read(GGA0) + z.read(GGA1)))
    by_hash, n = {}, 0
    for o in env.objects:
        if o.type.name != "MonoScript":
            continue
        try:
            m = o.read()
            raw = o.get_raw_data()
            ln = struct.unpack_from("<i", raw, 0)[0]
            off = (4 + ln + 3) // 4 * 4 + 4
            h = raw[off:off + 16].hex()
            cls = getattr(m, "m_ClassName", "") or ""
            if not cls or len(h) != 32:
                continue
            by_hash.setdefault(h, {"cls": cls, "ns": getattr(m, "m_Namespace", ""),
                                   "asm": getattr(m, "m_AssemblyName", ""), "pid": o.path_id})
            n += 1
        except Exception:
            continue
    (WORK / "class_hash29.json").write_text(json.dumps(by_hash, ensure_ascii=False, indent=0),
                                            encoding="utf-8")
    print("MonoScript", n, "unique hash", len(by_hash))

    dm = json.loads((WORK / "donor_meta.json").read_text(encoding="utf-8"))
    out, miss = {}, 0
    for asset, v in dm.items():
        hit = by_hash.get(v["oth"])
        if hit:
            out[asset] = {"cls": hit["cls"], "ns": hit["ns"], "sid": v["sid"], "oth": v["oth"]}
        else:
            miss += 1
    (WORK / "donor_class_map.json").write_text(json.dumps(out, ensure_ascii=False, indent=1),
                                                encoding="utf-8")
    print("donor", len(dm), "mapped", len(out), "unmatched", miss)
    for k in ("AvatarData", "CityEventDirectory", "StageReviveCostData", "CgData"):
        print(" ", k, out.get(k, {}).get("cls"))


if __name__ == "__main__":
    main()
