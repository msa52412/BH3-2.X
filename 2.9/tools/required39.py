# -*- coding: utf-8 -*-
"""required39.py - 取 HashDataContent 39 个 reader 的资产路径 / T / 元素字段(静态,IDA 伪码)
用法: python required39.py   (需 IDA il2cpp 端口 31338 在线)
产出: work/required39.csv  work/required39_raw.json
规则(K171): 枚举/取字面量一律用 IDA 伪码(decomp),不用顺序扫
"""
import json, re, subprocess, sys, csv, os

IDAC = r"D:\BH3\2.9\_work\ida\idac29.py"
WORK = r"D:\BH3\2.9\BH2029\work"
SLIT = r"D:\BH3\2.9\_work\dump\stringliteral.json"


def ida(*args, timeout=120):
    r = subprocess.run([sys.executable, IDAC, "il2cpp", *args],
                       capture_output=True, text=True, timeout=timeout,
                       encoding="utf-8", errors="ignore")
    out = r.stdout.strip()
    try:
        return json.loads(out)
    except Exception:
        return {"ok": False, "raw": out[:500], "err": r.stderr[:300]}


def names_of(sub):
    j = ida("names", "sub=" + sub)
    return {n["name"]: n["ea"] for n in j.get("names", [])}


def decomp(ea):
    r = subprocess.run([sys.executable, IDAC, "il2cpp", "decomp", "addr=" + ea],
                       capture_output=True, text=True, timeout=120,
                       encoding="utf-8", errors="ignore")
    return r.stdout


def main():
    lits = json.load(open(SLIT, encoding="utf-8"))
    readers = [x.strip() for x in open(os.path.join(WORK, "hash_readers.txt"), encoding="utf-8") if x.strip()]
    rows, raw = [], {}
    for rd in readers:
        row = dict(reader=rd, path="", T="", lit="", status="")
        if rd == "PropObjectData":
            row["status"] = "ASYNC-形态,需单独看(ReloadFromFileAsync)"
            rows.append(row); continue
        ns = names_of("MoleMole." + rd + "$$")
        cc = next((ea for n, ea in ns.items() if n.endswith("$$.cctor")), None)
        lf = next((ea for n, ea in ns.items() if n.endswith("$$LoadFromFile")), None)
        if not cc or not lf:
            row["status"] = "缺 cctor/LoadFromFile: cc=%s lf=%s" % (cc, lf)
            rows.append(row); continue
        c = decomp(cc)
        m = re.findall(r"StringLiteral_(\d+)", c)
        if m:
            idx = int(m[0]); row["lit"] = idx
            row["path"] = lits[idx - 1]["value"] if 0 < idx <= len(lits) else "?"
        l = decomp(lf)
        t = re.findall(r"Method\$MoleMole\.Miscs\.LoadResource_(\w+?)_\(\)", l)
        row["T"] = t[0] if t else ""
        row["has_assetPath_cmp"] = "Y" if re.search(r"assetPath", l) else "N"
        row["status"] = "ok" if row["path"] and row["T"] else "部分"
        raw[rd] = dict(cctor=cc, loadfromfile=lf)
        rows.append(row)
    keys = ["reader", "path", "T", "lit", "has_assetPath_cmp", "status"]
    with open(os.path.join(WORK, "required39.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    json.dump(raw, open(os.path.join(WORK, "required39_raw.json"), "w", encoding="utf-8"), indent=1)
    ok = sum(1 for r in rows if r["status"] == "ok")
    print("done: %d/%d ok" % (ok, len(rows)))
    for r in rows:
        print("%-42s %-46s %-34s %s" % (r["reader"], r["path"], r["T"], r["status"]))


if __name__ == "__main__":
    main()
