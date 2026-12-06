"""acct29.py — 2.9 用户数据（JSON 存放）+ 已验证 tag 的响应编码。

参考 1.9 服务端的两层结构：
  1) account fixture（JSON，可读写、可热加载）——对应 1.9 account.json
  2) schema/字节编码层——对应 1.9 server19_protocol.py 的 encode_message

差异（必须明确）：2.9 的 protobuf tag 目前只对「实测过」的字段有把握，
所以本模块只构造 11(GetMainDataRsp) / 25(GetAvatarDataRsp) 两个消息，
其余 cmd 仍由 mock29.py 的旧常量兜底。新增任何字段前，先补 tag 依据。

字段 tag 依据（L2/L3 混合，逐条注在 _main_fields/_avatar_fields 里）：
  GetMainDataRsp: 1 retcode / 2 nickname / 3 level / 4 exp / 5 hcoin / 6 scoin
                  7 stamina / 8 stamina_recover_left_time / 9 ..._config_time
                  10 skill_point / 13 skill_point_limit / 19 assistant_avatar_id
                  28 is_all / 29 mcoin
  Avatar:         1 avatar_id / 2 star / 3 level
  GetAvatarDataRsp: 1 retcode / 2 avatar_list(repeated Avatar) / 3 is_all
"""
import json
import os
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
USERS = HERE / "users"
DEFAULT = HERE / "account29_default.json"

_lock = threading.Lock()
_cache = {}  # uid -> (mtime, dict)


def log(msg):
    import time
    print("[%s] ACCT %s" % (time.strftime("%H:%M:%S"), msg), flush=True)


# ---------------- protobuf primitives ----------------

def varint(v):
    v = int(v)
    if v < 0:
        v &= 0xFFFFFFFFFFFFFFFF
    out = bytearray()
    while v > 0x7F:
        out.append((v & 0x7F) | 0x80)
        v >>= 7
    out.append(v)
    return bytes(out)


def tag_var(field, value):
    """varint 字段，value=None 表示不写（protobuf 默认值）。"""
    if value is None or value == 0:
        return b""
    return varint(field << 3 | 0) + varint(value)


def tag_var_force(field, value):
    """显式写 0 的 varint（exp 必须写 0，见 GAME_OVERRIDES[11] 的注释）。"""
    return varint(field << 3 | 0) + varint(value)


def tag_str(field, value):
    if not value:
        return b""
    raw = value.encode("utf-8")
    return varint(field << 3 | 2) + varint(len(raw)) + raw


def tag_msg(field, payload):
    return varint(field << 3 | 2) + varint(len(payload)) + payload


# ---------------- account store ----------------

def _defaults():
    return json.loads(DEFAULT.read_text(encoding="utf-8"))


def ensure(uid):
    """首次访问时按模板落地 users/<uid>.json；返回路径。"""
    path = USERS / ("%d.json" % uid)
    if not path.exists():
        USERS.mkdir(parents=True, exist_ok=True)
        acc = _defaults()
        acc["uid"] = uid
        save(uid, acc)
        log("created %s from template" % path.name)
    return path


def load(uid):
    path = ensure(uid)
    st = path.stat().st_mtime
    with _lock:
        hit = _cache.get(uid)
        if hit and hit[0] == st:
            return hit[1]
    acc = json.loads(path.read_text(encoding="utf-8"))
    with _lock:
        _cache[uid] = (st, acc)
    return acc


def save(uid, acc):
    USERS.mkdir(parents=True, exist_ok=True)
    path = USERS / ("%d.json" % uid)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(acc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    with _lock:
        _cache.pop(uid, None)


# ---------------- response builders ----------------

def main_body(acc):
    m = dict(acc.get("main") or {})
    out = bytearray()
    out += tag_var_force(1, 0)                              # retcode（显式写 0，对齐已验证字节）
    out += tag_str(2, m.get("nickname", ""))                # nickname
    out += tag_var(3, m.get("level", 1))                    # level
    out += tag_var_force(4, int(m.get("exp", 0)))           # exp（0 也写，客户端 Slider 需要）
    out += tag_var(5, m.get("hcoin", 0))                    # hcoin
    out += tag_var(6, m.get("scoin", 0))                    # scoin
    out += tag_var(7, m.get("stamina", 0))                  # stamina
    out += tag_var(8, m.get("stamina_recover_left_time", 0))
    out += tag_var(9, m.get("stamina_recover_config_time", 0))
    out += tag_var(10, m.get("skill_point", 0))             # skill_point
    out += tag_var(13, m.get("skill_point_limit", 0))       # skill_point_limit
    out += tag_var(19, m.get("assistant_avatar_id", 0))     # assistant_avatar_id
    out += tag_var(28, 1 if m.get("is_all", True) else 0)   # is_all（PlayerModule 有效性门）
    out += tag_var(29, m.get("mcoin", 0))                   # mcoin
    return bytes(out)


def avatar_entry(a):
    body = bytearray()
    body += tag_var(1, a.get("avatar_id", 0))
    body += tag_var(2, a.get("star", 0))
    body += tag_var(3, a.get("level", 0))
    body += tag_var(4, int(a.get("exp", 0)))
    body += tag_var(6, a.get("weapon_unique_id", 0))   # 装备槽：武器 unique_id
    # 圣痕三槽 tag 7/8/9（1.9 schema 实测同序：weapon=6, stigmata_1..3=7..9；
    # 2.9 dump 里 proto.Avatar 的 _stigmata_unique_id_1..3 紧随 weapon 之后，
    # 且带 *Specified（optional）语义 —— 0 时不写即"未设置"，与原型一致）
    body += tag_var(7, a.get("stigmata_unique_id_1", 0))
    body += tag_var(8, a.get("stigmata_unique_id_2", 0))
    body += tag_var(9, a.get("stigmata_unique_id_3", 0))
    # 技能：proto.Avatar tag10 skill_list（AvatarSkill: 1=skill_id, 2=sub_skill_list;
    # AvatarSubSkill: 1=sub_skill_id, 2=level, 3=is_mask 可选，省略）
    for s in a.get("skill_list") or []:
        sk = tag_var(1, s.get("skill_id", 0))
        for sub in s.get("sub_skill_list") or []:
            sk += tag_msg(2, tag_var(1, sub.get("sub_skill_id", 0)) + tag_var(2, sub.get("level", 0)))
        body += tag_msg(10, sk)
    # 好感度：tag11 touch_goodfeel / tag13 stage_goodfeel（2.4 proto.Avatar ProtoMember 核实）
    # **必须显式写 0**：GalTouchModule.OnGetAvatarDataRsp 只在
    # touch_goodfeelSpecified && stage_goodfeelSpecified 都为真时才建 GalTouchInfoItem；
    # 缺字段则 _galTouchInfoItems 为空 → ChangeAvatar 空转 → GetCurrentTouchAvatarID=0
    # → SetGalInteract 的 InteractBegin(avatar=0) → GetMonoGalInteract=null → 主界面无气泡。
    body += tag_var_force(11, int(a.get("touch_goodfeel", 0)))
    body += tag_var_force(13, int(a.get("stage_goodfeel", 0)))
    # 皮肤：proto.Avatar tag14 dress_list(repeated) / tag15 dress_id（2.9 dump 字段序核实）
    for d in a.get("dress_list") or []:
        body += tag_var(14, d)
    body += tag_var(15, a.get("dress_id", 0))
    return bytes(body)


def avatar_body(acc):
    out = bytearray()
    out += tag_var_force(1, 0)
    for a in acc.get("avatar_list") or []:
        out += tag_msg(2, avatar_entry(a))
    out += tag_var(3, 1 if acc.get("is_all", True) else 0)  # is_all=1：AvatarModule 有效性门
    return bytes(out)


# ---------------- GetConfigRsp (cmd 110 -> 111) ----------------
# tag 依据：work/B2/dec_Serializer_Write_GetConfigRsp.c 里 WriteFieldHeader 的实参序列
#   （dump.cs 声明序号比真实 tag 小 1，不能直接用）。已核：server_cur_time=7、
#   16 个 avatar_combat_* = 16..30、scoin_limit=41、friends_point_limit=42、
#   avatar_max_add_goodfeel=12（中间 tag 11 在 2.9 已删除）。
# 系数来源 S2：1.9 BH2017/src/server19.py 的 AVATAR_COMBAT_CONFIG / POWER_UP_CONFIG。
CONFIG_FIELDS = [
    (2, "stamina_recover_config_time", 7200),
    (3, "skill_point_recover_config_time", 7200),
    (4, "avatar_revive_hcoin_cost", 0),
    (5, "same_type_power_up_rate", 100),
    (6, "day_time_offset", 14400),
    (8, "power_up_scoin_cost_rate", 50),
    (9, "max_friend_num", 100),
    (10, "endless_min_player_level", 25),
    (12, "avatar_max_add_goodfeel", 99999999),
    (16, "avatar_combat_base_weight", 100),
    (17, "avatar_combat_base_star_rate", 2000),
    (18, "avatar_combat_base_level_rate", 300),
    (19, "avatar_combat_base_unlock_star_rate", 1000),
    (20, "avatar_combat_skill_weight", 300),
    (21, "avatar_combat_island_weight", 1),
    (22, "avatar_combat_weapon_weight", 100),
    (23, "avatar_combat_weapon_rarity_rate", 5000),
    (24, "avatar_combat_weapon_sub_rarity_rate", 1000),
    (25, "avatar_combat_weapon_level_rate", 200),
    (26, "avatar_combat_stigmata_weight", 60),
    (27, "avatar_combat_stigmata_rarity_rate", 5000),
    (28, "avatar_combat_stigmata_sub_rarity_rate", 1000),
    (29, "avatar_combat_stigmata_level_rate", 200),
    (30, "avatar_combat_stigmata_suit_num_rate", 500),
    (41, "scoin_limit", 100000000),
    (42, "friends_point_limit", 100000),
]


def config_body(acc):
    """retcode=0 + 上表字段；server_cur_time 取当前时间（修 1970 弹窗）。"""
    import time as _t
    cfg = dict(acc.get("config") or {})
    out = bytearray()
    out += tag_var_force(1, 0)                                  # retcode
    out += tag_var(7, cfg.get("server_cur_time") or int(_t.time()))  # server_cur_time
    for tag, name, default in CONFIG_FIELDS:
        v = cfg.get(name, default)
        if tag == 4:                                            # 0 也要写：显式覆盖
            out += tag_var_force(tag, int(v))
        else:
            out += tag_var(tag, int(v))
    out += tag_str(32, cfg.get("region_name", "server29-local"))  # region_name
    return bytes(out)


# ---------------- GetEquipmentDataRsp (cmd 26 -> 27) ----------------
# tag 依据（实测，非 dump.cs 声明序号）：
#   GetEquipmentDataRsp: 1 retcode / 2 weapon_list / 3 stigmata_list /
#                        4 material_list / 5 is_all / 7 vitality_value
#   Weapon:              1 unique_id / 2 id / 3 level / 4 exp /
#                        5 is_protected / 6 cancel_protect_time / 7 is_extracted
#   Material:            1 id / 2 num
# 约束（L2）：武器行 id 必须在 WeaponData 命中且该行 powerType 必须在
#   PowerTypeData 命中——WeaponDataItem.GetPowerUpConf 查不到即 raise。
def weapon_entry(w):
    body = bytearray()
    body += tag_var(1, w.get("unique_id", 0))
    body += tag_var(2, w.get("id", 0))
    body += tag_var(3, w.get("level", 0))
    body += tag_var_force(4, int(w.get("exp", 0)))     # exp 显式写 0
    return bytes(body)


def material_entry(m):
    body = bytearray()
    body += tag_var(1, m.get("id", 0))
    body += tag_var(2, m.get("num", 0))
    return bytes(body)


#   Stigmata（2.9 WriteFieldHeader 实参，非声明序）：
#     1 unique_id / 2 id / 3 level / 4 exp / 5 is_protected / 6 is_affix_identify /
#     7 cancel_protect_time / 8 slot_num / 9 rune_list / 10 wait_select_rune_list /
#     11 refine_value / 12 promote_times / 13 title_level / 14 title_exp / 15 title_id
#   本步只写 1~4；rune_list 空、title_id 0、is_affix_identify 不写（默认 false）。
def stigmata_entry(s):
    body = bytearray()
    body += tag_var(1, s.get("unique_id", 0))
    body += tag_var(2, s.get("id", 0))
    body += tag_var(3, s.get("level", 0))
    body += tag_var_force(4, int(s.get("exp", 0)))     # exp 显式写 0
    return bytes(body)


def equipment_body(acc):
    out = bytearray()
    out += tag_var_force(1, 0)                          # retcode
    for w in acc.get("weapon_list") or []:
        out += tag_msg(2, weapon_entry(w))
    for s in acc.get("stigmata_list") or []:
        out += tag_msg(3, stigmata_entry(s))
    for m in acc.get("material_list") or []:
        out += tag_msg(4, material_entry(m))
    out += tag_var(5, 1 if acc.get("is_all", True) else 0)  # is_all：StorageModule 有效性门
    return bytes(out)


def mission_body(acc):
    """GetMissionDataRsp(113)：mission_list=[10007 status=3(FINISH) progress=1]，is_all=1。
    UnlockUIData[2].OnDoing=0 ⇒ 必须 status 3/5 才能解锁角色技能入口。"""
    m = b"\x08" + varint(10007) + b"\x10\x03" + b"\x18\x01"
    out = bytearray()
    out += tag_var_force(1, 0)          # retcode
    out += tag_msg(2, m)                # mission_list
    out += tag_var(7, 1)                # is_all
    return bytes(out)


BODIES = {
    11: main_body,
    25: avatar_body,
    27: equipment_body,
    111: config_body,
    113: mission_body,
}


# ---------------- DressEquipmentReq (39 -> 40) ----------------
# 结构对齐 1.9 server19_equipment._dress + 2.9 实机请求体（08 65 10 02 18 0e）：
#   req: 1 avatar_id / 2 slot / 3 unique_id（三个都是 varint）
#   slot: 1=武器，2/3/4=圣痕上/中/下；unique_id=0 表示卸下
#   rsp 40 只有 retcode 一个字段：0 SUCC / 1 FAIL / 2 AVATAR_NOT_EXIST /
#        3 EQUIPMENT_NOT_EXIST / 4 EQUIPMENT_DRESSED / 5 EQUIPMENT_SLOT_ERROR /
#        6 COST_LACK / 7 AFFIX_NOT_IDENTIFY
# 骨架范围：账号层面改槽 + 回包 + 推 GetAvatarDataRsp/GetEquipmentDataRsp 快照。
# 未做：cost/负重上限（需要 avatardata.cost 与 PlayerDataItem.costAddByAvatarStar）、
#       baseType 槽位兼容（需要 stigmatadata.baseType / avatardata.weaponBaseTypeList）、
#       词缀鉴定门。这些等有表再补，判据同 1.9。
SLOT_FIELDS = {1: "weapon_unique_id", 2: "stigmata_unique_id_1",
               3: "stigmata_unique_id_2", 4: "stigmata_unique_id_3"}


_W_META = None
_W_MT = None
_A_META = None
_A_MT = None


def _weapon_meta(wid):
    global _W_META, _W_MT
    p = HERE.parent / "work" / "B2" / "weapon29_r92_full24.json"
    try:
        mt = p.stat().st_mtime
    except OSError:
        return None
    if _W_META is None or _W_MT != mt:
        _W_META = {int(x["ID"]): x for x in json.loads(p.read_text(encoding="utf-8"))}
        _W_MT = mt
    return _W_META.get(int(wid))


def _avatar_meta(aid):
    global _A_META, _A_MT
    p = HERE.parent / "work" / "B2" / "avatar29_26rows.json"
    try:
        mt = p.stat().st_mtime
    except OSError:
        return None
    if _A_META is None or _A_MT != mt:
        _A_META = {int(x["avatarID"]): x for x in json.loads(p.read_text(encoding="utf-8"))}
        _A_MT = mt
    return _A_META.get(int(aid))


def dress(uid, avatar_id, slot, unique_id):
    """改一个装备槽；返回 (retcode, avatar_id)。成功时已落盘。"""
    uid = uid or 10001
    acc = load(uid)
    avatars = {a.get("avatar_id"): a for a in acc.get("avatar_list") or []}
    avatar = avatars.get(avatar_id)
    if avatar is None:
        return 2, None
    if type(slot) is not int or slot not in SLOT_FIELDS or (slot == 1 and not unique_id):
        return 5, None
    if unique_id:
        pool = acc.get("weapon_list") or [] if slot == 1 else acc.get("stigmata_list") or []
        hit = next((w for w in pool if int(w.get("unique_id", 0)) == unique_id), None)
        if hit is None:
            return 3, None
        if slot == 1:
            # 角色只吃一种武器类型：weapon.baseType 必须在 avatar.weaponBaseTypeList 内
            wm = _weapon_meta(hit.get("id", 0))
            am = _avatar_meta(avatar_id)
            if wm and am and int(wm.get("baseType") or 0) not in (am.get("weaponBaseTypeList") or []):
                log("dress reject weapon type: avatar=%s weapon=%s baseType=%s list=%s"
                    % (avatar_id, hit.get("id"), wm.get("baseType"), am.get("weaponBaseTypeList")))
                return 5, None
        # 武器与圣痕的 unique_id 是两套独立命名空间，不能跨槽比较（否则 uid 撞号会误报 DRESSED）
        fields = {1: SLOT_FIELDS[1]} if slot == 1 else                  {s: f for s, f in SLOT_FIELDS.items() if s != 1}
        owners = [(aid, s) for aid, a in avatars.items() for s, f in fields.items()
                  if a.get(f) == unique_id]
        if any(o != (avatar_id, slot) for o in owners):
            return 4, None
    avatar[SLOT_FIELDS[slot]] = int(unique_id)
    save(uid, acc)
    log("dress avatar=%s slot=%s unique_id=%s ok" % (avatar_id, slot, unique_id))
    return 0, avatar_id


_DRESS_META = None
_DRESS_META_MTIME = None


def _dress_meta(dress_id):
    """用 DressData 源（work/B2/dress29_2rows.json）做 dressType/avatarIDList 校验。"""
    global _DRESS_META, _DRESS_META_MTIME
    p = HERE.parent / "work" / "B2" / "dress29_2rows.json"
    try:
        mt = p.stat().st_mtime
    except OSError:
        return None
    if _DRESS_META is None or _DRESS_META_MTIME != mt:
        _DRESS_META = {int(x["dressID"]): x for x in json.loads(p.read_text(encoding="utf-8"))}
        _DRESS_META_MTIME = mt
    return _DRESS_META.get(int(dress_id))


def set_dress(uid, avatar_id, dress_id):
    """SetDressReq(248) -> 249；语义照 1.9 server19_equipment._set_dress。

    retcode: 0 成功 / 2 AVATAR_NOT_EXIST / 3 DRESS_NOT_EXIST / 4 DRESS_CAN_NOT_USE。
    dress_id=0 或 avatar_id 表示还原默认装。
    """
    uid = uid or 10001
    acc = load(uid)
    avatars = {a.get("avatar_id"): a for a in acc.get("avatar_list") or []}
    avatar = avatars.get(avatar_id)
    if avatar is None or not int(avatar.get("star", 0) or 0):
        return 2
    if dress_id in (0, avatar_id):
        avatar["dress_id"] = 0
        save(uid, acc)
        log("set_dress avatar=%s -> default" % avatar_id)
        return 0
    meta = _dress_meta(dress_id)
    if meta is None:
        return 3
    if dress_id not in (avatar.get("dress_list") or []):
        return 3
    if avatar_id not in (meta.get("avatarIDList") or []) or int(meta.get("dressType") or 0) != 1:
        return 4
    for aid, a in avatars.items():
        if aid != avatar_id and a.get("dress_id") == dress_id:
            a["dress_id"] = 0
    avatar["dress_id"] = int(dress_id)
    save(uid, acc)
    log("set_dress avatar=%s dress=%s ok" % (avatar_id, dress_id))
    return 0


def dress_notifications(uid):
    """穿戴成功后按 1.9 顺序推快照：先 GetAvatarDataRsp，再 GetEquipmentDataRsp。

    客户端 AvatarChangeEquipPageContext.OnDressEquipmentRsp 在 retcode==0 后
    会取 AvatarDataItem.GetStigmata(slot)，取到 0 就直接 return（页面不刷新、
    也不关）。所以只回 retcode 不够，必须把新的 avatar 快照推过去。
    """
    acc = load(uid or 10001)
    return [(25, avatar_body(acc)), (27, equipment_body(acc))]


def body_for(rid, uid):
    """返回该 rsp 的 body；未登记的 cmd 返回 None（交回 mock29 旧常量）。"""
    fn = BODIES.get(rid)
    if fn is None:
        return None
    acc = load(uid or 10001)
    return fn(acc)
