# Jibot 六轴机械臂 · HAL 固件

面向 **Jibot 六轴机械臂 / ZL-KPZ51 控制板** 的 STM32F103C8T6 固件，当前标识为 **`JibotHAL-20261221-r2`**。基于 STM32Cube HAL 与 CubeMX，控制底座、大臂、小臂、手腕俯仰、腕部旋转和夹爪六个轴。

> 本目录只包含 **STM32 主控固件** 及其文档；配套的 Python 上位机在同级 [desktop/README.md](../desktop/README.md)。K210 脚本、ESP32 语音模块等其它组件不在本次源码包中。

> ⚠️ **首次上电/烧录前先看 [安全须知](#安全须知)**：舵机必须独立供电并与 MCU 共地；上电可能执行已保存的开机动作组；软件停止（`$DST!`）不会切断舵机电源。

## 特性

- **串口协议**支持 `$……!` 命令帧、`#……!` 单舵机帧、`{……}` 多舵机帧和 `<……>` 保存帧。与旧工具联用时请核对[指令协议](docs/protocol.md)，特别是回包端口与停止确认。
- **运动控制**包括六轴动作、`$KMS:x,y,z,t!` 逆运动学和动作组调度。
- **断电保存**：W25Q64（8 MB）可存 `G0000`～`G2047` 共 2048 个动作组（每组 256 字节），另存舵机偏差、开机动作组等；支持读回与擦除。
- **PS2 手柄**：普通 / 智能(AI) / 视觉 三档按键表；SELECT 循环切档，蜂鸣次数报档位。
- **视觉**：K210 12 字节二进制帧解析与校验、单目像素测距、自动夹取状态机；也可用超声波/红外测距模块。新增 `$VDM!`、`$VDS!`、`$AUTO!`、`$GRAB!`、`$VCAL:` 等命令。
- **诊断**：`$DRS!` 查固件信息/偏差/开机动作/电池电压，`$PIN!` 做舵机引脚自检；约 3 s 独立看门狗、工作灯、蜂鸣器。
- **可维护**：`Core/` 为 CubeMX 生成代码，`App/` 为独立应用层；`main.c` 只在 `USER CODE` 区调用 `xi_tong_chu_shi()` 和 `zhu_xun_huan()`。

## 硬件

| 项目 | 配置 |
|---|---|
| MCU | STM32F103C8T6（LQFP48，64 KB Flash / 20 KB RAM，Cortex-M3） |
| 时钟 | HSE 8 MHz × PLL9 = **72 MHz** |
| 控制板 | ZL-KPZ51（Jibot 六轴机械臂控制板） |
| 外部存储 | W25Q64，8 MB，SPI2 |
| 电压检测 | PA5 / ADC1_IN5，默认 11:1 分压。`di_dian_ya_jian_cha()` 阈值 9600 mV，**主循环不会自动调用**。请结合实际电源和分压电路核对 `battery:` 读数 |
| 串口 | USART1：上位机 / 串口 ISP；USART3：总线（K210、串口语音模块等）；均 **115200 8N1** |
| 调试/烧录 | 固件运行后 SWD 被关闭，使用 **USART1 串口 ISP**（BOOT0=1） |

### 引脚分配

| 功能 | 引脚 | 说明 |
|---|---|---|
| 舵机 PWM DJ0～DJ5 | PB3 / PB8 / PB9 / PB6 / PB7 / PB4 | DJ0～DJ4 为关节，DJ5 为爪子 |
| 舵机 PWM DJ6 | PA8 | 备用 |
| 蜂鸣器 BEEP | PB5 | |
| 工作灯 NLED | PB13 | 与 SPI2_SCK 共用 |
| W25Q64 | CS=PB12，SCK=PB13，MISO=PB14，MOSI=PB15 | SPI2 |
| PS2 手柄 | CLK=PA12，ATT=PA13，CMD=PA14，DAT=PA15 | 红灯模式 |
| 超声波/红外 S3 口 | TRIG=PB0，ECHO=PA2 | 也可把 PB0 作数字量输入 |
| 电池电压 | PA5 | ADC1_IN5 |
| USART1 | PA9=TX，PA10=RX | 上位机、串口 ISP |
| USART3 | PB10=TX，PB11=RX | 总线舵机、K210 或语音模块等共用。按硬件接口选择接线，避免多个发送端直接并接 |

> **PS2 与 SWD 互斥。** `App/Src/app_gpio.c` 中调用 `__HAL_AFIO_REMAP_SWJ_DISABLE()`，释放 PB3/PB4/PA13/PA14/PA15 给舵机和 PS2 使用。固件一旦运行，SWD 调试口不可用；请按下面的步骤用 **BOOT0=1 + USART1 串口 ISP** 烧录。想恢复 SWD 必须修改接线和固件，不能只改一个开关。

### 舵机输出

固件同时保留两种输出方式：

1. **软件 PWM**：TIM2 更新中断驱动，8 路、50 Hz（每通道 2500 µs 时隙，整帧 20 ms）。实际引出通道 0～6，通道 7 未接。
2. **总线舵机转发**。主控将上位机发来的 `#……!` / `{……}` 动作帧从 USART3 转发，并同时回显到 USART1。查询 ID 后，来自 USART3 的对应 `#nnnP` 或 `#nnnP!` 短应答只转到 USART1。原始查询回显不能证明舵机在线。

实测的一台整机使用 **总线舵机**（ID `000`～`005` 串联），其 PWM 引脚未接舵机；不同批次硬件可能不同，请以实物接线为准。总线舵机 ID 的排查见 [总线舵机与 ID](docs/bus-servo-id.md)。

## 固件目录

```text
firmware/
├─ App/
│  ├─ Inc/                    应用层头文件（配置、协议、视觉等）
│  └─ Src/                    14 个应用模块（全部手写）
├─ Core/                      CubeMX 生成：main.c / 中断 / MSP / HAL 配置
├─ Drivers/                   本目标使用的 ST HAL 和 CMSIS 文件及许可证
├─ docs/                      指令协议、总线舵机、架构说明
├─ tests/                     电脑端 GCC 回归测试及模拟硬件接口
├─ MDK-ARM/
│  ├─ JibotHAL.uvprojx        Keil MDK 工程
│  └─ startup_stm32f103xb.s   启动文件
├─ JibotHAL.ioc               CubeMX 工程
├─ LICENSES/                  第三方许可文本
├─ CHANGELOG.md
├─ THIRD_PARTY_NOTICES.md
└─ README.md
```

## 快速开始

### 1. 环境

| 项 | 版本 / 说明 |
|---|---|
| IDE | Keil MDK-ARM 5（uVision 5） |
| 编译器 | **Arm Compiler 5（ARMCC V5.06 update 5, build 528）** |
| 设备包 | Keil.STM32F1xx_DFP.2.2.0（见 `MDK-ARM/JibotHAL.uvprojx`） |
| HAL | STM32Cube FW_F1 V1.8.7 |
| CubeMX | 6.16.1（仅在重新生成底层代码时需要） |

> 工程使用 Arm Compiler 5 构建；较新的 MDK 默认不带 ARMCC 5，需要单独安装。本目录未提供 Arm Compiler 6、Makefile 或 CMake 构建。

### 2. 构建

以下命令均在 `firmware` 目录执行。使用 Keil 打开 `MDK-ARM/JibotHAL.uvprojx`，选择目标 `JibotHAL`，按 F7 编译。如果已将 `UV4.exe` 所在目录加入 PATH，也可在 PowerShell 使用以下命令。

```powershell
UV4.exe -b "MDK-ARM\JibotHAL.uvprojx" -j0 -o "MDK-ARM\build_log.txt"
```

请核对构建日志和本次生成的 `MDK-ARM\JibotHAL\JibotHAL.hex`。Keil 会生成 `RTE/` 和 `DebugConfig/`。本机调试配置不随仓库分发，使用调试器时可能需要重新选择探针。

### 在电脑上运行离线测试

准备 Python 3.8 或更高版本，并确认 PATH 中的 `gcc` 能生成本机可执行文件且支持 C11。Windows 可用 MinGW-w64 GCC。运行以下命令。

```sh
python tests/run_tests.py
```

脚本在临时目录生成测试程序，使用模拟的 HAL、UART 和 W25Q64 测试实际应用模块。覆盖串口查询及 ID 应答、读写失败与擦除范围、开机设置、动作时序、停止、视觉取消和 K210 对准。通过时会打印 `PASS`。无需接板，也不会生成可烧录的 STM32 固件。

> `Drivers/` 随附当前 STM32F103C8T6 工程所需的组件。用 CubeMX 重新生成前请备份。生成后可能多出其他驱动文件，请核对 `Core/Src/main.c` 的 `USER CODE` 区和 Keil 的 `Application/User/App` 分组，再完整编译。切换芯片或启用新外设时，请从对应版本的 STM32CubeF1 补齐驱动。

### 3. 烧录（USART1 串口 ISP）

1. 先切断舵机电源。用 **3.3 V 电平**的 USB 转串口模块接 USART1，模块 TX → PA10（RX），模块 RX → PA9（TX），GND 共地。不要把串口模块的 3.3 V 当作舵机电源。
2. 将 **BOOT0 置 1**，复位（或重新上电）进入芯片内置串口 Bootloader。
3. 打开 FlyMcu（或 STM32CubeProgrammer 的串口 ISP）：选择对应 COM 口，波特率 115200，选择 `MDK-ARM\JibotHAL\JibotHAL.hex`，下载并勾选校验。
4. 下载完成后将 **BOOT0 拨回 0**，复位，运行用户固件。

> `FlyMcuConfig.ini` 是 FlyMcu 的本机设置（含本机绝对路径/COM 口），已被 `.gitignore` 忽略；换机器时请在 FlyMcu 里重新选择串口和 hex。不同 USB 转串口芯片的 DTR/RTS 控制方式不同，按 FlyMcu 的常规串口 ISP 步骤操作即可。

### 4. 上电自检

保持舵机断电。通过 USART1（115200 8N1）观察启动信息。若打开串口时主控已启动，可能看不到该行。

```text
=== JibotHAL-20261221-r2 ready ===
```

先发送 `$CAP!`，收到 **`@CAP:JIBOT-2!`** 后再查询状态或动作组。仅收到 `$GETA!` 的 `AAA` 或看到模块名无法确认协议版本。旧版固件可能将状态中的动作或读回的帧发往舵机总线。若能力检查失败，请保持舵机断电并核对接线及固件。

| 发送 | 预期结果 |
|---|---|
| `$DRS!` | `module:`、`bias:`、`preCmd:`、`battery:` 四行状态 |
| `$VSTA!` | 视觉状态，需启用视觉模块 |
| `$DST!` | 请求软件停止，观察广播回显及 `@STOP OK!` |

若 `preCmd:` 非空，先确认是否需要保留现有开机动作。不需要时发送 `<$!>`，等到 `@CLEAR PRE_CMD OK!` 后再次查询 `$DRS!`，确认 `preCmd:` 后为空。若读到 `UNKNOWN`，说明开机配置状态不明，请保持舵机断电并检查存储。

## 串口协议速查

完整说明、回包格式、K210 二进制帧和 PS2 按键表见 **[docs/protocol.md](docs/protocol.md)**。常用指令：

| 类别 | 指令 | 作用 |
|---|---|---|
| 握手 / 状态 | `$CAP!` / `$GETA!` / `$DRS!` | 能力查询 / 在线探测 / 状态。各自只回复请求串口 |
| 回中 / 停 | `$DJR!` / `$DST!` / `$DST:x!` | 广播回中 / 软件停止 / 只请求指定舵机停止 |
| 动作组 | `$DGS:x!` / `$DGT:a-b,n!` | 单组执行一次。多组按区间执行 n 遍，n=0 无限循环。若 a=b，也只执行一次 |
| 读回 / 擦除 | `$PTG:a-b!` / `$DEG:a-b!` / `$DEA!` | 读回指定范围 / 逻辑清空指定范围 / 擦除前 256 组 |
| 保存 | `<G0005#000P1500T1000!>` | 将一条单轴动作存成第 5 组，成功回 `A`，拒绝或写入失败回 `E` |
| 开机动作 | `<$DGT:3-7,1!>` / `<$!>` | 设置 / 清除开机动作 |
| 单舵机 | `#000P1500T1000!` | 0 号舵机 1000 ms 转到 1500 µs |
| 多舵机 | `{#000P1500T1000!#001P1500T1000!}` | 同时执行 |
| 偏差 | `#000PSCK+087!` | 0 号舵机偏差 +87 µs（±500 内） |
| 逆运动学 | `$KMS:0,200,15,1500!` | 末端到 (x,y,z) mm，用时 1500 ms |
| 视觉 | `$VDM!` `$VDS!` `$AUTO!` `$VSTOP!` `$GRAB!` `$VCAL:PX,MM!` `$VSTA!` | 单目 / 传感器测距、自动夹取开关、单次触发、标定、状态 |
| 手柄 | `$MODE!` / `$PM:0!`…`$PM:2!` | 循环切档 / 直接设为普通、智能、视觉档 |
| 其它 | `$PIN!` / `$RST!` | 引脚自检（会暂停 PWM，不写 Flash） / 软件复位 |

### 停止与执行结果

- 串口接收时单独识别 `$DST!`、`$RESET!` 和 `$VSTOP!`。主循环优先处理待停止请求并丢弃两路串口中待处理的旧帧。已开始的硬件操作可能需要时间才能结束。
- `$DST!` 在原请求串口回复 `@STOP OK!`，`$RESET!` 回复 `@RESET OK!`。直接发送 `$VSTOP!` 时，`@AUTO=OFF!` 从 USART1 返回。确认表示主控已处理停止请求，无法证明每只舵机都已停稳。`$RST!` 则会复位主控。
- 有限次数的多组任务正常结束后，两路串口都会收到 `@GroupDone!`。单组没有完成回包。执行时遇到空槽、组号不符或 Flash 读取失败，固件执行软件停止并从 USART1 报告 `@GroupError!`。
- 执行动作组时，本地 PWM 对小于 500 ms 的轴动作增加 300 ms。动作组按各轴换算后的最长时间调度，总线转发保留原帧的时间字段。组完成通知不代表实测到位。

### 动作组存储与开机设置

建议从 USART1 进行下装、核对和擦除。舵机号、脉宽、时间采用 3 / 4 / 4 位十进制，不足补零。每个 256 字节槽位需留一个字符串结束字节，保存帧最多 255 字节。随包上位机写入的六轴帧为 97 字节。

| 操作 | 行为及 USART1 应答 |
|---|---|
| 保存动作组 | 逐帧写入和读回校验，收到单独的 `A` 后再发下一帧。收到 `E` 或超时请中止并核对 |
| `$PTG:a-b!` | 每槽一行，以 CRLF 结束。空槽也输出一行。收到 `@PTG E!` 或行数不足，请丢弃该次结果。USART3 请求只收到 `@PTG:USART1_ONLY!` |
| `$DEG:a-b!` | 按范围把每槽首字节写成 0，逻辑清空。返回 `@DEG:a-b OK!` 或 `@DEG:a-b E!` |
| `$DEA!` | 擦除 G0000～G0255 所在的前 64 KB，保留其余组和开机设置。返回 `@DEA OK!` 或 `@DEA E!` |
| `<$DGT:3-3,1!>` | 将 G0003 当时的动作帧另存为开机快照，按原帧时间执行一次。空槽、读取失败或快照长度达到 128 字节时拒绝设置 |
| `<$DGT:3-7,1!>` | 保存区间指令，开机时读取相应槽位。使用前先确认所有目标组已下装。两种设置都返回 `@SET PRE_CMD OK!` 或 `@SET PRE_CMD E!` |
| `<$!>` | 单独清除开机配置，返回 `@CLEAR PRE_CMD OK!` 或 `@CLEAR PRE_CMD E!` |

**擦除或覆盖原组不会清除开机快照。** 设置开机动作不会改变当前播放队列。若要取消开机动作，请单独清除并查询 `$DRS!` 确认。USART3 上的 `preCmd:` 只显示空值、`ENABLED` 或 `UNKNOWN`，避免把执行指令或动作帧送回总线。

写入前先读取原扇区，读取失败时放弃修改。数据相同则跳过写入，只有需要把位从 0 改为 1 时才擦除并重写整个 4 KB 扇区。固件会核对写入或擦除结果，但供电中断时无法保证恢复旧数据。批量写入或擦除中止时，部分槽位可能已改变。操作前请备份，异常后请核对受影响的组和相邻槽位。

## 配置速查

| 想改…… | 位置 |
|---|---|
| 功能开关、版本号、舵机通道数、PWM 时序 | `App/Inc/app_config.h` |
| 视觉距离窗口、稳定次数、对准增益、爪子 PWM、放置动作组 | `App/Inc/app_vision.h` |
| K210 默认焦距、物块宽度、帧超时 | `App/Inc/app_k210.h` |
| 电池分压比、低压阈值（低压检测函数需显式调用，主循环不自动调用） | `App/Inc/app_adc.h` |
| Flash 地址与动作组容量 | `App/Inc/app_flash.h` |
| 连杆长度 | `App/Src/app_main.c`：`ni_yun_dong_chu_shi(110.0f, 105.0f, 75.0f, 190.0f)` |
| PS2 三档按键表 | `App/Src/app_main.c`：`PS2_an_jian_biao`、`PS2_AI_an_jian_biao`、`PS2_SHI_JUE_an_jian_biao` |
| 指令分发入口 | `App/Src/app_main.c` 的 `jie_xi_ming_ling()` 与 `App/Src/app_action.c` 的 `jie_xi_ming_ling_zhen()` |

应用层各模块的职责、启动顺序和主循环任务见 [架构说明](docs/architecture.md)。

## 安全须知

这是直接驱动机械臂的固件，误动作可能损坏机构或伤人：

- 舵机必须使用符合规格的**独立电源**，并与 MCU 共地；不要用 ST-Link、USB 转串口或板载 3.3 V 给舵机供电。
- 首次上电、烧录、打开串口或修改接线前，请先支撑好机械臂，切断舵机电源并清空活动范围。部分 USB 转串口模块会通过 DTR/RTS 复位主控。
- 上电或复位可能执行之前保存的开机动作。需要清除时请按上文核对 `@CLEAR PRE_CMD OK!` 和 `preCmd:`。确认没有待执行的动作后再恢复舵机供电。
- 软件停止会取消动作队列和视觉请求，停止本地 PWM 插补，并向总线广播 `#255PDST!`。主控仍输出 PWM，舵机仍有电，之后的新命令仍可产生动作。串口传输和 Flash 操作会影响响应时间。**紧急情况请立即切断舵机电源。**
- K210 单目模式在开爪或对准时丢失目标、对准超时会请求软件停止。对准后前伸保留底座方向。距离无效或逆解失败等情况仍可能触发张爪，请防止物体掉落。自动夹取没有碰撞检测，请勿无人值守运行。

## 已知限制

- STM32 目标工程使用 Keil MDK 和 Arm Compiler 5。GCC 测试只在电脑上运行部分应用代码。请在实际控制板上单独验证启动、停止响应、舵机方向、行程和供电。
- 视觉自动夹取依赖标定（`$VCAL:`）与目标宽度（`K210_WU_KUAN_MM` 默认 40 mm）；单目测距在目标倾斜、遮挡或尺寸不同时误差会增大。
- `DUO_JI_NUM` 定义为 8，但第 7 路没有引出；实际可用 PWM 为 0～6。
- 启用 PS2 后 SWD 被关闭，只能用串口 ISP 重新烧录。
- 整机使用总线舵机时，PWM 引脚不接舵机；请按实际硬件选择驱动方式。

## 参与贡献

欢迎 Issue 和 Pull Request。提交前请阅读 [CONTRIBUTING.md](../CONTRIBUTING.md)；安全问题请不要公开提交，按 [SECURITY.md](../SECURITY.md) 处理。更新记录见 [CHANGELOG.md](CHANGELOG.md)。

## 许可证

本项目作者编写的代码与文档采用 [MIT + NO CLAUDE（MITNC-1.0）](../LICENSE)。`Drivers/` 等第三方组件沿用各自许可证（ST HAL 为 BSD-3-Clause，CMSIS 为 Apache-2.0 等），详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
