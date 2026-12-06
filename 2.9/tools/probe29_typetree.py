"""probe29_typetree.py — 离线探查 2.9 官方 Asb 的 SerializedFile 形态。

  python probe29_typetree.py <obb> [stride] [out.json]

只读 OBB（zip 中央目录 + 逐包解压到内存），不写设备、不改包。
产出：每个样本包 enable_type_tree / class 表 / 114 的 script ppid / typetree 是否存在。
"""
import collections
import io
import json
import sys
import zipfile

import UnityPy


def main():
    obb = sys.argv[1]
    stride = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    out = sys.argv[3] if len(sys.argv) > 3 else None

    z = zipfile.ZipFile(obb)
    names = [n for n in z.namelist() if n.endswith(".unity3d")]
    sample = names[::stride]
    recs, agg = [], collections.Counter()
    for n in sample:
        r = {"bundle": n}
        try:
            env = UnityPy.load(io.BytesIO(z.read(n)))
            bf = list(env.files.values())[0]
            sf = list(bf.files.values())[0]
            r["engine"] = bf.version_engine
            r["player"] = bf.version_player
            r["tt"] = bool(getattr(sf, "_enable_type_tree", False))
            r["types"] = [{"cls": t.class_id,
                           "sti": t.script_type_index,
                           "oth": t.old_type_hash.hex() if t.old_type_hash else None,
                           "node": t.node is not None} for t in sf.types]
            objs = list(env.objects)
            hist = collections.Counter(o.type.name for o in objs)
            r["objs"] = dict(hist)
            c114 = [o for o in objs if o.type.name == "MonoBehaviour"]
            pp = collections.Counter()
            for o in c114[:400]:
                try:
                    m = o.read()
                    p = getattr(m, "m_Script", None)
                    if p is not None:
                        pp[f"{p.m_PathID}"] += 1
                except Exception:
                    pp["ERR"] += 1
            r["script_ppid_top"] = pp.most_common(5)
            agg["tt" if r["tt"] else "nott"] += 1
            agg[f"engine:{r['engine']}"] += 1
            agg["node_present" if any(t["node"] for t in r["types"]) else "node_absent"] += 1
        except Exception as exc:  # noqa: BLE001
            r["error"] = f"{type(exc).__name__}: {exc}"
            agg["error"] += 1
        recs.append(r)

    res = {"obb": obb, "sampled": len(sample), "agg": dict(agg), "recs": recs}
    if out:
        with open(out, "w", encoding="utf-8") as fp:
            json.dump(res, fp, ensure_ascii=False, indent=1)
    print(json.dumps(res["agg"], ensure_ascii=False, indent=1))
    for r in recs[:6]:
        print(r["bundle"].split("/")[-1][:40], "tt=", r.get("tt"), "types=",
              [(t["cls"], t["sti"]) for t in r.get("types", [])], "objs=", r.get("objs"))
    print("->", out)


main()