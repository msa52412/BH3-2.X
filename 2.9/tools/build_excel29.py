"""build_excel29.py — 造 `_ExcelOutputAsset/*` 表(tt=0, 包内 MonoScript, 头部四段)

  # 空表(itemList=0, assetPath="")
  python build_excel29.py --cls AvatarDataAsset --asset AvatarData --empty

  # 任意字段区(不含头部)
  python build_excel29.py --cls AvatarDataAsset --asset AvatarData --payload-file work/avatar_payload.bin

sid 来源: work/donor_meta.json(<asset> 的 114 script_id, 2.4 与 2.9 类同名 => sid 稳定)
oth 来源: 本包 MonoScript 的 16B propertiesHash(必须一致, 否则 "scripts that are not compatible")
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cls", default="AvatarDataAsset")
    ap.add_argument("--asset", default="AvatarData")
    ap.add_argument("--empty", action="store_true", help="itemList=0 + assetPath 空")
    ap.add_argument("--payload-file", default="")
    ap.add_argument("--sid", default="")
    ap.add_argument("--container", default="")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()

    msraw = WORK / ("ms_%s.bin" % a.cls)
    if not msraw.exists():
        raise SystemExit("缺 %s, 先跑 tools/ggm_ms29.py %s" % (msraw, a.cls))
    msb = msraw.read_bytes()
    n = struct.unpack_from("<i", msb, 0)[0]
    off = (4 + n + 3) // 4 * 4 + 4
    oth = msb[off:off + 16]

    sid = a.sid
    if not sid:
        # sid = MD4(className + namespace + assemblyName) —— 313/313 基准已验(见 tools/sid_formula.py)
        import sys as _s
        _s.path.insert(0, str(Path(__file__).resolve().parent))
        from sid_formula import md4 as _md4
        ns = "MoleMole"
        asm = "Assembly-CSharp.dll"
        sid = _md4((a.cls + ns + asm).encode())
        dm_path = WORK / "donor_meta.json"
        dm = json.loads(dm_path.read_text(encoding="utf-8")) if dm_path.exists() else {}
        if a.asset in dm and dm[a.asset]["sid"] != sid:
            print("[warn] donor sid != 计算 sid: %s vs %s" % (dm[a.asset]["sid"], sid))

    if a.payload_file:
        body = Path(a.payload_file).read_bytes()
    elif a.empty:
        body = struct.pack("<ii", 0, 0)     # itemList count=0 ; assetPath len=0
    else:
        raise SystemExit("需要 --empty 或 --payload-file")

    z = zipfile.ZipFile(OBB)
    env = UnityPy.load(io.BytesIO(z.read(SKELETON)))
    bf = list(env.files.values())[0]
    sf = list(bf.files.values())[0]
    ms = [o for o in env.objects if o.type.name == "MonoScript"][0]
    ms_pid = ms.path_id
    ms.set_raw_data(msb)
    t114 = [t for t in sf.types if t.class_id == 114][0]
    t114.script_id = bytes.fromhex(sid)
    t114.old_type_hash = oth
    print("[t114] sid =", sid, "\n[t114] oth =", oth.hex())

    mb = [o for o in env.objects if o.type.name == "MonoBehaviour"][0]
    hdr = (b"\x00" * 12 + struct.pack("<i", 1) + struct.pack("<i", 0) +
           struct.pack("<q", ms_pid) + enc_str(a.asset))
    pl = hdr + body
    mb.set_raw_data(pl)

    cab = "CAB-" + hashlib.md5(("excel29:" + a.asset).encode()).hexdigest()[:32]
    cabguard29.ensure_unique(cab, "excel_" + a.asset)
    sf.name = cab
    bf.files = {cab: sf}

    ab = [o for o in env.objects if o.type.name == "AssetBundle"][0].read()
    name = "%s_%s.unity3d" % (a.asset.lower(), hashlib.md5(pl).hexdigest()[:8])
    ab.m_Name = name
    ab.m_AssetBundleName = "excel29"
    info = list(ab.m_Container)[0][1]
    keys = a.container.split(",") if a.container else ["_ExcelOutputAsset/" + a.asset]
    out_keys = []
    for k in keys:
        for cand in (k, k.lower(), "assets/" + k.lower()):
            if cand not in out_keys:
                out_keys.append(cand)
    ab.m_Container = [(k, info) for k in out_keys]
    ab.save()

    out_bytes = bf.save(packer="none")
    outp = Path(a.out) / name
    outp.write_bytes(out_bytes)

    env2 = UnityPy.load(str(outp))
    mb2 = [o for o in env2.objects if o.type.name == "MonoBehaviour"][0]
    rb = mb2.get_raw_data()
    chk = {"file": str(outp), "size": len(out_bytes),
           "crc32": "%08X" % (__import__("zlib").crc32(out_bytes) & 0xFFFFFFFF),
           "cls": a.cls, "asset": a.asset, "raw_len": len(rb), "raw_ok": rb == pl,
           "sid": sid, "oth": oth.hex(), "cab": cab,
           "containers": [c[0] for c in [o for o in env2.objects if o.type.name == "AssetBundle"][0].read().m_Container]}
    o = sf29.parse(unityfs_shim.read_body(out_bytes))
    chk["sf"] = {"tt": o["tt"], "objs": [(x["pid"], x["start"], x["size"]) for x in o["objects"]],
                 "align4": all(x["start"] % 4 == 0 for x in o["objects"])}
    cabguard29.record("excel_" + a.asset, cab, "ok", "build_excel29 %s" % a.cls)
    print(json.dumps(chk, ensure_ascii=False, indent=1))
    if not chk["raw_ok"]:
        raise SystemExit("自检失败")


if __name__ == "__main__":
    main()
