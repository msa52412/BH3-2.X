"""build_baked29.py — 造 2.9 的 `_Baked/*` 容器资产(tt=0, 包内 MonoScript, 头部四段)

  # 索引型(PackedIndexConfigContainer): offsets=[] packedBytes=[] packedHash=0
  python build_baked29.py --cls PackedIndexConfigContainer --asset BakedConfigEntityAttackEffect

  # 配置型(PackedConfigContainer): indices=[] overrideIndices=[] packedBytes=[] packedHash=0
  python build_baked29.py --cls PackedConfigContainer --asset BakedPropData

骨架 = 官方 asbresversion bundle(与 build_psm29 同源, 已在 2.9 实测可用)。
MonoScript 用 ggm 的权威原始载荷(tools/ggm_ms29.py 产出 work/ms_<cls>.bin)。
payload = [12B m_GameObject][4B m_Enabled][12B m_Script(0,包内ms pid)][m_Name][字段...]
"""
import argparse
import hashlib
import io
import json
import struct
import sys
import zipfile
from pathlib import Path

import UnityPy

OBB = Path(r"D:\BH3\2.9\main.190.com.miHoYo.bh3rdJP.obb")
SKELETON = "assets/Asb/android/asbresversion_089e2e305735fee76638f9eb10f84253.unity3d"
OUT = Path(r"D:\BH3\2.9\BH2029\dist")
WORK = Path(__file__).resolve().parent.parent / "work"
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sf29  # noqa: E402
import unityfs_shim  # noqa: E402
import cabguard29  # noqa: E402


def enc_str(s):
    b = s.encode("utf-8")
    out = struct.pack("<i", len(b)) + b
    return out + b"\x00" * ((4 - len(out) % 4) % 4)


def lower_variants(keys):
    out = list(keys)
    for k in keys:
        lk = k.lower()
        if lk not in out:
            out.append(lk)
        if not lk.startswith("assets/"):
            ak = "assets/" + lk
            if ak not in out:
                out.append(ak)
    return out


def fields_for(cls):
    if cls == "PackedIndexConfigContainer":
        return struct.pack("<iii", 0, 0, 0)          # offsets / packedBytes / packedHash
    if cls == "PackedConfigContainer":
        return struct.pack("<iiii", 0, 0, 0, 0)      # indices / overrideIndices / packedBytes / packedHash
    raise SystemExit("未知类: " + cls)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cls", default="PackedIndexConfigContainer")
    ap.add_argument("--asset", default="BakedConfigEntityAttackEffect")
    ap.add_argument("--payload-file", default="", help="覆盖字段区(不含头部)")
    ap.add_argument("--container", default="", help="逗号分隔;默认 Assets/AsbRes/_Baked/<asset>,_Baked/<asset>")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()

    msraw = WORK / ("ms_%s.bin" % a.cls)
    if not msraw.exists():
        raise SystemExit("缺少 %s，先跑 tools/ggm_ms29.py %s" % (msraw, a.cls))

    z = zipfile.ZipFile(OBB)
    raw = z.read(SKELETON)
    env = UnityPy.load(io.BytesIO(raw))
    bf = list(env.files.values())[0]
    sf = list(bf.files.values())[0]
    assert not sf._enable_type_tree

    ms = [o for o in env.objects if o.type.name == "MonoScript"][0]
    ms_pid = ms.path_id
    ms.set_raw_data(msraw.read_bytes())
    mb = [o for o in env.objects if o.type.name == "MonoBehaviour"][0]
    # 包内 type114 引用包内 MonoScript
    t114 = [t for t in sf.types if t.class_id == 114][0]
    # type114 的 old_type_hash 必须等于本包 MonoScript 的 16 字节 propertiesHash,
    # 否则 Unity 报 "references scripts that are not compatible"(实测 17:18)
    msb = msraw.read_bytes()
    import struct as _st
    _n = _st.unpack_from("<i", msb, 0)[0]
    _off = (4 + _n + 3) // 4 * 4 + 4
    _hash = msb[_off:_off + 16]
    # sid = 该类在 SerializedFile 里的 script_id(与类名绑定, 跨版本一致);
    # 实测来源: 2.4 donor_baked 的 114 记录 / 已跑通的 stringmap_v13
    SID = {
        "PackedStringMap": "95b6cf3a95b01d4827dbb10a2d35d775",
        "PackedIndexConfigContainer": "b37d2a749640aa970c423f40061ae3ed",
        "PackedConfigContainer": "78cd8da94c1d8a56a51b7391fed6ee94",
    }
    if a.cls not in SID:
        raise SystemExit("缺 sid 表项: " + a.cls)
    t114.script_id = bytes.fromhex(SID[a.cls])
    t114.old_type_hash = _hash
    print("[t114] oth =", _hash.hex())

    if a.payload_file:
        body = Path(a.payload_file).read_bytes()
    else:
        body = fields_for(a.cls)
    hdr = (b"\x00" * 12 + struct.pack("<i", 1) + struct.pack("<i", 0) +
           struct.pack("<q", ms_pid) + enc_str(a.asset))
    pl = hdr + body
    mb.set_raw_data(pl)

    ab = [o for o in env.objects if o.type.name == "AssetBundle"][0].read()
    name = "%s_%s.unity3d" % (a.asset.lower(), hashlib.md5(pl).hexdigest()[:8])
    ab.m_Name = name
    ab.m_AssetBundleName = "baked29"
    info = list(ab.m_Container)[0][1]
    keys = a.container.split(",") if a.container else [
        "Assets/AsbRes/_Baked/" + a.asset, "_Baked/" + a.asset]
    ab.m_Container = [(k, info) for k in lower_variants([x for x in keys if x])]
    ab.save()

    # K3: CAB 名必须唯一(骨架遗留 CAB-01cbe2... 会与 stringmap/DataVersion 冲突)
    cab = "CAB-" + hashlib.md5(("baked29:" + a.asset).encode()).hexdigest()[:32]
    cabguard29.ensure_unique(cab, "baked_" + a.asset)   # K3/K109 断言(此处应在)
    sf.name = cab
    bf.files = {cab: sf}

    out_bytes = bf.save(packer="none")
    outp = Path(a.out) / name
    outp.write_bytes(out_bytes)

    # 自检: 重读 + 头部/字段核对 + sf29
    env2 = UnityPy.load(str(outp))
    mb2 = [o for o in env2.objects if o.type.name == "MonoBehaviour"][0]
    rb = mb2.get_raw_data()
    chk = {
        "file": str(outp), "size": len(out_bytes),
        "crc32": "%08X" % (__import__("zlib").crc32(out_bytes) & 0xFFFFFFFF),
        "cls": a.cls, "asset": a.asset,
        "raw_len": len(rb), "payload_len": len(pl),
        "raw_ok": rb == pl,
        "ms_pid": ms_pid,
        "ms_name": [o for o in env2.objects if o.type.name == "MonoScript"][0].read().m_ClassName,
        "containers": [c[0] for c in [o for o in env2.objects if o.type.name == "AssetBundle"][0].read().m_Container],
    }
    o = sf29.parse(unityfs_shim.read_body(out_bytes))
    chk["sf"] = {"tt": o["tt"], "size_ok": o["size"] == len(o["body"]) if "body" in o else None,
                 "objs": [(x["pid"], x["start"], x["size"]) for x in o["objects"]],
                 "start_align4": all(x["start"] % 4 == 0 for x in o["objects"])}
    cabguard29.record("baked_" + a.asset, cab, "ok", "build_baked29 %s" % a.cls)
    print(json.dumps(chk, ensure_ascii=False, indent=1))
    if not chk["raw_ok"]:
        raise SystemExit("自检失败: raw 不一致")


if __name__ == "__main__":
    main()
