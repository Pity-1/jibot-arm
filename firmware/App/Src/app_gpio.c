/**
  ******************************************************************************
  * @file    app_gpio.c
  * @brief   IO 口初始化与操作
  ******************************************************************************
  **/
#include "app_gpio.h"
#include "app_delay.h"
#include "app_flash.h"

/**
  * @brief 应用层 IO 初始化
  *
  * 职责：
  *  1) 关闭 SWJ（否则 PB3/PB4/PA13/PA14/PA15 无法当普通 IO 用）
  *  2) 把舵机、PS2 的输出引脚重配为高速翻转（CubeMX 默认是 LOW/2MHz）
  *  3) 配置 S3 传感器口
  **/
void GPIO_chu_shi(void)
{
    GPIO_InitTypeDef g = {0};

    __HAL_RCC_AFIO_CLK_ENABLE();

    /* ---- 1) 全关 JTAG+SWD，释放 PB3/PB4/PA13/PA14/PA15 ---- */
    __HAL_AFIO_REMAP_SWJ_DISABLE();

    /* ---- 2) 舵机与 PS2 输出脚提速到 50MHz ----
       舵机 PWM 是软件位翻转，边沿越陡越好；PS2 是 us 级时序，也需要快沿。 */
    g.Mode  = GPIO_MODE_OUTPUT_PP;
    g.Pull  = GPIO_NOPULL;
    g.Speed = GPIO_SPEED_FREQ_HIGH;

    g.Pin = GPIO_PIN_3 | GPIO_PIN_4 | GPIO_PIN_6 | GPIO_PIN_7 | GPIO_PIN_8 | GPIO_PIN_9;  /* 舵机 */
    HAL_GPIO_Init(GPIOB, &g);

    g.Pin = GPIO_PIN_8;                                                                   /* DJ6 备用 */
    HAL_GPIO_Init(GPIOA, &g);

    g.Pin = GPIO_PIN_12 | GPIO_PIN_13 | GPIO_PIN_14;                                      /* PS2 CLK/ATT/CMD */
    HAL_GPIO_Init(GPIOA, &g);

    /** 蜂鸣器：PB5 低速即可（减少对舵机电源的干扰） **/
    g.Pin   = GPIO_PIN_5;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(GPIOB, &g);
    feng_ming_guan();

    /** USART3_RX（PB11）改成**上拉**输入。
        CubeMX 生成的是浮空输入（IN_FLOATING），PB11 空着不接东西时会被环境噪声
        打出一串乱字节；这些字节进 USART3 中断后就是"总线口莫名收到数据"，
        会把上位机正在拼的下装帧撕碎（表现为"下装了没反应"）。
        上拉之后空闲电平稳定在高，噪声基本消失；外部模块推挽输出照样能拉低，不影响接收。 */
    g.Pin   = GPIO_PIN_11;
    g.Mode  = GPIO_MODE_INPUT;
    g.Pull  = GPIO_PULLUP;
    HAL_GPIO_Init(GPIOB, &g);

    /** 3) S3 传感器口 **/
    S3_she_zhi_mo_shi(S3_MO_SHI_CHAO_SHENG_BO);

    /** 上电先让舵机输出为低，避免上电瞬间抖动 **/
    duo_ji_IO_she_zhi(0, 0);
    duo_ji_IO_she_zhi(1, 0);
    duo_ji_IO_she_zhi(2, 0);
    duo_ji_IO_she_zhi(3, 0);
    duo_ji_IO_she_zhi(4, 0);
    duo_ji_IO_she_zhi(5, 0);

    NLED_guan();
}

/**
  * @brief 工作指示灯翻转
  *
  * PB13 与 W25Q64 的 SPI2_SCK 复用。先把该脚切成普通
  * 推挽输出后再点灯，这里保持同样做法：先 FLASH_SPI_shi_neng(0) 释放引脚，
  * 再写电平。下一次访问 Flash 时 app_flash_* 内部会重新把 SPI 打开。
  **/
void NLED_kai_guan(void)
{
    static u8 s_biao_zhi = 0;

    FLASH_SPI_shi_neng(0);      /* PB13 → 普通输出 */
    if (s_biao_zhi) {
        NLED_kai();
    } else {
        NLED_guan();
    }
    s_biao_zhi = (u8)(!s_biao_zhi);
}

/** 蜂鸣 times 次，每次响 / 停各 delay_ms 毫秒 **/
void feng_ming_xiang_ci(int times, int delay_ms)
{
    int i;
    for (i = 0; i < times; i++) {
        feng_ming_kai();
        yan_shi_ms((u32)delay_ms);
        feng_ming_guan();
        yan_shi_ms((u32)delay_ms);
    }
}

/**
  * @brief  8 路舵机 IO 输出（索引 → 物理引脚）
  *         0~5 对应机械臂 6 个关节；6 号接 PA8（备用），7 号未接
  **/
void duo_ji_IO_she_zhi(u8 index, u8 level)
{
    switch (index) {
    case 0: HAL_GPIO_WritePin(GPIOB, GPIO_PIN_3, (GPIO_PinState)level); break;
    case 1: HAL_GPIO_WritePin(GPIOB, GPIO_PIN_8, (GPIO_PinState)level); break;
    case 2: HAL_GPIO_WritePin(GPIOB, GPIO_PIN_9, (GPIO_PinState)level); break;
    case 3: HAL_GPIO_WritePin(GPIOB, GPIO_PIN_6, (GPIO_PinState)level); break;
    case 4: HAL_GPIO_WritePin(GPIOB, GPIO_PIN_7, (GPIO_PinState)level); break;
    case 5: HAL_GPIO_WritePin(GPIOB, GPIO_PIN_4, (GPIO_PinState)level); break;
    case 6: HAL_GPIO_WritePin(GPIOA, GPIO_PIN_8, (GPIO_PinState)level); break;
    default: break;
    }
}

/**
  * @brief  读回某路舵机脚的真实电平（$PIN! 自检用）
  *         引脚是推挽输出，IDR 反映的是引脚上的实际电平：
  *         驱动脚短路/损坏时读回会和写出去的不一致。
  **/
u8 duo_ji_IO_du_zhi(u8 index)
{
    switch (index) {
    case 0: return (HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_3) == GPIO_PIN_SET) ? 1u : 0u;
    case 1: return (HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_8) == GPIO_PIN_SET) ? 1u : 0u;
    case 2: return (HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_9) == GPIO_PIN_SET) ? 1u : 0u;
    case 3: return (HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_6) == GPIO_PIN_SET) ? 1u : 0u;
    case 4: return (HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_7) == GPIO_PIN_SET) ? 1u : 0u;
    case 5: return (HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_4) == GPIO_PIN_SET) ? 1u : 0u;
    case 6: return (HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_8) == GPIO_PIN_SET) ? 1u : 0u;
    default: return 0u;
    }
}

/**
  * @brief S3 口模式切换
  *        ULTRA  ：PB0 = 推挽输出（TRIG），PA2 = 浮空输入（ECHO）
  *        DIGITAL：PB0 = 上拉输入（数字量传感器"检出"脚）
  **/
void S3_she_zhi_mo_shi(u8 mode)
{
    GPIO_InitTypeDef g = {0};

    if (mode == S3_MO_SHI_SHU_ZI) {
        g.Pin  = GPIO_PIN_0;
        g.Mode = GPIO_MODE_INPUT;
        g.Pull = GPIO_PULLUP;
        HAL_GPIO_Init(GPIOB, &g);
    } else {
        g.Pin   = GPIO_PIN_0;
        g.Mode  = GPIO_MODE_OUTPUT_PP;
        g.Pull  = GPIO_NOPULL;
        g.Speed = GPIO_SPEED_FREQ_HIGH;
        HAL_GPIO_Init(GPIOB, &g);
        HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0, GPIO_PIN_RESET);
    }

    g.Pin  = GPIO_PIN_2;
    g.Mode = GPIO_MODE_INPUT;
    g.Pull = GPIO_NOPULL;
    HAL_GPIO_Init(GPIOA, &g);
}

/** S3 口 TRIG 输出指定电平 **/
void S3_chu_fa(u8 level)
{
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0, level ? GPIO_PIN_SET : GPIO_PIN_RESET);
}

/** 读 S3 口 ECHO 电平，1 = 高 **/
u8 S3_hui_bo(void)
{
    return (HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_2) == GPIO_PIN_SET) ? 1u : 0u;
}

/** 读 S3 口数字量（PB0）电平，1 = 高 **/
u8 S3_shu_zi_du(void)
{
    return (HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_0) == GPIO_PIN_SET) ? 1u : 0u;
}
