"""add_assets29.py — p7：只往 APK 里加 assets/Video（不加 bin/Data），单变量。

  python add_assets29.py [--prefix assets/Video] [--out ...] [--no-sign]
"""
import argparse, hashlib, os, shutil, subprocess, zipfile
from pathlib import Path

ROOT = Path(r"D:\BH3\2.9"); BH = ROOT / "BH2029"
BASE = ROOT / "com.miHoYo.bh3rdJP.apk"
OBB = ROOT / "main.190.com.miHoYo.bh3rdJP.obb"
OUT = BH / "dist" / "bh3rdJP_video.apk"
SDK = Path(r"D:\BH3\tools\android-14")
KS = Path(r"D:\BH3\2.4\BH2024\work\bh3test.jks")
SKIP = (".RSA", ".SF", ".MF", ".DSA", ".EC")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", default="assets/Video/")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--no-sign", action="store_true")
    a = ap.parse_args()
    outp = Path(a.out)
    raw = outp.with_name(outp.stem + ".unsigned.apk")
    aligned = outp.with_name(outp.stem + ".aligned.apk")

    bz, oz = zipfile.ZipFile(BASE), zipfile.ZipFile(OBB)
    extra = [i for i in oz.infolist() if i.filename.startswith(a.prefix)]
    print("base", len(bz.infolist()), "extra", len(extra), "bytes", sum(i.file_size for i in extra), flush=True)
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_STORED, allowZip64=True) as w:
        for i in bz.infolist():
            low = i.filename.upper()
            if low.startswith("META-INF/") and low.endswith(SKIP):
                continue
            with bz.open(i) as f, w.open(zipfile.ZipInfo(i.filename, i.date_time), "w") as o:
                shutil.copyfileobj(f, o, 1 << 22)
        for i in extra:
            with oz.open(i) as f, w.open(zipfile.ZipInfo(i.filename, i.date_time), "w") as o:
                shutil.copyfileobj(f, o, 1 << 22)
    print("unsigned", raw.stat().st_size, flush=True)
    subprocess.run([str(SDK / "zipalign.exe"), "-p", "-f", "4", str(raw), str(aligned)], check=True)
    if not a.no_sign:
        env = dict(os.environ, JAVA_HOME=r"C:\Program Files\Java\jdk-17")
        r = subprocess.run([str(SDK / "apksigner.bat"), "sign", "--ks", str(KS),
                            "--ks-pass", "pass:123456", "--key-pass", "pass:123456",
                            "--v1-signing-enabled", "true", "--v2-signing-enabled", "true",
                            "--out", str(outp), str(aligned)], capture_output=True, text=True, env=env)
        if r.returncode:
            raise SystemExit(r.stdout + r.stderr)
    print("out", outp, outp.stat().st_size, hashlib.md5(outp.read_bytes()).hexdigest(), flush=True)


if __name__ == "__main__":
    main()
