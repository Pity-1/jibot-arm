/**
  ******************************************************************************
  * @file    app_delay.h
  * @brief   延时与时间基准
  *          ms  —— 用 HAL 的 SysTick 时基
  *          us  —— 用 DWT 周期计数器，精度 ±1 个 CPU 周期（约 14ns @72MHz）
  ******************************************************************************
  **/
#ifndef __APP_DELAY_H__
#define __APP_DELAY_H__

#include "app_types.h"

void     shi_jian_chu_shi(void);   /* 初始化 DWT 周期计数器 */
u32      hao_miao(void);           /* 系统运行毫秒数（=HAL_GetTick） */

void     yan_shi_us(u32 us);
void     yan_shi_ms(u32 ms);

#endif /* __APP_DELAY_H__ */
