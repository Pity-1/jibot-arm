/**
  ******************************************************************************
  * @file    app_kinematics.h
  * @brief   四连杆逆运动学
  *
  * 机械结构：bi_chang_L0 = 底座高度，bi_chang_L1/bi_chang_L2 = 大臂/小臂，bi_chang_L3 = 腕部到爪子
  * 输入：x / y / z（mm，放大 10 倍参与运算）+ Alpha（爪子与水平面夹角，度）
  * 输出：0~3 号舵机的角度与 PWM
  *
  * 初始化参数顺序：bi_chang_L0=110, bi_chang_L1=105, bi_chang_L2=75, bi_chang_L3=190
  ******************************************************************************
  **/
#ifndef __APP_KINEMATICS_H__
#define __APP_KINEMATICS_H__

#include "app_types.h"

extern ni_yun_dong_t ni_yun_dong_jie_guo;

void ni_yun_dong_chu_shi(float bi_chang_L0, float bi_chang_L1, float bi_chang_L2, float bi_chang_L3);

/**
  * @brief  逆解：由末端坐标求 4 个关节角
  * @retval 0 = 成功；其它 = 失败原因（1~7）
  **/
int  ni_yun_dong_jie_suan(float x, float y, float z, float Alpha, ni_yun_dong_t *kin);

/**
  * @brief  在 Alpha = 0 ~ -135° 范围内寻找可行解，取绝对值最小的 Alpha，
  *         然后驱动 0~3 号舵机
  * @retval 1 = 找到并已下发；0 = 无解
  **/
int  ni_yun_dong_yi_dong(float x, float y, float z, int time_ms);

/** 沿已对准的方向前伸，只驱动 1~3 号舵机，保留 0 号底座目标。 **/
int  ni_yun_dong_qian_shen(float y, float z, int time_ms);

#endif /* __APP_KINEMATICS_H__ */
