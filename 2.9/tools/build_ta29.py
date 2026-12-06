"""build_ta29.py — 造一个「容器 + TextAsset」的 2.9 数据 bundle

骨架：2.4 的 DataVersion 模板（tt=0，1 个 AssetBundle + 2 个 TextAsset），
2.9 客户端已实测接受同源的版本文件，故形态安全。

  python build_ta29.py --name "Data/MiscData" --text work/miscdata_clean.json \
         --containers "Assets/Data/MiscData,Data/MiscData,assets/data/miscdata" \
         --out BH2029/dist/miscdata_bundle.unity3d
"""
import argparse
import hashlib
import io
import json
import sys
from pathlib import Path

import UnityPy

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import sf29  # noqa: E402
import unityfs_shim  # noqa: E402

TPL = Path(r"D:\BH3\2.4\_24net\_dv764.unity3d")


def lower_variants(keys):
    """K-键: Unity 5.6 LoadAsset 先 lower(name) 再精确匹配容器键
    => 必须同时提供小写形态(含 assets/ 前缀版本)
    注: 用 ASCII lower,勿用区域相关 lower
    """
    out = list(keys)
    for k in keys:
        lk = k.lower()
        if lk not in out:
            out.append(lk)
        if not lk.startswith("assets/"):
            ak = "assets/" + lk
            if ak not in out:
                out.append(ak)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="Data/MiscData")
    ap.add_argument("--text", default=str(TOOLS.parent / "work" / "miscdata_clean.json"))
    ap.add_argument("--containers", default="Assets/Data/MiscData,Data/MiscData,assets/data/miscdata")
    ap.add_argument("--out", default=str(TOOLS.parent / "dist" / "miscdata_bundle.unity3d"))
    a = ap.parse_args()
    outp = Path(a.out)
    text = Path(a.text).read_text(encoding="utf-8")

    raw = TPL.read_bytes()
    if raw[:7] != b"UnityFS":
        raise SystemExit("模板不是 UnityFS")
    env = UnityPy.load(io.BytesIO(raw))
    bf = list(env.files.values())[0]

    tas = [o for o in env.objects if o.type.name == "TextAsset"]
    ab_o = [o for o in env.objects if o.type.name == "AssetBundle"][0]
    keep_pid = 5362820787553313112
    keep = [o for o in tas if o.path_id == keep_pid][0]
    for o in tas:
        tree = o.read_typetree()
        tree["m_Name"] = a.name
        tree["m_Script"] = text
        o.save_typetree(tree)

    abtree = ab_o.read_typetree()
    info = abtree["m_Container"][0][1]
    keys = [x for x in a.containers.split(",") if x]
    keys = lower_variants(keys)   # K-键: 必含小写与 assets/ 小写形态
    abtree["m_Container"] = [[k, info] for k in keys]
    abtree["m_Name"] = "miscdata29"
    ab_o.save_typetree(abtree)

    packed = bf.save(packer="none")
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_bytes(packed)

    # 自检
    env2 = UnityPy.load(io.BytesIO(packed))
    got = {}
    for o in env2.objects:
        if o.type.name == "TextAsset":
            t = o.read()
            got[o.path_id] = (t.m_Name, len(t.m_Script), t.m_Script == text)
    ab2 = [o for o in env2.objects if o.type.name == "AssetBundle"][0].read_typetree()
    cont2 = [c[0] for c in ab2["m_Container"]]
    o = sf29.parse(unityfs_shim.read_body(packed))
    ok = (got.get(keep_pid, (None, 0, False))[0] == a.name
          and got.get(keep_pid, (None, 0, False))[2]
          and cont2 == keys
          and all(x["start"] % 8 == 0 for x in o["objects"]))
    print(json.dumps({
        "out": str(outp), "size": len(packed), "md5": hashlib.md5(packed).hexdigest(),
        "tt": o["tt"], "types": [(t["class"], t["sti"]) for t in o["types"]],
        "objects": [[x["pid"], x["start"], x["size"]] for x in o["objects"]],
        "textassets": {str(k): v for k, v in got.items()},
        "containers": cont2, "text_len": len(text), "check": ok,
    }, ensure_ascii=False, indent=1))
    if not ok:
        raise SystemExit("自检失败")


if __name__ == "__main__":
    main()
