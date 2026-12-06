"""patch_obb29.py — 在保留全部条目的前提下重建 2.9 OBB，替换版本资源并加入 3b bundle。

  python patch_obb29.py <src.obb> <dst.obb> [--version FILE] [--bundle FILE] [--bundle-name NAME]

只改两处: assets/bin/Data/2b135fea... (StreamingAsbVersion) 与 assets/Asb/android/<bundle>。
其余条目按原压缩方式逐条复制（不修改内容）。
"""
import argparse
import zipfile
from pathlib import Path

VER_ENTRY = "assets/bin/Data/2b135fead748c420b849c73ec5962349"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--version", default=None)
    ap.add_argument("--bundle", default=None)
    ap.add_argument("--bundle-name", default=None)
    a = ap.parse_args()

    ver = Path(a.version).read_bytes() if a.version else None
    bundle = Path(a.bundle).read_bytes() if a.bundle else None
    bname = a.bundle_name or (Path(a.bundle).name if a.bundle else None)

    src = zipfile.ZipFile(a.src)
    out = zipfile.ZipFile(a.dst, "w", zipfile.ZIP_DEFLATED, allowZip64=True)
    changed = []
    for i in src.infolist():
        data = None
        if i.filename == VER_ENTRY and ver is not None:
            data, tag = ver, "replace-version"
        elif i.filename == bname and bundle is not None:
            data, tag = bundle, "replace-bundle"
        if data is None:
            with src.open(i) as f:
                data = f.read()
        zi = zipfile.ZipInfo(i.filename, i.date_time)
        zi.compress_type = i.compress_type
        zi.external_attr = i.external_attr
        zi.internal_attr = i.internal_attr
        zi.create_system = i.create_system
        out.writestr(zi, data)
        if data is not None and i.filename in (VER_ENTRY, bname) and (ver is not None or bundle is not None):
            changed.append((i.filename, len(data)))

    if bundle is not None and bname not in src.namelist():
        zi = zipfile.ZipInfo(bname, (2026, 11, 24, 0, 0, 0))
        zi.compress_type = zipfile.ZIP_STORED
        out.writestr(zi, bundle)
        changed.append((bname, len(bundle)))
    out.close()

    chk = zipfile.ZipFile(a.dst)
    print("entries:", len(src.infolist()), "->", len(chk.infolist()))
    print("changed:", changed)
    print("version_ok:", chk.read(VER_ENTRY) == ver if ver is not None else "n/a")
    print("bundle_ok:", chk.read(bname) == bundle if bundle is not None else "n/a")
    print("->", a.dst)


if __name__ == "__main__":
    main()
