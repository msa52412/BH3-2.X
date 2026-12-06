"""o8_donor.py — o8 离线证据(1): 从 2.4 donor 裸 SerializedFile 头部取配置类 old_type_hash。

  python o8_donor.py <donor_dir> <pid_table_24.json> [types_table_29.json] [out.json]

2.4 donor 文件是裸 SF(v17)，其 SerializedFile.types 里 114 条目自带 script_id + old_type_hash，
script_type_index -> m_Script pathID(=pid) -> 2.4 pid 表 -> 类名。
输出：类名 -> {oth, script_id, n}，并与 2.9 的 184 类表按类名对照。
只读。
"""
import collections
import json
import os
import sys

import UnityPy


def load_pid24(path):
    d = json.load(open(path, encoding="utf-8"))
    m = {}
    for row in d:
        pid, cls = row[0], row[1]
        m.setdefault(pid, cls)
    return m


def main():
    donor_dir, pid_path = sys.argv[1], sys.argv[2]
    t29_path = sys.argv[3] if len(sys.argv) > 3 else None
    out = sys.argv[4] if len(sys.argv) > 4 else None
    pid24 = load_pid24(pid_path)

    files = sorted(os.listdir(donor_dir))
    per = collections.defaultdict(lambda: {"oth": set(), "sid": set(), "n": 0})
    recs, err = [], 0
    for fn in files:
        p = os.path.join(donor_dir, fn)
        if not os.path.isfile(p):
            continue
        r = {"file": fn}
        try:
            env = UnityPy.load(p)
            sf = list(env.files.values())[0]
            r["tt"] = bool(getattr(sf, "_enable_type_tree", False))
            st = [getattr(s, "local_identifier_in_file", None) for s in sf.script_types]
            rows = []
            for t in sf.types:
                if t.class_id != 114:
                    continue
                pid = st[t.script_type_index] if 0 <= t.script_type_index < len(st) else None
                cls = pid24.get(pid, f"?pid{pid}")
                oth = t.old_type_hash.hex() if t.old_type_hash else None
                sid = t.script_id.hex() if t.script_id else None
                per[cls]["oth"].add(oth)
                per[cls]["sid"].add(sid)
                per[cls]["n"] += 1
                rows.append([cls, oth])
            r["classes"] = rows
        except Exception as exc:  # noqa: BLE001
            r["error"] = f"{type(exc).__name__}: {exc}"
            err += 1
        recs.append(r)

    table = {k: {"oth": sorted(x for x in v["oth"] if x), "n": v["n"],
                 "oth_d": len(v["oth"]), "sid_d": len(v["sid"])} for k, v in per.items()}

    cross = {}
    if t29_path:
        t29 = json.load(open(t29_path, encoding="utf-8"))["table"]
        for k in set(table) & set(t29):
            a = table[k]["oth"][0] if table[k]["oth"] else None
            b = t29[k]["oth"]
            cross[k] = {"oth24": a, "oth29": b, "same": a == b}

    res = {"donor_dir": donor_dir, "files": len(files), "err": err,
           "classes": len(table),
           "config_classes": {k: v for k, v in table.items()
                              if any(s in k for s in ("AvatarMetaData", "PackedConfigContainer",
                                                      "RewardData", "TextMapMetaData",
                                                      "CabinTechTreeMetaData", "AvatarDataAsset"))},
           "cross_24_29": cross, "table": table, "recs": recs}
    print(json.dumps({"files": len(files), "err": err, "classes": len(table),
                      "overlap_24_29": len(cross),
                      "overlap_same": sum(1 for v in cross.values() if v["same"])}, ensure_ascii=False))
    print("config:", json.dumps({k: v["oth"] for k, v in res["config_classes"].items()}, ensure_ascii=False)[:600])
    print("cross sample:", json.dumps(dict(list(cross.items())[:4]), ensure_ascii=False))
    if out:
        json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("->", out)


main()