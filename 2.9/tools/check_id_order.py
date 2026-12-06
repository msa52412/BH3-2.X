"""check_id_order.py — 表行文件的硬断言（打包前必跑）

  python tools/check_id_order.py --rows work/B2/weapon29_r92.json \
      --skill-json work/B2/equipskill29_r92.json \
      --fk prop1ID,prop2ID,prop3ID --evo evoID

检查项（任一失败即 exit 1）:
  1) 升序：ID 严格递增（客户端二进制查找不做 Sort，乱序 = 静默未命中）
  2) 唯一：ID 无重复
  3) 首尾键：打印并可选 --expect-first/--expect-last 校验
  4) 外键闭合：--fk 列的每个非零值必须出现在 --skill-json 的 ID 集合里
  5) evo 链尾：非零 evoID 必须指向本表内存在的行（否则 CalculateEvoList 会走空指针）
"""
import argparse
import json
import sys
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", required=True)
    ap.add_argument("--id-field", default="ID")
    ap.add_argument("--skill-json", default="")
    ap.add_argument("--skill-id-field", default="ID")
    ap.add_argument("--fk", default="")
    ap.add_argument("--evo", default="")
    ap.add_argument("--expect-first", type=int, default=0)
    ap.add_argument("--expect-last", type=int, default=0)
    ap.add_argument("--max-report", type=int, default=12)
    a = ap.parse_args()

    rows = json.loads(Path(a.rows).read_text(encoding="utf-8"))
    ids = [int(r[a.id_field]) for r in rows]
    bad = []

    # 1) 升序
    desc = [(ids[i - 1], ids[i]) for i in range(1, len(ids)) if ids[i] <= ids[i - 1]]
    if desc:
        bad.append("非升序 %d 处: %s" % (len(desc), desc[:a.max_report]))
    # 2) 唯一
    dup = sorted({i for i in ids if ids.count(i) > 1}) if len(set(ids)) != len(ids) else []
    if dup:
        bad.append("ID 重复 %d 个: %s" % (len(dup), dup[:a.max_report]))
    # 3) 首尾
    first, last = (ids[0], ids[-1]) if ids else (0, 0)
    if a.expect_first and first != a.expect_first:
        bad.append("首键 %d != 期望 %d" % (first, a.expect_first))
    if a.expect_last and last != a.expect_last:
        bad.append("尾键 %d != 期望 %d" % (last, a.expect_last))

    # 4) 外键
    fk_report = []
    if a.fk and a.skill_json:
        skills = json.loads(Path(a.skill_json).read_text(encoding="utf-8"))
        sk_ids = {int(r[a.skill_id_field]) for r in skills}
        for col in [c.strip() for c in a.fk.split(",") if c.strip()]:
            refs = {int(r.get(col) or 0) for r in rows} - {0}
            miss = sorted(refs - sk_ids)
            fk_report.append((col, len(refs), len(miss), miss[:a.max_report]))
            if miss:
                bad.append("%s 悬空 %d: %s" % (col, len(miss), miss[:a.max_report]))

    # 5) evo 链尾
    evo_report = None
    if a.evo:
        idset = set(ids)
        dangling = [(int(r[a.id_field]), int(r.get(a.evo) or 0)) for r in rows
                    if int(r.get(a.evo) or 0) and int(r.get(a.evo)) not in idset]
        tails = sum(1 for r in rows if int(r.get(a.evo) or 0))
        evo_report = (tails, len(dangling), dangling[:a.max_report])
        if dangling:
            bad.append("evoID 悬空 %d: %s" % (len(dangling), dangling[:a.max_report]))

    print("rows=%d  first=%d  last=%d" % (len(rows), first, last))
    for col, nref, nmiss, sample in fk_report:
        print("  外键 %-10s 引用 %5d  缺失 %3d %s" % (col, nref, nmiss, sample))
    if evo_report:
        print("  %s 非零 %d  悬空 %d %s" % (a.evo, evo_report[0], evo_report[1], evo_report[2]))
    if bad:
        print("FAIL")
        for b in bad:
            print("  -", b)
        sys.exit(1)
    print("PASS 升序/唯一/首尾/外键/evo 全部通过")


if __name__ == "__main__":
    main()
