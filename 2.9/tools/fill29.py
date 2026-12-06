"""fill29.py — 1.9 JSON -> 2.9 序列化 payload（DataAsset 形态）

用法:
  python fill29.py --class StageReviveCostDataAsset --json <1.9.json> [--limit N] [--out payload.bin]

说明:
 · 字段顺序与类型取自 dump.cs；按 il2cpp/Unity 默认布局序列化(tt=0)
 · 支持 int / float / bool / string / int[] / List<primitive> / List<class> / 嵌套 class
 · string = int32 长度 + UTF-8 字节 + 4 字节对齐
 · 数组/List = int32 数量 + 元素(内联)
 · 输出仅字段区；MonoBehaviour 头部由 build 脚本拼接
"""
import argparse
import json
import re
import struct
from pathlib import Path

DUMP = Path(r"D:\BH3\2.9\_work\dump\dump.cs")
_CLASS_CACHE = {}
_DUMP_TEXT = []

PRIM = {"Int32": "i", "UInt32": "I", "Single": "f", "Boolean": "?", "Byte": "B",
        "Int16": "h", "UInt16": "H", "Int64": "q"}


def load_class(name):
    if name in _CLASS_CACHE:
        return _CLASS_CACHE[name]
    if not _DUMP_TEXT:
        _DUMP_TEXT.append(DUMP.read_text(encoding="utf-8", errors="replace"))
    s = _DUMP_TEXT[0]
    m = re.search(r"\npublic (?:class|struct) %s\b[^{]*\{(.*?)\n\}" % re.escape(name), s, re.S)
    if not m:
        raise SystemExit("class not found: %s" % name)
    fields = []
    for line in m.group(1).splitlines():
        t = line.strip()
        mm = re.match(r"public\s+(.+?)\s+(\w+);\s*//\s*0x([0-9A-Fa-f]+)", t)
        if mm:
            fields.append((mm.group(2), mm.group(1).strip(), int(mm.group(3), 16)))
    fields.sort(key=lambda x: x[2])
    _CLASS_CACHE[name] = fields
    return fields


def parse_type(t):
    """返回 (kind, arg)

    小宽度标量通则(2026-11-27 实测):bool / char 在 Unity 的
    MonoBehaviour(TypeTree) 序列化流里各占 4 字节,与 CLR 内存布局
    (bool 1 字节)不同。其余定长标量按自身宽度。
    """
    t = t.strip()
    if t in ("int", "float", "bool", "string", "char",
             "uint", "long", "ulong", "short", "ushort", "byte", "sbyte", "double"):
        return ("prim", t)
    if t.endswith("[]"):
        return ("arr", t[:-2])
    m = re.match(r"List<(.+)>$", t)
    if m:
        return ("list", m.group(1))
    return ("cls", t)


def pack_string(v):
    b = (v or "").encode("utf-8")
    out = struct.pack("<i", len(b)) + b
    pad = (4 - len(out) % 4) % 4
    return out + b"\x00" * pad


def pack_value(t, v, depth=0):
    if depth > 6:
        return b""
    kind, arg = parse_type(t)
    if kind == "prim":
        if arg == "int":
            return struct.pack("<i", int(v or 0))
        if arg == "char":
            # 2.9 布局实测: paramLogic 0x38 -> paramSubID 0x3C，char 占 4 字节
            if isinstance(v, str):
                v = ord(v) if v else 0
            return struct.pack("<i", int(v or 0))
        if arg == "float":
            return struct.pack("<f", float(v or 0))
        if arg == "bool":
            # 2.9 实测(StageData_Main 4 行): bool 占 4 字节(int32)。
            # 写成 1 字节会让元素长度少 3*N，多行时第 2 行起整体错位 →
            # 字符串长度读成垃圾 → strlen 野指针 → SIGSEGV(PreloadUIViews)。
            return struct.pack("<i", 1 if v else 0)
        if arg == "string":
            return pack_string(v if isinstance(v, str) else "")
        if arg == "uint":
            return struct.pack("<I", int(v or 0) & 0xFFFFFFFF)
        if arg == "long":
            return struct.pack("<q", int(v or 0))
        if arg == "ulong":
            return struct.pack("<Q", int(v or 0))
        if arg == "short":
            return struct.pack("<h", int(v or 0))
        if arg == "ushort":
            return struct.pack("<H", int(v or 0) & 0xFFFF)
        if arg == "byte":
            return struct.pack("<B", int(v or 0) & 0xFF)
        if arg == "sbyte":
            return struct.pack("<b", int(v or 0))
        if arg == "double":
            return struct.pack("<d", float(v or 0))
    if kind == "arr":
        seq = v or []
        out = struct.pack("<i", len(seq))
        for e in seq:
            out += pack_value(arg, e, depth + 1)
        return out
    if kind == "list":
        seq = v or []
        out = struct.pack("<i", len(seq))
        for e in seq:
            out += pack_value(arg, e, depth + 1)
        return out
    if kind == "cls":
        return pack_class(arg, v or {}, depth + 1)
    raise SystemExit("unsupported type: %s" % t)


def pack_class(cls, obj, depth=0):
    fields = load_class(cls)
    out = b""
    for fname, ftype, _off in fields:
        key = fname
        val = obj.get(key)
        if val is None:
            # 允许大小写/驼峰差异
            for k2 in obj:
                if k2.lower() == key.lower():
                    val = obj[k2]
                    break
        out += pack_value(ftype, val, depth)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--class", dest="cls", required=True)
    ap.add_argument("--json", required=True)
    ap.add_argument("--limit", type=int, default=2)
    ap.add_argument("--element", default="", help="元素类名(默认由 DataAsset 推导)")
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    data = json.loads(Path(a.json).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("itemList") or data.get("items") or [data]
    rows = data[: a.limit]
    payload = struct.pack("<i", len(rows))
    for r in rows:
        elem = a.element or a.cls.replace("DataAsset", "MetaData")
        payload += pack_class(elem, r)
    payload += pack_string("")
    if a.out:
        Path(a.out).write_bytes(payload)
    print(json.dumps({"cls": a.cls, "rows": len(rows), "bytes": len(payload),
                      "hex": payload[:48].hex(" "), "out": a.out}, ensure_ascii=False))


if __name__ == "__main__":
    main()
