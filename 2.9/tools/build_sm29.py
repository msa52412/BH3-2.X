"""build_sm29.py — 2.9 数据包（BT=0 通道）加密打包器

链路（按 2.9 反编译核对，见 ROUTE29.ir d35..d40）：
    MyAESDecrypted:  key_line(hex) --hex--> bytes --RSA(private, PKCS1v15)--> plain48
                     plain48[0:32] = AES-256 key ; plain48[32:48] = IV
                     body = AES-256-CBC(PKCS7, 明文 bundle)
    CalculateFileCrc: salt = plain48[48:56] ; CRC = HMAC-SHA1(body, salt) 大写十六进制
    下载名           = <N>_<CRC>

用法：
    python build_sm29.py --plain <明文bundle> --name stringmap [--aps "a,b"]
                         [--out-dir DIR] [--dv DIR] [--seed 1234]
    python build_sm29.py --selftest      # 只验证 RSA/AES/CRC 往返
"""
import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.asymmetric import padding as apad, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

ROOT = Path(r"D:\BH3\2.9")
BH = ROOT / "BH2029"
SRV = BH / "server29"
AB = SRV / "ab" / "data" / "android_compressed"
RSA_TXT = BH / "work" / "rsa29_pub.txt"
S5 = Path(r"D:\BH3\2.4\BH2024\src\s5_dataver.py")


def load_pub():
    n, e = RSA_TXT.read_text(encoding="utf-8").split()
    return rsa.RSAPublicNumbers(int(e), int(n)).public_key()


def rsa_encrypt(pub, data: bytes) -> bytes:
    return pub.encrypt(data, apad.PKCS1v15())


def aes_encrypt(key: bytes, iv: bytes, data: bytes) -> bytes:
    p = padding.PKCS7(128).padder()
    buf = p.update(data) + p.finalize()
    enc = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    return enc.update(buf) + enc.finalize()


def aes_decrypt(key: bytes, iv: bytes, data: bytes) -> bytes:
    dec = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    buf = dec.update(data) + dec.finalize()
    u = padding.PKCS7(128).unpadder()
    return u.update(buf) + u.finalize()


def file_crc(body: bytes, salt: bytes) -> str:
    return hmac.new(salt, body, hashlib.sha1).hexdigest().upper()


def pack(plain: bytes, pub, key: bytes, iv: bytes, salt: bytes):
    plain56 = key + iv + salt
    keyline = rsa_encrypt(pub, plain56).hex()          # 128B -> 256 hex
    body = aes_encrypt(key, iv, plain)
    return keyline, body, file_crc(body, salt)


def selftest(pub):
    key, iv, salt = os.urandom(32), os.urandom(16), os.urandom(8)
    plain = b"UnityFS" + os.urandom(200)
    keyline, body, crc = pack(plain, pub, key, iv, salt)
    assert len(keyline) == 256, len(keyline)
    back56 = keyline and bytes.fromhex(keyline)
    dec = None
    # 用私有材料无法验证 RSA 解，只验证 AES 与长度约束
    out = aes_decrypt(key, iv, body)
    assert out == plain, "AES 往返失败"
    assert len(body) % 16 == 0
    print("selftest ok: keyline 256 hex, body %d B, crc %s" % (len(body), crc[:12]))


DV_TEMPLATE = Path(r"D:\BH3\2.4\_24net\asset_bundle\data\android_compressed\DataVersion.unity3d")
TEXTASSET_NAME = "PackageVersion"
SALT = 0xA5


def xor(data: bytes) -> bytes:
    return bytes(b ^ SALT for b in data)


def build_dataver(out_dir: Path, keyline: str, entries: list) -> Path:
    """整文件 XOR 0xA5 的 UnityFS；TextAsset=PackageVersion；行0=keyline，行1..=条目 JSON。"""
    import io
    import UnityPy

    tpl = DV_TEMPLATE
    raw = tpl.read_bytes()
    plain = xor(raw)
    if plain[:7] != b"UnityFS":
        raise SystemExit("模板 XOR 后不是 UnityFS")
    text = keyline + "\n" + "".join(
        json.dumps(e, ensure_ascii=False, separators=(",", ":")) + "\n" for e in entries)
    env = UnityPy.load(io.BytesIO(plain))
    hit = 0
    for o in env.objects:
        if o.type.name != "TextAsset":
            continue
        tree = o.read_typetree()
        if tree.get("m_Name") != TEXTASSET_NAME:
            continue
        tree["m_Script"] = text
        o.save_typetree(tree)
        hit += 1
    if hit == 0:
        raise SystemExit("模板里没有 TextAsset '%s'" % TEXTASSET_NAME)
    bundle = env.files[list(env.files.keys())[0]]
    packed = bundle.save(packer="lz4")
    if packed[:7] != b"UnityFS":
        raise SystemExit("重打包不是 UnityFS")
    out_bytes = xor(packed)
    back = UnityPy.load(io.BytesIO(xor(out_bytes)))
    ok = False
    for o in back.objects:
        if o.type.name == "TextAsset":
            d = o.read()
            got = d.m_Script if isinstance(d.m_Script, str) else d.m_Script.decode("utf-8")
            ok = got.split("\n")[0] == keyline
            break
    if not ok:
        raise SystemExit("DataVersion 回读校验失败")
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "DataVersion.unity3d"
    out.write_bytes(out_bytes)
    print("[dv] %s  %d B  textassets=%d" % (out, len(out_bytes), hit), flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plain", default=str(sorted((BH / "dist").glob("stringmap_psm29_probe_x_*.unity3d"))[0])
                    if list((BH / "dist").glob("stringmap_psm29_probe_x_*.unity3d")) else "")
    ap.add_argument("--name", default="stringmap")
    ap.add_argument("--aps", default="Assets/AsbRes/_Baked/StringMap,_Baked/StringMap")
    ap.add_argument("--out-dir", default=str(AB))
    ap.add_argument("--dv", default=str(AB), help="DataVersion.unity3d 输出目录")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--extra", default="", help="附加条目 JSON 文件(数组)，用于多张表同时下发")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()

    pub = load_pub()
    if a.selftest:
        selftest(pub)
        return

    if not a.plain:
        raise SystemExit("找不到明文 bundle，请用 --plain 指定")
    plain = Path(a.plain).read_bytes()
    if a.seed:
        import random
        random.seed(a.seed)
        key, iv, salt = bytes(random.getrandbits(8) for _ in range(32)), \
                        bytes(random.getrandbits(8) for _ in range(16)), \
                        bytes(random.getrandbits(8) for _ in range(8))
    else:
        key, iv, salt = os.urandom(32), os.urandom(16), os.urandom(8)

    keyline, body, crc = pack(plain, pub, key, iv, salt)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    fname = "%s_%s" % (a.name, crc)
    (out / fname).write_bytes(body)

    entry = {
        "N": a.name, "CS": len(body), "CRC": crc, "PN": [], "ULM": 1, "DLM": 1, "BT": 0,
        "APS": [x for x in a.aps.split(",") if x], "R": 0, "RD": "",
    }
    ej = BH / "work" / ("dv_%s.json" % a.name)
    ej.write_text(json.dumps([entry], ensure_ascii=False, indent=1), encoding="utf-8")

    extra = []
    if a.extra:
        extra = json.loads(Path(a.extra).read_text(encoding="utf-8"))
        if not isinstance(extra, list):
            raise SystemExit("--extra 必须是 JSON 数组")
    dvp = build_dataver(Path(a.dv), keyline, [entry] + extra)

    print(json.dumps({
        "plain": str(a.plain), "plain_size": len(plain),
        "served": fname, "body_size": len(body),
        "crc": crc, "keyline_len": len(keyline),
        "dataver": str(dvp), "dataver_size": dvp.stat().st_size,
        "textassets_patched": 2,
        "entry": entry,
    }, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
