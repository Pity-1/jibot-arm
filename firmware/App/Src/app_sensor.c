/**
  ******************************************************************************
  * @file    app_sensor.c
  * @brief   S3 传感器口：超声波测距 / 数字量输入
  ******************************************************************************
  **/
#include "app_sensor.h"
#include "app_gpio.h"
#include "app_delay.h"
#include "app_global.h"

extern TIM_HandleTypeDef htim3;

/** S3 口切超声波模式，并把 TIM3 作为 us 计数器启动 **/
void chuan_gan_qi_chu_shi(void)
{
    S3_she_zhi_mo_shi(S3_MO_SHI_CHAO_SHENG_BO);
    S3_chu_fa(0);

    /** TIM3 只当"自由运行的 us 计数器"用，不需要中断 **/
    __HAL_TIM_SET_COUNTER(&htim3, 0);
    HAL_TIM_Base_Start(&htim3);
}

/** 单次超声波测距，返回 cm；0 = 无回波 / 超时 / 超量程 **/
int chao_sheng_bo_du_cm(void)
{
    u16 t;          /* 回波高电平宽度（us） */
    int cm;

    /** 1) 发 20us 触发脉冲 **/
    S3_chu_fa(1);
    yan_shi_us(CHAO_SHENG_BO_CHU_FA_us);
    S3_chu_fa(0);

    /** 2) 等 ECHO 上升沿（带超时） **/
    __HAL_TIM_SET_COUNTER(&htim3, 0);
    while (S3_hui_bo() == 0) {
        if (__HAL_TIM_GET_COUNTER(&htim3) > CHAO_SHENG_BO_DENG_SHANG_YAN_us) {
            return 0;                       /* 模块没接 / 没响应 */
        }
    }

    /** 3) 量 ECHO 高电平宽度 **/
    __HAL_TIM_SET_COUNTER(&htim3, 0);
    while (S3_hui_bo() != 0) {
        if (__HAL_TIM_GET_COUNTER(&htim3) > CHAO_SHGENG_BO_HUI_BO_CHAO_SHI_us) {
            return 0;                       /* 超量程 */
        }
    }
    t = (u16)__HAL_TIM_GET_COUNTER(&htim3);

    if (t >= CHAO_SHENG_BO_ZUI_DA_JI_SHU) {
        return 0;
    }

    /** 340m/s → 0.017cm/us（往返已经折算好） **/
    cm = (int)((float)t * 0.017f);
    return cm;
}

/** 连续测 5 次取中位数，抗毛刺 **/
int chao_sheng_bo_du_cm_zhong_zhi(void)
{
    u8  i;
    int v[5];

    for (i = 0; i < 5; i++) {
        v[i] = chao_sheng_bo_du_cm();
    }
    xuan_ze_pai_xu(v, 5);
    return v[2];
}

/** 把 S3 口切到数字量模式并读一次电平 **/
u8 S3_shu_zi_du_zhi(void)
{
    return S3_shu_zi_du();
}
