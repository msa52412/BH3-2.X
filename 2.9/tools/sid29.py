"""sid29.py — 复算 Unity 5.6 的 MonoBehaviour script_id（MD4 变体搜寻）

已知样本（2.9 官方 Asb 包内 MonoScript + 同包 class=114 的 script_id）：
  BehaviorDesigner.Runtime.ExternalBehaviorTree (asm=Assembly-CSharp-firstpass.dll) -> 461f98f6902eeb7cd630a812e46c4b91
  MoleMole.StreamingAssetBundleData       (asm=Assembly-CSharp.dll)              -> c2783b51e270c21237c0a62f3e92422c
  MoleMole.MonoAnimatedHitboxDetect       (asm=Assembly-CSharp.dll)              -> 59fadca3e24b3084cf3128a2f463a669

用法:
  python sid29.py --search
  python sid29.py --calc --asm Assembly-CSharp.dll --ns MoleMole --cls PackedStringMap
"""
import argparse
import struct


# ---------------- MD4 (RFC 1320) ----------------
def _lrot(x, n):
    x &= 0xFFFFFFFF
    return ((x << n) | (x >> (32 - n))) & 0xFFFFFFFF


def md4(msg: bytes) -> bytes:
    ml = len(msg) * 8
    msg = msg + b"\x80" + b"\x00" * ((56 - (len(msg) + 1) % 64) % 64) + struct.pack("<Q", ml)
    a, b, c, d = 0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476
    for i in range(0, len(msg), 64):
        x = list(struct.unpack("<16I", msg[i:i + 64]))
        aa, bb, cc, dd = a, b, c, d
        for j in range(16):
            k = j
            s = [3, 7, 11, 19][j % 4]
            f = (b & c) | (~b & d)
            a = _lrot(a + f + x[k], s)
            a, b, c, d = d, a, b, c
        for j in range(16):
            k = (j % 4) * 4 + j // 4
            s = [3, 5, 9, 13][j % 4]
            g = (b & c) | (b & d) | (c & d)
            a = _lrot(a + g + x[k] + 0x5A827999, s)
            a, b, c, d = d, a, b, c
        order = [0, 8, 4, 12, 2, 10, 6, 14, 1, 9, 5, 13, 3, 11, 7, 15]
        for j in range(16):
            k = order[j]
            s = [3, 9, 11, 15][j % 4]
            h = b ^ c ^ d
            a = _lrot(a + h + x[k] + 0x6ED9EBA1, s)
            a, b, c, d = d, a, b, c
        a = (a + aa) & 0xFFFFFFFF
        b = (b + bb) & 0xFFFFFFFF
        c = (c + cc) & 0xFFFFFFFF
        d = (d + dd) & 0xFFFFFFFF
    return struct.pack("<4I", a, b, c, d)


SAMPLES = [
    ("Assembly-CSharp-firstpass.dll", "BehaviorDesigner.Runtime", "ExternalBehaviorTree", "461f98f6902eeb7cd630a812e46c4b91"),
    ("Assembly-CSharp.dll", "MoleMole", "StreamingAssetBundleData", "c2783b51e270c21237c0a62f3e92422c"),
    ("Assembly-CSharp.dll", "MoleMole", "MonoAnimatedHitboxDetect", "59fadca3e24b3084cf3128a2f463a669"),
]


def candidates(asm, ns, cls):
    out = {}
    S = lambda s: s.encode("utf-8")
    L = lambda s: struct.pack("<i", len(s.encode("utf-8"))) + s.encode("utf-8")
    out["asm+ns+cls"] = S(asm) + S(ns) + S(cls)
    out["cls+ns+asm"] = S(cls) + S(ns) + S(asm)
    out["ns+cls"] = S(ns) + S(cls)
    out["cls+ns"] = S(cls) + S(ns)
    out["ns.cls+asm"] = S(ns + "." + cls) + S(asm)
    out["asm+ns.cls"] = S(asm) + S(ns + "." + cls)
    out["len(asm+ns+cls)"] = L(asm) + L(ns) + L(cls)
    out["len(cls+ns+asm)"] = L(cls) + L(ns) + L(asm)
    out["asm|ns|cls"] = S(asm + "|" + ns + "|" + cls)
    out["asm/ns/cls"] = S(asm + "/" + ns + "/" + cls)
    return out


def search():
    variants = None
    for asm, ns, cls, want in SAMPLES:
        got = {k: md4(v).hex() for k, v in candidates(asm, ns, cls).items()}
        hit = {k for k, v in got.items() if v == want}
        print("sample %s.%s -> %s" % (ns, cls, want))
        for k, v in got.items():
            mark = "  <== HIT" if k in hit else ""
            print("   %-18s %s%s" % (k, v, mark))
        variants = hit if variants is None else (variants & hit)
    print("consistent variants:", variants)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--search", action="store_true")
    ap.add_argument("--calc", action="store_true")
    ap.add_argument("--asm", default="Assembly-CSharp.dll")
    ap.add_argument("--ns", default="MoleMole")
    ap.add_argument("--cls", default="PackedStringMap")
    a = ap.parse_args()
    if a.search:
        search()
    if a.calc:
        for k, v in candidates(a.asm, a.ns, a.cls).items():
            print("%-18s %s" % (k, md4(v).hex()))


if __name__ == "__main__":
    main()
