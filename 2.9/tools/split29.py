"""split29.py — 离线核对 2.9 分片的完整性（header file_size vs 分片总长）。

  python split29.py <obb> [out.json]

只读 OBB。对每个 `<base>.splitN` 组：读 split0 头部取 metadata_size/file_size，
与 sum(splitN 的 file_size) 比较。不读正文，不写设备。
"""
import collections
import json
import struct
import sys
import zipfile


def hdr(head):
    """SerializedFile v17 头前 20 字节：meta_size, file_size, version, data_offset。"""
    if len(head) < 20:
        return None
    meta, size, ver, off = struct.unpack(">IIII", head[:16])
    return {"meta": meta, "size": size, "ver": ver, "off": off}


def main():
    obb = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else None
    z = zipfile.ZipFile(obb)
    info = {i.filename: i.file_size for i in z.infolist()}

    groups = collections.defaultdict(dict)
    for n in info:
        if ".split" in n:
            base, _, idx = n.rpartition(".split")
            groups[base][idx] = n

    recs, bad = [], 0
    for base, parts in sorted(groups.items()):
        n0 = parts.get("0")
        if not n0:
            recs.append({"base": base, "err": "no split0"})
            continue
        h = hdr(z.read(n0)[:20])
        total = sum(info[p] for p in parts.values())
        r = {"base": base, "shards": len(parts), "sum": total,
             "hdr": h, "delta": (h["size"] - total) if h else None}
        if r["delta"]:
            bad += 1
        recs.append(r)

    ok = [r for r in recs if r.get("delta") == 0]
    res = {"obb": obb, "groups": len(groups), "exact": len(ok), "mismatch": bad,
           "recs": recs}
    print(json.dumps({k: res[k] for k in ("groups", "exact", "mismatch")}, ensure_ascii=False))
    for r in recs[:12]:
        print(r["base"].split("/")[-1], "shards", r.get("shards"), "sum", r.get("sum"),
              "hdr_size", (r.get("hdr") or {}).get("size"), "delta", r.get("delta"))
    if out:
        with open(out, "w", encoding="utf-8") as fp:
            json.dump(res, fp, ensure_ascii=False, indent=1)
    print("->", out)


if __name__ == "__main__":
    main()
