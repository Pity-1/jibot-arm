/**
  ******************************************************************************
  * @file    app_servo.h
  * @brief   8 路舵机软件 PWM（TIM2 更新中断驱动）
  *
  * 原理：
  *   TIM2 预分频 71 → 计数时钟 1MHz，即 1 个计数 = 1us。
  *   每个通道占两个中断节拍：先输出高电平，自动重装值 = 脉宽；再输出低电平，
  *   自动重装值 = 2500 - 脉宽。8 个通道合计 8 × 2500us = 20ms 一帧（50Hz）。
  *
  * 设计要点：
  *   TIM2 中断**常开**。不在舵机到位后关闭中断——中断可能在某个通道的
  *   高电平段被关闭，导致该引脚一直输出高电平、舵机被顶到极限。
  *   常开时每 20ms 仅 16 次中断，每次约 1us，CPU 占用可忽略，同时消除了卡高电平的风险。
  ******************************************************************************
  **/
#ifndef __APP_SERVO_H__
#define __APP_SERVO_H__

#include "app_types.h"

void duo_ji_PWM_chu_shi(void);      /* 启动 TIM2 中断，开始输出 PWM */
void duo_ji_PWM_zhong_duan(void);   /* 由 HAL_TIM_PeriodElapsedCallback 调用 */

void duo_ji_bu_jin_tui_jin(u8 index);                     /* 按 bu_jin 推进当前 PWM 值 */
void duo_ji_shu_ru_pwm(u8 index, u16 pwm, u16 time_ms);   /* 设定目标与到位时间 */

/** 定时保存/监控用：是否还有舵机在运动 **/
u8   duo_ji_zai_yun_dong(void);

/** 暂停 / 恢复舵机 PWM 更新中断（GPIO 自检用，见 $PIN!） **/
void duo_ji_PWM_zan_ting(void);
void duo_ji_PWM_ji_xu(void);

#endif /* __APP_SERVO_H__ */
