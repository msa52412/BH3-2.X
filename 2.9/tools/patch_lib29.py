"""patch_lib29.py — R1-B: SetupBakedDataRead 的 4 处 jz 目标改到正常收尾

依据（ROUTE29.ir / rules/patch_sites_29.json）：
  0x2863466 jz -> 0x28638A7   改 -> 0x286389F   (sizeof +6, 0F 84 rel32)
  0x2863482 jz -> 0x28638A7   改 -> 0x286389F
  0x28635E8 jz -> 0x28638A7   改 -> 0x286389F
  0x2863892 jz -> 0x28638A7   改 -> 0x286389F   (short jz, 74 rel8)

用法: python patch_lib29.py [--src ...] [--out ...]
"""
import argparse
import hashlib
from pathlib import Path

SRC = Path(r"D:\BH3\2.9\_work\ida\il2cpp\libil2cpp_x86.so")
OUT = Path(r"D:\BH3\2.9\BH2029\work\lib_patched\libil2cpp_x86.so")

# (address, 原始字节 hex, 目标地址)
SITES = [
    (0x2863466, "0f843b040000", 0x286389F),
    (0x2863482, "0f841f040000", 0x286389F),
    (0x28635E8, "0f84b9020000", 0x286389F),
    (0x2863892, "74138b46188b", 0x286389F),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(SRC))
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    src, out = Path(a.src), Path(a.out)
    b = bytearray(src.read_bytes())
    print("src", src, len(b), hashlib.md5(bytes(b)).hexdigest())

    for ea, exp, target in SITES:
        n = len(exp) // 2
        got = bytes(b[ea:ea + n]).hex()
        if got != exp:
            raise SystemExit("前像不符 @%#x: %s != %s" % (ea, got, exp))
        if got.startswith("0f84"):
            rel = target - (ea + 6)
            new = b"\x0f\x84" + rel.to_bytes(4, "little", signed=True)
            b[ea:ea + 6] = new
        elif got.startswith("74"):
            rel = target - (ea + 2)
            if not -128 <= rel <= 127:
                raise SystemExit("short jmp 超范围 @%#x" % ea)
            new = b"\x74" + int(rel).to_bytes(1, "little", signed=True)
            b[ea:ea + 2] = new
        else:
            raise SystemExit("未知指令 @%#x" % ea)
        print("patch %#x: %s -> %s (target %#x)" % (ea, got, new.hex(), target))

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(bytes(b))
    chk = bytearray(src.read_bytes())
    # 后像自检：只有这 4 处不同
    diff = [i for i in range(len(chk)) if chk[i] != b[i]]
    allowed = set()
    for ea, exp, _ in SITES:
        ln = 6 if exp.startswith("0f84") else 2
        allowed.update(range(ea, ea + ln))
    bad = [i for i in diff if i not in allowed]
    print("diff bytes", len(diff), "outside_sites", len(bad))
    print("out", out, out.stat().st_size, hashlib.md5(out.read_bytes()).hexdigest())
    if bad:
        raise SystemExit("补丁越界")


if __name__ == "__main__":
    main()
