/**
  ******************************************************************************
  * @file    app_sensor.h
  * @brief   S3 传感器口：超声波测距 / 数字量传感器（HAL 版）
  *
  * 引脚：TRIG = PB0（白线）   ECHO = PA2（绿线）
  * 计时：TIM3，预分频 71 → 1MHz，1 计数 = 1us，满量程 65.5ms
  *
  * 主要接口：
  *   chao_sheng_bo_du_cm()           单次测距
  *   chao_sheng_bo_du_cm_zhong_zhi() 连续 5 次取中位数
  *   S3_shu_zi_du_zhi()              数字量输入
  *
  * 设计要点：
  *   1) 用 DWT 产生精确的 20us 触发脉冲。
  *   2) 读 TIM3 计数器做真正的超时判断，模块不在时不会死等。
  *   3) 等待回波期间，TIM2 舵机中断照常响应，不影响 PWM 输出。
  ******************************************************************************
  **/
#ifndef __APP_SENSOR_H__
#define __APP_SENSOR_H__

#include "app_types.h"

/** 触发脉宽（us），HC-SR04 要求 ≥10us **/
#define CHAO_SHENG_BO_CHU_FA_us         20
/** 等上升沿超时（us） **/
#define CHAO_SHENG_BO_DENG_SHANG_YAN_us    3000
/** 等下降沿超时（us）：30ms ≈ 5m，超出视为无回波 **/
#define CHAO_SHGENG_BO_HUI_BO_CHAO_SHI_us      30000
/** 单次计数上限，超过认为无效（25000us ≈ 4.25m） **/
#define CHAO_SHENG_BO_ZUI_DA_JI_SHU         25000

void chuan_gan_qi_chu_shi(void);           /* 配置 S3 口并把 TIM3 跑起来 */

/**
  * @brief  单次超声波测距
  * @retval 距离（cm）；0 = 无回波 / 超时 / 超量程
  **/
int  chao_sheng_bo_du_cm(void);

/**
  * @brief  连续测 5 次取中位数（抗毛刺）
  **/
int  chao_sheng_bo_du_cm_zhong_zhi(void);

/**
  * @brief  把 S3 口切到数字量模式并读电平
  * @retval 1 = 高电平（未检出），0 = 低电平（检出，例如红外/颜色模块输出低有效）
  **/
u8   S3_shu_zi_du_zhi(void);

#endif /* __APP_SENSOR_H__ */
