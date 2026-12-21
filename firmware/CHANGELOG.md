# 更新记录

## 2026-12-21 · `JibotHAL-20261221-r2`

固件启动标识见 `App/Inc/app_config.h` 的 `GU_JIAN_BAN_BEN`。W25Q64 中的数据版本号 `BAN_BEN_HAO` 仍为 `20260928`。升级后请保持舵机断电，先核对旧开机设置和动作组。

- 新增 `$CAP!` 查询，向请求串口回复 `@CAP:JIBOT-2!`。`$PTG` 只从 USART1 输出动作组，USART3 的 `$DRS!` 在 `preCmd:` 字段仅显示状态。舵机 ID 短应答只转发到上位机。
- 两路串口单独识别软件停止请求，主循环优先处理并清除待处理的旧帧。`$DST!` 回复 `@STOP OK!`，`$RESET!` 回复 `@RESET OK!`。停止取消动作队列、PWM 插补和视觉请求，广播 `#255PDST!`，舵机仍有电。
- 单组操作替换旧播放队列。多组调度按各轴换算后的最长时长推进。遇到空组或读取失败时执行软件停止并从 USART1 报告 `@GroupError!`，避免误报 `@GroupDone!`。
- 开机设置独立于当前播放队列。单组保存动作快照，多组保存区间命令。清除需单独发 `<$!>`，擦除动作组不会清除开机设置。配置读取异常时显示 `preCmd:UNKNOWN`。
- Flash 修改前检查扇区读取结果，跳过相同内容，仅在必要时擦除并重写整扇区。写入和擦除后核对结果。读回失败或被中止时报 `@PTG E!`。`$DEA!` 只擦除前 256 组。
- 单目对准后前伸保留底座方向。开爪或对准阶段目标丢失、对准超时会中止当次流程。软件停止取消视觉动作时不主动张爪。
- 新增 `python tests/run_tests.py`，使用电脑端 GCC 和模拟外设测试串口、存储、开机、调度、停止和视觉流程。构建与实机核对步骤见 [README](README.md)，上位机配套改动见[上位机更新记录](../desktop/CHANGELOG.md)。
- 仓库使用 `firmware/` 和 `desktop/` 两个同级模块。按本目标编译依赖精简 `Drivers/`，保留 Keil 工程、CubeMX 工程和第三方许可。

## 首次开源快照（基于 JibotHAL-20260928）

### 功能

- STM32F103C8T6 / ZL-KPZ51 的 STM32Cube HAL 固件：CubeMX 初始化 + `App/` 应用层；
- 兼容 Jibot1 的 `$……!`、`#……!`、`{……}`、`<……>` 串口协议；
- 8 路 TIM2 软件 PWM（实际引出 0～6）与 USART3 总线舵机命令转发；
- 动作组存取（W25Q64，`G0000`～`G2047`，每组 256 字节）、偏差与开机动作组保存、读回与擦除；
- 四连杆逆运动学 `$KMS:x,y,z,t!`；
- PS2 三档手柄：普通 / 智能(AI) / 视觉；
- K210 二进制帧解析、单目测距、自动夹取状态机，超声波/红外备选测距；
- 电池电压检测、约 3 s 独立看门狗、工作灯/蜂鸣器、`$PIN!` 引脚自检。

### 开源准备

- 新增 `README.md`、`LICENSE`（MIT）、`THIRD_PARTY_NOTICES.md`；
- 新增 `CONTRIBUTING.md`、`SECURITY.md`、`CHANGELOG.md`、`.github/` Issue 与 PR 模板；
- 新增 `docs/protocol.md`、`docs/architecture.md`、`docs/bus-servo-id.md`，按当前代码校对过字段名与行为；
- 新增 `.gitignore`（忽略 Keil 构建产物与本机 FlyMcu 配置）和 `.gitattributes`。
