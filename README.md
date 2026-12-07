# 崩坏3 2.X 本地服务端 · 归档

> 归档时间：2026-11-29　**179 MB / 1777 文件**
> 源码文档 ~3.6 MB，构建产物 ~177 MB（`2.9/artifacts/`，可直接部署）
> 原工作区：`D:\BH3\2.9\BH2029`（2.9 目标）、`D:\BH3\2.4`（2.4 供体）

---

## 一、目录结构

```
2.X/
├── README.md
├── 2.4/                       供体：官方表真值来源 + 参照服务端 + 当年路线文档
│   ├── docs/    6 篇          2.4_执行路线、BH2024_项目总结、解包测试×2、反编译流程、说明
│   ├── server/  server24      67 个 .py（server19.py 全套）+ 3 份 json 配置
│   └── tools/   proto         SeaRelWin8.4.0.proto + compare_proto / desc2proto
└── 2.9/                       目标：实际运行 + 下发
    ├── docs/     19 篇        B1~B8 分支 + 五条链路总结 + 运行时资源构成
    ├── server/   5 个         mock29 / acct29 / gm29 / start_servers.bat / users/10001.json
    ├── tables/   3 个         自造下发表（all_items / baked_items_all / miscdata_r90r）
    ├── tools/    60 个        构建脚本（打表 / 改 CAB / 重算 DV / 校验）
    └── artifacts/            构建产物（可直接部署，不用重建）
        ├── ab/   36 MB        662 个规范化包 + DataVersion.unity3d ← 运行时真正下发的
        └── dist/ 141 MB       902 个自造 .unity3d 源包（构建输入，可追溯）
```

**不在归档内**：反编译库（`dump.cs` / IDA 脚本 / `_work/ida` / `_work/dump`）、OBB、APK、`.idsig`。

---

## 二、环境依赖与启动

### 2.1 依赖清单

**归档内已包含**（`2.9/` 下）：服务端代码、60 个构建脚本、662 个下发包（`artifacts/ab`）、19 篇文档、3 张自造表。

**必须外部准备**（不在归档内，体积大或属其他分支）：
：https://pan.quark.cn/s/f354a65cc4cd
| 依赖 | 路径 | 体积 | 用途 | 是否必需 |
|---|---|---|---|---|
| 2.9 客户端 APK | `D:\BH3\2.9\com.miHoYo.bh3rdJP.apk` | 92 MB | 游戏本体（190 日服） | ✅ 必需 |
| 2.9 客户端 OBB | `D:\BH3\2.9\main.190.com.miHoYo.bh3rdJP.obb` | 1.8 GB | 资源本体（AUDIO_Default.pck 在其中） | ✅ 必需 |
| **2.4 表真值** | `D:\BH3\2.4\_24net\ta_out\` | 18 MB / 546 文件 | 官方配置表（供体），2.9 缺的表全从这里借 | ✅ 构建时必需 |
| 2.4 服务端 | `D:\BH3\2.4\server24\` | 11 MB | 参照实现（归档内已有副本） | ⬜ 参考 |
| **1.9 数据包** | `D:\BH3\1.9\_probe\client-resources.zip` | 733 MB | 1514 个 `.wem` 音频 + 253 张配置表 + 522 个 lua | ⬜ 按需（补音频/查旧表） |
| 1.9 服务端项目 | `D:\BH3\1.9\BH2017\` | 21 MB | `server19_*.py` 参照实现 | ⬜ 参考 |
| 2.4 客户端资源 | `D:\BH3\2.4\BH2024\` | 21 GB | 2.4 OBB/asb 全集 | ⬜ 按需（查 asb 时） |

**工具链**：

| 工具 | 版本/路径 | 用途 |
|---|---|---|
| Python | `C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe` | 跑服务端与构建脚本（WorkBuddy 自带的 3.13.12 亦可） |
| UnityPy | 已装 | 解析 asb / pck / metadata（tools 依赖） |
| frida（Python 绑定） | 已装 | 探针 hook（可选） |
| Pillow | 已装 | 截图处理（可选） |
| adb | `C:\Program Files\MuMuPlayer\nx_main\adb.exe` | 设备操作 + gm29 改舰桥角色 |
| MuMu 模拟器 | x86 镜像，已装 2.9 客户端 | 运行环境 |

> `msgpack` **不需要**（`_pckhdr/mpdump.py` 是自写的 MessagePack 解析器）。

### 2.2 一次性准备（客户端侧）

1. 装 `com.miHoYo.bh3rdJP.apk`，把 OBB 推到
   `/sdcard/Android/obb/com.miHoYo.bh3rdJP/main.190.com.miHoYo.bh3rdJP.obb`
2. **域名导流**：MuMu（有 root）需配置 **hosts + 自签证书**，把 SDK/gateway 域名指到 `127.0.0.1`
   （这是当前唯一跑通的方式；域名不在 APK 任何明文位置，见 `docs/运行时资源构成.md`）
3. 确认 `adb devices` 能看到 `127.0.0.1:7555`

### 2.3 启动

```
双击 2.9\server\start_servers.bat
```

脚本会自动做三件事：
1. 若 `server\ab\` 不存在，从 `..\artifacts\ab` 复制 662 个下发包
2. 起 **mock29**（80 / 443 / 8899 / 21019）
3. 起 **gm29**（8900）并打开 http://127.0.0.1:8900/

| 服务 | 端口 | 说明 |
|---|---|---|
| mock29 | 80 / 443 / 8899 / 21019 | 协议服务（80/443 在 Windows 上需要管理员权限或无占用） |
| gm29 | 8900 | GM 网页：改舰桥角色 / 改数值 / 发武器圣痕 |

> Python 路径优先用 3.12，找不到自动回退 `python`（脚本里已判断）。

### 2.4 常见故障

| 现象 | 原因 | 处理 |
|---|---|---|
| `start_servers.bat` 一闪而过 | 缺 `ab\` 或缺 `users\10001.json` | 看窗口提示；确认 `..\artifacts\ab` 存在 |
| 80/443 起不来 | 被 IIS/其他进程占用 | `netstat -ano \| findstr :443` 找占用进程 |
| GM 网页打不开 | gm29 未起 | 单独跑 `python gm29.py --port 8900` |
| 游戏卡标题页 | mock29 没起 / hosts 未生效 | 先 `netstat` 确认四端口在听 |
| 改舰桥角色无效 | 没重开游戏 | gm29 会 force-stop，改完手动重开 |

---

## 三、运行时资源构成（详见 `2.9/docs/运行时资源构成.md`）

| 类 | 来源 | 设备位置 | 体积 | 状态 |
|---|---|---|---|---|
| **A** 服务端下发 | mock29 | `files/Data/` | 11 MB / **662 文件** | ✅ 齐 |
| **B** CDN 下载 | 官方资源服务 | `files/StreamingAsb/` | 36 KB | ❌ 几乎全缺 |
| **C** 客户端自生成 | 客户端 | `files/{il2cpp,assets,Resources}/` + `shared_prefs/` | 294 MB | ✅ 自动 |

**A 类明细**：DV（1）+ ExcelOutputAsset（**625**）+ `_Baked`（**22**）+ `Data/*` 杂项（**10**，含 `Data/WwiseAudio/LoopEventPair`、`Data/AI/GroupAIGrid_*`）

核对：`ls files/Data | wc -l` → **662**

**B 类缺的是**：`entities/avatar/<char>_gal_cN_<hash>.unity3d`（37 个）与 `add_ani_*`（战斗补动画）

> **A 齐 → 配置层全正常**（气泡 / 交互 / 语音101 / forge / GM 全通）
> **B 缺 → 主界面 T-pose、37 角色无台词、22 角色战斗动画异常**，这是唯一缺口

---

## 四、tables/ 说明（自造下发真值）

| 文件 | 作用 | 关键点 |
|---|---|---|
| `all_items.json` | 下发清单：662 条目 → 资源名/CRC/大小/容器键 | 增删包必须同步改这里 |
| `baked_items_all.json` | `_Baked/*` 22 个烘焙包清单 | 对应 ExcelOutputAsset 的 baked 分支 |
| `miscdata_r90r.json` | MiscData 全文（10 万字符 JSON） | 见下 |

```jsonc
"AvatarGalTouch": {
  "RoleIDGalTouchBankMap": {            // ★ 键是 roleID，不是 avatarID
    "1": "BK_VO_GalTouch_Kiana",        // 101-104
    "2": "BK_VO_GalTouch_Mei",          // 201-204
    "3": "BK_VO_GalTouch_Bronya",       // 301-304/311/312
    "4".."7": "BK_VO_GalTouch_Himeko",  // 占位
    "101"/"102": "BK_GalTouch"          // 非 roleID，无效但保留
  }
}
```

这 4 个 bank 名是**唯一正确值**（从 7.0 进程内存扫出，6 个 id 全部 FNV 对上），填错则主界面无声。

---

## 五、构建产物（`2.9/artifacts/`）

| 目录 | 内容 | 体积 | 用途 |
|---|---|---|---|
| `ab/data/` | **662 个规范化包 + `DataVersion.unity3d`**（71 KB） | 36 MB | 运行时真正下发的，拷到 `server29/ab/` 即可用 |
| `ab/event` `ab/resource` | 事件/资源分支 | — | 同上 |
| `dist/` | **902 个自造 `.unity3d`** | 141 MB | 构建输入（MiscData/GalEventData(813行)/AvatarData/baked），可追溯 |

### 用归档直接起服（不重建）

```bat
xcopy /E /I D:\BH3\2.X\2.9\artifacts\ab   D:\BH3\2.9\BH2029\server29\ab
xcopy /E /I D:\BH3\2.X\2.9\artifacts\dist\* D:\BH3\2.9\BH2029\dist\
D:\BH3\2.X\2.9\server\start_servers.bat
```

---

## 六、重建链（改了 tables 之后）

```bash
cd D:\BH3\2.9\BH2029

# 1) 打 MiscData
python tools/build_ta29.py --name "Data/MiscData" --text work/miscdata_r90r.json \
  --containers "Assets/Data/MiscData,Data/MiscData,assets/data/miscdata" \
  --out dist/miscdata_r90r.unity3d

# 2) 改 CAB 名（尾号递增，避免撞旧包）
python tools/cabrename29.py --in dist/miscdata_r90r.unity3d \
  --out dist/miscdata_r90r_cab.unity3d --name "CAB-miscdata29ncbX0000000000000000001"

# 3) 重算 DV（662 条目）
python tools/serve29_batch.py --seed 29 --excel work/all_items.json --baked work/baked_items_all.json
```

`serve29_batch.py` 必须打印 `[assert] CAB 唯一 OK / 容器键 OK / 条目名唯一 OK`，三项缺一不可。

---

## 七、2.4 与 2.9 的关系

- **2.4 = 供体**：`D:\BH3\2.4\_24net\ta_out\*.txt` 是官方表真值，2.9 缺的表从这里借。
- **2.9 = 目标**：客户端 190，协议按 `dump.cs`（不在归档内，需重新生成）。
- 两版表结构不同，借用需按 2.9 类字段重排（`2.9/tools/build_all_tables.py`）。
- **2.4 的 MiscData 没有 `RoleIDGalTouchBankMap`**（2.9 新增字段），别指望从 2.4 找 bank 名。

---

## 八、已知缺口（2026-11-29 定稿）

| 缺口 | 证据 | 影响 |
|---|---|---|
| `*_gal_*.unity3d` 只有 2 份 | 2.9 OBB 内仅 `kiana_gal_c2`(9.3 MB) + `rita_gal`(3.5 MB)；2.4 / 7.0 / 1.9 / apk 全无 | 其余 37 角色**主界面 T-pose + 无触摸台词**；战斗不受影响 |
| 22 个角色战斗动画 | OBB 内 134 个 avatar asb：15 个 `AnimationClip=0`、7 个 `AvatarData` 缺 `registryKey` | Theresa 501-511、Himeko 401-404、Fuka 602-604 进关卡异常 |
| `BakedAvatarData` 是 937 B 空壳 | 官方 2.4 对应包 236 KB / 64 条目 | 角色 `ConfigAvatar` 为空，影响战斗配置 |

`*_gal_*.unity3d` 唯一来源是 2.9 官方 CDN；本地已清点 **9 处来源**（2.9 OBB / 2.4 / 7.0 客户端 / 7.0 官方 apk / 7.0apk 资源包 / 1.9 独立版 apk / 1.9 服务端 / 1.9 client-resources.zip / analysis 全套），确认不存在。

---

## 九、排查手法（复用价值最高）

- **bank 真名**：PC 端（7.0）跑起来后读进程内存扫 `BK_*`，FNV 撞 pck 的 bank id —— 比任何静态推断可靠。
  6 个 id 一次全中：`f20660f7`→Kiana / `47a5cc3a`→Mei / `8edb4e1e`→Bronya / `f231daba`→Himeko / `15ac9c92`→GalTouch(空壳) / `f9fff319`→MainMenu。
- **pck 解析**：`AUDIO_Default.pck` 结构明文（AKPK 头 + 613 条 bank 表 + 明文 `BKHD`），359 个唯一 bank / 8907 个 event。
- **探针判据**：hook `GetCurrentTouchAvatarID / InitBubble / ManualPrepareBank / AkSoundEngine.LoadBank / Post`，只看 `POST` 返回值是否 `1`。
- **改舰桥角色**：在客户端 `PlayerPrefs` 的 `USD_<uid>`（URL-encoded JSON）的 `_lastGalAvatarId`，**不在服务端**；gm29 用 adb 改（先 force-stop）。

### 三条已证伪的错路（别再试）

| 做法 | 结果 |
|---|---|
| 外部 `.bnk` 放 `files/Audio/GeneratedSoundBanks/Android/` | `LoadBank` 返回 **66 AK_FileNotFound** |
| OBB **追加** `.bnk` 条目 | Unity 不挂载 OBB，asb 全回落 `base.apk!assets/` |
| OBB 内 pck **改表项 + 双 CRC** | 游戏读不到 OBB |
| `LoadBank(uint id, AkBankType)` | 恒 **66**（连已加载的 `BK_MainMenu` 也是 66）→ 该重载不查 file package |
