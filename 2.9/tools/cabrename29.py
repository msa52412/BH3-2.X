"""cabrename29.py — 把明文 UnityFS 包内部的 CAB(SerializedFile) 名改成唯一值

依据 2.4 的 s9_cabname.py（RULING-31）：所有包都继承同一模板的 CAB 名，同名的 bundle
无法在同一进程共存。做法：改 BundleFile.files 的键 + packer="none" 重写，
并做三项自校验（新名可见 / 对象清单一致 / 对象原始字节一致）。

用法:
  python cabrename29.py --in dist/miscdata_v2.unity3d --out dist/miscdata_cab.unity3d \
      [--name CAB-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import UnityPy

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import sf29  # noqa: E402
import cabguard29  # noqa: E402
import unityfs_shim  # noqa: E402


def cab_name_of(plain: Path):
    env = UnityPy.load(str(plain))
    bf = list(env.files.values())[0]
    names = [str(k) for k in bf.files.keys()]
    return names, env, bf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", dest="dst", required=True)
    ap.add_argument("--name", default="")
    a = ap.parse_args()

    src, dst = Path(a.src), Path(a.dst)
    names, env, bf = cab_name_of(src)
    assert len(names) == 1, "本工具只处理单 SerializedFile 的包: %r" % names
    old = names[0]
    new = a.name or ("CAB-" + hashlib.md5(src.read_bytes()).hexdigest())
    # K109 断言：新 CAB 名不得被其他包占用
    cabguard29.ensure_unique(new, name=src.stem)

    # 记录旧对象的原始字节，用于改后比对
    before = [(o.path_id, o.type.name, hashlib.md5(o.get_raw_data()).hexdigest())
              for o in env.objects]

    # 改名：重建 files 字典的键（保持值对象不变）
    files = bf.files
    bf.files = {new: files[old]}
    out = bf.save(packer="none")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(out)

    # 自校验 1：独立解析器看到新节点名
    env2 = UnityPy.load(str(dst))
    bf2 = list(env2.files.values())[0]
    names2 = [str(k) for k in bf2.files.keys()]
    chk1 = names2 == [new]

    # 自校验 2：对象清单一致
    after = [(o.path_id, o.type.name, hashlib.md5(o.get_raw_data()).hexdigest())
             for o in env2.objects]
    chk2 = [x[:2] for x in before] == [x[:2] for x in after]

    # 自校验 3：对象原始字节逐字节一致（md5 对比）
    chk3 = before == after

    # 附加：用 unityfs_shim + sf29 复核（不经 UnityPy 高层）
    body = unityfs_shim.read_body(dst.read_bytes())
    sf = sf29.parse(body)
    chk4 = sf["tt"] == 0 and len(sf["objects"]) == len(before)

    res = {"src": str(src), "dst": str(dst), "old_cab": old, "new_cab": new,
           "size": len(out), "md5": hashlib.md5(out).hexdigest(),
           "chk_new_name": chk1, "chk_objects": chk2, "chk_bytes": chk3, "chk_sf29": chk4,
           "objects": [x[1] for x in after]}
    cabguard29.record(src.stem, new, "ok", "renamed from %s" % old)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    if not (chk1 and chk2 and chk3 and chk4):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
