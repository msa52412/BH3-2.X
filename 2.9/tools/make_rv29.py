"""make_rv29.py — 生成 event/android_compressed/ResourceVersion.unity3d (0 条目)

与 DataVersion 同源格式: XOR 0xA5 + TextAsset `PackageVersion` + 全零 key 行。
用途: 客户端问活动资源版本时返回"无活动资源", 避免「下载活动资源失败」弹窗。
"""
import io
import json
import sys
from pathlib import Path

import UnityPy

ROOT = Path(r"D:\BH3\2.9\BH2029")
TEMPLATE = Path(r"D:\BH3\2.4\_24net\asset_bundle\data\android_compressed\DataVersion.unity3d")
DST = ROOT / "server29" / "ab" / "event" / "android_compressed" / "ResourceVersion.unity3d"
KEY_LINE = "0" * 32


def xor(b):
    return bytes(x ^ 0xA5 for x in b)


def main():
    entries = []
    argv = [a for a in sys.argv[1:] if not a.startswith("--")]
    if argv:
        entries = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    pad = 0
    for a in sys.argv[1:]:
        if a.startswith("--pad="):
            pad = int(a.split("=", 1)[1])
    text = KEY_LINE + "\n" + "".join(
        json.dumps(e, ensure_ascii=False, separators=(",", ":")) + "\n" for e in entries)
    if pad:
        text += "\n" * pad
    plain = xor(TEMPLATE.read_bytes())
    assert plain[:7] == b"UnityFS", plain[:16]
    env = UnityPy.load(io.BytesIO(plain))
    hit = 0
    for o in env.objects:
        if o.type.name != "TextAsset":
            continue
        t = o.read_typetree()
        if t.get("m_Name") != "PackageVersion":
            continue
        t["m_Script"] = text
        o.save_typetree(t)
        hit += 1
    assert hit, "模板无 PackageVersion"
    # 换唯一 CAB：否则与 data/DataVersion 同内部包名，Unity 报
    # "The AssetBundle 'Memory' can't be loaded because another AssetBundle with the same files is already loaded."
    import hashlib
    sys.path.insert(0, str(ROOT / "tools"))
    import cabguard29
    bf = env.files[list(env.files.keys())[0]]
    cab = "CAB-" + hashlib.md5(b"rv29event").hexdigest()[:32]
    cabguard29.ensure_unique(cab, "rv29event")
    files = bf.files
    old = list(files.keys())[0]
    bf.files = {cab: files[old]}          # 只换键, 不动 sf.name(否则打包损坏)
    plain_out = bf.save(packer="lz4")
    out = plain_out if "--plain" in sys.argv else xor(plain_out)
    cabguard29.record("rv29event", cab, "ok", "event/ResourceVersion empty")
    DST.parent.mkdir(parents=True, exist_ok=True)
    DST.write_bytes(out)
    # 回读校验
    back = UnityPy.load(io.BytesIO(out if "--plain" in sys.argv else xor(out)))
    got = None
    for o in back.objects:
        if o.type.name == "TextAsset":
            d = o.read()
            got = d.m_Script if isinstance(d.m_Script, str) else d.m_Script.decode("utf-8")
            break
    print(json.dumps({"dst": str(DST), "size": len(out), "entries": len(entries),
                      "lines": len((got or "").split("\n"))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
