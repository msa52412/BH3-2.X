#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tools/cmdid29.py — 从 2.9 的 dump.cs 抽 CmdId 全表（照 2.4 的 cmdid24.py）

dump.cs 里每个协议类都带嵌套枚举 `public const XxxRsp.CmdId CMD_ID = N;`，
这是权威 cmd 编号表，比 "Req+1" 可靠（Notify 无 Rsp）。

产物 server29/cmdid29.json：
  {"by_id": {"5": "GetPlayerTokenRsp", ...},
   "req_to_rsp": {"4": 5, ...},
   "notify": ["1", ...]}
用法：python tools/cmdid29.py [--show]
"""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DUMP = Path(r"D:/BH3/2.9/_work/dump/dump.cs")
OUT = ROOT / "server29" / "cmdid29.json"

PAT = re.compile(r"public const ([\w\.]+)\.CmdId CMD_ID = (\d+);")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()

    txt = DUMP.read_text(encoding="utf-8", errors="replace")
    pairs = [(n, int(i)) for n, i in PAT.findall(txt)]
    by_name = {}
    for n, i in pairs:
        by_name.setdefault(n, i)

    by_id = {}
    for n, i in pairs:
        by_id.setdefault(str(i), n)
    notify = sorted((str(i) for n, i in pairs if n.endswith("Notify")), key=int)
    req_to_rsp = {}
    for n, i in pairs:
        if not n.endswith("Req"):
            continue
        r = by_name.get(n[:-3] + "Rsp")
        if r is not None:
            req_to_rsp[str(i)] = r

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"by_id": by_id, "req_to_rsp": req_to_rsp,
                               "notify": notify}, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    print(json.dumps({"pairs": len(pairs), "ids": len(by_id),
                      "req_to_rsp": len(req_to_rsp), "notify": len(notify),
                      "out": str(OUT)}, ensure_ascii=False))
    if a.show:
        for k in sorted(by_id, key=int)[:30]:
            print(k, by_id[k])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
