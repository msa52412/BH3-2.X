# B8 · ARM 真机迁移(最后做)

> 先读 `00_公共约定.md`。**依赖 B7(登记表/环境固化)与 B1/B2/B6 达到"一关"。占设备(加锁)。**

## 目标
把 MuMu(x86) 上验证过的链路迁到 ARM 真机,所有"仅 MuMu 验证"的旁路逐项评估。

## 已知事实
- IDA:`libil2cpp_x86.so`(287,617 函数,:31338)、`libunity_x86.so`(46,716 函数,:31339)。**ARM 版需另建 IDB**;libunity 与 2.4 同一份构建,2.4 偏移可 1:1 平移(v2 §1)。
- so 补丁目前 **4 处**(`rules/patch_sites_29.json`),APK 资源改动 0 处。**迁 ARM 时必须在 ARM 库上重新定位 4 处**,不得把固定 x86 地址套用到 ARM(1.9 AGENTS.md:"不把固定 ARM 地址套用于其他库,修改补丁前验证原生库指纹、指令前像和依赖顺序")。
- 官方 APK(原件 96 MB、627 条目)只含 `res/assets/bin/lib`,**不含音频**;音频在 OBB 的 `assets/Audio/GeneratedSoundBanks/Android/`。我们的 `patched2.apk`(1.3 GB)把 OBB 的 `assets` 大部分并入,但无 `Audio/`。
- 音频旁路(B7)依赖 `Android/data/<pkg>/files/` 可写;**Android 11+ 分区存储对 `Android/data` 访问受限,真机推送方式不同**,需重新设计(adb 之外的方案:首次启动脚本、或把 `Audio/` 并入 APK assets——后者会违背"APK 资源改动 0",须由用户决定)。
- APK 变体(dist):`bh3rdJP_patched2.apk`(+ aligned/unsigned)、`_prefab.apk`(1.18 GB)、`_video.apk`、`_formB_video.apk`;OBB 变体:`main.190.bh3rdJP.stored.obb`、`...prefab.obb`(**命名与官方 `main.190.com.miHoYo.bh3rdJP.obb` 不同**,OBB 文件名必须是 `main.<versionCode>.<包名>.obb`,装机用哪份需确认)。
- CA/hosts:MuMu 靠 bind mount 注入系统证书;**真机(非 root)无此手段**,需要改走用户证书 + 网络安全配置(会动 APK 的 `network_security_config`,与"APK 改动 0"冲突)或 root/Magisk 方案。
- 真机与 MuMu 的网络:`server29` 需要对真机可达(局域网 IP、端口 80/443/8899/21019),域名劫持方式要重新设计(hosts 不可写时用 DNS/代理)。

## 范围外
iOS;商店上架。

## 步骤
1. 清点"仅 MuMu 验证"项:音频旁路、证书注入、hosts、frida 探针、`IDA_HOST` 局域网、x86 so 补丁。逐项给出真机替代方案与是否破坏"APK 改动 0"。
2. ARM so 定位:对 `libil2cpp_arm.so`/`libunity_arm.so` 建 IDB,按 4 处补丁的**函数特征/指令前像**重新找落点(不使用 x86 地址)。
3. 装机流程脚本化:APK + OBB(命名/路径)+ 数据目录;自检脚本。
4. 先跑通"登录 → 主界面"再逐页迁移;每步沿用三项记录。

## 判据
真机上登录→主界面,音频、文字、点击均正常;so 补丁数量不增(或明确列出新增并说明理由)。

## 风险
- 证书信任与网络劫持是真机迁移的最大不确定项。
- OBB 命名/versionCode 不匹配会导致 OBB 不被识别。
- ARM 版 il2cpp 偏移与 x86 不同,所有以地址为依据的 hook 脚本需重写。

## 产出
`work\B8\`:替代方案表、ARM 补丁落点表、装机脚本、真机三项记录。
