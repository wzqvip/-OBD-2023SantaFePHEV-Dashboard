# 2023 Santa Fe PHEV Limited 车机（Gen5W S5W_M）资料与调研

抓取时间：2026-12-12，通过 USB ADB + `nemesis root` 从车机实时读取。原始输出全部在 [raw/](raw/)，部署记录见 [docs/headunit_deployment.md](../docs/headunit_deployment.md)。

## 目录

| 路径 | 内容 |
|---|---|
| `raw/` | getprop、build.prop、cpuinfo、meminfo、dmesg（root）、logcat、USB 设备树、网卡、驱动、分区、挂载、包列表、系统服务、dumpsys（display/wifi/connectivity）等原始抓取 |
| `packages/nemesis-core/` | NEMESIS 1.17.3 官方发布包（USB 安装包、在线更新包、OTA 包） |
| `packages/store/` | NEMESIS 商店常用包（17 个，均已按商店 SHA-256 校验） |
| `packages/hmg-api/` | HMG-API 1.1.0 + 无线 CarPlay/AA 模组 2.2.0（已按 SHA256SUMS 校验） |
| `packages/eqengine/` | Gen5W EQ Engine 0.8.7 U 盘安装 / 救援包（SHA-256 与发布说明一致） |

---

## 1. 平台与硬件参数

| 项目 | 值 |
|---|---|
| 设备代号 | `wp_daudioplus_tmphev23_us`（D-Audio Plus，TM = Santa Fe，PHEV 23 款，美规） |
| 车型信息 | `ro.product.vehicleinfo=TMCP.S5BM`，`ro.product.vcrm.model=tmphev`，SOP 年份 2022 |
| 零件号 | `96560CL560` |
| 固件 | `TM_P_23.USA.S5W_M.V015.012.260507`（`ro.build.product=TMPHEV23.USA.0000.V015.012.260507`） |
| Android | 4.4.2 / API 19 / `KVT49L dev-keys` |
| 内核 | `Linux 3.18.24-tcc`，gcc 4.7，SMP PREEMPT，编译于 2026-05-07 KST；**不开启 modversions**，vermagic=`3.18.24-tcc SMP preempt mod_unload ARMv7 p2v8` |
| SoC | Telechips TCC897x，4 核 ARM Cortex-A7（part 0xc07），NEON / VFPv4 / LPAE |
| GPU | Mali-Utgard（Mali-400 系列），OpenGL ES 2.0 |
| 内存 | 1.7 GB（MemTotal 1784880 kB） |
| 存储 | eMMC `S0J59X` 118 GiB；`/system` 1.9G（剩 568M），`/data` 992M（剩 848M） |
| 屏幕 | 1920×720 @60Hz，240 dpi，内置触摸屏 |
| 主板硬件版本 | `daudio_hw_ver=34014465`，ADC：hw=152 main=902 bt=508 lcd=1271 |
| 视频编解码 | VPU（H.264 等）、HEVC、JPU 模块 |
| 音频格式 | AAC / MP3 / FLAC / APE / Vorbis / WAV / WMA |
| GPS | Trimble 时钟源，GPS 固件 `6.12.7.2023621` |
| 蜂窝 | LG Innotek 调制解调器（USB VID:PID `1d74:3104`），高通 **MDM9628**，基带 `MODEM.01U_WVZW … LTD-VL3000.230417`，Verizon，走 `rmnet0`（10.160.x.x 私网，仅 BlueLink） |
| 蓝牙 | Broadcom，地址 `50:81:40:xx:xx:xx`（已脱敏），设备名 "Santa Fe"；固件里同时带 BCM89071 (`bcm20702.hcd`) 和 BCM89359 (`bcm4349.hcd`) 两种模块的补丁 |
| 以太网 | 有 `eth0`（SoC 内置 GMAC，`71600000.gmac`），DOWN，无外接 |
| USB 控制器 | `dwc_otg`（bus 1，OTG，就是**前面用户 USB 口**，现在处于从机模式跑 ADB）；`tcc-ehci`/`ohci`（bus 2/3，内部，只挂了 LTE 模块） |
| 投屏相关进程 | `com.daudio.app.dipo`（CarPlay）、`com.google.android.projection.sink`（Android Auto）、`com.daudio.app.phoneprojection`、`iapserver`、`com.tcc.iap2server` |
| 导航 | `com.mnsoft.navi`（HKMC_Navi_ExSL，现代 MnSoft） |
| NEMESIS | 1.17.3，守护进程 PID 149 以 root 运行 |

---

## 2. 有没有 Wi-Fi 硬件？——**结论：没有装（软件栈齐全，但芯片没贴/没上电）**

证据：

| 检查项 | 结果 | 说明 |
|---|---|---|
| `/proc/net/dev`、`/sys/class/net` | 无 `wlan0` / `p2p0` | — |
| 内核启动参数 | `androidboot.wifimac=`（空） | 工厂没写 Wi-Fi MAC；有 Wi-Fi 的车机这里有值 |
| dmesg | `tcc_bluetooth_probe: BT_RESET[1], WIFI_REG_ON[0]`；`wifi_reg_on_port=46, gpio_get_value: 0` | Wi-Fi 使能脚 GPIO46 一直是低电平 |
| SDIO 总线 | 有 `mmc1` 主控，但 `/sys/bus/sdio/devices` 为空，`mmc1` 下没有卡 | Broadcom Wi-Fi 走 SDIO，这里没有任何设备被识别 |
| 驱动 | `bcmdhd.ko` 已加载，`/system/wifi/` 有 `fw_bcmdhd.bin`、`89359.clm_blob`、`bcmdhd.cal` | 这是所有 Gen5W 共用的固件，装了驱动不代表有芯片 |
| WifiService | "Wi-Fi is enabling" 一直卡住，扫描结果为空 | 驱动找不到芯片 |
| 特性 | 有 `com.hkmc.software.wifi.module`，**没有** `android.hardware.wifi` | — |

推测：这台主板配的是**只有蓝牙**的 BCM89071 模块；BCM89359 是 Wi-Fi + 蓝牙二合一，用在带 Wi-Fi 的车型上。NEMESIS 文档也说 Wi-Fi 按钮只在"带 Wi-Fi 模块的车机"上出现。靠软件打开 Wi-Fi 不可能，需要换主板/模块或外接 USB Wi-Fi。

## 3. 能不能无线 CarPlay？

* **原厂路线（`wireless.projection` + `projection.carplay-aa` / `enhanced.projection` / Open-HMG `wireless-carplay-aa`）：不行。** 这些包都是打开原厂已有的 Wi-Fi 热点，Open-HMG 仓库明确写了 "requires a Gen5W head unit with Wi-Fi hardware"。
* **USB Wi-Fi 网卡路线（`jmk-wifi` 2.1.4）：技术上有希望，但现成包不让装。**
  * 它带的 Realtek `88x2bu.ko`（RTL8812BU/8822BU）和 `8851bu.ko`（RTL8851BU）的 vermagic 是 `3.18.24-tcc SMP preempt mod_unload ARMv7 p2v8`，**和这台车机内核一字不差**，而且两边都没开 modversions，所以模块大概率能加载（它是按 tcc803x 配置编的，没实测过 TCC897x）。
  * 但这个包限定 `os="*.KOR.*"`（只给韩国固件，韩文界面），还依赖 `jmk-map-menu`，安装时会被拒绝。驱动源码和补丁按 GPL-2.0 开放，但构建脚本禁止复用，所以要自己移植就得另写构建流程。
  * 另一个问题：用户 USB 口只有一个 `dwc_otg`。插 Wi-Fi 网卡就占了有线 CarPlay 要用的口，不过无线 CarPlay 本来也就不需要它了（需要 USB Hub 或单独供电的口才能同时用别的设备）。
* **最省事的办法：外置无线 CarPlay 盒子**（插在 USB 口上，车机以为是有线 CarPlay），不用改车机。

## 4. USB 口自己接 4G 网卡能不能用？

* **内核里有的 USB 网卡驱动**：`cdc_ncm`、`cdc_subset`、`net1080`、`rmnet_ether`（另有 `cdc_acm`、`usbserial`）。`usbnet` 核心已编进内核。
* **没有**：`rndis_host`、`cdc_ether`（ECM）、`qmi_wwan`、`option`、`ipheth`（iPhone USB 共享）、`usb_modeswitch`、`pppd`。
* 所以：
  * 常见的 4G 网卡（华为 E3372 HiLink 等）用 RNDIS/ECM，**插上去不能直接用**；只认 NCM 模式的网卡才可能直接出 `usb0`。
  * 因为内核 vermagic 已知、没有 modversions（`jmk-wifi` 已经证明可以给这个内核另编模块），自己用 Linux 3.18.24 源码交叉编译 `cdc_ether.ko` / `rndis_host.ko` 是**可行的**。
  * Android 4.4 的 ConnectivityService 不会管 `usb0`，需要 root 脚本手动 `dhcpcd usb0`、加默认路由和 DNS。**不要动 `rmnet0` 的路由**（BlueLink）。
  * NEMESIS 的调试防火墙允许 `wlan*`、`bnep*`、`usb*`、`rndis*` 走流量，并默认屏蔽内置调制解调器，所以接上后 NEMESIS 商店、更新能直接用这条网络。
  * 网卡同样占用唯一的用户 USB 口（和有线 CarPlay 冲突）。
* **现成替代方案**：商店里的 `bluetooth.pan` 3.0.1（已下载），通过手机蓝牙热点让车机上网，不占 USB 口，不用编驱动。

## 5. CarPlay 时仪表中间屏显示导航（TBT）能不能联动？——**有软件方案，有希望**

原厂只有内置导航（`com.mnsoft.navi`）会通过 `HKMC_Navi_ExSL` 把转向信息发给仪表。社区方案就是把 CarPlay/AA 的导航数据转发到同一个通道：

| 包 | 说明 | 适用性 |
|---|---|---|
| `projection.turn-by-turn` 1.3.0（NEMESIS） | CarPlay 和 AA 的下一个转向、距离、车道、到达时间显示到仪表和 HUD。用 LivePatch 改 `HKMC_DiPO`、`HKMC_GPM`、`HKMC_Navi_ExSL`、`Iap2ServerApp` 的 odex | `os=any`。**依赖** `projection.carplay-aa` → `wireless.projection`。依赖链本身不检查 Wi-Fi 硬件，TBT 的代码钩在 DiPO/GPM 上，有线 CarPlay 也走同样路径，**有线投屏理论上可用**，但没有 S5W_M + 无 Wi-Fi 车机的实测报告。装 `wireless.projection` 会让系统声明支持无线投屏，在无 Wi-Fi 车机上可能出现无效的无线选项 |
| `enhanced.projection` 4.1.0 | 上面三个包的合集 + 控制 App | 同上 |
| `hmgapi.wired-carplay-tbt-lx2pe` 0.1.46（HMG-API） | **明确写了支持有线**的 CarPlay 转向和车道引导；AA 还没做 | 需要 HMG-API ≥1.0.2；名字里的 lx2pe 是帕里斯帕德，Santa Fe 是否有对应的钩子映射未知 |

**结论：走 NEMESIS 路线，装 `projection.turn-by-turn`。** HMG-API 1.1.0 发布说明里写了它 "is separating from NEMESIS"，商店里也有包声明和 `hmgapi` 冲突，所以本车不装 HMG-API（`packages/hmg-api/` 仅留档）。

**旁证**：[HMG-Leafia-Plus #175](https://github.com/VysseCodes/HMG-Leafia-Plus/issues/175)（2026-10-31）。车机 `SG2EV.USA.0000.V015.012.260507`（2023 款 Niro EV），同为 `S5W_M` / 260507，同样没有 Wi-Fi（`failed to power up DHD`）。作者确认**有线 CarPlay 的转向在 HUD 上可以显示**，无线 CarPlay 起不来。Leafia-Plus 已于 2026-11-01 归档，而且和其他投屏包改的是同一批文件，所以本车不装它；NEMESIS 的 `projection.turn-by-turn` 是同一类补丁的独立维护版本。

### 安装记录（2026-12-12）
`nemesis compat` 三个包都是 `compat=full`。按依赖顺序安装：
1. `wireless.projection` 2.0.5：✅ 安装过程中车机会**自动重启一次**（ADB 会断开，属正常现象）。
2. `projection.carplay-aa` 1.0.7：LivePatch 需要现场移植 `HKMC_DiPO`、`Iap2ServerApp`、`Bluetooth` 等应用，**耗时 5 分钟以上**。
3. `projection.turn-by-turn` 1.3.0。

卸载（按相反顺序）：`nemesis uninstall projection.turn-by-turn`，然后依次卸载 `projection.carplay-aa`、`wireless.projection`。

## 6. 中间屏幕能不能自定义内容？

* **仪表中间那块屏**：属于仪表 ECU，不是车机 Android 画的。车机只能通过已有协议发送有限的内容：转向图标、距离、车道、路名/到达时间、媒体/电话信息等。**不能任意画图**。上面的 TBT 包就是在这个协议范围内工作的。要做更多（比如自定义仪表画面），需要逆向 M-CAN 上车机发给仪表的报文，目前没有现成方案。
* **车机主屏（1920×720）**：可以大幅自定义：
  * `gen5w.launcher` 0.6.2（已下载）：主题主屏，主题见 market.ioniqthemes.com
  * `ccnc.gen5w`：ccNC 风格的整套主屏和应用（23 MB，没下载，需要可以再拉）
  * `gen5w.boot.themes`（已下载）：自定义开机画面和关机视频
  * `deflight.buttonmapper`（已下载）：自定义方向盘/面板按键
  * 也可以直接 `adb install` 兼容 API 19 / ARMv7 的普通 APK

---

## 7. 已下载安装包清单

### `packages/nemesis-core/`（v1.17.3，来自 xwtk/hmg_nemesis Releases）
| 文件 | 大小 | 用途 |
|---|---|---|
| `nemesis-usb-update-package.7z` | 3.3 MB | U 盘全新安装 |
| `nemesis-update-1.17.3.zip` + `NEMESIS.data` | 1.7 MB | U 盘 / Manager 在线更新 |
| `ota_package.tar` | 1.9 MB | OTA 方式安装 |

### `packages/store/`（NEMESIS 商店，`portal.xwtk.cloud`，全部 SHA-256 OK）
| 包 | 版本 | 用途 | 本车适用性 |
|---|---|---|---|
| `projection.turn-by-turn` | 1.3.0 | CarPlay/AA 转向 → 仪表/HUD | 见第 5 节，值得一试 |
| `projection.carplay-aa` | 1.0.7 | 无线 CarPlay + AA 稳定性修复 | 无线部分不可用；TBT 的依赖 |
| `wireless.projection` | 2.0.5 | 打开原厂 Wi-Fi + 无线 AA | 无 Wi-Fi，仅作依赖 |
| `enhanced.projection` | 4.1.0 | 以上合集 + 控制 App | 同上 |
| `projection.wifi-recovery` | 1.0.0 | Wi-Fi 关闭后恢复热点 | 不适用（EPP 依赖） |
| `hmgapi.wired-carplay-tbt-lx2pe` | 0.1.46 | 有线 CarPlay 转向 → 仪表 | 需要 HMG-API |
| `bluetooth.pan` | 3.0.1 | 通过手机蓝牙热点上网 | 适用，可替代 4G 网卡 |
| `eqengine` | 0.8.7 | 10/20 段 EQ，AA 48 kHz 输出 | 适用（Android 4.4） |
| `deflight.buttonmapper` | 1.3.4 | 按键自定义 | 适用 |
| `adb.tcp` | 2.0.0 | 工程模式 ADB 菜单 | 适用 |
| `gen5w.launcher` | 0.6.2 | 主题主屏 | 适用 |
| `gen5w.boot.themes` | 1.0.0 | 开机画面/关机视频 | 适用 |
| `keyboard.hackers` / `keyboard.activate` | 2.0.2 | 输入法（限 S5W_M） | 适用 |
| `media.codecs` | 2.2 | ExoPlayer 类 App 视频解码 | 适用 |
| `hu.logger` | 1.0.0 | 投屏/蓝牙/电源事件日志 | 适用（与 EPP 冲突） |
| `jmk-wifi` | 2.1.4 | USB Wi-Fi 网卡当热点 | 限韩国固件，**装不上**，留作驱动参考 |

> 文档里提到的 `voicehandler.vr-gates` 目前不在商店目录里（可能已下架或并入别的包）。

### `packages/hmg-api/`（Open-HMG/HMG-API v1.1.0）
`hmgapi-1.1.0-nemesis-package.zip`（商店格式）、`hmgapi-1.1.0-nemesis.zip`、`hmgapi-1.1.0-usb.zip`、`wireless-carplay-aa-2.2.0-nemesis-package.zip`（需要 Wi-Fi，仅留档）、`SHA256SUMS`。

### `packages/eqengine/`
`eqengine-stick-0.8.7.zip`（U 盘安装）、`eqengine-rescue-stick-0.8.7.zip`（救援）。

安装命令（Windows CMD，参见部署记录）：
```bat
adb push <包>.zip /sdcard/
echo /system/xbin/nemesis install /sdcard/<包>.zip | adb shell /system/xbin/nemesis root
```

## 8. 待验证 / 下一步

1. 实测 `projection.turn-by-turn` 在有线 CarPlay 下仪表是否出转向。
2. 4G 网卡：交叉编译 `cdc_ether.ko` / `rndis_host.ko`（Linux 3.18.24，gcc 4.7，ARMv7），或者先找一个 NCM 模式的网卡直接测试。
3. USB Wi-Fi：用 `insmod` 试加载 `88x2bu.ko`，看 TCC897x 上能否起 `wlan0`（只加载驱动，不动系统 Wi-Fi 配置）。
