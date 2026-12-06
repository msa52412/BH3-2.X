"""sf29_parse.py — 裸 SerializedFile(v17, tt=0) 的字节级解析/回写探针。

  python sf29_parse.py <file> [--reemit out.bin]

目的：为 form1（enable_type_tree=0）写入器做地基——先把官方文件的 header/types/objects
按字节读清，再原样回写并与原文件逐字节比对。目标：round-trip 完全一致。
只读输入；--reemit 才写文件。
"""
import struct
import sys


def u32(b, p):
    return struct.unpack_from(">I", b, p)[0]


def cstr(b, p):
    e = b.index(b"\x00", p)
    return b[p:e].decode("latin1"), e + 1


def parse(b):
    o = {}
    o["meta_size"], o["file_size"], o["version"], o["data_offset"] = struct.unpack_from(">IIII", b, 0)
    o["endian"] = b[16]
    p = 20
    o["unity"], p = cstr(b, p)
    o["platform"] = struct.unpack_from(">i", b, p)[0]
    p += 4
    o["tt"] = b[p]
    p += 1
    n_types = struct.unpack_from(">i", b, p)[0]
    p += 4
    types = []
    for _ in range(n_types):
        t = {}
        t["class"] = struct.unpack_from(">i", b, p)[0]
        p += 4
        t["stripped"] = b[p]
        p += 1
        t["sti"] = -1
        if t["class"] == 114:
            t["sti"] = struct.unpack_from(">h", b, p)[0]
            p += 2
        t["sid"] = None
        if t["sti"] >= 0:
            t["sid"] = b[p:p + 16].hex()
            p += 16
        t["oth"] = b[p:p + 16].hex()
        p += 16
        t["nodes"] = []
        if o["tt"]:
            n = struct.unpack_from(">i", b, p)[0]
            p += 4
            for _ in range(n):
                ver, lvl, fl = struct.unpack_from(">HBB", b, p)
                toff, noff, bs, idx, mf = struct.unpack_from(">IIiii", b, p + 4)
                p += 24
                t["nodes"].append((ver, lvl, fl, toff, noff, bs, idx, mf))
        types.append(t)
    o["types"] = types
    if o["tt"]:
        # 字符串缓冲
        sy = struct.unpack_from(">i", b, p)[0]
        o["strbuf"] = b[p:p + 4 + sy]
        p += 4 + sy
    n_obj = struct.unpack_from(">i", b, p)[0]
    p += 4
    objs = []
    for _ in range(n_obj):
        pid = struct.unpack_from(">q", b, p)[0]
        start, size, tid = struct.unpack_from(">III", b, p + 8)[0], struct.unpack_from(">I", b, p + 12)[0], struct.unpack_from(">i", b, p + 16)[0]
        p += 20
        objs.append({"pid": pid, "start": start, "size": size, "tid": tid})
    o["objects"] = objs
    o["objects_hdr_end"] = p
    return o


def main():
    path = sys.argv[1]
    b = open(path, "rb").read()
    o = parse(b)
    print("file", path, len(b))
    print("hdr meta=%d size=%d ver=%d data_off=0x%X endian=%d unity=%s plat=%d tt=%d"
          % (o["meta_size"], o["file_size"], o["version"], o["data_offset"], o["endian"],
             o["unity"], o["platform"], o["tt"]))
    print("types", len(o["types"]), [(t["class"], t["sti"], (t["sid"] or "")[:8], t["oth"][:8]) for t in o["types"]])
    print("objs", len(o["objects"]), "hdr_end=0x%X" % o["objects_hdr_end"])
    for ob in o["objects"][:6]:
        print("  pid=%d start=0x%X size=%d tid=%d" % (ob["pid"], ob["start"], ob["size"], ob["tid"]))
    # 对齐判定
    if len(o["objects"]) > 1:
        gaps = [o["objects"][i + 1]["start"] - (o["objects"][i]["start"] + o["objects"][i]["size"])
                for i in range(len(o["objects"]) - 1)]
        print("gaps between objects:", gaps[:10])
        align = [ob["start"] % 8 for ob in o["objects"][:10]]
        print("start%8:", align, " start%4:", [ob["start"] % 4 for ob in o["objects"][:10]])


if __name__ == "__main__":
    main()
