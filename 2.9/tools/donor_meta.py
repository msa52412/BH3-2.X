"""donor_meta.py — 扫描 bare SerializedFile 目录, 输出 {m_Name: {sid, oth, size, file}}

用来取 Excel SO 的 script_id(sid): 2.4 donor_excel 的 114 记录与 2.9 类定义同源(oth 逐字节相同, 已证),
所以 sid 可直接复用。

  python donor_meta.py D:\\BH3\\2.4\\BH2024\\work\\donor_excel
  -> work/donor_meta.json
"""
import json
import struct
import sys
from pathlib import Path

import UnityPy

OUT = Path(__file__).resolve().parent.parent / "work" / "donor_meta.json"


def name_of(raw):
    if len(raw) < 32:
        return ""
    n = struct.unpack_from("<i", raw, 28)[0]
    if 0 <= n <= 128 and 32 + n <= len(raw):
        try:
            return raw[32:32 + n].decode("utf-8")
        except Exception:
            return ""
    return ""


def main():
    d = Path(sys.argv[1])
    res, err = {}, 0
    for f in sorted(d.iterdir()):
        if not f.is_file():
            continue
        try:
            env = UnityPy.load(str(f))
            sf = list(env.files.values())[0]
            t114 = [t for t in sf.types if t.class_id == 114]
            if not t114:
                continue
            objs = [o for o in env.objects if o.type.name == "MonoBehaviour"]
            if not objs:
                continue
            raw = objs[0].get_raw_data()
            nm = name_of(raw)
            res[nm or f.name] = {"sid": t114[0].script_id.hex(),
                                 "oth": t114[0].old_type_hash.hex(),
                                 "size": f.stat().st_size, "file": f.name,
                                 "raw_len": len(raw)}
        except Exception:
            err += 1
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("scanned", len(res), "err", err, "->", OUT)
    for k in ("AvatarData", "StageReviveCostData", "WeaponData"):
        if k in res:
            print(" ", k, res[k]["sid"], res[k]["oth"][:8], res[k]["raw_len"])


if __name__ == "__main__":
    main()
