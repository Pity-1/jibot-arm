/**
  ******************************************************************************
  * @file    app_adc.h
  * @brief   电池电压采集（ADC1_IN5 / PA5，HAL 轮询版）
  *
  * 电压只在需要时读取，所以采用按需轮询并做 8 次平均滤波，
  * 不使用 DMA + 连续转换。
  *
  * 分压比需要按实际硬件标定：把万用表量到的电压和 ADC_zhuan_mV() 对比，
  * 调整 DIAN_CHI_FEN_YA_X100 即可。
  ******************************************************************************
  **/
#ifndef __APP_ADC_H__
#define __APP_ADC_H__

#include "app_types.h"

/** 分压比 ×100（默认 11.00 倍：例如 12V 电池 → 1.09V 进 ADC） **/
#define DIAN_CHI_FEN_YA_X100 1100
#define ADC_CAN_KAO_mV       3300

/** 低压阈值（mV）。di_dian_ya_jian_cha() 是需显式调用的检测函数；
 *  当前主循环不自动调用它，请以 $DRS! 的 battery 读数为准，不要依赖自动低压报警。 **/
#define DI_DIAN_YA_mV        9600

void ADC_chu_shi(void);

u16  ADC_du_zhi(void);     /* 原始值 0~4095（8 次平均） */
u16  ADC_zhuan_mV(void);   /* PA5 引脚电压 mV */
u16  dian_chi_mV(void);    /* 折算回电池电压 mV */

/**
  * @brief  按需低压检测：低于 DI_DIAN_YA_mV 时蜂鸣 2 声并返回 1
  *         注意：当前主循环没有自动调用；需要时由调用方自行每隔约 1s 调用。
  **/
u8   di_dian_ya_jian_cha(void);

#endif /* __APP_ADC_H__ */
