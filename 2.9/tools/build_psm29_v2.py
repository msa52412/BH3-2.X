"""build_psm29_v2.py — 以**官方 asbresversion** 为骨架构造 PackedStringMap 包（修正形态）

与 v1 的区别（v1 用自建骨架，形态错误）：
  - 不再自带 MonoScript 对象（官方骨架本来就没有）
  - MonoBehaviour 的 m_Script 改为外部引用 (fileID=1, pathID=5200)  ← ggm 里 PackedStringMap 的 MonoScript
  - type114 的 sid = PackedStringMap 的 sid（16 字节完整），oth 保留骨架的完整 16 字节
  - 容器键改为我们的资产名

用法:
  python build_psm29_v2.py --payload work/psm24_payload.bin --out dist/stringmap_v2.unity3d \
      --sid 95b6cf3a95b01d4827dbb10a2d35d755 [--pid 5200] [--container Assets/Resources/_baked/stringmap.asset]
"""
import argparse
import hashlib
import io
import json
import struct
import zipfile
from pathlib import Path

import UnityPy

OBB = Path(r"D:\BH3\2.9\main.190.com.miHoYo.bh3rdJP.obb")
ASB = "assets/Asb/android/asbresversion_089e2e305735fee76638f9eb10f84253.unity3d"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--payload", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--sid", default="95b6cf3a95b01d4827dbb10a2d35d775")
    ap.add_argument("--pid", type=int, default=5200)
    ap.add_argument("--container", default="Assets/Resources/_baked/stringmap.asset")
    a = ap.parse_args()

    payload = bytearray(Path(a.payload).read_bytes())
    assert len(payload) > 64
    # 44 字节头: GO PPtr(12) + enabled(4) + m_Script PPtr(12) + m_Name(str)
    struct.pack_into("<i", payload, 16, 1)              # fileID = 1 (externals 序号)
    struct.pack_into("<q", payload, 20, a.pid)          # pathID = 5200

    z = zipfile.ZipFile(OBB)
    env = UnityPy.load(io.BytesIO(z.read(ASB)))
    bf = list(env.files.values())[0]
    sf = list(bf.files.values())[0]
    assert not sf._enable_type_tree, "骨架必须 tt=0"
    objs = [o for o in env.objects]
    kinds = [o.type.name for o in objs]
    assert kinds.count("MonoScript") == 0, "骨架不应含 MonoScript"
    mo = [o for o in objs if o.type.name == "MonoBehaviour"][0]
    mo.set_raw_data(bytes(payload))

    t114 = [t for t in sf.types if t.class_id == 114][0]
    t114.script_id = bytes.fromhex(a.sid)
    # oth 保持骨架原值（完整 16 字节），只记录
    oth = t114.old_type_hash.hex()

    ab = [o for o in objs if o.type.name == "AssetBundle"][0].read()
    key0, info = list(ab.m_Container)[0]
    ab.m_Container = [(a.container, info)]
    ab.save()

    out = bf.save(packer="none")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_bytes(out)

    # 自检
    env2 = UnityPy.load(str(a.out))
    bf2 = list(env2.files.values())[0]
    sf2 = list(bf2.files.values())[0]
    kinds2 = sorted(o.type.name for o in env2.objects)
    mo2 = [o for o in env2.objects if o.type.name == "MonoBehaviour"][0]
    raw2 = mo2.get_raw_data()
    fid = struct.unpack_from("<i", raw2, 16)[0]
    pid = struct.unpack_from("<q", raw2, 20)[0]
    t2 = [t for t in sf2.types if t.class_id == 114][0]
    cont = [c[0] for c in [o for o in env2.objects if o.type.name == "AssetBundle"][0].read().m_Container]
    ext = [getattr(e, "path", "") for e in (sf2.externals or [])]
    chk = {
        "out": a.out, "size": len(out), "md5": hashlib.md5(out).hexdigest(),
        "crc32": __import__("zlib").crc32(out) & 0xFFFFFFFF,
        "objects": kinds2, "script": [fid, pid],
        "type114_sid": t2.script_id.hex(), "type114_oth": t2.old_type_hash.hex(),
        "container": cont, "externals": ext, "payload_len": len(raw2),
    }
    print(json.dumps(chk, ensure_ascii=False, indent=1))
    Path(str(a.out) + ".manifest.json").write_text(json.dumps(chk, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
