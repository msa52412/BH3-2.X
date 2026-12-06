"""build_version29.py — 重写 StreamingAsbVersion 资源(Resources 资产, 裸 SF, tt=0)。

  python build_version29.py "<version line>" [out]

用途: 3b 配套 —— 版本行必须与要下发的 bundle 一致(crc=0, 文件名含 32hex, size/hash 对得上)。
做法: 自家 sf29 解析 -> 重编 TextAsset payload -> 重写 object 表/尺寸 -> sf29 emit。
自检: sf29 复解析 + UnityPy 读文本 + 独立解码三方一致。
"""
import sys
from pathlib import Path

import UnityPy

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import sf29  # noqa: E402

SRC = Path(r"D:\BH3\2.9\BH2029\dist\2b135fead748c420b849c73ec5962349")
OUT_DEF = Path(r"D:\BH3\2.9\BH2029\dist\2b135fead748c420b849c73ec5962349_psm29")


def decode_textasset(payload):
    """TextAsset: m_Name = i32 len + utf8 + align4 ; m_Script = i32 len + bytes + align4"""
    n = int.from_bytes(payload[0:4], "little", signed=True)
    name = payload[4:4 + n].decode("utf-8")
    p = 4 + n
    p += (4 - p % 4) % 4
    ln = int.from_bytes(payload[p:p + 4], "little", signed=True)
    p += 4
    text = payload[p:p + ln].decode("utf-8")
    return name, text


def encode_textasset(name, text):
    nb = name.encode("utf-8")
    out = bytearray(len(nb).to_bytes(4, "little") + nb)
    out += b"\x00" * ((4 - len(out) % 4) % 4)
    tb = text.encode("utf-8")
    # 实测: 文本长度非 4 的倍数时, UnityPy/官方读取器都会错位; 官方样本长度恰为 4 的倍数
    # => 用尾部空格补到 4 的倍数(客户端对 quality/数字段容忍首尾空白, 见 f57)
    if len(tb) % 4:
        tb += b" " * (4 - len(tb) % 4)
    out += len(tb).to_bytes(4, "little") + tb
    # 对象数据按 8 字节对齐补位（实测官方 TextAsset: 116 -> 120）
    out += b"\x00" * ((8 - len(out) % 8) % 8)
    return bytes(out)


def main():
    raw = sys.argv[1:]
    src, outp, pos = SRC, OUT_DEF, []
    for a in raw:
        if a.startswith("--src="):
            src = Path(a.split("=", 1)[1])
        else:
            pos.append(a)
    line = pos[0]
    if len(pos) > 1:
        outp = Path(pos[1])
    b = src.read_bytes()
    o = sf29.parse(b)
    assert o["tt"] == 0 and len(o["objects"]) == 1
    ob = o["objects"][0]
    old = o["data"][ob["start"]:ob["start"] + ob["size"]]
    name, old_text = decode_textasset(old)
    new = encode_textasset(name, line)
    ob["start"], ob["size"] = 0, len(new)
    o["data"] = new
    o["data_offset"] = 4096
    o["size"] = 4096 + len(new)
    nb = sf29.emit(o)
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_bytes(nb)

    # 自检 1: sf29 复解析
    o2 = sf29.parse(nb)
    ok1 = (o2["size"] == len(nb) and o2["tt"] == 0 and o2["objects"][0]["size"] == len(new))
    # 自检 2: UnityPy 读文本
    tmp = outp.with_name(outp.name + ".tmpcheck")
    tmp.write_bytes(nb)
    env = UnityPy.load(str(tmp))
    ta = [x for x in env.objects if x.type.name == "TextAsset"][0].read()
    ok2 = ta.m_Script == line
    # 自检 3: 独立解码
    n2, t2 = decode_textasset(o2["data"][:o2["objects"][0]["size"]])
    ok3 = (n2 == name and t2 == line)
    # 客户端语义自检: Trim -> Split(',') -> 4 token, 且 token1/token2 可解析
    probe = line.strip()
    toks = probe.split(",")
    ok4 = len(toks) == 4
    try:
        int(toks[1]); int(toks[2]); ok4 = ok4 and True
    except Exception:
        ok4 = False
    ok5 = toks[3].strip() in ("HD", "SD", "LOW", "MID", "HIGH")
    print("old_text:", old_text.strip()[:80])
    print("new_text:", line)
    print("size:", len(nb), "object:", o2["objects"][0]["size"], "meta:", o2["meta"],
          "data_offset:", o2["data_offset"])
    print("self_check: sf29=%s unitypy=%s independent=%s tokens4=%s quality_enum=%s"
          % (ok1, ok2, ok3, ok4, ok5))
    assert len(new) % 4 == 0, "对象数据必须 4/8 字节对齐"
    assert ok1 and ok2 and ok3 and ok4 and ok5, "写入器自检失败"
    print("->", outp)


if __name__ == "__main__":
    main()
