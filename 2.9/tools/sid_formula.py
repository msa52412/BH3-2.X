"""sid_formula.py — 验证 Unity 的 type114 script_id 是否 = MD4(类名 + 命名空间 + 程序集名)

用 work/donor_class_map.json(313 个 (cls, ns, sid))做基准, 试多种拼接变体。
输出一致率最高的变体; 一致则给出 src/sid 计算函数供 build_excel29 使用。
"""
import json
import struct
from pathlib import Path

WORK = Path(__file__).resolve().parent.parent / "work"


# ---------- 纯 Python MD4 ----------
def _lrot(x, n):
    x &= 0xFFFFFFFF
    return ((x << n) | (x >> (32 - n))) & 0xFFFFFFFF


def md4(msg: bytes) -> str:
    a, b, c, d = 0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476
    ml = len(msg) * 8
    msg = msg + b"\x80"
    while len(msg) % 64 != 56:
        msg += b"\x00"
    msg += struct.pack("<Q", ml)

    def F(x, y, z): return (x & y) | (~x & z)
    def G(x, y, z): return (x & y) | (x & z) | (y & z)
    def H(x, y, z): return x ^ y ^ z

    for off in range(0, len(msg), 64):
        X = list(struct.unpack("<16I", msg[off:off + 64]))
        aa, bb, cc, dd = a, b, c, d
        # round 1
        for i in range(16):
            k = i
            s = [3, 7, 11, 19][i % 4]
            if i % 4 == 0:
                a = _lrot(a + F(b, c, d) + X[k], s)
            elif i % 4 == 1:
                d = _lrot(d + F(a, b, c) + X[k], s)
            elif i % 4 == 2:
                c = _lrot(c + F(d, a, b) + X[k], s)
            else:
                b = _lrot(b + F(c, d, a) + X[k], s)
        # round 2
        order = [0, 4, 8, 12, 1, 5, 9, 13, 2, 6, 10, 14, 3, 7, 11, 15]
        for i, k in enumerate(order):
            s = [3, 5, 9, 13][i % 4]
            if i % 4 == 0:
                a = _lrot(a + G(b, c, d) + X[k] + 0x5A827999, s)
            elif i % 4 == 1:
                d = _lrot(d + G(a, b, c) + X[k] + 0x5A827999, s)
            elif i % 4 == 2:
                c = _lrot(c + G(d, a, b) + X[k] + 0x5A827999, s)
            else:
                b = _lrot(b + G(c, d, a) + X[k] + 0x5A827999, s)
        # round 3
        order = [0, 8, 4, 12, 2, 10, 6, 14, 1, 9, 5, 13, 3, 11, 7, 15]
        for i, k in enumerate(order):
            s = [3, 9, 11, 15][i % 4]
            if i % 4 == 0:
                a = _lrot(a + H(b, c, d) + X[k] + 0x6ED9EBA1, s)
            elif i % 4 == 1:
                d = _lrot(d + H(a, b, c) + X[k] + 0x6ED9EBA1, s)
            elif i % 4 == 2:
                c = _lrot(c + H(d, a, b) + X[k] + 0x6ED9EBA1, s)
            else:
                b = _lrot(b + H(c, d, a) + X[k] + 0x6ED9EBA1, s)
        a = (a + aa) & 0xFFFFFFFF
        b = (b + bb) & 0xFFFFFFFF
        c = (c + cc) & 0xFFFFFFFF
        d = (d + dd) & 0xFFFFFFFF
    return struct.pack("<4I", a, b, c, d).hex()


VARIANTS = {
    "cls+ns+asm": lambda c, n, a: c + n + a,
    "cls+'.'+ns+.','+asm": lambda c, n, a: c + "." + n + "," + a,
    "ns+'.'+cls+','+asm": lambda c, n, a: n + "." + c + "," + a,
    "ns+'.'+cls+'|'+asm": lambda c, n, a: n + "." + c + "|" + a,
    "cls+asm+ns": lambda c, n, a: c + a + n,
    "cls+'|'+ns+'|'+asm": lambda c, n, a: c + "|" + n + "|" + a,
    "ns+'.'+cls": lambda c, n, a: n + "." + c,
    "cls": lambda c, n, a: c,
}


def main():
    m = json.loads((WORK / "donor_class_map.json").read_text(encoding="utf-8"))
    base = [(v["cls"], v["ns"], v["asm"] if "asm" in v else "Assembly-CSharp.dll", v["sid"])
            for v in m.values() if v.get("ns")]
    print("基准样本", len(base), "例:", base[0][:3])
    for name, fn in VARIANTS.items():
        hit = 0
        for c, n, a, sid in base:
            try:
                if md4(fn(c, n, a).encode()) == sid:
                    hit += 1
            except Exception:
                pass
        print("%-24s %d/%d" % (name, hit, len(base)))


if __name__ == "__main__":
    main()
