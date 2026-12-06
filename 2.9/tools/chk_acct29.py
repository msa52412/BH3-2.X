"""chk_acct29.py — 回归自检：acct29 生成的 body 必须与 mock29 里已验证的常量语义等价。

做法：解析双方的 protobuf 字段，忽略显式写 0 的差异（protobuf 语义相同），
逐字段比对 tag/value。不是"看着差不多"，是对每个 tag 断言。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server29"))
import acct29  # noqa: E402

LEGACY = {
    11: bytes.fromhex(
        "0800" "1801" "2000" "12074361707461696E" "28C0843D" "30C0843D"
        "3864" "4000" "48E802" "500A" "680A" "980165" "E00101" "E801AAD828"
    ),
    25: bytes.fromhex("0800" "1206" "0865" "1001" "1801" "1801"),
}


def read_varint(d, i):
    v = 0
    for sh in range(0, 70, 7):
        b = d[i]; i += 1
        v |= (b & 0x7F) << sh
        if not b & 0x80:
            return v, i
    raise ValueError("bad varint")


def fields(d):
    out, i = {}, 0
    while i < len(d):
        k, i = read_varint(d, i)
        tag, wire = k >> 3, k & 7
        if wire == 0:
            v, i = read_varint(d, i)
        elif wire == 2:
            ln, i = read_varint(d, i)
            v = d[i:i + ln]; i += ln
        else:
            raise ValueError("wire %d" % wire)
        out.setdefault(tag, []).append(v)
    return out


def norm(f):
    """去掉值为 0/空的 varint（protobuf 默认值语义等价）。"""
    return {t: [v for v in vs if not (isinstance(v, int) and v == 0)]
            for t, vs in f.items()
            if any(not (isinstance(v, int) and v == 0) for v in vs)}


def main():
    ok = True

    legacy_main = {
        "main": {"nickname": "Captain", "level": 1, "exp": 0, "hcoin": 1000000,
                 "scoin": 1000000, "stamina": 100, "stamina_recover_left_time": 0,
                 "stamina_recover_config_time": 360, "skill_point": 10,
                 "skill_point_limit": 10, "assistant_avatar_id": 101,
                 "mcoin": 666666, "is_all": True},
        "avatar_list": [],
    }
    got = norm(fields(acct29.main_body(legacy_main)))
    want = norm(fields(LEGACY[11]))
    if got != want:
        ok = False
        print("[FAIL] cmd11")
        for t in sorted(set(got) | set(want)):
            if got.get(t) != want.get(t):
                print("   tag", t, "got", got.get(t), "want", want.get(t))
    else:
        print("[OK] cmd11 body 与已验证常量语义等价（%d 字段）" % len(want))

    legacy_av = {"avatar_list": [{"avatar_id": 101, "star": 1, "level": 1}], "is_all": True}
    got = norm(fields(acct29.avatar_body(legacy_av)))
    want = norm(fields(LEGACY[25]))
    # 嵌套比较：tag2 是 Avatar 子消息
    got_n = {t: ([norm(fields(v)) for v in vs] if t == 2 else vs) for t, vs in got.items()}
    want_n = {t: ([norm(fields(v)) for v in vs] if t == 2 else vs) for t, vs in want.items()}
    if got_n != want_n:
        ok = False
        print("[FAIL] cmd25", got_n, want_n)
    else:
        print("[OK] cmd25 单角色 body 与已验证常量语义等价")

    acc = json.loads((Path(acct29.DEFAULT)).read_text(encoding="utf-8"))
    body = acct29.avatar_body(acc)
    f = fields(body)
    print("[INFO] 满配 avatar_list 条数=%d body=%dB rsp=%dB"
          % (len(f.get(2, [])), len(body), len(body) + 44))
    print("[INFO] avatar ids:", [fields(x)[1][0] for x in f[2]])
    print("[RESULT]", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
