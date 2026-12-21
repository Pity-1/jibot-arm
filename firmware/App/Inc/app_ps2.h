/**
  ******************************************************************************
  * @file    app_ps2.h
  * @brief   PS2 索尼手柄驱动（HAL 版，软件模拟时序）
  *
  * 引脚：
  *   PS2_CLK = PA12 (输出)   PS2_ATT = PA13 (输出)
  *   PS2_CMD = PA14 (输出)   PS2_DAT = PA15 (输入, 下拉)
  *
  * 注意：PA13 / PA14 / PA15 复位后是 SWD / JTAG 调试口，
  *       必须在 GPIO_chu_shi() 里执行 SWJ 完全关闭之后才能当 IO 用。
  *       因此本工程启用 PS2 后无法再用 SWD 下载，请用 UART1 + FlyMcu（BOOT0=1）。
  ******************************************************************************
  **/
#ifndef __APP_PS2_H__
#define __APP_PS2_H__

#include "app_types.h"

#define PS2_HUAN_CUN_SIZE     9

#define PS2_QI_SHI_MING_LING          0x01u
#define PS2_QING_QIU_SHU_JU_MING_LING 0x42u

void PS2_chu_shi(void);

/**
  * @brief  读取一次手柄全部 9 字节数据
  * @param  get_buf  至少 9 字节
  *         [0] 0xFF [1] 模式(0x41 绿灯 / 0x73 红灯) [2] 0x5A
  *         [3][4] 16 个按键位（0 = 按下）  [5..8] 摇杆值
  **/
void PS2_xie_du(u8 *get_buf);

/** 低层时序：单字节双向传输 **/
u8   PS2_chuan_shu(u8 dat);

#endif /* __APP_PS2_H__ */
