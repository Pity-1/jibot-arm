/**
  ******************************************************************************
  * @file    app_gpio.h
  * @brief   IO 口：工作指示灯 / 蜂鸣器 / 8 路舵机 / S3 传感器口
  *
  * 引脚表（与 ZL-KPZ51 控制板一致）：
  *   DJ0 = PB3    DJ1 = PB8    DJ2 = PB9    DJ3 = PB6
  *   DJ4 = PB7    DJ5 = PB4（爪子）          DJ6 = PA8（备用）
  *   BEEP = PB5   NLED = PB13（与 SPI2_SCK 复用，见 app_flash）
  *   W25Q64_CS = PB12
  *   PS2：CLK=PA12  ATT=PA13  CMD=PA14  DAT=PA15
  *   S3 口：TRIG = PB0（或数字量输入），ECHO = PA2
  *
  * 注意：PB3 / PB4 / PA13 / PA14 / PA15 默认是 JTAG/SWD 调试口，
  *       本函数会执行 SWJ 完全关闭（__HAL_AFIO_REMAP_SWJ_DISABLE），
  *       释放这些引脚作普通 IO 使用。
  ******************************************************************************
  **/
#ifndef __APP_GPIO_H__
#define __APP_GPIO_H__

#include "app_types.h"

void GPIO_chu_shi(void);      /* 必须在 MX_GPIO_Init() 之后调用 */

/** 指示灯 / 蜂鸣器 **/
#define NLED_kai()       HAL_GPIO_WritePin(GPIOB, GPIO_PIN_13, GPIO_PIN_RESET)
#define NLED_guan()      HAL_GPIO_WritePin(GPIOB, GPIO_PIN_13, GPIO_PIN_SET)
#define feng_ming_kai()  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_5,  GPIO_PIN_SET)
#define feng_ming_guan() HAL_GPIO_WritePin(GPIOB, GPIO_PIN_5,  GPIO_PIN_RESET)

void NLED_kai_guan(void);
void feng_ming_xiang_ci(int times, int delay_ms);

/** 8 路舵机 IO（由 TIM2 中断驱动） **/
void duo_ji_IO_she_zhi(u8 index, u8 level);
u8   duo_ji_IO_du_zhi(u8 index);           /* 读回该路引脚真实电平（$PIN! 自检） */

/** S3 传感器口 **/
void S3_she_zhi_mo_shi(u8 mode);          /* S3_MO_SHI_CHAO_SHENG_BO / S3_MO_SHI_SHU_ZI */
void S3_chu_fa(u8 level);
u8   S3_hui_bo(void);
u8   S3_shu_zi_du(void);

#endif /* __APP_GPIO_H__ */
