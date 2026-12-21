/**
  ******************************************************************************
  * @file    app_servo.c
  * @brief   8 路舵机软件 PWM 实现
  ******************************************************************************
  **/
#include "app_servo.h"
#include "app_gpio.h"
#include "app_global.h"

extern TIM_HandleTypeDef htim2;

/** 0 = 输出高电平段，1 = 输出低电平段 **/
static volatile u8  s_xiang_wei    = 0;
static volatile u8  s_shi_xi       = 0;
static volatile u16 s_mai_chong_us = 1500;

/** 取浮点绝对值（不依赖 math.h 的 fabsf） **/
static float jue_dui_zhi_float(float v)
{
    return (v > 0.0f) ? v : (-v);
}

/** 把脉宽限制在 PWM_ZUI_XIAO ~ PWM_AN_QUAN_SHANG_XIAN 之间 **/
static u16 xian_fu_mai_chong(float v)
{
    if (v > (float)PWM_AN_QUAN_SHANG_XIAN) {
        return PWM_AN_QUAN_SHANG_XIAN;
    }
    if (v < (float)PWM_ZUI_XIAO) {
        return PWM_ZUI_XIAO;
    }
    return (u16)v;
}

/** 8 路舵机软件 PWM 初始化：设 TIM2 重装值并常开更新中断 **/
void duo_ji_PWM_chu_shi(void)
{
    s_xiang_wei = 0;
    s_shi_xi  = 0;
    __HAL_TIM_SET_AUTORELOAD(&htim2, DUO_JI_SHI_XI_us);
    __HAL_TIM_SET_COUNTER(&htim2, 0);
    /** 常开，见头文件说明 **/
    HAL_TIM_Base_Start_IT(&htim2);
}

/**
  * @brief TIM2 更新中断 → HAL 回调
  *        每 20ms 共 16 次（8 通道 × 高/低两段）
  **/
void HAL_TIM_PeriodElapsedCallback(TIM_HandleTypeDef *htim)
{
    if (htim->Instance != TIM2) {
        return;
    }
    duo_ji_PWM_zhong_duan();
}

/** TIM2 更新中断服务：按 高 / 低 两段逐通道输出 PWM **/
void duo_ji_PWM_zhong_duan(void)
{
    if (s_shi_xi >= DUO_JI_TONG_DAO_NUM) {
        s_shi_xi = 0;
    }

    if (s_xiang_wei == 0) {
        /** 高电平段：脉宽由当前 PWM 决定 **/
        s_mai_chong_us = xian_fu_mai_chong(duo_ji_zhuang_tai[s_shi_xi].dang_qian);
        __HAL_TIM_SET_AUTORELOAD(&htim2, s_mai_chong_us);
        duo_ji_IO_she_zhi(s_shi_xi, 1);
        duo_ji_bu_jin_tui_jin(s_shi_xi);
    } else {
        /** 低电平段：补足 2500us，保证整帧严格 20ms **/
        __HAL_TIM_SET_AUTORELOAD(&htim2, (u16)(DUO_JI_SHI_XI_us - s_mai_chong_us));
        duo_ji_IO_she_zhi(s_shi_xi, 0);
        s_shi_xi++;
    }
    s_xiang_wei = (u8)(!s_xiang_wei);
}

/**
  * @brief 按 bu_jin 推进当前 PWM 值；接近目标时直接对齐并停止
  *        每个 PWM 帧（20ms）调用一次
  **/
void duo_ji_bu_jin_tui_jin(u8 index)
{
    float mu_biao;

    if (duo_ji_zhuang_tai[index].bu_jin == 0.0f) {
        return;
    }
    mu_biao = (float)duo_ji_zhuang_tai[index].mu_biao;
    if (mu_biao > 2490.0f) {
        mu_biao = 2490.0f;
    } else if (mu_biao < 500.0f) {
        mu_biao = 500.0f;
    }

    if (jue_dui_zhi_float(mu_biao - duo_ji_zhuang_tai[index].dang_qian) <= jue_dui_zhi_float(duo_ji_zhuang_tai[index].bu_jin * 2.0f)) {
        duo_ji_zhuang_tai[index].dang_qian = mu_biao;
        duo_ji_zhuang_tai[index].bu_jin = 0.0f;
    } else {
        duo_ji_zhuang_tai[index].dang_qian += duo_ji_zhuang_tai[index].bu_jin;
    }
}

/**
  * @brief 设定某路舵机的目标与到位时间
  *        time_ms <= 20 时立即跳变（不做插值）
  **/
void duo_ji_shu_ru_pwm(u8 index, u16 pwm, u16 time_ms)
{
    if (index >= DUO_JI_NUM) {
        return;
    }
    if (pwm > PWM_AN_QUAN_SHANG_XIAN) {
        pwm = PWM_AN_QUAN_SHANG_XIAN;
    }
    if (pwm < PWM_ZUI_XIAO) {
        pwm = PWM_ZUI_XIAO;
    }

    if (time_ms < 20u) {
        duo_ji_zhuang_tai[index].mu_biao = pwm;
        duo_ji_zhuang_tai[index].dang_qian = (float)pwm;
        duo_ji_zhuang_tai[index].bu_jin = 0.0f;
    } else {
        duo_ji_zhuang_tai[index].mu_biao  = pwm;
        duo_ji_zhuang_tai[index].shi_jian = time_ms;
        /** 每个 PWM 帧 = 20ms，求每帧增量 **/
        duo_ji_zhuang_tai[index].bu_jin = ((float)pwm - duo_ji_zhuang_tai[index].dang_qian) / ((float)time_ms / 20.0f);
    }
}

/** 是否还有舵机在运动（有 bu_jin 非 0 的通道即返回 1） **/
u8 duo_ji_zai_yun_dong(void)
{
    u8 i;
    for (i = 0; i < DUO_JI_NUM; i++) {
        if (duo_ji_zhuang_tai[i].bu_jin != 0.0f) {
            return 1;
        }
    }
    return 0;
}

/**
 * @brief  暂停 / 恢复舵机 PWM 更新中断
 *         自检用：自检要自己拉高拉低引脚再读回，不能让 PWM 中断同时去写同一批脚。
 **/
void duo_ji_PWM_zan_ting(void)
{
    __HAL_TIM_DISABLE_IT(&htim2, TIM_IT_UPDATE);
}

void duo_ji_PWM_ji_xu(void)
{
    __HAL_TIM_ENABLE_IT(&htim2, TIM_IT_UPDATE);
}
