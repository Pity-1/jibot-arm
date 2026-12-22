# Jibot 六轴机械臂

主控固件STM32F103C8T6(HAL库）

已在电脑上编译固件并模拟串口、存储和视觉输入。首次连接、烧录和复位前请先断开舵机电源，确保机械臂有支撑，清空运动范围。

项目分为固件和上位机两个模块。

| 目录 | 内容 |
|---|---|
| [firmware](firmware/README.md) | STM32F103C8T6 / ZL-KPZ51 主控固件，支持逆运动学、动作组存储、PS2 手柄与 K210 视觉自动夹取 |
| [desktop](desktop/README.md) | Python 本地控制台，在浏览器中调试关节、编辑和下装动作组、控制视觉功能及诊断设备 |

> **离线预览**　下载并解压后，用浏览器打开 [desktop/preview.html](desktop/preview.html)。无需安装 Python，不连接串口，也不写文件。
>
> **首次上电前**请读[固件安全须知](firmware/README.md#安全须知)。打开串口可能经 DTR/RTS 复位主控并执行开机动作组。`$DST!` 和 `$RESET!` 都是软件停止，**不会切断舵机电源**。紧急情况请直接断电。

请保持 `firmware/` 和 `desktop/` 同级。上位机自检会读取固件源码。

## 快速入口

- 用 Keil 打开 [JibotHAL.uvprojx](firmware/MDK-ARM/JibotHAL.uvprojx)。构建与烧录步骤见[固件说明](firmware/README.md)。
- Windows 运行 [desktop/start.bat](desktop/start.bat)，或按[上位机说明](desktop/README.md)安装依赖后，在 `desktop/` 中运行 `python jibot_controller.py`。
- 查阅[串口协议](firmware/docs/protocol.md)和[固件架构](firmware/docs/architecture.md)。
- 提交改动前请阅读[贡献指南](CONTRIBUTING.md)。安全问题请按[安全策略](SECURITY.md)私密报告。

## 选择接线和配套软件

| 用途 | 接口 | 本包提供的内容 |
|---|---|---|
| 电脑调试、下装和读回 | USART1，PA9 发、PA10 收 | STM32 固件和 Python 控制台，运行时 115200 8N1 |
| 总线舵机 | USART3，PB10 发、PB11 收 | 动作转发和 [ID 逐只核对工具](firmware/docs/bus-servo-id.md)。样例按底座至夹爪 000～005 排列 |
| ESP32-S3 语音控制 | USART3，当前配置注明的外部控制器 | STM32 侧命令解析。需另备 ESP32-S3 程序 |
| K210 单目视觉 | USART3，替换语音控制器 | STM32 侧目标帧解析和实验性自动夹取。需另备 K210 程序并标定相机 |

请根据实际板卡和总线接口选配。不要将 ESP32-S3 与 K210 两个主动发送端直接并接到 PB11。`ZONG_XIAN_ZHU_REN` 记录接线选择，切换宏不会替你切换线路。自动夹取没有碰撞检测。

## 首次使用

1. 首先在隔离舵机动力的状态下确认固件。只读命令 `$CAP!` 应返回 `@CAP:JIBOT-2!`。旧固件可能把读回的动作发到舵机总线，未确认版本时请先升级。上位机的下装、读回、擦除和开机配置功能都会检查这一应答。
2. 在 USART1 上用 `$DRS!` 核对 `preCmd`。`UNKNOWN` 表示存储状态未确认。需要取消开机动作时发送 `<$!>`，收到 `@CLEAR PRE_CMD OK!` 后再次核对。擦除普通动作组不会移除单组开机快照。
3. 核对舵机编号及行程。网页默认关闭实时下发和同步播放。下装前核对快捷动作区间和六轴数据，逐帧收到独立 `A` 才继续。若中途停止或报错，请在执行前重新读回核对，已写入的帧不会自动回滚。
4. 在隔离动力时测试 `$DST!`。`@STOP OK!` 只表示主控已处理停止请求，无法证明舵机已经停稳。运行中紧急情况请直接切断舵机动力。确认硬件和接线后再进行有人值守的空载试验。

## 离线回归

在仓库根目录运行以下命令。完整检查需要 Python 3.8 或更高版本、本机 GCC、Node.js、Edge 或 Chrome，以及[上位机依赖](desktop/requirements.txt)。请先在仓库根目录用 `python -m pip install -r desktop/requirements.txt` 安装依赖。测试使用模拟外设，最后两项会重新生成预览、报告和截图。

```sh
python firmware/tests/run_tests.py
cd desktop
python -m unittest test_control test_cli
python selftest.py
python download_actions.py actions.ini --dry
python make_preview.py
python ui_check.py
```

## 许可证

项目作者编写的代码与文档采用 [MIT + NO CLAUDE（MITNC-1.0）](LICENSE)，标识为 `LicenseRef-MITNC-1.0`。第 2 条将 Anthropic、其关联方和条款列明的其他主体排除在授权范围之外。因此本项目公开源码，但不符合 [OSI 开源定义第 5 条](https://opensource.org/osd)。

- 此次变更前按 [MIT 许可](https://github.com/Pity-1/jibot-arm/blob/dbdbb7491e986818be80e786e1f908fca8573b9e/LICENSE) 发布的版本仍可按原条款使用。
- ST HAL 和 CMSIS 等组件沿用各自许可证，详见[固件第三方说明](firmware/THIRD_PARTY_NOTICES.md)和[许可文本](firmware/LICENSES/)。
- 上位机的运行时依赖为 `pyserial`（BSD-3-Clause），详见[上位机第三方说明](desktop/THIRD_PARTY_NOTICES.md)。
