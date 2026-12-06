"""build_psm29_v9.py — 2.4 C-1 形态的 2.9 版：**包内不放 MonoScript**，脚本走 externals

依据：2.4 的 C-1 成功形态（不含包内 MonoScript / GameObject / Transform，externals 只留 globalgamemanagers.assets，
      对象 m_Script=(1,4076)，type 条目沿用别类的 sid/oth 也能通过）

做法：
  1) 解析 v8 包体（sf29，保持 tail/externals 原样）
  2) 丢掉 class=115（MonoScript）的 type 条目与对应对象，重排 tid
  3) 把 payload 头的 m_Script 改为 (fileID=1, pathID=5200) —— ggm 里 PackedStringMap 的 MonoScript
  4) emit，自检（对象数、类型表、脚本指针、externals 仍在）
"""
import json
import struct
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import sf29  # noqa: E402
import unityfs_shim  # noqa: E402

SRC = Path(r"D:\BH3\2.9\BH2029\dist\stringmap_v8.unity3d")
OUT = Path(r"D:\BH3\2.9\BH2029\dist\stringmap_v9.unity3d")
PID = 5200
FILEID = 1


def main():
    body = unityfs_shim.read_body(SRC.read_bytes())
    o = sf29.parse(body)
    print("src types:", [(i, t["class"], t["sti"]) for i, t in enumerate(o["types"])])
    print("src objs :", [(x["pid"], x["tid"], x["size"]) for x in o["objects"]])
    tail = o.get("tail", b"")
    print("tail len", len(tail), "has ggm:", b"globalgamemanagers" in tail)

    # 找 MonoScript 的 type 下标与其对象
    ms_type_idx = [i for i, t in enumerate(o["types"]) if t["class"] == 115]
    assert len(ms_type_idx) == 1, "预期恰好一个 115 类型"
    drop_t = ms_type_idx[0]
    drop_objs = [x for x in o["objects"] if x["tid"] == drop_t]
    assert len(drop_objs) == 1, "预期恰好一个 MonoScript 对象"

    # 1) 改 m_Script：对象 tid=? 的那个 MonoBehaviour
    mo = [x for x in o["objects"] if o["types"][x["tid"]]["class"] == 114][0]
    data = bytearray(o["data"])
    off = mo["start"]
    struct.pack_into("<i", data, off + 16, FILEID)
    struct.pack_into("<q", data, off + 20, PID)

    # 2) 删对象与类型，重排 tid
    keep_types = [t for i, t in enumerate(o["types"]) if i != drop_t]
    remap = {}
    for new_i, old_i in enumerate(i for i in range(len(o["types"])) if i != drop_t):
        remap[old_i] = new_i
    keep_objs = []
    for x in o["objects"]:
        if x["tid"] == drop_t:
            continue
        y = dict(x)
        y["tid"] = remap[x["tid"]]
        keep_objs.append(y)

    o2 = dict(o)
    o2["types"] = keep_types
    o2["objects"] = keep_objs
    o2["data"] = bytes(data)
    out = sf29.emit(o2)
    OUT.write_bytes(out)

    # 自检
    chk_body = unityfs_shim.read_body(out)
    c = sf29.parse(chk_body)
    print(json.dumps({
        "out": str(OUT), "size": len(out),
        "types": [(i, t["class"], t["sti"]) for i, t in enumerate(c["types"])],
        "objs": [(x["pid"], x["tid"], x["size"]) for x in c["objects"]],
        "tail_len": len(o.get("tail", b"")),
        "ggm_in_tail": b"globalgamemanagers" in o.get("tail", b""),
    }, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
