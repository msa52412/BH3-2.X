"""assemble29.py — 形态 B: 把 OBB 的 assets/bin/Data 并入 APK（含预制 map）。

  python assemble29.py [--obb X] [--base Y] [--out Z] [--no-sign]

参考 2.4 src/s6_assemble.py build_b_data_only：ZIP_STORED 复制，去 META-INF 签名，
zipalign -p 4 后用 bh3test.jks v1+v2 签名。
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(r"D:\BH3\2.9")
BH = ROOT / "BH2029"
BASE = ROOT / "com.miHoYo.bh3rdJP.apk"
OBB = BH / "dist" / "main.190.bh3rdJP.prefab.obb"
OUT = BH / "dist" / "bh3rdJP_prefab.apk"
SDK = Path(r"D:\BH3\tools\android-14")
ZIPALIGN, APKSIGNER = SDK / "zipalign.exe", SDK / "apksigner.bat"
KS = Path(r"D:\BH3\2.4\BH2024\work\bh3test.jks")
KS_PASS, ALIAS = "123456", "bh3"
JAVA_HOME = Path(r"C:\Program Files\Java\jdk-17")
SKIP_SIG = (".RSA", ".SF", ".MF", ".DSA", ".EC")


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=str(BASE))
    ap.add_argument("--obb", default=str(OBB))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--no-sign", action="store_true")
    ap.add_argument("--also", default="")   # 逗号分隔的额外 OBB 前缀，如 assets/Video/
    ap.add_argument("--lib", default="", help="替换 lib/x86/libil2cpp.so 的补丁文件")
    a = ap.parse_args()
    outp = Path(a.out)
    raw = outp.with_name(outp.stem + ".unsigned.apk")
    aligned = outp.with_name(outp.stem + ".aligned.apk")

    bz, oz = zipfile.ZipFile(a.base), zipfile.ZipFile(a.obb)
    base_names = {i.filename for i in bz.infolist()}
    prefixes = ["assets/bin/Data/"] + [x for x in a.also.split(",") if x]
    data = [i for i in oz.infolist() if any(i.filename.startswith(pf) for pf in prefixes)]
    replace = {i.filename: i for i in data}
    add = [i for i in data if i.filename not in base_names]
    print("base", len(base_names), "obb bin/Data", len(data), "replace", len(replace), "new", len(add), flush=True)
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_STORED, allowZip64=True) as w:
        for i in bz.infolist():
            low = i.filename.upper()
            if low.startswith("META-INF/") and low.endswith(SKIP_SIG):
                continue
            if a.lib and i.filename == "lib/x86/libil2cpp.so":
                data = Path(a.lib).read_bytes()
                z = zipfile.ZipInfo(i.filename, i.date_time)
                w.writestr(z, data)
                continue
            j = replace.get(i.filename)
            if j is not None:
                with oz.open(j) as f, w.open(zipfile.ZipInfo(i.filename, i.date_time), "w") as o:
                    shutil.copyfileobj(f, o, 1 << 22)
                continue
            with bz.open(i) as f, w.open(zipfile.ZipInfo(i.filename, i.date_time), "w") as o:
                shutil.copyfileobj(f, o, 1 << 22)
        for i in add:
            with oz.open(i) as f, w.open(zipfile.ZipInfo(i.filename, i.date_time), "w") as o:
                shutil.copyfileobj(f, o, 1 << 22)
    print("unsigned", raw.stat().st_size, md5(raw), flush=True)
    subprocess.run([str(ZIPALIGN), "-p", "-f", "4", str(raw), str(aligned)], check=True)
    print("aligned", aligned.stat().st_size, md5(aligned), flush=True)
    if not a.no_sign:
        env = dict(os.environ, JAVA_HOME=str(JAVA_HOME))
        r = subprocess.run([str(APKSIGNER), "sign", "--ks", str(KS), "--ks-pass", f"pass:{KS_PASS}",
                            "--key-pass", f"pass:{KS_PASS}", "--v1-signing-enabled", "true",
                            "--v2-signing-enabled", "true", "--out", str(outp), str(aligned)],
                           capture_output=True, text=True, env=env)
        if r.returncode:
            raise SystemExit(f"apksigner failed: {r.stdout}\n{r.stderr}")
    print("out", outp, outp.stat().st_size, md5(outp), flush=True)


if __name__ == "__main__":
    main()
