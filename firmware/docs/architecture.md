# 架构说明

本文说明 HAL 固件的启动顺序、主循环、模块边界与关键设计。

## 1. 启动到主循环

```text
上电/复位
  └─ main()                                   Core/Src/main.c
       ├─ HAL_Init()
       ├─ SystemClock_Config()                 HSE 8 MHz × 9 = 72 MHz
       ├─ MX_GPIO_Init() / MX_ADC1_Init() / MX_SPI2_Init()
       ├─ MX_TIM2_Init() / MX_TIM3_Init()
       ├─ MX_USART1_UART_Init() / MX_USART3_UART_Init()
       ├─ xi_tong_chu_shi()                    App/Src/app_main.c
       └─ while (1) zhu_xun_huan()
```

所有应用层初始化都在 `xi_tong_chu_shi()`，主循环任务都在 `zhu_xun_huan()`；`Core/Src/main.c` 只在 `USER CODE` 区调用这两个函数。`Core/Src/*.c` 里其它被添加的手写内容也放在 `USER CODE` 区，CubeMX 重新生成时不会被覆盖。

初始化顺序（`xi_tong_chu_shi()`）：

1. `shi_jian_chu_shi()` — 使能 DWT 周期计数器，供 µs 延时与毫秒时基使用；
2. `GPIO_chu_shi()`、`quan_ju_chu_shi()` — 关 SWJ、配置 IO、清零全局状态；
3. `chuan_kou_chu_shi()` — 打开 USART1 / USART3 接收中断；
4. `FLASH_chu_shi()`、`dong_zuo_chu_shi()` — 初始化 W25Q64，读取掉电保存区并校验版本/偏差标志；
5. `ADC_chu_shi()`、`chuan_gan_qi_chu_shi()`、`PS2_chu_shi()`、`K210_chu_shi()` — 各传感器/模块（受 `app_config.h` 功能开关控制）；
6. `ni_yun_dong_chu_shi(110,105,75,190)`、`she_zhi_duo_ji_pian_cha()`、`duo_ji_PWM_chu_shi()` — 运动学参数、舵机偏差、启动 TIM2 PWM；
7. `IWDG_chu_shi()`、`kai_ji_ti_shi()` — 约 3 s 看门狗、上电三短声三闪灯；
8. `she_zhi_kai_ji_dong_zuo()` — 执行掉电区里保存的开机动作组。

## 2. 主循环

```c
void zhu_xun_huan(void)
{
    IWDG_wei_gou();        /* 喂狗（约 3 s 超时） */
    xun_huan_NLED();       /* 工作灯 */
    xun_huan_chuan_kou();  /* 取一帧：命令 / 动作 / 保存 */
    xun_huan_dong_zuo();   /* 动作组队列推进（非阻塞，按组内最大 T 节拍） */
    xun_huan_PS2_shu_ju(); /* 每 50 ms 读一次 PS2 */
    xun_huan_PS2_an_jian();/* 按键变化 → 对应的 $ 命令 */
    K210_lun_xun();        /* K210 目标超时（400 ms）检测 */
    shi_jue_ren_wu();      /* 视觉自动夹取状态机 */
}
```

（上面省略了 `#if (KAI_QI_...)` 功能开关包裹。）

主循环里没有阻塞式长延时：动作组插补由 TIM2 中断的 20 ms 节拍推进，`xun_huan_dong_zuo()` 只负责在合适时刻切换到下一组。串口接收由 RXNE 中断逐字节填缓冲，主循环检测到完整帧后再解析。

## 3. 应用层模块地图（`App/`）

| 文件 | 职责 |
|---|---|
| `app_config.h` | 全局配置：版本、舵机通道数、PWM 时序、功能开关 |
| `app_types.h` | `duoji_t`、`eeprom_info_t`、`kinematics_t`、K210 目标等公共类型 |
| `app_delay.c/h` | DWT 周期计数器做 µs 延时 + `hao_miao()` 毫秒时基 |
| `app_global.c/h` | 全局变量与小工具（字符串查找/替换、排序等） |
| `app_gpio.c/h` | 关闭 SWJ、舵机/PS2/S3 IO、蜂鸣器、NLED |
| `app_servo.c/h` | TIM2 更新中断驱动的 8 路软件 PWM + 插值到位 |
| `app_flash.c/h` | W25Q64 SPI Flash 驱动（HAL_SPI），安全写入（读-擦-改-写） |
| `app_usart.c/h` | USART1 / USART3 接收中断 + 帧状态机 + 发送/回包合并 |
| `app_action.c/h` | 动作组解析、执行、存取、偏差、`$` 动作组命令 |
| `app_kinematics.c/h` | 四连杆逆运动学 |
| `app_ps2.c/h` | PS2 手柄软件时序与三档按键表（表在 `app_main.c`） |
| `app_adc.c/h` | 电池电压采集（ADC1_IN5 轮询 + 8 次平均）与按需低压检测函数（当前主循环不自动调用） |
| `app_sensor.c/h` | 超声波测距 / S3 口数字量输入 |
| `app_k210.c/h` | K210 二进制帧解析、超时、单目测距与焦距标定 |
| `app_vision.c/h` | K210/测距 + 自动夹取状态机（全非阻塞） |
| `app_main.c/h` | 初始化序列、主循环、命令分发、PS2 按键表、IWDG |

## 4. 中断与时间基准

| 来源 | 处理 |
|---|---|
| SysTick | HAL 1 ms tick（`HAL_IncTick`） |
| TIM2 更新中断 | `HAL_TIM_PeriodElapsedCallback()` → `duo_ji_PWM_zhong_duan()`；每个通道分“高电平 + 低电平”两段，8 通道恰好 20 ms = 50 Hz |
| USART1 RXNE / USART3 RXNE | `App/Src/app_usart.c` 的接收处理：各自维护缓冲、帧模式和截止符 `!` / `}` / `>` |
| TIM3 | 超声波 ECHO 高电平计时（轮询计数，不作为 ISR 任务） |
| IWDG | 独立看门狗，预分频 256、重装 468，约 3 s；主循环每轮喂一次 |

引脚冲突提醒：

- **PB13** 在 SPI2_SCK 与工作灯 NLED 之间复用，`app_flash.c` 负责切换；
- **PA13 / PA14 / PA15 / PB3 / PB4** 被 PS2/舵机占用，`app_gpio.c` 中 `__HAL_AFIO_REMAP_SWJ_DISABLE()` 关闭 JTAG/SWD；
- **PA5** 是电池分压输入，不可再作普通 IO。

## 5. 存储布局（W25Q64）

| 地址 | 内容 |
|---|---|
| `0x000000 + n×256` | 第 n 组动作组（n = 0～2047；每组最多 256 字节） |
| `0x7FF000` | 最后一个 4 KB 扇区：`eeprom_info`/掉电保存区（版本、开机动作组、8 路偏差等） |

细节：

- 一组动作组保存为 `{...}` 文本，最长 255 字节；组内多个 `#……!` 以多舵机帧执行；
- 保存普通组使用 `<Gxxxx……>`；先读完整扇区，读取出错时放弃写入。仅当需要把位从 0 改为 1 时才擦除并重写整个扇区。写后读回校验。断电或器件故障仍可能破坏数据；
- `$DEG:a-b!` 只往每组首字节写 `0x00` 做逻辑清空，不会整扇区擦掉邻居；
- `$DEA!` 按 4 KB 扇区擦除前 64 KB（`G0000`～`G0255`），不会碰 `0x7FF000` 掉电区。

## 6. 视觉自动夹取

```text
IDLE ──距离稳定 N 次且在窗口内──▶ OPEN ──▶ ALIGN ──▶ APPROACH ──▶ CLOSE ──▶ LIFT ──▶ PLACE ──▶ IDLE
                         │ 单次触发 $GRAB! 直接从 OPEN 开始            │
                         └──── 超范围 / 逆解失败 → 中止并蜂鸣两声 ◀───┘
```

- `ALIGN` 只在 K210 单目模式下执行：按 `|zhong_xin_x − 160|` 的像素偏差微调 0 号舵机；
- 距离 → 逆运动学 y 坐标：`y_mm = d_cm × 10 + 120`；
- 默认参数：可抓距离 5～20 cm，IK y 范围 120～330 mm，稳定 20 次、容差 2 cm，上电前 3 s 暂缓视觉触发（开机动作另行处理）；全部在 `App/Inc/app_vision.h` 的宏里；
- K210 物块宽度默认 40 mm、焦距默认 280 px，在 `App/Inc/app_k210.h`；也可用 `$VCAL:` 现场标定；
- 可用 `$VDM!` / `$VDS!` 在 K210 单目和超声波/红外测距之间切换，`$VSTA!` 查状态。

单目模式在张爪或对准时丢失目标，或对准达到 3 s 时触发统一停止。对准后前伸保留底座角度。

状态机的状态名与 `$VSTA!` 的 `state=` 字段一致：`IDLE`、`OPEN`、`ALIGN`、`APPROACH`、`CLOSE`、`LIFT`、`PLACE`。

## 7. 关键设计

中断在普通缓冲已满时仍识别 `$DST!`、`$RESET!` 和 `$VSTOP!`，主循环优先处理停止并清掉待处理帧。USART3 发送动作时过滤本口回显，USART1 保持接收。读回或擦除多个槽位时按组或扇区检查停止请求，单次擦写可能延迟响应。详见[协议](protocol.md)。

1. **TIM2 更新中断常开**：每个通道按“高电平段 + 低电平段”两拍输出（高电平 ARR = 脉宽，低电平 ARR = 2500 − 脉宽）。不在到位后关闭 TIM2 中断，避免在正处在高电平段时把引脚一直拉高、让舵机顶到极限。
2. **µs 延时使用 DWT 周期计数器**：`app_delay.c` 用 DWT 得到稳定的 µs 延时，满足 PS2 时序与超声波触发的要求。
3. **Flash 写入用读-擦-改-写**：重新保存同一组或写掉电区时，不会因为 Flash 只能 1→0 而残留旧数据。
4. **USART1 / USART3 各自独立的接收缓冲和帧状态机**：总线上（USART3）的噪声/模块输出不会把上位机正在下装的帧撕碎；上位机口和总线口都能单独发命令。
5. **PS2 三个档位**：普通档、智能(AI)档和视觉档；视觉命令单独占第三档，不占用普通档和智能档的按键；SELECT 在三档间循环。
6. **电池电压读数、按需低压检测函数、引脚自检、软件复位、扩展擦除命令**：`$DRS!` 增加 `battery:` 行，新增 `$PIN!`、`$RESET!`、`$DEG:`、`$DEA!`、`$PM:` 等。注意 `di_dian_ya_jian_cha()` 目前**没有**在主循环里自动调用，不要依赖自动低压报警。
7. **统一软件停止**：`$DST!`、`$RESET!`、`$VSTOP!` 与关闭 `$AUTO!` 时调用 `quan_ju_ting_zhi()`，同时停动作组、PWM 插补、视觉状态机并广播 `#255PDST!`；`$PTG` 读回只从 USART1 输出，`$DRS!` 只回发起请求的串口。
8. **视觉流程的舵机输出**：视觉里的张爪、合爪、对准会同时更新本地 PWM 目标并向总线发送对应的 `#……!` 帧，两种接线都能执行。

## 8. 重新生成与维护提示

- **备份再操作**：用 CubeMX 6.16.1 打开 `JibotHAL.ioc` 重新生成前，先提交或备份；
- 生成后检查 `Core/Src/main.c` 的 `USER CODE` 区仍调用 `xi_tong_chu_shi()` / `zhu_xun_huan()`；
- 检查 `MDK-ARM/JibotHAL.uvprojx` 的 `Application/User/App` 分组及 `App/Inc` 包含路径是否还在（CubeMX 可能覆盖工程文件）；
- `Drivers/` 只包含本目标使用的 HAL 与 CMSIS 子集、编译器适配头文件和许可证。CubeMX 可能重新复制完整库。重新生成后请核对所需驱动并全量编译。
- 改引脚/外设后先重新编译，再按 [README 的烧录步骤](../README.md#3-烧录usart1-串口-isp) 用 USART1 ISP 验证；SWD 已关闭时只能走串口 ISP；
- 只改 `App/` 时不必动 `Core/` 与 `Drivers/`；新模块加入 Keil 工程时，同时把 `.c` 文件加到 `Application/User/App` 分组。

## 9. 已验证内容

- `JibotHAL-20261221-r2` 使用 Keil MDK-ARM 和 Arm Compiler V5.06 update 5 全量编译，0 错误、0 警告。`Code=37116 RO-data=1964 RW-data=156 ZI-data=14316`。
- 在 `firmware/` 中运行 `python tests/run_tests.py` 可以用模拟外设验证应用层逻辑。当前版本尚未做实机联调。视觉、舵机、PS2 等功能仍须按 [README 的上电自检](../README.md#4-上电自检) 验证。
