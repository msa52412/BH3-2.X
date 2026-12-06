"""serve29_batch.py — 用同一把 key/iv/salt 批量加密并重建 DataVersion

  python serve29_batch.py --seed 29

要点: DV 只有一行 keyline(第 0 行), 所以**所有条目必须用同一把 key 加密**;
build_sm29 每次随机 key 会把旧条目弄成"下载后解不开"(现象: 客户端反复重下 miscdata/stringmap 但不落盘)。

条目表见 ITEMS(明文包, N, APS)。全部用 seed 派生同一把 key/iv/salt。
"""
import argparse
import hashlib
import hmac
import io
import json
import os
import random
import sys
from pathlib import Path

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.asymmetric import padding as apad, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

ROOT = Path(r"D:\BH3\2.9")
BH = ROOT / "BH2029"
AB = BH / "server29" / "ab" / "data" / "android_compressed"
RSA_TXT = BH / "work" / "rsa29_pub.txt"
DV_TEMPLATE = Path(r"D:\BH3\2.4\_24net\asset_bundle\data\android_compressed\DataVersion.unity3d")

ITEMS = [
    ("dist/channel3_cab.unity3d", "channel",
     ["Assets/Data/ChannelSettings", "Data/ChannelSettings"]),
    ("dist/lua_cab.unity3d", "lua",
     ["Assets/Data/LuaHackConfig", "Data/LuaHackConfig"]),
    ("dist/miscdata_r90r_cab.unity3d", "miscdata",
     ["Assets/Data/MiscData", "Data/MiscData"]),
    ("dist/stage19_cab.unity3d", "stage",
     ["_ExcelOutputAsset/StageReviveCostData"]),
    ("dist/stringmap_v13.unity3d", "stringmap",
     ["Assets/Resources/_baked/stringmap.asset", "_Baked/StringMap"]),
]


def load_pub():
    n, e = RSA_TXT.read_text(encoding="utf-8").split()
    return rsa.RSAPublicNumbers(int(e), int(n)).public_key()


def pack(plain, pub, key, iv, salt):
    keyline = pub.encrypt(key + iv + salt, apad.PKCS1v15()).hex()
    p = padding.PKCS7(128).padder()
    buf = p.update(plain) + p.finalize()
    enc = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    body = enc.update(buf) + enc.finalize()
    crc = hmac.new(salt, body, hashlib.sha1).hexdigest().upper()
    return keyline, body, crc


def xor(data):
    return bytes(b ^ 0xA5 for b in data)


def build_dataver(out_dir, keyline, entries):
    import UnityPy
    plain = xor(DV_TEMPLATE.read_bytes())
    assert plain[:7] == b"UnityFS"
    text = keyline + "\n" + "".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) + "\n"
                                    for e in entries)
    env = UnityPy.load(io.BytesIO(plain))
    hit = 0
    for o in env.objects:
        if o.type.name != "TextAsset":
            continue
        tree = o.read_typetree()
        if tree.get("m_Name") != "PackageVersion":
            continue
        tree["m_Script"] = text
        o.save_typetree(tree)
        hit += 1
    if not hit:
        raise SystemExit("模板无 PackageVersion")
    bf = env.files[list(env.files.keys())[0]]
    out = xor(bf.save(packer="lz4"))
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / "DataVersion.unity3d"
    p.write_bytes(out)
    return p, len(out), hit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=29)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--baked", default="", help="baked_items_bN.json: 追加 _Baked 条目")
    ap.add_argument("--item", action="append", default=[], help="附加条目: <plain>:<name>:<aps1|aps2>")
    ap.add_argument("--excel", action="append", default=[], help="required_items.json/all_items.json 可多次")
    a = ap.parse_args()

    random.seed(a.seed)
    key = bytes(random.getrandbits(8) for _ in range(32))
    iv = bytes(random.getrandbits(8) for _ in range(16))
    salt = bytes(random.getrandbits(8) for _ in range(8))
    pub = load_pub()

    items = list(ITEMS)
    if a.baked:
        bp = Path(a.baked)
        if not bp.exists():
            bp = BH / "work" / a.baked
        if not bp.exists():
            bp = BH / a.baked
        bj = json.loads(bp.read_text(encoding="utf-8"))
        for i, it in enumerate(bj):
            items.append(("dist/" + it["file"], "bk%02d" % (i + 1),
                          ["Assets/AsbRes/_Baked/" + it["asset"], "_Baked/" + it["asset"]]))
        print("[baked] +%d 条目" % len(bj))

    _seen = set()
    _gl = [0]
    for xf in a.excel:
        ep = Path(xf)
        if not ep.exists():
            ep = BH / "work" / a.excel
        ej = json.loads(ep.read_text(encoding="utf-8"))
        k = 0
        for it in ej:
            if it["path"] in _seen:
                continue
            _seen.add(it["path"])
            k += 1
            _gl[0] += 1
            items.append(("dist/" + it["file"], "ex%03d" % _gl[0], [it["path"]]))
        print("[excel] %s +%d 条目" % (Path(xf).name, k))

    for it in a.item:
        rel, nm, aps = it.split(":", 2)
        items.append((rel, nm, [x for x in aps.split("|") if x]))
        print("[item] +", nm, aps)

    # 去重(同一明文只上一次)
    _u, _ded = set(), []
    for rel, nm, aps in items:
        if rel in _u:
            continue
        _u.add(rel); _ded.append((rel, nm, aps))
    items = _ded

    entries, keyline, rows = [], None, []
    for rel, name, aps in items:
        plain = (BH / rel).read_bytes()
        kl, body, crc = pack(plain, pub, key, iv, salt)
        keyline = kl
        fname = "%s_%s" % (name, crc)
        if not a.dry:
            (AB / fname).write_bytes(body)
        e = {"N": name, "CS": len(body), "CRC": crc, "PN": [], "ULM": 1, "DLM": 1,
             "BT": 0, "APS": aps, "R": 0, "RD": ""}
        entries.append(e)
        rows.append({"file": fname, "size": len(body), "plain": rel, "plain_size": len(plain)})

    # ---- 下发前全局断言: CAB 唯一 + 容器键含裸小写(K1/K3) ----
    import UnityPy
    seen = {}
    for rel, name, aps in items:
        env = UnityPy.load(str(BH / rel))
        bf = list(env.files.values())[0]
        for cab in bf.files:
            if cab in seen and seen[cab] != rel:
                raise SystemExit("K3 违规: CAB %s 同时出现在 %s 与 %s" % (cab, seen[cab], rel))
            seen[cab] = rel
        ab = [o for o in env.objects if o.type.name == "AssetBundle"][0].read()
        keys = [c[0] for c in ab.m_Container]
        for ap in aps:
            lk = ap.lower()
            need3 = lk if lk.startswith("assets/") else "assets/" + lk
            for need in (ap, lk, need3):
                if need not in keys:
                    raise SystemExit("K1 违规: %s 的容器键缺 %r (现有 %s)" % (rel, need, keys))
    _names = [n for _, n, _ in items]
    if len(set(_names)) != len(_names):
        dup = [n for n in set(_names) if _names.count(n) > 1]
        raise SystemExit("条目名重复(客户端会丢包): %s" % dup[:5])
    print("[assert] CAB 唯一 OK (%d 个包), 容器键 OK, 条目名唯一 OK" % len(seen))

    print(json.dumps({"seed": a.seed, "keyline_len": len(keyline), "items": rows},
                     ensure_ascii=False, indent=1))
    if a.dry:
        return
    p, n, hit = build_dataver(AB, keyline, entries)
    print("[dv]", p, n, "B textassets=%d entries=%d" % (hit, len(entries)))
    (BH / "work" / "dv_all.json").write_text(json.dumps(entries, ensure_ascii=False, indent=1),
                                             encoding="utf-8")


if __name__ == "__main__":
    main()

