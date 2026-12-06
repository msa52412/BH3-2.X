"""build_baked_batch.py — 批量造 `_Baked/*` 容器(空 payload)并产出下发清单

  python build_baked_batch.py --batch 1     # 11 个
  python build_baked_batch.py --batch 2     # 余下
  python build_baked_batch.py --list        # 只打印分组

类归属依据(直证, 2.4 donor_baked 的 114 记录 + 载荷内 m_Name):
  PackedConfigContainer        sid 78cd8da9..  oth 81e51b23..   16 个(含 BakedPropData / BakedMiscDataCombined)
  PackedIndexConfigContainer   sid b37d2a74..  oth c6664d33..   5 个(5 个 BakedConfig*/Mixin)
  PackedStringMap              sid 95b6cf3a..  oth 33fdc204..   1 个(StringMap, 已完成)
`BakedLineLinkDescData` 在 2.4 donor 里没有 -> 先按 config 试(类型不符时 LoadResource 会返 0, 可观测)。
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
BH = TOOLS.parent
WORK = BH / "work"

IDX = "PackedIndexConfigContainer"
CFG = "PackedConfigContainer"

# (batch, asset, cls)
ITEMS = [
    (1, "BakedConfigEntityAttackEffect", IDX),
    (1, "BakedConfigEntityAttackProperty", IDX),
    (1, "BakedConfigEntityCameraShake", IDX),
    (1, "BakedGrenadesMixinArgument", IDX),
    (1, "BakedHitExplodeTracingBulletMixinArgument", IDX),
    (1, "BakedMiscDataCombined", CFG),
    (1, "BakedGrandKeyBuffData", CFG),
    (1, "BakedLevelStasticsData", CFG),
    (1, "BakedMonsterData", CFG),
    (1, "BakedMPEquipSkillData", CFG),
    (1, "BakedNewbieBattleBuffData", CFG),
    (2, "BakedAbilityData", CFG),
    (2, "BakedAvatarData", CFG),
    (2, "BakedCardSkillData", CFG),
    (2, "BakedEquipSkillData", CFG),
    (2, "BakedGalTouchData", CFG),
    (2, "BakedLineLinkDescData", CFG),   # 2.4 donor 缺失, 类归属待验
    (2, "BakedPropData", CFG),
    (2, "BakedSharedAnimEventData", CFG),
    (2, "BakedSpecialBuffData", CFG),
    (2, "BakedTeamBuffData", CFG),
    (2, "BakedWeaponData", CFG),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", type=int, default=0)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list:
        for b in (1, 2):
            print(b, [x[1] for x in ITEMS if x[0] == b])
        return
    sel = [x for x in ITEMS if a.batch in (0, x[0])]
    out = []
    for b, asset, cls in sel:
        r = subprocess.run([sys.executable, str(TOOLS / "build_baked29.py"),
                            "--cls", cls, "--asset", asset],
                           capture_output=True, text=True, encoding="utf-8")
        if r.returncode:
            print("[FAIL]", asset, r.stdout[-400:], r.stderr[-400:])
            continue
        j = json.loads(r.stdout[r.stdout.index("{"):])
        out.append({"asset": asset, "cls": cls, "file": Path(j["file"]).name,
                    "size": j["size"], "crc32": j["crc32"]})
        print("[ok] %-42s %-28s %6d" % (asset, cls, j["size"]))
    p = WORK / ("baked_items_b%d.json" % a.batch)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("->", p, len(out))


if __name__ == "__main__":
    main()
