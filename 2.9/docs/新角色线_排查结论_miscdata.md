# 新角色线 · 缺角 & 丽塔武器/技能页报错 · 只读排查结论

> 2026-11-29 14:5x · 分支 `B5/新角色` · **本轮只读，未改任何表/账号/DV**
> 现象来源：用户实机（14:47）——① 新增角色里 空之律者(113)、真红骑士·月蚀(412) 不在名册；② 丽塔 打开武器/技能界面报 `KeyNotFoundException`。
> 结论：**两处都是 `MiscData`（S1 继承 2.4）的条目缺口，不是新角色的表错**。

## 一、结论速览

| # | 现象 | 根因 | 证据 | 修法（未执行） |
|---|---|---|---|---|
| 1 | 113/114/411/412 不出现在女武神名册 | `MiscData.AvatarIdDoNotShow = [113,114,411,412,512,701]`（2.4 时代"未上线先隐藏"名单） | IDA：`UIUtil.IsAvatartDoNotShow` 读 `ConfigMisc+0xC4`，`AvatarOverviewPageContext.IsAvatarValid` 返回 `!DoNotShow` | 从该列表摘掉 113/114/411/412 |
| 2 | 丽塔技能页 `KeyNotFoundException` | `MiscData.AvatarClassSkillIconPath` 只有 2.4 的 32 个 registryKey，7 个新角色全缺；`get_Item` 无回落 | IDA：`MonoAvatarDetailSkillTab.SetupSkillListView` 读 `ConfigMisc+0x84` 后直接 `get_Item(registryKey)` | 补 7 条（丽塔→`Skill_Tattoo_Rita`，OBB 已确认存在） |
| 3 | `UIUtil.GetAvatarShowInfo` `ArgumentNullException: key=null` | 从装备页返回详情页时 `SetupAvatarRotatePanel(null)` 传 null tabName，函数末尾 `ContainsKey(tabName)` 无 null 保护 | IDA：`GetAvatarShowInfo` 末尾 `ContainsKey(a4)` | 非数据问题；客户端路径，无法用表修 |
| 4 | （附带）`PageAvatarShowInfo[*].AvatarTabTransformInfos`、`PlotAvatarCameraPosInfo` 同样缺 7 个 key | 同上，S1 继承 | 扫描 miscdata 中按 registryKey 索引的字典 | 可选：按家族/Default 拷贝补齐（有回落，不修也不崩） |

## 二、证据 1：名册过滤（113/114/411/412）

### 2.1 字段偏移（`_work/dump/dump.cs`，ConfigMisc）
| 偏移 | 类型 | 字段 |
|---|---|---|
| **+0xC0** | `List<int>` | `AvatarClassDoNotShow`（当前空） |
| **+0xC4** | `List<int>` | **`AvatarIdDoNotShow`** |
| +0xC8 | `List<int>` | `AvatarIdShowForDebug`（当前空） |
| **+0x84** | `ConfigDynamicArguments`(= `Dictionary<string,object>`) | **`AvatarClassSkillIconPath`** |

### 2.2 `UIUtil.IsAvatartDoNotShow`（`0x1A4954E`）反编译要点
```c
Config = MiscData.get_Config();
if (*(Config + 192) != 0)                       // +0xC0 AvatarClassDoNotShow
    if (List<int>.Contains(clsList, avatar.getClassId())) return true;
if (*(Config + 196) == 0) return false;         // +0xC4 AvatarIdDoNotShow 为空则不隐藏
return List<int>.Contains(*(Config + 196), *(avatar + 12));   // +0xC = AvatarDataItem.avatarID
```
- `AvatarDataItem` 字段偏移（dump.cs）：`0x00C int avatarID` → 比的确实是 avatarID。
- 调用方 28 处，核心为 **`AvatarOverviewPageContext.IsAvatarValid`** 与 `AvatarOverviewPageContext._SetupAvatarListPanel_m__F/11/12`（女武神名册的过滤与列表装配）。

### 2.3 `AvatarOverviewPageContext.IsAvatarValid`（`0x1F78BE0`）
```c
IsAvatartDoNotShow = UIUtil.IsAvatartDoNotShow(0, avatarDataItem);
...
return IsAvatartDoNotShow ^ 1;      // 在 DoNotShow 里 → 判为无效 → 不入列表
```

### 2.4 为什么名单是这 6 个
2.4 客户端 `_24net/ta_out/avatardata.txt` 共 **32 个角色**，**恰好不含** 113/114/411/412/512/701 —— 这 6 个 id 在 2.4 属"数据已埋、未上线"，故 miscdata 用 `AvatarIdDoNotShow` 隐藏。我们把 113/114/411/412 加进了 AvatarData/账号，但没摘隐藏名单，所以名册里看不到（用户看到 2 个，实际 4 个都被隐藏）。

## 三、证据 2：丽塔技能页 `KeyNotFoundException`

### 3.1 `MonoAvatarDetailSkillTab.SetupSkillListView`（`0x22F438F`）
```c
Config = MiscData.get_Config();
v10 = *(Config + 132);                      // +0x84 = AvatarClassSkillIconPath (Dictionary<string,object>)
key = AvatarDataItem.get_AvatarRegistryKey(avatar);
Item = Dictionary<string,object>.get_Item(v10, key);   // ← 无 ContainsKey、无回落，缺 key 直接抛
UIUtil.SetupImageComponentSprite(v30, Item);           // 该图 = 技能页人物纹样
```

### 3.2 数据现状
`AvatarClassSkillIconPath` 32 条，按家族统一取值：
```
Kiana_C2_PT / Kiana_C1_FX / ... → SpriteOutput/AvatarClassSkillIcon/Skill_Tattoo_Kiana
Mei_* / Bronya_* / Himeko_* / Sakura_* / Theresa_* / Kallen_* / Fuka_* 同理
```
**7 个新 registryKey（Kiana_C5_YL / Kallen_C3_JK / Himeko_C5_NQ / Himeko_C6_SD / Rita_C2_LG / Rita_C3_NP / Rita_C4_DQ）一个都没有。**
A 组 6 人（Kallen_C1_KT / Theresa_C5_GM / Fuka_C1_FK~C4_JW）在 2.4 miscdata 里本来就有，所以 A 组不炸，只有 B 组炸。

### 3.3 资源侧确认（只读，未改包）
2.9 OBB `assets/Asb/android/spriteoutput/avatarclassskillicon_29b0e199…unity3d` 内含 10 个 Sprite：
`Skill_Tattoo_{Bronya,Fuka,Himeko,Kallen,Kiana,Mei,Rita,Sakura,Theresa}` → **`Skill_Tattoo_Rita` 存在**，丽塔可用正确图标，无需借用别家。
（同一 OBB 也确认 7 个模型包齐全：`entities/avatar/{kiana_c5_yl,kallen_c3_jk,himeko_c5_nq,himeko_c6_sd,rita_c2_lg,rita_c3_np,rita_c4_dq}.unity3d`。）

## 四、证据 3：`GetAvatarShowInfo` 的 null key（非数据问题）

`UIUtil.GetAvatarShowInfo`（`0x1A3298E`）逻辑：
```
PageAvatarShowInfo(pageKey).AvatarTabTransformInfos:
   if dict.ContainsKey(registryKey) → 用它
   else if dict.ContainsKey(registryKey.Split('_')[0])   // 家族，如 "Kiana"
        → 用家族条目
   else → dict["Default"]
然后 key = Concat(tabName, "_", showOrder)
   ContainsKey(key) → get_Item；否则 ContainsKey(tabName) → get_Item；否则 get_Item("Default")
```
- 前三层都有回落 → **缺 registryKey 不会 KeyNotFound**（所以这条不是根因）。
- 但倒数第二层 `ContainsKey(tabName)` **没有 null 判断**；从装备页返回详情页时 `SetupAvatarRotatePanel(null)` 传 null → `ArgumentNullException: key`。
- 与表数据无关，任何角色走这条路径都会触发；客户端路径问题，表侧无法修（登记为既有项，页面不崩）。

## 五、修复方案（待批准，本轮未执行）

1. `work\miscdata_r90r.json`：
   - `AvatarIdDoNotShow`：`[113,114,411,412,512,701]` → 去掉 113/114/411/412（512/701 保持——表里没有这两个 id，留着无副作用；701 已在账号里摘除）。
   - `AvatarClassSkillIconPath`：补 7 条
     `Kiana_C5_YL→Skill_Tattoo_Kiana`、`Kallen_C3_JK→Skill_Tattoo_Kallen`、
     `Himeko_C5_NQ/Himeko_C6_SD→Skill_Tattoo_Himeko`、`Rita_*→Skill_Tattoo_Rita`（均为 `SpriteOutput/AvatarClassSkillIcon/<名>`）。
   - （可选）`PageAvatarShowInfo[0..11].AvatarTabTransformInfos`：给 7 个 registryKey 按家族条目拷贝 `AvatarShowInfos`，让取景落到本角色而非家族。
2. 重打：`build_ta29 --name "Data/MiscData"` → `cabrename29 --name CAB-miscdata29ncd1…` → `serve29_batch --seed 29 --baked work/baked_items_all.json --excel work/all_items.json`。
3. 验证：① 女武神页出现 113/114/411/412（共 39 张卡）；② 丽塔详情页技能页不再 `KeyNotFoundException`，纹样图标正确；③ 冷启 `E Unity` 基线 130、`NullReference` 0；④ 顺带看 113/412 的模型与技能页。

## 六、与"灵魂觉醒共享技能等级"的关系（待实机确认）

- 7 个 B 组角色的 `baseAvatarID`：113→103、114→102、411→403、412→402；702~704→0。
- 账号侧对 39 个角色都是**各自的 `skill_list` 全量 + 子技能 level=maxLv**，不依赖 base 角色的等级；`baseAvatarID` 只用于"觉醒关系"展示/共享结算。
- 若实机出现"觉醒角色某些技能等级显示为 0/未继承"，再按 `baseAvatarID` 把 base 角色对应子技能等级同步（两边都是 80/SSS 满级，理论一致）。本轮未验证，登记为待办。

## 七、证据文件
- `BH2029\work\newchar\skilltab.json`（SetupSkillListView 反编译）
- `BH2029\work\newchar\isvalid.c`（IsAvatarValid）
- `BH2029\work\newchar\donotshow.c` / `donotshow_ex.c`（IsAvatartDoNotShow / Ex）
- `BH2029\work\newchar\showinfo.c`（GetAvatarShowInfo）
- `BH2029\work\newchar\ncb_err.log`（14:47 完整报错栈，44 条 KeyNotFound + 1 条 ArgumentNullException）
