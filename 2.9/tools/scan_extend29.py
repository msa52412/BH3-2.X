"""scan_extend29.py — 机械扫描 *ReaderExtend.LoadFromFileAndBuildMap 的"空表安全性"

判据(指令级启发式, 不是 L3 伪码):
  1) null-safety : 调用 GetItemList 后是否先 test/cmp 再解引用 (无守卫 => null 会 NRE)
  2) empty-safety: 是否存在 get_Count / 枚举 + 循环结构 (有循环 => 空表 0 次迭代, 安全)
  3) first-elem  : 是否有 get_Item(0) / First() (有 => 空表必炸)
  4) dup-key     : Dictionary.Add 次数 (>=1 => 真数据需保证键唯一)

校准: AvatarMetaDataReaderExtend 已知 L3 行为 = null 不安全 / 空表安全 / 键需唯一。

输出: work/extend_scan.csv  + 控制台表
"""
import csv
import json
import sys
from pathlib import Path

from capstone import Cs, CS_ARCH_X86, CS_MODE_32
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_OP_REG, X86_REG_EAX

ROOT = Path(r"D:\BH3\2.9")
SO = ROOT / "BH2029" / "work" / "lib_patched" / "libil2cpp_x86.so"
SCRIPT = ROOT / "_work" / "dump" / "script.json"
OUT = ROOT / "BH2029" / "work" / "extend_scan.csv"

md = Cs(CS_ARCH_X86, CS_MODE_32)
md.detail = True


def load_syms():
    d = json.loads(SCRIPT.read_text(encoding="utf-8"))
    ms = d["ScriptMethod"]
    addr2name, addrs = {}, []
    for m in ms:
        a = m["Address"]
        addr2name.setdefault(a, m["Name"])
        addrs.append(a)
    addrs = sorted(set(addrs))
    return addr2name, addrs


def resolve(target, addr2name):
    for d in (0, -1, 1, -2, 2, 4):
        n = addr2name.get(target + d)
        if n:
            return n
    return None


def fend(start, addrs):
    import bisect
    i = bisect.bisect_right(addrs, start)
    return addrs[i] if i < len(addrs) else start + 8192


def scan(code, start, end, addr2name):
    """关键: il2cpp 的 null 检查常编成 `test eax,eax; je <冷尾>` —— 跳到函数体之外的冷块,
    冷块第一条指令就是抛 NRE 的调用。所以判据 = je 目标是否落在**最后一个 ret 之后**。"""
    res = {"getitemlist": 0, "null": "n/a", "deref_after": False, "getcount": 0,
           "loop": 0, "first_elem": 0, "add": 0, "loadfromfile": 0, "calls": []}
    ins = list(md.disasm(code[start:end], start))
    rets = [x.address for x in ins if x.mnemonic == "ret"]
    last_ret = max(rets) if rets else end
    for i, x in enumerate(ins):
        if x.mnemonic != "call":
            continue
        if not x.operands or x.operands[0].type != X86_OP_IMM:
            continue
        nm = resolve(x.operands[0].imm, addr2name) or ("@%x" % x.operands[0].imm)
        res["calls"].append(nm)
        if "GetItemList" in nm:
            res["getitemlist"] += 1
            # 找紧跟的 test/cmp + je
            verdict = "no-guard"
            for y in ins[i + 1:i + 4]:
                if y.mnemonic in ("test", "cmp"):
                    for z in ins[i + 1:i + 5]:
                        if z.mnemonic in ("je", "jz", "jne", "jnz") and z.operands:
                            tgt = z.operands[0].imm
                            verdict = "guard->throw(NRE)" if tgt > last_ret else "guard->skip(safe)"
                            break
                    break
                if y.mnemonic.startswith("mov") and len(y.operands) >= 2:
                    src = y.operands[1]
                    if src.type == X86_OP_MEM and src.mem.base == X86_REG_EAX:
                        res["deref_after"] = True
                        verdict = "UNSAFE(deref)"
                        break
            if res["null"] == "n/a":
                res["null"] = verdict
        elif "get_Count" in nm:
            res["getcount"] += 1
        elif nm.endswith("MoveNext") or "GetEnumerator" in nm:
            res["loop"] += 1
        elif "get_Item" in nm:
            if i > 0:
                pp = ins[i - 1]
                if pp.mnemonic == "push" and pp.operands and pp.operands[0].type == X86_OP_IMM                         and pp.operands[0].imm == 0:
                    res["first_elem"] += 1
        elif "First" in nm and "Enumerable" in nm:
            res["first_elem"] += 1
        elif "Dictionary" in nm and nm.endswith("$$Add"):
            res["add"] += 1
        elif nm.endswith("$$LoadFromFile"):
            res["loadfromfile"] += 1
    return res


def main():
    addr2name, addrs = load_syms()
    so = SO.read_bytes()
    d = json.loads(SCRIPT.read_text(encoding="utf-8"))
    targets = [m for m in d["ScriptMethod"]
               if "ReaderExtend$$LoadFromFileAndBuildMap" in m["Name"]
               or "ReaderExtend$$LoadFromFile" in m["Name"]
               or "ReaderExtend$$InitFromReader" in m["Name"]
               or "ReaderExtend$$InitExtendData" in m["Name"]
               or "ReaderExtend$$LoadFromFileAndInitData" in m["Name"]
               or "ReaderExtend$$InitLocationMap" in m["Name"]]
    seen, rows = set(), []
    for m in targets:
        key = (m["Name"], m["Address"])
        if key in seen:
            continue
        seen.add(key)
        cls = m["Name"].split("$$")[0].split(".")[-1]
        base = cls.replace("ReaderExtend", "")
        r = scan(so, m["Address"], fend(m["Address"], addrs), addr2name)
        # 归类
        if r["first_elem"]:
            empty = "NRE(first-elem)"
        elif r["loop"] or r["getcount"]:
            empty = "empty-ok"
        else:
            empty = "unknown(no-loop)"
        null = r["null"] if r["getitemlist"] else "n/a"
        dup = "dup-risk(%d)" % r["add"] if r["add"] else "-"
        # 消费表(按 base reader 名猜)
        table = "_ExcelOutputAsset/" + base.replace("MetaDataReader", "Data").replace("DataReader", "Data") \
            if base else "?"
        rows.append({"cls": cls, "method": m["Name"].split("$$")[1], "addr": hex(m["Address"]),
                     "bytes": 0, "getitemlist": r["getitemlist"], "null": null, "empty": empty,
                     "dupkey": dup, "table_guess": table, "add": r["add"],
                     "loadfromfile": r["loadfromfile"]})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    # 只打印有 BuildMap 的
    print("%-52s %-6s %-17s %-16s %-8s" % ("class", "getL", "null", "empty", "add"))
    for r in rows:
        if r["method"] not in ("LoadFromFileAndBuildMap", "LoadFromFile", "LoadFromFileAndInitData"):
            continue
        print("%-52s %-6d %-17s %-16s %-8d" % (r["cls"], r["getitemlist"], r["null"], r["empty"], r["add"]))
    print("\n->", OUT, len(rows))


if __name__ == "__main__":
    main()
