"""build_psm29.py — 3b 打样: form1(enable_type_tree=0) 的 PackedStringMap bundle（离线）。

  python build_psm29.py [--strings A,B] [--hash 0xBEEF] [--out DIR]

路线 v3.2 §14 要求:
  - 自写/自控 emit, 不靠 UnityPy 的 typetree 序列化
  - 重读 + 独立校验(自家解析器)
  - 对齐补位
  - 版本行与 bundle 配套(crc=0, size/hash 对得上)

做法: 取 2.9 官方 asbresversion bundle 作骨架(它本身就是 tt=0 + 内含 MonoScript),
      改写 MonoScript 类名 -> PackedStringMap, 换掉 MonoBehaviour 的 raw payload,
      改写 AssetBundle 清单, 再用 BundleFile.save(packer="none") 落盘, 最后用独立解析器复核。
只读 OBB；输出到 BH2029/dist/。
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
TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import sf29  # noqa: E402


def enc_vector_string(items):
    """vector<string>: i32 count + (i32 len + utf8 + pad4) * """
    out = bytearray(struct.pack("<i", len(items)))
    for s in items:
        b = s.encode("utf-8")
        out += struct.pack("<i", len(b)) + b
        pad = (4 - len(b) % 4) % 4
        out += b"\x00" * pad
    return bytes(out)


def payload(strings, packed_hash):
    return enc_vector_string(strings) + struct.pack("<i", packed_hash)


def decode_payload(b):
    """独立解码器（不借 UnityPy），用于自检。"""
    n = struct.unpack_from("<i", b, 0)[0]
    p = 4
    items = []
    for _ in range(n):
        ln = struct.unpack_from("<i", b, p)[0]
        p += 4
        items.append(b[p:p + ln].decode("utf-8"))
        p += ln + ((4 - ln % 4) % 4)
    h = struct.unpack_from("<i", b, p)[0]
    return items, h, p + 4


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strings", default="PSM29_PROBE_A,PSM29_PROBE_B")
    ap.add_argument("--hash", default="0xBEEF")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--name", default="stringmap_psm29_probe_x_0123456789abcdef0123456789abcdef.unity3d")
    ap.add_argument("--sid", default="eba9d235")   # 来自 2.4 构建的 PackedStringMap（未证 2.9 同值）
    ap.add_argument("--oth", default="c453156b")
    ap.add_argument("--ns", default="MoleMole.Bake")
    ap.add_argument("--container", default="Assets/AsbRes/_Baked/StringMap")
    ap.add_argument("--payload-file", default="")
    ap.add_argument("--ms-hash", default="", help="MonoScript 16 字节 properties hash(十六进制)")
    ap.add_argument("--ms-raw", default="", help="用给定 105 字节直接替换 MonoScript payload(权威拷贝)")
    a = ap.parse_args()
    strings = [s for s in a.strings.split(",") if s]
    phash = int(a.hash, 0)

    z = zipfile.ZipFile(OBB)
    raw = z.read(SKELETON)
    env = UnityPy.load(io.BytesIO(raw))
    bf = list(env.files.values())[0]
    sf = list(bf.files.values())[0]
    assert not sf._enable_type_tree, "骨架必须是 tt=0"

    # 1) MonoScript 改类名
    ms = [o for o in env.objects if o.type.name == "MonoScript"][0]
    if a.ms_raw:
        ms.set_raw_data(Path(a.ms_raw).read_bytes())
    m = ms.read()
    old_cls = m.m_ClassName
    m.m_Name = "PackedStringMap"
    m.m_ClassName = "PackedStringMap"
    m.m_AssemblyName = "Assembly-CSharp.dll"
    m.m_Namespace = a.ns
    if not a.ms_raw:
        m.save()
    if a.ms_hash and not a.ms_raw:
        raw = bytearray(ms.get_raw_data())
        assert len(raw) >= 40, "MonoScript 太短"
        raw[24:40] = bytes.fromhex(a.ms_hash)
        ms.set_raw_data(bytes(raw))

    # 2) 114 类型: 脚本 id/旧哈希 -> PackedStringMap(2.4 值, 作为"待验假设"固定下来)
    t114 = [t for t in sf.types if t.class_id == 114][0]
    t114.script_id = bytes.fromhex((a.sid + "0" * 32)[:32])
    t114.old_type_hash = bytes.fromhex((a.oth + "0" * 32)[:32])
    # 3) 换 114 对象 payload
    mb = [o for o in env.objects if o.type.name == "MonoBehaviour"][0]
    # 关键: m_Script 必须指向**包内** MonoScript(fileID=0, pathID=该对象 pid)
    try:
        mb_tree = mb.read_typetree()
        mb_tree["m_Script"] = {"m_FileID": 0, "m_PathID": ms.path_id}
        mb.save_typetree(mb_tree)
    except Exception as _e:
        print("warn m_Script fix:", _e)
    if a.payload_file:
        pl = Path(a.payload_file).read_bytes()
    else:
        pl = payload(strings, phash)
    mb.set_raw_data(pl)

    # 4) 清单改写
    ab = [o for o in env.objects if o.type.name == "AssetBundle"][0].read()
    name = a.name
    ab.m_Name = name
    ab.m_AssetBundleName = "stringmap_psm29"
    cont = list(ab.m_Container)
    key_old, info = cont[0]
    _keys = [x for x in a.container.split(",") if x]
    for _k in list(_keys):
        _lk = _k.lower()
        if _lk not in _keys: _keys.append(_lk)
        if not _lk.startswith("assets/"):
            _ak = "assets/" + _lk
            if _ak not in _keys: _keys.append(_ak)
    ab.m_Container = [(_k, info) for _k in _keys]
    ab.save()

    out_bytes = bf.save(packer="none")
    OUT.mkdir(parents=True, exist_ok=True)
    outp = Path(a.out) / name
    outp.write_bytes(out_bytes)

    # ---- 自检 ----
    chk = {"file": str(outp), "size": len(out_bytes),
           "md5": hashlib.md5(out_bytes).hexdigest(),
           "crc32": __import__("zlib").crc32(out_bytes) & 0xFFFFFFFF,
           "strings": strings, "packedHash": phash, "monoscript_class": old_cls}
    # 重读
    env2 = UnityPy.load(str(outp))
    bf2 = list(env2.files.values())[0]
    sf2 = list(bf2.files.values())[0]
    chk["reload_tt"] = bool(sf2._enable_type_tree)
    chk["reload_name"] = sf2.name
    ms2 = [o for o in env2.objects if o.type.name == "MonoScript"][0].read()
    chk["reload_class"] = ms2.m_ClassName
    mb2 = [o for o in env2.objects if o.type.name == "MonoBehaviour"][0]
    rb = mb2.get_raw_data()
    if a.payload_file:
        chk["independent_decode"] = {"mode": "payload-file", "raw_len": len(rb), "match_file": rb == pl}
        chk["decode_ok"] = (rb == pl)
    else:
        items, h, used = decode_payload(rb)
        chk["independent_decode"] = {"strings": items, "packedHash": h, "bytes_used": used, "raw_len": len(rb)}
        chk["decode_ok"] = (items == strings and h == phash and used == len(rb))
    # SF 层复核: 从 bundle 解出 body 用自家解析器
    from unityfs_shim import read_body  # 见下
    body = read_body(out_bytes)
    o = sf29.parse(body)
    chk["sf"] = {"tt": o["tt"], "endian": o["endian_byte"], "types": [(t["class"], t["sti"]) for t in o["types"]],
                 "objs": [(x["pid"], x["start"], x["size"]) for x in o["objects"]],
                 "start_align4": all(x["start"] % 4 == 0 for x in o["objects"]),
                 "data_offset": o["data_offset"], "file_size": o["size"], "len": len(body)}
    chk["sf_ok"] = (o["tt"] == 0 and o["size"] == len(body) and
                    all(x["start"] % 4 == 0 for x in o["objects"]))
    # 版本行
    line = "%s,%d,0,HD" % (name, len(out_bytes))
    chk["version_line"] = line
    print(json.dumps(chk, ensure_ascii=False, indent=1))
    (Path(a.out) / "psm29_manifest.json").write_text(json.dumps(chk, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
