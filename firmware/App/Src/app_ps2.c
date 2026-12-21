/**
  ******************************************************************************
  * @file    app_ps2.c
  * @brief   PS2 索尼手柄驱动（HAL 版）
  ******************************************************************************
  **/
#include "app_ps2.h"
#include "app_delay.h"

#define PS2_CLK(x)   HAL_GPIO_WritePin(GPIOA, GPIO_PIN_12, (GPIO_PinState)((x) ? 1 : 0))
#define PS2_ATT(x)   HAL_GPIO_WritePin(GPIOA, GPIO_PIN_13, (GPIO_PinState)((x) ? 1 : 0))
#define PS2_CMD(x)   HAL_GPIO_WritePin(GPIOA, GPIO_PIN_14, (GPIO_PinState)((x) ? 1 : 0))
#define PS2_DAT_RD() HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_15)

/** PS2 手柄 IO 初始化：CLK / ATT / CMD 推挽输出，DAT 下拉输入 **/
void PS2_chu_shi(void)
{
    GPIO_InitTypeDef g = {0};

    /** CLK / ATT / CMD 推挽输出 **/
    g.Pin   = GPIO_PIN_12 | GPIO_PIN_13 | GPIO_PIN_14;
    g.Mode  = GPIO_MODE_OUTPUT_PP;
    g.Pull  = GPIO_NOPULL;
    g.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(GPIOA, &g);

    /** DAT 下拉输入 **/
    g.Pin  = GPIO_PIN_15;
    g.Mode = GPIO_MODE_INPUT;
    g.Pull = GPIO_PULLDOWN;
    HAL_GPIO_Init(GPIOA, &g);

    PS2_ATT(1);
    PS2_CMD(1);
    PS2_CLK(1);
}

/**
  * @brief  PS2 单字节双向传输（SPI-like，bit0 先出）
  **/
u8 PS2_chuan_shu(u8 dat)
{
    u8 rd = 0;
    u8 i;

    for (i = 0; i < 8; i++) {
        PS2_CMD((dat & (0x01u << i)) ? 1 : 0);
        yan_shi_us(1);

        PS2_CLK(1);
        yan_shi_us(10);

        PS2_CLK(0);
        yan_shi_us(10);

        PS2_CLK(1);
        if (PS2_DAT_RD() == GPIO_PIN_SET) {
            rd |= (u8)(0x01u << i);
        }
    }
    return rd;
}

/** 一次完整读回手柄 9 字节数据 **/
void PS2_xie_du(u8 *get_buf)
{
    PS2_ATT(0);

    get_buf[0] = PS2_chuan_shu(PS2_QI_SHI_MING_LING);
    get_buf[1] = PS2_chuan_shu(PS2_QING_QIU_SHU_JU_MING_LING);
    get_buf[2] = PS2_chuan_shu(get_buf[0]);
    get_buf[3] = PS2_chuan_shu(get_buf[0]);
    get_buf[4] = PS2_chuan_shu(get_buf[0]);
    get_buf[5] = PS2_chuan_shu(get_buf[0]);
    get_buf[6] = PS2_chuan_shu(get_buf[0]);
    get_buf[7] = PS2_chuan_shu(get_buf[0]);
    get_buf[8] = PS2_chuan_shu(get_buf[0]);

    PS2_ATT(1);
}
