"""sf29.py — 裸 SerializedFile v17(tt=0/1) 的字节级 读/写 地基。

  python sf29.py parse <file>
  python sf29.py rtrip <file> [out.bin]      # 读->原样回写, 与原件逐字节比对

要点(实测 OBB 官方文件):
  头部 4 个 u32 = 大端(meta_size,file_size,version,data_offset)
  endian 字节: 0 => 之后全部 **小端** ; 1 => 大端
  unity cstr | platform i32 | enable_type_tree u8 | typeCount i32
  每 type: classID i32 | isStripped u8 | scriptTypeIndex i16(存在) | [scriptID16 if sti>=0] | oldTypeHash16 |
           [nodeCount i32 + nodes 24B each]  (仅 tt=1)
  tt=1 时还有字符串缓冲: size i32 + bytes
  objectCount i32 | 每 object: pathID i64 | byteStart u32 | byteSize u32 | typeID i32
  其后(tail): scriptTypes / externals / userInformation / 其它 -> 原样保留
"""
import struct
import sys


def parse(b):
    o = {}
    o["meta"], o["size"], o["ver"], o["data_offset"] = struct.unpack_from(">IIII", b, 0)
    o["endian_byte"] = b[16]
    o["reserved"] = b[17:20]
    E = "<" if o["endian_byte"] == 0 else ">"
    o["E"] = E
    p = 20
    e = b.index(b"\x00", p)
    o["unity"] = b[p:e].decode("latin1")
    p = e + 1
    o["platform"] = struct.unpack_from(E + "i", b, p)[0]
    p += 4
    o["tt"] = b[p]
    p += 1
    nt = struct.unpack_from(E + "i", b, p)[0]
    p += 4
    types = []
    for _ in range(nt):
        t = {"class": struct.unpack_from(E + "i", b, p)[0]}
        p += 4
        t["stripped"] = b[p]
        p += 1
        t["sti"] = struct.unpack_from(E + "h", b, p)[0]
        p += 2
        t["sid"] = None
        if t["sti"] >= 0:
            t["sid"] = b[p:p + 16]
            p += 16
        t["oth"] = b[p:p + 16]
        p += 16
        t["nodes"] = []
        if o["tt"]:
            n = struct.unpack_from(E + "i", b, p)[0]
            p += 4
            for _ in range(n):
                t["nodes"].append(b[p:p + 24])
                p += 24
        types.append(t)
    o["types"] = types
    if o["tt"]:
        sy = struct.unpack_from(E + "i", b, p)[0]
        o["strbuf"] = b[p:p + 4 + sy]
        p += 4 + sy
    no = struct.unpack_from(E + "i", b, p)[0]
    p += 4
    objs = []
    for _ in range(no):
        pid = struct.unpack_from(E + "q", b, p)[0]
        start, size = struct.unpack_from(E + "II", b, p + 8)
        tid = struct.unpack_from(E + "i", b, p + 16)[0]
        p += 20
        objs.append({"pid": pid, "start": start, "size": size, "tid": tid})
    o["objects"] = objs
    o["tail"] = b[p:o["data_offset"]]          # scriptTypes/externals/userinfo 等，原样保存
    o["data"] = b[o["data_offset"]:]
    return o


def emit(o, meta_override=None):
    E = o["E"]
    out = bytearray()
    out += struct.pack(">IIII", meta_override if meta_override is not None else o["meta"],
                       o["size"], o["ver"], o["data_offset"])
    out += bytes([o["endian_byte"]]) + o["reserved"]
    out += o["unity"].encode("latin1") + b"\x00"
    out += struct.pack(E + "i", o["platform"]) + bytes([o["tt"]])
    out += struct.pack(E + "i", len(o["types"]))
    for t in o["types"]:
        out += struct.pack(E + "i", t["class"]) + bytes([t["stripped"]])
        out += struct.pack(E + "h", t["sti"])
        if t["sti"] >= 0:
            out += t["sid"]
        out += t["oth"]
        if o["tt"]:
            out += struct.pack(E + "i", len(t["nodes"]))
            for n in t["nodes"]:
                out += n
    if o["tt"]:
        out += o["strbuf"]
    out += struct.pack(E + "i", len(o["objects"]))
    for ob in o["objects"]:
        out += struct.pack(E + "qIIi", ob["pid"], ob["start"], ob["size"], ob["tid"])
    out += o["tail"]
    if len(out) > o["data_offset"]:
        raise ValueError("meta overflow: %d > %d" % (len(out), o["data_offset"]))
    out += b"\x00" * (o["data_offset"] - len(out))
    out += o["data"]
    return bytes(out)


def main():
    cmd, path = sys.argv[1], sys.argv[2]
    b = open(path, "rb").read()
    o = parse(b)
    print("hdr meta=%d size=%d ver=%d doff=0x%X endian=%s unity=%s plat=%d tt=%d"
          % (o["meta"], o["size"], o["ver"], o["data_offset"],
             "LE" if o["endian_byte"] == 0 else "BE", o["unity"], o["platform"], o["tt"]))
    print("types", [(t["class"], t["sti"], (t["sid"].hex()[:8] if t["sid"] else None),
                     t["oth"].hex()[:8], len(t["nodes"])) for t in o["types"]])
    print("objs", [(ob["pid"], hex(ob["start"]), ob["size"], ob["tid"]) for ob in o["objects"]])
    print("tail_len", len(o["tail"]), "data_len", len(o["data"]))
    if cmd == "rtrip":
        nb = emit(o)
        same = nb == b
        print("reemit equal:", same, "len", len(nb), "orig", len(b))
        if len(sys.argv) > 3:
            open(sys.argv[3], "wb").write(nb)
        if not same:
            for i in range(min(len(nb), len(b))):
                if nb[i] != b[i]:
                    print("first diff at 0x%X: %02x vs %02x" % (i, nb[i], b[i]))
                    break


if __name__ == "__main__":
    main()