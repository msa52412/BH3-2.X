"""prefab_map29.py — 「预制 map」: 把 2.4 donor 配置表 + 3b StringMap 作为 ggm 外部资源塞进 2.9。

参考 2.4 src/s3_merge.py（往 ResourceManager.m_Container 追加 path -> (fileID,pathID)），
在 2.9 的 ggm 上做同样的事；再把新 ggm 与 donor 文件写进 OBB。

  python prefab_map29.py [--obb-src X] [--obb-dst Y]

产出: work/ggm29_prefab.bin / work/prefab29_manifest.json / 新 OBB
"""
import argparse
import hashlib
import importlib.util
import json
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(r"D:\BH3\2.9\BH2029")
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))
import sf29  # noqa: E402
import unityfs_shim  # noqa: E402

GGM = "assets/bin/Data/globalgamemanagers"
DONOR = Path(r"D:\BH3\2.4\BH2024\work\donor_excel\a25ff9690e32d40bebd236eac88fed38")
DONOR_HASH = "a25ff9690e32d40bebd236eac88fed38"
DONOR_PID_24, DONOR_PID_29 = 220, 247     # 2.4 CgDataAsset -> 2.9 CgDataAsset
BUNDLE = ROOT / "dist" / "stringmap_psm29_probe_x_0123456789abcdef0123456789abcdef.unity3d"
BUNDLE_HASH = "0123456789abcdef0123456789abcdef"
BUNDLE_PID = 5362820787553313112          # 3b SF 内的 MonoBehaviour pathID

PATCH_GGM = r"D:\BH3\2.4\_24net\patch_ggm.py"


def load_g():
    sp = importlib.util.spec_from_file_location("patch_ggm", PATCH_GGM)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


def remap_pid(data, old, new):
    """替换 SerializedFile.script_types 里的 pid (i64 LE)。"""
    tok = struct.pack("<q", old)
    rep = struct.pack("<q", new)
    n = data.count(tok)
    if n == 0:
        raise SystemExit("donor 中未找到旧 pid %d" % old)
    return data.replace(tok, rep), n


def patch_ggm(src, adds):
    G = load_g()
    info = G.parse(src)
    rm = G.find_rm(info)
    entries, cont_start, cont_end, obj_end = G.read_container(src, info, rm)
    tail = src[cont_end:obj_end]

    rt = bytes(G.emit(src, info, info["objs"], []))
    if rt != src:
        raise SystemExit("T1 往返不一致，拒绝继续")

    old_map = {}
    for p, fid, pid in entries:
        old_map[p] = (fid, pid)
    ext_names = list(info["exts"])
    merged = [[p, fid, pid] for p, (fid, pid) in old_map.items()]
    added = []
    for path, ext, pid in adds:
        if path in old_map:
            print("  [skip] ggm 已有", path)
            continue
        if ext in ext_names:
            fid = ext_names.index(ext) + 1
        else:
            ext_names.append(ext)
            fid = len(ext_names)
        merged.append([path, fid, pid])
        added.append({"path": path, "ext": ext, "fileID": fid, "pathID": pid})
    merged.sort(key=lambda e: e[0].encode("utf-8"))
    new_ext = ext_names[len(info["exts"]):]
    new_rm = G.pack_container(merged, tail)

    data = src[info["data_offset"]:]
    before, after = data[:rm["byte_start"]], data[rm["byte_start"] + rm["byte_size"]:]
    nd = bytearray(before + after)
    while len(nd) % 16:
        nd += b"\x00"
    new_rm_start = len(nd)
    nd += new_rm
    objs = []
    for o in info["objs"]:
        o = dict(o)
        if o["rec_at"] == rm["rec_at"]:
            o["byte_start"], o["byte_size"] = new_rm_start, len(new_rm)
        elif o["byte_start"] > rm["byte_start"]:
            o["byte_start"] -= rm["byte_size"]
        objs.append(o)
    out = bytearray(G.emit(src, info, objs, new_ext))
    do = struct.unpack_from(">I", out, 12)[0]
    out = bytearray(out[:do]) + nd
    struct.pack_into(">I", out, 4, len(out))

    i2 = G.parse(bytes(out)); rm2 = G.find_rm(i2)
    e2, _, _, _ = G.read_container(bytes(out), i2, rm2)
    map2 = {p: (f, id_) for p, f, id_ in e2}
    bad = {p: (v, map2.get(p)) for p, v in old_map.items() if map2.get(p) != v}
    if bad:
        raise SystemExit("T2 失败: 原条目被改动 %d 条" % len(bad))
    return bytes(out), {"added": added, "new_externals": new_ext, "entries": len(map2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--obb-src", default=r"D:\BH3\2.9\main.190.com.miHoYo.bh3rdJP.obb")
    ap.add_argument("--obb-dst", default=str(ROOT / "dist" / "main.190.bh3rdJP.prefab.obb"))
    a = ap.parse_args()

    src_ggm = Path(ROOT / "work" / "ggm29.bin").read_bytes()
    donor = bytearray(DONOR.read_bytes())
    donor, n = remap_pid(bytes(donor), DONOR_PID_24, DONOR_PID_29)
    print("donor pid 替换次数:", n)

    body = unityfs_shim.read_body(BUNDLE.read_bytes())
    o = sf29.parse(body)
    assert o["tt"] == 0 and o["objects"][-1]["pid"] == BUNDLE_PID

    new_ggm, info = patch_ggm(src_ggm, [
        ("_exceloutputasset/cgdata", DONOR_HASH, 1),
        ("_baked/stringmap", BUNDLE_HASH, BUNDLE_PID),
    ])
    (ROOT / "work" / "ggm29_prefab.bin").write_bytes(new_ggm)
    print("ggm:", len(src_ggm), "->", len(new_ggm), "added:", len(info["added"]))

    adds = {GGM: new_ggm,
            "assets/bin/Data/" + DONOR_HASH: bytes(donor),
            "assets/bin/Data/" + BUNDLE_HASH: body}
    zin = zipfile.ZipFile(a.obb_src)
    with zipfile.ZipFile(a.obb_dst, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as zout:
        for i in zin.infolist():
            d = adds.get(i.filename)
            if d is None:
                with zin.open(i) as f:
                    d = f.read()
            zi = zipfile.ZipInfo(i.filename, i.date_time)
            zi.compress_type = i.compress_type
            zi.external_attr = i.external_attr
            zout.writestr(zi, d)
        for name, d in adds.items():
            if name not in zin.namelist():
                zi = zipfile.ZipInfo(name, (2026, 11, 24, 0, 0, 0))
                zi.compress_type = zipfile.ZIP_STORED
                zout.writestr(zi, d)

    man = {"src_ggm_md5": hashlib.md5(src_ggm).hexdigest(),
           "out_ggm_md5": hashlib.md5(new_ggm).hexdigest(),
           "donor_pid_remap": [DONOR_PID_24, DONOR_PID_29, n],
           "injected": [{"path": k, "size": len(v), "md5": hashlib.md5(v).hexdigest()}
                        for k, v in adds.items()],
           "ggm_info": info, "obb": a.obb_dst,
           "obb_size": Path(a.obb_dst).stat().st_size}
    json.dump(man, open(ROOT / "work" / "prefab29_manifest.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(json.dumps({k: man[k] for k in ("src_ggm_md5", "out_ggm_md5", "obb_size")}, ensure_ascii=False))
    print("->", a.obb_dst)


if __name__ == "__main__":
    main()
