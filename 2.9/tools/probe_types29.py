"""probe_types29.py — 离线建立 2.9 官方 Asb 的 class114 序列化类型表（o6）。

  python probe_types29.py <obb> [stride] [out.json]

对每个样本 bundle：
  MonoScript(pathID -> class) ; sf.script_types(index -> pathID) ; types(class114: sti, script_id, old_type_hash)
  -> 解析出 class -> {script_id, old_type_hash}
聚合：同一 class 跨包 old_type_hash 是否恒定（form1 写入器必须复刻该 16 字节）。
只读 OBB。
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

    per_class = collections.defaultdict(lambda: {"oth": set(), "sid": set(), "n": 0})
    unresolved, recs = 0, []
    for n in sample:
        r = {"bundle": n.split("/")[-1], "tt": None}
        try:
            env = UnityPy.load(io.BytesIO(z.read(n)))
            sf = list(list(env.files.values())[0].files.values())[0]
            r["tt"] = bool(getattr(sf, "_enable_type_tree", False))

            ms = {}
            for o in env.objects:
                if o.type.name == "MonoScript":
                    try:
                        m = o.read()
                        ms[o.path_id] = getattr(m, "m_ClassName", "") or "?"
                    except Exception:  # noqa: BLE001
                        pass
            st = [None] * len(sf.script_types)
            for i, s in enumerate(sf.script_types):
                st[i] = getattr(s, "local_identifier_in_file", None)
            r["ms_n"], r["st_n"] = len(ms), len(st)

            rows = []
            for t in sf.types:
                if t.class_id != 114:
                    continue
                sid = t.script_id.hex() if t.script_id else None
                oth = t.old_type_hash.hex() if t.old_type_hash else None
                pid = st[t.script_type_index] if 0 <= t.script_type_index < len(st) else None
                cls = ms.get(pid)
                if cls is None:
                    unresolved += 1
                    cls = f"?pid{pid}"
                per_class[cls]["oth"].add(oth)
                per_class[cls]["sid"].add(sid)
                per_class[cls]["n"] += 1
                rows.append([cls, t.script_type_index, sid[:8] if sid else None,
                             oth[:8] if oth else None])
            r["t114"] = rows
        except Exception as exc:  # noqa: BLE001
            r["error"] = f"{type(exc).__name__}: {exc}"
        recs.append(r)

    multi = {k: {"n": v["n"], "oth_distinct": len(v["oth"]), "sid_distinct": len(v["sid"]),
                 "oth": sorted(x for x in v["oth"] if x)[:3]} for k, v in per_class.items()}
    var = {k: v for k, v in multi.items() if v["n"] > 1 and v["oth_distinct"] > 1}
    const = {k: v for k, v in multi.items() if v["n"] > 1 and v["oth_distinct"] == 1}
    res = {"sampled": len(sample), "classes": len(per_class), "unresolved": unresolved,
           "more_than_1_class_observed": len(const) + len(var),
           "oth_constant_across_bundles": len(const),
           "oth_variable_across_bundles": len(var),
           "variable_list": dict(list(var.items())[:10]),
           "per_class": multi, "recs": recs}
    print(json.dumps({k: res[k] for k in ("sampled", "classes", "unresolved",
                                          "more_than_1_class_observed",
                                          "oth_constant_across_bundles",
                                          "oth_variable_across_bundles")}, ensure_ascii=False))
    print("variable:", json.dumps(dict(list(var.items())[:5]), ensure_ascii=False))
    print("sample_const:", json.dumps(dict(list(const.items())[:5]), ensure_ascii=False))
    if out:
        with open(out, "w", encoding="utf-8") as fp:
            json.dump(res, fp, ensure_ascii=False, indent=1)
    print("->", out)


main()