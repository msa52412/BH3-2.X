"""cabguard29.py — CAB 名唯一性守卫（K109）

规则: 同一 DataVersion 内所有包的 SerializedFile(CAB) 名必须互不相同，
      否则 Unity 报 "another AssetBundle with the same files is already loaded"。

用法:
  from cabguard29 import ensure_unique, record
  ensure_unique("CAB-xxxx")            # 冲突则 raise
  record(name, cab, note="")           # 登记

注册表: BH2029/rules/cab_registry.json
  {"entries": [{"name","cab","status":"ok|violation","note","ts"}]}
"""
import json
import time
from pathlib import Path

REG = Path(__file__).resolve().parent.parent / "rules" / "cab_registry.json"


def _load():
    if REG.exists():
        return json.loads(REG.read_text(encoding="utf-8"))
    return {"entries": []}


def _save(d):
    REG.parent.mkdir(parents=True, exist_ok=True)
    REG.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def violations():
    return [e for e in _load()["entries"] if e.get("status") == "violation"]


def ensure_unique(cab, name=""):
    """若 cab 已被**其他**包占用 -> raise RuntimeError（K109 断言）"""
    for e in _load()["entries"]:
        if e["cab"] == cab and e.get("name") != name:
            raise RuntimeError(
                "K109 违规: CAB %s 已被 %s 占用（当前 %s）" % (cab, e.get("name"), name))
    return True


def record(name, cab, status="ok", note=""):
    d = _load()
    for e in d["entries"]:
        if e["name"] == name:
            e.update({"cab": cab, "status": status, "note": note,
                      "ts": time.strftime("%Y-%m-%d %H:%M")})
            _save(d)
            return e
    e = {"name": name, "cab": cab, "status": status, "note": note,
         "ts": time.strftime("%Y-%m-%d %H:%M")}
    d["entries"].append(e)
    _save(d)
    return e


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "list":
        for e in _load()["entries"]:
            print("%-14s %-40s %-10s %s" % (e["name"], e["cab"], e["status"], e.get("note", "")))
    else:
        print("usage: python cabguard29.py list")