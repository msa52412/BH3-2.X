"""find_asset29.py — 在 OBB 的 assets/bin/Data 里按 ASCII 字面量定位某一资源所在文件。

  python find_asset29.py <obb> <needle> [max] [out.json]

用途：定位 `StreamingAsbVersion` 之类 Resources 资产所在的 SerializedFile（bin/Data 文件名被哈希化）。
只读 OBB。
"""
import json
import sys
import zipfile

NEEDLE_DEFAULT = "StreamingAsbVersion"


def main():
    obb = sys.argv[1]
    needle = (sys.argv[2] if len(sys.argv) > 2 else NEEDLE_DEFAULT).encode()
    max_hits = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    z = zipfile.ZipFile(obb)
    names = [n for n in z.namelist() if "/bin/Data/" in n]
    hits, scanned, total = [], 0, 0
    for n in names:
        try:
            d = z.read(n)
        except Exception:  # noqa: BLE001
            continue
        scanned += 1
        total += len(d)
        pos = d.find(needle)
        if pos >= 0:
            hits.append({"file": n, "size": len(d), "offset": pos,
                         "head": d[:16].hex(), "tail_ctx": d[pos - 16:pos + 64].decode("latin1", "replace")})
            if len(hits) >= max_hits:
                break
    res = {"obb": obb, "needle": needle.decode(), "scanned": scanned,
           "bytes": total, "hits": hits}
    print(json.dumps({k: res[k] for k in ("needle", "scanned", "bytes")}, ensure_ascii=False))
    for h in hits:
        print(h["file"], h["size"], "off", h["offset"], "hdr", h["head"], "|", h["tail_ctx"][:60])
    if len(sys.argv) > 4:
        with open(sys.argv[4], "w", encoding="utf-8") as fp:
            json.dump(res, fp, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
