"""build_all_tables.py — 批量造 `_ExcelOutputAsset/*` 空表(字面量表名 + 类名规则 + donor sid)

类名规则: literal 基名 B -> B+"Asset" / B+"DataAsset" / B+"MetaDataAsset" 中**存在于 2.9 ggm** 的那个。
sid: work/donor_meta.json[B] (2.4 的 114 记录, 类同名则稳定); 无 donor 的跳过并列出。
可重复运行(已造过的跳过), 产物 work/all_items.json。
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
BH = TOOLS.parent
WORK = BH / "work"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="", help="逗号分隔的表名, 只造这些")
    a = ap.parse_args()

    lit = [x["value"] for x in json.loads((BH.parent / "_work" / "dump" / "stringliteral.json")
                                          .read_text(encoding="utf-8"))
           if x["value"].startswith("_ExcelOutputAsset/")]
    ch = json.loads((WORK / "class_hash29.json").read_text(encoding="utf-8"))
    classes = {v["cls"] for v in ch.values()}
    dm = json.loads((WORK / "donor_meta.json").read_text(encoding="utf-8"))
    outp = WORK / "all_items.json"
    prev = {x["path"] for x in json.loads(outp.read_text(encoding="utf-8"))} if outp.exists() else set()
    only = {x.strip() for x in a.only.split(",") if x.strip()}

    built, skip = [], []
    n = 0
    all_items = json.loads(outp.read_text(encoding="utf-8")) if outp.exists() else []
    for p in lit:
        b = p.split("/")[-1]
        if p in prev or (only and b not in only):
            continue
        cls = next((c for c in (b + "Asset", b + "DataAsset", b + "MetaDataAsset") if c in classes), None)
        if not cls:
            skip.append((b, "无类名"))
            continue
        # sid 由 MD4(类名+命名空间+程序集) 计算, 不再依赖 donor
        if a.limit and n >= a.limit:
            break
        n += 1
        if not (WORK / ("ms_%s.bin" % cls)).exists():
            subprocess.run([sys.executable, str(TOOLS / "ggm_ms29.py"), cls],
                           capture_output=True, text=True)
        r = subprocess.run([sys.executable, str(TOOLS / "build_excel29.py"),
                            "--cls", cls, "--asset", b, "--empty"],
                           capture_output=True, text=True, encoding="utf-8")
        if r.returncode:
            skip.append((b, (r.stdout or r.stderr)[-120:]))
            continue
        j = json.loads(r.stdout[r.stdout.index("{"):])
        all_items.append({"asset": b, "cls": cls, "path": p,
                          "file": Path(j["file"]).name, "size": j["size"]})
        built.append(b)
        if n % 20 == 0:
            print("  ...", n, flush=True)
    outp.write_text(json.dumps(all_items, ensure_ascii=False, indent=1), encoding="utf-8")
    print("built", len(built), "skip", len(skip), "total_items", len(all_items))
    for s in skip[:8]:
        print("  [skip]", s[0], s[1])


if __name__ == "__main__":
    main()
