"""BakedWeaponData 行校验器（镜像 2.9 ConfigWeaponFormatter 读取语义）。

用法:
  python tools/check_baked_rows.py --payload work/B2/bakedweapon_r54_payload.bin
  python tools/check_baked_rows.py --payload ... --acct server29/users/10001.json

判据:
  1) 1460 行全部 10 位读完且无残留；嵌套条目按 2.9 类型校验（string 位不允许 int）。
  2) 行内 WeaponID == 偏移表 id。
  3) OwnerRole ∈ 1..8，且 Attach key == ROLE2KEY[OwnerRole]。
  4) 可选 --acct：weapon_list 的每个 id 都在 baked 键集合内。
退出码非 0 即失败，并打印前若干条明细。
"""
import argparse, json, struct, sys
sys.stdout.reconfigure(encoding="utf-8")

ROLE2KEY = {1: 4, 2: 5, 3: 1, 4: 3, 5: 2, 6: 5, 7: 8, 8: 7}
PAYLOAD_ARITY = {1: ("s", "b"), 2: ("s",), 3: ("s", "s", "s", "s"),
                 4: ("s",), 5: ("s",), 6: (), 7: ("s",), 8: ("s",)}
ENTRY_SCHEMA = {3: 5, 4: 2, 5: 2, 6: 2}  # 字段号 -> 每个条目 string 数


class Bad(Exception):
    pass


def _need(b, i, k=1):
    if i + k > len(b):
        raise Bad(("oob", i))


def hdr(b, i):
    _need(b, i)
    t = b[i]
    if 0x90 <= t <= 0x9f:
        return t & 0xF, i + 1
    if t == 0xDC:
        _need(b, i, 3)
        return struct.unpack_from(">H", b, i + 1)[0], i + 3
    if t == 0xDD:
        _need(b, i, 5)
        return struct.unpack_from(">I", b, i + 1)[0], i + 5
    raise Bad(("hdrtag", i, t))


def numv(b, i):
    _need(b, i)
    t = b[i]
    if t <= 0x7F:
        return t, i + 1
    if t >= 0xE0:
        return t - 256, i + 1
    ln = {0xCC: 1, 0xD0: 1, 0xCD: 2, 0xD1: 2, 0xCE: 4, 0xD2: 4, 0xCF: 8, 0xD3: 8}.get(t)
    if ln is None:
        raise Bad(("numtag", i, t))
    _need(b, i, 1 + ln)
    signed = t in (0xD0, 0xD1, 0xD2, 0xD3)
    return int.from_bytes(b[i + 1:i + 1 + ln], "big", signed=signed), i + 1 + ln


def string(b, i):
    _need(b, i)
    t = b[i]
    if t == 0xC0:
        return i + 1
    if 0xA0 <= t <= 0xBF:
        n = t & 0x1F
        _need(b, i, 1 + n)
        return i + 1 + n
    if t == 0xD9:
        n = b[i + 1]
        _need(b, i, 2 + n)
        return i + 2 + n
    if t == 0xDA:
        n = struct.unpack_from(">H", b, i + 1)[0]
        _need(b, i, 3 + n)
        return i + 3 + n
    if t == 0xDB:
        n = struct.unpack_from(">I", b, i + 1)[0]
        _need(b, i, 5 + n)
        return i + 5 + n
    raise Bad(("strtag", i, t))


def boolean(b, i):
    _need(b, i)
    if b[i] in (0xC0, 0xC2, 0xC3):
        return i + 1
    raise Bad(("booltag", i, b[i]))


def single(b, i):
    _need(b, i)
    t = b[i]
    if t == 0xC0:
        return i + 1
    if t == 0xCA:
        _need(b, i, 5)
        return i + 5
    if t == 0xCB:
        _need(b, i, 9)
        return i + 9
    raise Bad(("floattag", i, t))


def entry(b, i, nstr):
    cnt, i = hdr(b, i)
    if cnt != nstr:
        raise Bad(("entrycnt", i, cnt, nstr))
    for _ in range(nstr):
        i = string(b, i)
    return i


def array_field(b, i, nstr):
    if b[i] == 0xC0:
        return i + 1
    cnt, i = hdr(b, i)
    for _ in range(cnt):
        i = entry(b, i, nstr)
    return i


def attach(b, i):
    cnt, i = hdr(b, i)
    if cnt != 2:
        raise Bad(("attachhdr", i, cnt))
    key, i = numv(b, i)
    if key not in PAYLOAD_ARITY:
        raise Bad(("attachkey", key))
    _, i = hdr(b, i)
    for f in PAYLOAD_ARITY[key]:
        i = string(b, i) if f == "s" else boolean(b, i)
    return key, i


def row(b):
    cnt, i = hdr(b, 0)
    if cnt != 10:
        raise Bad(("rowhdr", cnt))
    wid, i = numv(b, i)
    owner, i = numv(b, i)
    key, i = attach(b, i)
    for f in (3, 4, 5, 6):
        i = array_field(b, i, ENTRY_SCHEMA[f])
    for _ in range(3):
        i = single(b, i)
    if i != len(b):
        raise Bad(("leftover", i, len(b)))
    return wid, owner, key


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--payload", required=True)
    ap.add_argument("--acct", default="")
    ap.add_argument("--expect", type=int, default=1460)
    ap.add_argument("--max-report", type=int, default=12)
    a = ap.parse_args()

    p = open(a.payload, "rb").read()
    n = struct.unpack_from("<i", p, 0)[0]
    base = 4 + 8 * n + 8
    ids = [struct.unpack_from("<i", p, 4 + 8 * k)[0] for k in range(n)]
    offs = [struct.unpack_from("<i", p, 4 + 8 * k + 4)[0] for k in range(n)]
    end = struct.unpack_from("<i", p, 4 + 8 * n + 4)[0]

    fails = []
    if n != a.expect:
        fails.append(("count", n, a.expect))
    if ids != sorted(ids):
        fails.append(("ids_unsorted",))
    if offs != sorted(offs):
        fails.append(("offs_unsorted",))

    for k in range(n):
        st = base + offs[k]
        z = base + (offs[k + 1] if k + 1 < n else end)
        if not (base <= st <= z <= base + end):
            fails.append(("bounds", ids[k])); continue
        r = p[st:z]
        try:
            wid, owner, key = row(r)
        except Bad as e:
            fails.append(("parse", ids[k], e.args[0])); continue
        if wid != ids[k]:
            fails.append(("rowid", ids[k], wid))
        if not (1 <= owner <= 8):
            fails.append(("owner", ids[k], owner))
        elif ROLE2KEY[owner] != key:
            fails.append(("key_owner", ids[k], owner, key))

    acct_n = 0
    if a.acct:
        d = json.load(open(a.acct, encoding="utf-8"))
        wl = d.get("weapon_list") or []
        keys = set(ids)
        miss = [w.get("id") for w in wl if w.get("id") not in keys]
        acct_n = len(wl)
        if miss:
            fails.append(("acct_missing", len(miss), miss[:8]))

    print("rows=%d readable=%d fails=%d acct_weapons=%d %s" %
          (n, n - sum(1 for f in fails if f[0] == "parse"), len(fails), acct_n,
           "PASS" if not fails else "FAIL"))
    for f in fails[:a.max_report]:
        print("  ", f)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
