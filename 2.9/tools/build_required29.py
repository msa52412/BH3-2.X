"""build_required29.py — 批量造 38 张必需表的空表(B 集)

  python build_required29.py --limit 20        # 只造前 20 张(--limit 0 = 全部)
  python build_required29.py --skip AvatarData # 跳过已完成的

产物: work/required_items.json(供 serve29_batch --excel 使用)
"""
import argparse
import csv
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
    ap.add_argument("--skip", action="append", default=[])
    ap.add_argument("--out", default=str(WORK / "required_items.json"))
    a = ap.parse_args()

    rows = list(csv.DictReader(open(WORK / "required39_targets.csv", encoding="utf-8-sig")))
    dm = json.loads((WORK / "donor_meta.json").read_text(encoding="utf-8"))
    prev = set()
    outp = Path(a.out)
    if outp.exists():
        prev = {x["asset"] for x in json.loads(outp.read_text(encoding="utf-8"))}
    done, skip = [], []
    started = 0
    for r in rows:
        asset = r["path"].split("/")[-1]
        cls = r["T"]
        if asset in a.skip or asset == "AvatarData" or asset in prev:
            continue
        if a.limit and started >= a.limit:
            break
        if asset not in dm:
            skip.append({"asset": asset, "cls": cls, "why": "donor_meta 无 sid"})
            continue
        started += 1
        if not (WORK / ("ms_%s.bin" % cls)).exists():
            subprocess.run([sys.executable, str(TOOLS / "ggm_ms29.py"), cls],
                           capture_output=True, text=True)
        r2 = subprocess.run([sys.executable, str(TOOLS / "build_excel29.py"),
                             "--cls", cls, "--asset", asset, "--empty"],
                            capture_output=True, text=True, encoding="utf-8")
        if r2.returncode:
            skip.append({"asset": asset, "cls": cls, "why": (r2.stdout or r2.stderr)[-200:]})
            continue
        j = json.loads(r2.stdout[r2.stdout.index("{"):])
        done.append({"asset": asset, "cls": cls, "path": r["path"],
                     "file": Path(j["file"]).name, "size": j["size"]})
        print("[ok] %-38s %-34s %5d" % (asset, cls, j["size"]))

    all_items = (json.loads(outp.read_text(encoding="utf-8")) if outp.exists() else []) + done
    outp.write_text(json.dumps(all_items, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\nbuilt", len(done), "skipped", len(skip), "->", a.out)
    for s in skip:
        print("  [skip]", s["asset"], s["why"][:80])


if __name__ == "__main__":
    main()
