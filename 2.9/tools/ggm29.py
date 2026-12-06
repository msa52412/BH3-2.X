"""ggm29.py — 2.9 APK 的 MonoScript 实名表（pid 表）离线提取。

2.9 与 2.4 不同：`globalgamemanagers`（18 个设置对象）已不含脚本；
MonoScript 全部在 `globalgamemanagers.assets.split0+split1`（拼接后可解析）。

  python ggm29.py <apk> [out.json]

只读 APK。单位 = object 数（非 type 条目数，K156/K158）。
"""
import collections
import io
import json
import sys
import zipfile

import UnityPy

GGM = "assets/bin/Data/globalgamemanagers"
GGA0 = "assets/bin/Data/globalgamemanagers.assets.split0"
GGA1 = "assets/bin/Data/globalgamemanagers.assets.split1"


def load(z, name, parts=()):
    buf = z.read(name) + b"".join(z.read(p) for p in parts)
    return UnityPy.load(io.BytesIO(buf))


def main():
    apk = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else None
    z = zipfile.ZipFile(apk)

    env = load(z, GGA0, (GGA1,))
    objs = list(env.objects)
    hist = collections.Counter(o.type.name for o in objs)
    sf = list(env.files.values())[0]
    print("obj_hist", hist.most_common(6), "tt", getattr(sf, "_enable_type_tree", None))

    table, err = {}, 0
    for o in objs:
        if o.type.name != "MonoScript":
            continue
        try:
            m = o.read()
            table[str(o.path_id)] = {"cls": getattr(m, "m_ClassName", "") or "",
                                     "ns": getattr(m, "m_Namespace", "") or "",
                                     "asm": getattr(m, "m_AssemblyName", "") or ""}
        except Exception:  # noqa: BLE001
            err += 1
    asm = collections.Counter(v["asm"] for v in table.values())
    stats = {"monoscripts": len(table), "read_err": err,
             "empty_cls": sum(1 for v in table.values() if not v["cls"]),
             "asm_top": asm.most_common(8), "asm_n": len(asm)}
    print(json.dumps(stats, ensure_ascii=False))

    # 交叉核对：dump.cs 里的关键类是否在表中
    probe = ["AvatarMetaData", "AvatarDataAsset", "PackedConfigContainer", "PackedEntry",
             "RewardData", "CabinTechTreeMetaData", "TextMapMetaData", "PackedMiscLookUp"]
    have = {c: [(k, v["asm"]) for k, v in table.items() if v["cls"] == c][:3] for c in probe}
    print("probe", json.dumps(have, ensure_ascii=False))

    if out:
        with open(out, "w", encoding="utf-8") as fp:
            json.dump({"stats": stats, "map": table}, fp, ensure_ascii=False, indent=0)
    print("->", out)


if __name__ == "__main__":
    main()
