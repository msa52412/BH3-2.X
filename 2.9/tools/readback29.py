# -*- coding: utf-8 -*-
"""readback29.py — 回读 build_excel29 产出的表：行数 / 主键顺序 / 是否升序

用法:
  python readback29.py --bundle dist/stigmatadata_xxx.unity3d --element StigmataMetaData --asset StigmataData
  python readback29.py --scan        # 扫 all_items.json 里全部非空 bundle
"""
import argparse
import json
import re
import struct
import sys
from pathlib import Path

import UnityPy

TOOLS = Path(__file__).resolve().parent
BH = TOOLS.parent
WORK = BH / "work"
DIST = BH / "dist"
DUMP = Path(r"D:\BH3\2.9\_work\dump\dump.cs")

PRIM = {"int": 4, "uint": 4, "float": 4, "bool": 4, "char": 4,
        "long": 8, "ulong": 8, "short": 2, "ushort": 2, "byte": 1, "sbyte": 1, "double": 8}

_cache = {}


def load_class(name):
    if name in _cache:
        return _cache[name]
    s = DUMP.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"\npublic (?:class|struct) %s\b[^{]*\{(.*?)\n\}" % re.escape(name), s, re.S)
    if not m:
        raise RuntimeError("class not found: %s" % name)
    fields = []
    for line in m.group(1).splitlines():
        mm = re.match(r"public\s+(.+?)\s+(\w+);\s*//\s*0x([0-9A-Fa-f]+)", line.strip())
        if mm:
            fields.append((mm.group(2), mm.group(1).strip(), int(mm.group(3), 16)))
    fields.sort(key=lambda x: x[2])
    _cache[name] = fields
    return fields


def ptype(t):
    t = t.strip()
    if t in PRIM or t == "string":
        return ("prim", t)
    if t.endswith("[]"):
        return ("arr", t[:-2])
    m = re.match(r"List<(.+)>$", t)
    if m:
        return ("list", m.group(1))
    return ("cls", t)


class Reader:
    def __init__(self, buf):
        self.b = buf
        self.i = 0

    def int32(self):
        v = struct.unpack_from("<i", self.b, self.i)[0]
        self.i += 4
        return v

    def value(self, t, depth=0):
        kind, arg = ptype(t)
        if kind == "prim":
            if arg == "string":
                n = self.int32()
                s = self.b[self.i:self.i + n].decode("utf-8", "replace")
                self.i += (n + 3) // 4 * 4
                return s
            fmt = {"int": "<i", "uint": "<I", "float": "<f", "bool": "<i", "char": "<i",
                   "long": "<q", "ulong": "<Q", "short": "<h", "ushort": "<H",
                   "byte": "<B", "sbyte": "<b", "double": "<d"}[arg]
            v = struct.unpack_from(fmt, self.b, self.i)[0]
            self.i += PRIM[arg]
            return v
        if kind in ("arr", "list"):
            n = self.int32()
            return [self.value(arg, depth + 1) for _ in range(n)]
        return self.cls(arg, depth + 1)

    def cls(self, name, depth=0):
        if depth > 6:
            return {}
        out = {}
        for fname, ftype, _o in load_class(name):
            out[fname] = self.value(ftype, depth)
        return out


def read_bundle(path, element, asset):
    env = UnityPy.load(str(path))
    mb = [o for o in env.objects if o.type.name == "MonoBehaviour"][0]
    raw = mb.get_raw_data()
    r = Reader(raw)
    assert r.b[:12] == b"\x00" * 12, "header 12B 非零"
    r.i = 12
    r.int32()
    r.int32()
    pid = struct.unpack_from("<q", raw, 20)[0]
    r.i = 28
    r.value("string")  # assetPath
    cnt = r.int32()
    rows = [r.cls(element) for _ in range(cnt)]
    return rows


def check(rows, key):
    ks = [r[key] for r in rows]
    bad = [(i, ks[i], ks[i + 1]) for i in range(len(ks) - 1) if ks[i] > ks[i + 1]]
    return ks, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bundle")
    ap.add_argument("--element")
    ap.add_argument("--asset")
    ap.add_argument("--scan", action="store_true")
    a = ap.parse_args()

    items = json.loads((WORK / "all_items.json").read_text(encoding="utf-8"))
    targets = items if a.scan else [x for x in items if x.get("asset") == a.asset]
    print("目标条目 %d" % len(targets))
    for it in targets:
        f = DIST / it["file"]
        if not f.exists():
            print("缺文件", it["file"])
            continue
        cls = it.get("cls", "")
        elem = a.element or (cls.replace("DataAsset", "MetaData") if "DataAsset" in cls
                             else (cls[:-5] + "MetaData" if cls.endswith("Asset") else cls + "MetaData"))
        try:
            rows = read_bundle(f, elem, it["asset"])
        except (Exception, SystemExit) as e:
            print("[skip] %-28s %s: %s" % (it["asset"], f.name, e))
            continue
        if not rows:
            print("%-30s 空表" % it["asset"])
            continue
        key = "ID" if "ID" in rows[0] else ("name" if "name" in rows[0] else None)
        if key is None:
            print("%-30s 行 %4d 无 ID/name 键，首行键 %s" % (it["asset"], len(rows), list(rows[0])[:5]))
            continue
        ks, bad = check(rows, key)
        flag = "OK" if not bad else "逆序 %d 处 %s" % (len(bad), bad[:3])
        print("%-30s 行 %4d 键 %-4s %s %s..%s" % (it["asset"], len(rows), key,
                                                  flag, ks[0], ks[-1]))


if __name__ == "__main__":
    main()
