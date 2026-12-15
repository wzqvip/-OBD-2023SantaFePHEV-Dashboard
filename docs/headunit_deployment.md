# 2023 Hyundai Santa Fe PHEV (Gen5W / S5W_M) 车机部署记录

## 1. 车辆与车机硬件基线
* **车型**：2023 Hyundai Santa Fe Plug-in Hybrid (PHEV) Limited AWD (美规)
* **主机平台**：Standard-class Gen5W Navigation (`S5W_M`)
* **主机型号 / 零件号**：`TMCP.S5BMC.US` / `96560CL560`
* **硬件架构**：Telechips `tcc897x` (ARMv7 `armeabi-v7a`)，Android 4.4.2 (`API 19`, Build `KVT49L`)
* **固件版本**：`TM_P_23.USA.S5W_M.V015.012.260507` (编译日期 `2026-05-07`)
* **硬件核查结论**：
  * **Wi-Fi 硬件**：无物理 Wi-Fi 芯片（`/proc/net/dev` 无 `wlan0`，`ro.boot.wifimac` 为空），不支持原生无线 CarPlay / AA，需使用有线投屏或外置无线投屏盒子。
  * **蜂窝网络 (`rmnet0`)**：内置 Verizon LTE 专网调制解调器，仅用于 BlueLink 远程车控，无公网出口（切勿修改其路由或停用服务）。
  * **SELinux 状态**：内核出厂为 `Disabled`（无需也无法切换为 `Permissive`，直接忽略 NEMESIS 前端的 SELinux 切换提示）。

---

## 2. 已完成部署与系统状态
* **底层框架**：已通过 U 盘更新包路径（快速安装选项 2）成功刷入 **hmg_nemesis (`1.17.3+`)**。
  * SUID 守护进程 `/system/xbin/nemesis` 已在后台以 `root` 身份常驻运行（监听 `/data/nemesis/root.sock`）。
  * LivePatch 引擎 (`/data/nemesis/livepatch`) 已就绪（免改 `/system` 分区动态挂载）。
  * 顶部快捷抽屉服务 (`com.nemesis.manager:drawer`) 已启用。
* **官方 OTA 升级拦截**：**已开启**（已生成 `/data/nemesis/ota_blocked`，锁定当前 `260507` 固件防封堵）。
* **USB ADB 调试**：**已启用**（设备序列号已脱敏，可通过 USB 线直接连接电脑端调试与推包）。

---

## 3. 生态仓库与软件包地址

### 核心框架与工具仓库
* **主底层框架（已安装）**：[xwtk/hmg_nemesis](https://github.com/xwtk/hmg_nemesis)
  * **安装包 Releases**：[hmg_nemesis Releases](https://github.com/xwtk/hmg_nemesis/releases/latest)（使用 `nemesis-usb-update-package.7z`）
  * **在线软件包商店说明**：[NEMESIS Package Store](https://xwtk.cloud/services/nemesis#package-store)
  * **运行脚本与应急恢复文档**：[06-Run-Scripts.md](https://github.com/xwtk/hmg_nemesis/blob/main/06-Run-Scripts.md) / [09-LivePatch.md](https://github.com/xwtk/hmg_nemesis/blob/main/09-LivePatch.md)
* **平行 Hook 框架（备用参考，避免与 NEMESIS 同类模组混装）**：[Open-HMG/HMG-API](https://github.com/Open-HMG/HMG-API)

### 适配当前车机（无原生 Wi-Fi 版）的推荐功能模块
* **投屏与仪表联动增强** (`enhanced.projection`)：解除 CarPlay / Android Auto 行驶中的交互限制，增强路口转向同步。
* **方向盘语音键重映射** (`voicehandler.vr-gates`)：支持自定义语音按键的短按/长按行为（如短按原厂语音、长按唤醒 Siri / Google Assistant）。
* **音频 EQ 引擎（可选）**：[alexkozler/Gen5W-EQ-Engine](https://github.com/alexkozler/Gen5W-EQ-Engine)（多段 DSP 均衡器调节）。
* **PHEV 电量路由（可选，仅在使用 Android Auto 且配合 HMG-API 1.1.0-rc.10+ 时适用）**：[Open-HMG/projection-ev-routing](https://github.com/Open-HMG/projection-ev-routing)。
* *(注：因主机无 `wlan0` 芯片，跳过 `wireless.projection` 与 `Open-HMG/hmgapi-wireless-cp-aa`。)*

---

## 4. 常用 ADB 与 NEMESIS 运维命令（Windows CMD 兼容版）

> **注意**：车机系统为 Android 4.4.2，不支持 `scrcpy` 和 `adb reverse`；Windows CMD 下通过管道向 `nemesis root` 传参可避免引号转义问题。

### 离线安装模块与第三方 APK（需兼容 Android 4.4 / API 19 / ARMv7）
```bat
:: 1. 推送并安装 NEMESIS 模块包 (.zip)
adb push <模块文件名>.zip /sdcard/
echo /system/xbin/nemesis install /sdcard/<模块文件名>.zip | adb shell /system/xbin/nemesis root

:: 2. 安装第三方 Android 应用 (.apk)
adb install <应用文件名>.apk
```
