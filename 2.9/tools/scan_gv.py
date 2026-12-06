"""scan_gv.py — 机械扫描 GlobalVars 静态区 +0xD/+0xE 的字节写点

用法: python scan_gv.py [--ida-idac29 PATH]
输出: 每个命中 (函数地址, 函数名, 指令地址, 反汇编)
"""
import subprocess
import sys
from pathlib import Path

IDAC = Path(r"D:\BH3\2.9\_work\ida\idac29.py")
BASE = "MoleMole.GlobalVars_TypeInfo"

# 1) 取 TypeInfo 地址
def eval_code(code):
    r = subprocess.run([sys.executable, str(IDAC), "il2cpp", "eval", "code=" + code],
                       capture_output=True, encoding="utf-8", errors="replace")
    return r.stdout


def main():
    import json
    out = eval_code("hex(__import__('idc').get_name_ea_simple('%s'))" % BASE)
    ea = json.loads(out)["value"]
    print("TypeInfo addr:", ea)
    # 2) 取引用它的函数集合
    code = ("sorted({__import__('ida_funcs').get_func(x.frm).start_ea for x in "
            "__import__('idautils').XrefsTo(int(%s,16)) "
            "if __import__('ida_funcs').get_func(x.frm)})" % ea)
    out2 = eval_code(code)
    funcs = json.loads(out2)["value"]
    if isinstance(funcs, str):
        funcs = json.loads(funcs)
    print("functions referencing:", len(funcs))

    # 3) 在这些函数里找 byte 写 +0Dh/+0Eh
    code2 = (
        "(lambda F: [(hex(f.start_ea), __import__('idc').get_func_name(f.start_ea), hex(ea), "
        "__import__('idc').GetDisasm(ea)) for f in F for ea in __import__('idautils').Heads(f.start_ea, f.end_ea) "
        "if 'byte ptr' in __import__('idc').GetDisasm(ea) and "
        "('+0Dh' in __import__('idc').GetDisasm(ea) or '+0Eh' in __import__('idc').GetDisasm(ea) "
        "or '+0dh' in __import__('idc').GetDisasm(ea) or '+0eh' in __import__('idc').GetDisasm(ea))])"
        "([__import__('ida_funcs').get_func(a) for a in [%s]])" % ",".join(str(int(x)) for x in funcs)
    )
    out3 = eval_code(code2)
    try:
        hits = json.loads(out3)["value"]
    except Exception:
        print(out3[:800])
        return
    if isinstance(hits, str):
        print(hits)
        return
    print("hits:", len(hits))
    for h in hits:
        print(h)


if __name__ == "__main__":
    main()
