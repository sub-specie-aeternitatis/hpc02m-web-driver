# HPC02M Pro 2K 独立 HID 协议记录 2026-12-18

## 设备

- 无线接收器：`VID 0x3554 / PID 0xF53E`，product `incott 2K receiver`
- 有线鼠标：`VID 0x3554 / PID 0xF53D`
- 鼠标 MCU：nRF52833；传感器：PAW3395；接收器：CH32V305
- HPC 官方驱动：incott HPCpro 1.1.0.4
- 设备固件：接收器 v1.11，鼠标 v1.11（官方驱动均显示当前最新）
- HPC02M Pro 2K：无线最高 2000Hz，有线最高 1000Hz；无 4K 固件

## 通道

- 2K 接收器有多个 HID 集合，都会显示为 `incott 2K receiver`（VID 3554 / PID F53E）。
  WebHID 必须选 **`col05`**：
  - `usagePage = 0xFF02`、`usage = 0x02`
  - Input/Output Report ID `8`，各 17 字节（含 report ID）
- 其他集合包括键盘、鼠标、consumer、vendor 等；选错集合时
  `sendReport(8, ...)` 会失败或落到错误通道。
- 页面 WebHID 过滤器已经限定到 `usagePage 0xFF02 / usage 2`，并校验
  `collections` 中存在 output report ID 8。
- Output Report 8：16 字节
- 写入后通常要补 `08 03` 提交/查询包：
  `03 00 00 00 00 00 00 00 00 00 00 00 00 00 00 4A`（不含 report ID）
- 回报率闭环验证：1K = 1.000ms，2K = 0.500ms；只发 `08 07` 不生效。

## 回报率

Output 8，命令 `0x07`，16 字节：

```text
07 00 00 00 02 <code> <0x55-code> 00 00 00 00 00 00 00 00 EF
```

| 回报率 | code |
|---|---:|
| 125 | 0x08 |
| 250 | 0x04 |
| 500 | 0x02 |
| 1000 | 0x01 |
| 2000 | 0x10 |
| 4000 | 0x20（2K 接收器忽略，实测仍 2K） |

## DPI / X/Y

Output 8，命令 `0x07`，16 字节：

```text
07 00 00 10 04 <Xraw> <Yraw> 00 <0x55-Xraw-Yraw> 00 00 00 00 00 00 DD
```

- `Xraw = (XDPI / 50) - 1`，`Yraw = (YDPI / 50) - 1`
- 800 → raw 0x0F；1600 → 0x1F；3200 → 0x3F
- X/Y 独立：已在真机测试通过；驱动 UI 没暴露，但 `DriverLib.DPIConfig` 内部有 `xDPI/yDPI/DPIex/color`
- 页面当前安全范围 50–12800（单字节 raw）；32000 的高位编码尚未确认
- 写入后同样补 `08 03` 提交包
- 页面不读取设备当前 DPI

32000 时抓到的包：

```text
08 07 00 00 10 04 3F 3F 55 82 ... DD
```

高位/`DPIex` 含义未确认，不能猜写。

## 远距离 / 抗干扰模式

Output 8，命令 `0x16`：

```text
开：08 16 00 00 00 0A 01 00 ... 2C
关：08 16 00 00 00 0A 00 00 ... 2D
```

- 通过用户“开→关→开”两次顺序确认：01=开，00=关
- 页面只写，不读取当前状态；实际覆盖距离/功耗未测
- 打开会增加工作电流、降低续航

## 电量 / 电池状态

native `UsbFinder_GetBatteryLevel` 使用 Output 8 命令 `0x04`：

```text
请求：08 04 00 00 00 00 00 00 00 00 00 00 00 00 00 00 49
响应：08 04 00 00 00 02 PP 00 VV VV ...
```

- `PP`：电量百分比（抓包见 0x37=55、0x3C=60）
- 第 7 字节：充电/状态标志
- 第 8/9 字节：电压 mV（抓包见 0x0F50=3920mV）
- 响应校验：`0x55 - sum(bytes)` 在最后一字节
- 官方驱动 `ShowBatteryValue=0` 默认只显示图标；改成 1 后设备页显示具体百分比
- 官方驱动占用设备时，网页查询可能只收到 ACK（`08 00 01`），不返回 08 04
- 官方驱动抓包确认（进入设备页时）：
  `08 04 00 00 00 02 37 00 0F 50 ... B1`

## 传输层关键：control SET_REPORT vs WebHID interrupt OUT

官方驱动 `HidUsb.dll` 的查询/命令使用：

```text
HidD_SetOutputReport(handle, report, 17)  // control SET_REPORT, wValue=0x0208
```

设备才会回真实查询结果：

```text
08 04 → 08 04 ... 电量/电压
08 01 → 08 01 ... 握手
08 03 → 08 03 ... 在线/配置
08 08 → 08 08 ... Flash
```

而 Chromium WebHID 的 `sendReport` 在 Windows 上用 `WriteFile` 走 interrupt OUT：

- 在本机 HPC02M 2K 实测中，WebHID interrupt OUT 发送回报率 / DPI 命令只得到 ACK，设备没有应用设置
- 查询类命令只回 `08 00 01` ACK，不回真实数据
- WebHID 没有暴露 control SET_REPORT 的接口；`sendFeatureReport` 走 SET_FEATURE，设备没有 Feature 8，返回失败

所以本网页无法可靠读取或写入电量、Flash、当前配置；这不是协议没解，而是 WebHID 传输通道限制。完整读写需要官方驱动或本机 `HidD_SetOutputReport` helper：

```text
HidD_SetOutputReport 08 04 ... 49
→ 08 04 00 00 00 02 37 00 0F 47 ...   (55%, 3911mV)
```

## Flash 读取（control SET_REPORT）

正确请求（字节位置容易写错）：

```text
08 08 00 00 00 0A ... checksum
```

- `08 08`：命令
- byte3：offset 高
- byte4：offset 低
- byte5：读取数量（最多 10）
- 注意：`08 08 00 00 00 0A` 是 offset=0, count=10；多一个 0 会把 count 写到 byte6，设备只回 `08 08 01 ...`。

实测响应：

```text
08 08 00 00 00 0A 10 45 06 4F 01 54 00 55 00 55 92
```

- Flash offset 0 的 byte0 = `0x10`，对应 2000Hz
- DPI 当前态读 Flash offset 4；实测该字节为 `0x01`（不是 raw DPI）
- 长距离开关写入 `08 16` 后，`08 03` 与 Flash block0 都不变，无法通过这些回读
- 电量读 `08 04`，与 Flash 无关

## 本机电量 helper

- `tools/hpc_battery.py`：用 `HidD_SetOutputReport` 发 08 04，读回电量/电压
- `tools/hpc_battery.py`：在 Windows Python 环境运行
- 实测：`Battery: 55% / Charging flag: 0 / Voltage: 3911 mV`
- 运行前需完全退出官方驱动

## 无法做

- 4K：2K 接收器/2K 版硬件上限；写 0x20 后输入间隔仍 0.5ms
- 驱动/安装包没有 4K 固件；没有 4K 固件可刷
- 驱动安装目录没有固件二进制；固件在鼠标/接收器芯片内

## 页面

- `hpc02mpro.html`：独立 HPC02M Pro 页面
- WebHID 简版：`hpc02mpro_webhid.html`（只保留实验入口；当前固件下 interrupt OUT 写入不会应用）
- 已支持（经 `tools/hpc_bridge.py` 完整读写）：
  - 回报率、DPI 8 档、X/Y 独立、DPIex/32000 编码、DPI 指示灯、DPI 颜色
  - 传感器：LOD、LP/HP/Corded、Peak Performance、Motion Sync、Angle Snap、Ripple、去抖
  - 灯光：Light Bar 模式/颜色/亮度/速度/开关、移动关灯、静止关灯、DPI 灯效
  - 按键 16 个、快捷键/组合键上下文 6 项、宏 16 槽/每槽 70 事件
  - 电量、版本、CID/MID、远距离模式、长距离开关
  - FlashDataMap 导入/导出、原始 map 查看
- 未做（网页不伪造）：固件升级、配对、Dongle LED（4K）、鼠标垫表面校准、Windows 鼠标属性、开机启动、驱动语言
- 关键限制：完整读写必须走本地 bridge；在当前测试的 HPC02M 2K 固件上，纯 WebHID 的 interrupt OUT 写入只会得到 ACK、不会应用，读取 flash/电量也需要 control SET_REPORT

## 全量驱动的实现方式

- 官方驱动：incott HPCpro 1.1.0.4（Windows，C#）
- 分析方式：对官方驱动做离线静态分析；native `HIDUsb.dll` 的行为由 HID 抓包和离线分析确认
- 结构：`FlashDataMap` 0x28BC，设备 flash 6912 字节
- 读：`08 08` 分块读 6912；bridge 用 native `CS_ProtocolDataParser` 解析
- 写：native `CS_ProtocolDataCompareUpdate` 对比旧/新 FlashDataMap，生成 0x07 写队列；bridge 捕获队列并用 control SET_REPORT 发送
- 运行 bridge：`python tools/hpc_bridge.py`
- bridge 端口：`http://127.0.0.1:8765`
