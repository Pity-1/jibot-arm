# 第三方组件与许可说明

本仓库根目录的 [MIT + NO CLAUDE（MITNC-1.0）许可](../LICENSE)适用于项目作者编写的内容（`App/`、`docs/` 以及本仓库新增的项目文件）。

以下组件由第三方提供，**不属于 MITNC-1.0 授权范围**，继续适用其原有许可证；原始版权声明和许可证文件均予保留。

| 位置 | 组件 | 版权方 | 许可证 |
|---|---|---|---|
| `Drivers/STM32F1xx_HAL_Driver/` | STM32F1xx HAL Driver | STMicroelectronics | BSD-3-Clause，见 [`Drivers/STM32F1xx_HAL_Driver/LICENSE.txt`](Drivers/STM32F1xx_HAL_Driver/LICENSE.txt) |
| `Drivers/CMSIS/` | CMSIS-Core（Cortex-M3 及编译器适配头文件） | Arm Limited | Apache-2.0，见 [`Drivers/CMSIS/LICENSE.txt`](Drivers/CMSIS/LICENSE.txt) |
| `Drivers/CMSIS/Device/ST/STM32F1xx/` | STM32F1xx CMSIS 设备文件 | STMicroelectronics | Apache-2.0，见 [`Drivers/CMSIS/Device/ST/STM32F1xx/LICENSE.txt`](Drivers/CMSIS/Device/ST/STM32F1xx/LICENSE.txt) |
| `Core/`、`MDK-ARM/startup_stm32f103xb.s` | STM32CubeMX 生成的初始化、中断与启动代码 | STMicroelectronics | 见各文件头的原始声明与随附的 ST 许可证文件 |

## 分发范围

- 不要删除 `Core/`、`Drivers/`、`MDK-ARM/startup_stm32f103xb.s` 等文件中的原始版权和许可证声明。
- 本仓库仅随附当前目标需要的 HAL 和 CMSIS 子集及配套许可。未使用的 DSP、NN、RTOS、示例工程和预编译库不随本项目分发。
- `Jibot`、`Zide`、`ZL-KPZ51` 等名称、产品或协议属于各自权利人；本仓库与这些权利人没有隶属或背书关系。
- 除上表列出的第三方组件外，本仓库的 `App/`、`docs/` 及项目级文件（包括 `README.md`、构建与协议文档等）均为项目作者原创实现，采用根目录的 MITNC-1.0 许可。

## 版本与来源

- ST HAL、CMSIS 设备文件与 `Core/` 生成代码来自 **STM32Cube FW_F1 V1.8.7**（上游：<https://github.com/STMicroelectronics/STM32CubeF1/tree/v1.8.7>；本工程由 CubeMX 6.16.1 生成）。
- `Drivers/STM32F1xx_HAL_Driver/LICENSE.txt` 是 ST 随包提供的简版指引：脱离软件包或无其它条款时，按 BSD-3-Clause 处理。为便于离线阅读，标准 BSD-3-Clause 全文附在 [`LICENSES/ST-HAL-BSD-3-Clause.txt`](LICENSES/ST-HAL-BSD-3-Clause.txt)；版权归 STMicroelectronics，具体年份与作者见各源文件头。
- `Drivers/CMSIS/LICENSE.txt` 内含完整 Apache-2.0 条款。`Drivers/CMSIS/Device/ST/STM32F1xx/LICENSE.txt` 指向 Apache-2.0。
