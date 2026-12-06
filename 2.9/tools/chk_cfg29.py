"""chk_cfg29.py — 校验 cmd111 GetConfigRsp body 的 tag/值（不依赖网络）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server29"))
import acct29


def _varint(b, i):
    v = 0
    shift = 0
    while True:
        x = b[i]
        i += 1
        v |= (x & 0x7F) << shift
        shift += 7
        if not x & 0x80:
            return v, i


def decode(b):
    i = 0
    out = {}
    while i < len(b):
        key, i = _varint(b, i)
        field, wt = key >> 3, key & 7
        if wt == 0:
            v, i = _varint(b, i)
            out[field] = v
        elif wt == 2:
            ln, i = _varint(b, i)
            out[field] = ("bytes", b[i:i + ln])
            i += ln
        else:
            raise AssertionError("wire type %d at %d" % (wt, i))
    return out


if __name__ == "__main__":
    acc = acct29.load(10001)
    body = acct29.config_body(acc)
    print("len =", len(body))
    print("hex =", body.hex())
    d = decode(body)
    for k in sorted(d):
        v = d[k]
        if isinstance(v, tuple):
            v = v[1].decode("utf-8", "replace")
        print("  tag %-3d = %s" % (k, v))
    assert d[1] == 0, "retcode"
    assert d[7] > 1600000000, "server_cur_time 应为真实时间"
    for tag, name, default in acct29.CONFIG_FIELDS:
        assert d.get(tag) == default, "%s(tag %d) 值不符" % (name, tag)
    print("RESULT OK：retcode=0、server_cur_time=%d、25 个标量齐全、region_name=%s"
          % (d[7], d[32][1].decode()))
