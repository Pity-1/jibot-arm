/**
  ******************************************************************************
  * @file    app_adc.c
  * @brief   电池电压采集（ADC1_IN5 / PA5）
  ******************************************************************************
  **/
#include "app_adc.h"
#include "app_gpio.h"
#include "app_delay.h"

extern ADC_HandleTypeDef hadc1;

/** ADC1 初始化：执行一次自校准 **/
void ADC_chu_shi(void)
{
    HAL_ADCEx_Calibration_Start(&hadc1);
}

/** 读一次 ADC 原始值（0~4095），8 次平均滤波 **/
u16 ADC_du_zhi(void)
{
    u32 sum = 0;
    u8  i;

    for (i = 0; i < 8; i++) {
        HAL_ADC_Start(&hadc1);
        if (HAL_ADC_PollForConversion(&hadc1, 10) == HAL_OK) {
            sum += HAL_ADC_GetValue(&hadc1);
        }
        HAL_ADC_Stop(&hadc1);
        yan_shi_us(50);
    }
    return (u16)(sum / 8u);
}

/** 把 ADC 原始值折算成 PA5 引脚电压 mV **/
u16 ADC_zhuan_mV(void)
{
    return (u16)(((u32)ADC_du_zhi() * ADC_CAN_KAO_mV) / 4095u);
}

/** 把引脚电压折算回电池电压 mV（乘分压比） **/
u16 dian_chi_mV(void)
{
    return (u16)(((u32)ADC_zhuan_mV() * (u32)DIAN_CHI_FEN_YA_X100) / 100u);
}

/** 按需低压检测：低于 DI_DIAN_YA_mV 时蜂鸣 2 声并返回 1（当前主循环未自动调用） **/
u8 di_dian_ya_jian_cha(void)
{
    if (dian_chi_mV() < DI_DIAN_YA_mV) {
        feng_ming_xiang_ci(2, 80);
        return 1;
    }
    return 0;
}
