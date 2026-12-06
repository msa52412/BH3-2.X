"""check_json29.py — 2.4 文本表 -> 2.9 可解析 JSON 的预检

  去 // 注释（跳过字符串内）、去尾逗号，再 json.loads。
  输出：去掉的注释行数、字符数、顶层键数、是否合法。

用法: python check_json29.py <file> [--out 清洗后文件]
"""
import argparse
import json
import re
import sys
from pathlib import Path


def strip_comments(s: str):
    out = []
    i, n = 0, len(s)
    in_str = False
    esc = False
    removed = 0
    block = 0
    while i < n:
        c = s[i]
        if in_str:
            out.append(c)
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            out.append(c)
            i += 1
            continue
        if c == "/" and i + 1 < n and s[i + 1] == "/":
            j = s.find("\n", i)
            j = n if j < 0 else j
            # 整行都是注释时保留换行，避免行号错乱
            line_start = s.rfind("\n", 0, i) + 1
            if s[line_start:i].strip() == "":
                out.append("\n")
            removed += 1
            i = j
            continue
        if c == "/" and i + 1 < n and s[i + 1] == "*":
            j = s.find("*/", i + 2)
            j = n if j < 0 else j + 2
            block += 1
            out.append("\n")
            i = j
            continue
        out.append(c)
        i += 1
    return "".join(out), removed, block


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    p = Path(a.path)
    raw = p.read_text(encoding="utf-8")
    t, removed, block = strip_comments(raw)
    t2, ntrail = re.subn(r",(\s*[}\]])", r"\1", t)
    print("file      :", p)
    print("bytes     :", len(raw.encode("utf-8")), " chars:", len(raw), " lines:", raw.count("\n") + 1)
    print("comments  : // =", removed, " /* */ =", block, " trailing_commas_fixed:", ntrail)
    try:
        d = json.loads(t2)
        print("json      : OK  top_level_keys:", len(d) if isinstance(d, dict) else type(d).__name__)
        if isinstance(d, dict):
            print("first keys:", list(d)[:8])
    except Exception as e:  # noqa: BLE001
        print("json      : FAIL", e)
        pos = getattr(e, "pos", 0)
        print("context   :", repr(t2[max(0, pos - 120):pos + 120]))
        return 1
    if a.out:
        Path(a.out).write_text(t2, encoding="utf-8")
        print("cleaned   ->", a.out, len(t2.encode("utf-8")), "B")
    return 0


sys.exit(main())