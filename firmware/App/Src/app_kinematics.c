/**
  ******************************************************************************
  * @file    app_kinematics.c
  * @brief   四连杆逆运动学（HAL 版）
  ******************************************************************************
  **/
#include "app_kinematics.h"
#include "app_action.h"
#include <math.h>

#define YUAN_ZHOU_LV   3.1415926f

ni_yun_dong_t ni_yun_dong_jie_guo;

/** 初始化连杆长度：入参单位 mm，内部放大 10 倍存 0.1mm 分辨率 **/
void ni_yun_dong_chu_shi(float bi_chang_L0, float bi_chang_L1, float bi_chang_L2, float bi_chang_L3)
{
    /** 内部统一放大 10 倍（0.1mm 分辨率） **/
    ni_yun_dong_jie_guo.bi_chang_L0 = bi_chang_L0 * 10.0f;
    ni_yun_dong_jie_guo.bi_chang_L1 = bi_chang_L1 * 10.0f;
    ni_yun_dong_jie_guo.bi_chang_L2 = bi_chang_L2 * 10.0f;
    ni_yun_dong_jie_guo.bi_chang_L3 = bi_chang_L3 * 10.0f;
}

/** 逆解：由末端坐标与爪子夹角求 4 个关节角，0 = 成功 **/
int ni_yun_dong_jie_suan(float x, float y, float z, float Alpha, ni_yun_dong_t *kin)
{
    float theta3, theta4, theta5, theta6;
    float l0, l1, l2, l3;
    float aaa, bbb, ccc, zf_flag;

    x = x * 10.0f;
    y = y * 10.0f;
    z = z * 10.0f;

    l0 = kin->bi_chang_L0;
    l1 = kin->bi_chang_L1;
    l2 = kin->bi_chang_L2;
    l3 = kin->bi_chang_L3;

    if (x == 0.0f) {
        theta6 = 0.0f;
    } else {
        theta6 = atanf(x / y) * 180.0f / YUAN_ZHOU_LV;
    }

    /** 把末端坐标折算到腕关节所在的平面 **/
    y = sqrtf(x * x + y * y);
    y = y - l3 * cosf(Alpha * YUAN_ZHOU_LV / 180.0f);
    z = z - l0 - l3 * sinf(Alpha * YUAN_ZHOU_LV / 180.0f);

    if (z < -l0) {
        return 1;
    }
    if (sqrtf(y * y + z * z) > (l1 + l2)) {
        return 2;
    }

    ccc = acosf(y / sqrtf(y * y + z * z));

    bbb = (y * y + z * z + l1 * l1 - l2 * l2) / (2.0f * l1 * sqrtf(y * y + z * z));
    if (bbb > 1.0f || bbb < -1.0f) {
        return 5;
    }

    zf_flag = (z < 0.0f) ? -1.0f : 1.0f;

    theta5 = ccc * zf_flag + acosf(bbb);
    theta5 = theta5 * 180.0f / YUAN_ZHOU_LV;
    if (theta5 > 180.0f || theta5 < 0.0f) {
        return 6;
    }

    aaa = -(y * y + z * z - l1 * l1 - l2 * l2) / (2.0f * l1 * l2);
    if (aaa > 1.0f || aaa < -1.0f) {
        return 3;
    }

    theta4 = acosf(aaa);
    theta4 = 180.0f - theta4 * 180.0f / YUAN_ZHOU_LV;
    if (theta4 > 135.0f || theta4 < -135.0f) {
        return 4;
    }

    theta3 = Alpha - theta5 + theta4;
    if (theta3 > 90.0f || theta3 < -90.0f) {
        return 7;
    }

    kin->duo_ji_jiao[0] = theta6;
    kin->duo_ji_jiao[1] = theta5 - 90.0f;
    kin->duo_ji_jiao[2] = theta4;
    kin->duo_ji_jiao[3] = theta3;

    /** 270° 舵机：1500us 为中位，±2000us 对应 ±135° **/
    kin->duo_ji_pwm[0] = (float)(int)(1500.0f - 2000.0f * kin->duo_ji_jiao[0] / 270.0f);
    kin->duo_ji_pwm[1] = (float)(int)(1500.0f + 2000.0f * kin->duo_ji_jiao[1] / 270.0f);
    kin->duo_ji_pwm[2] = (float)(int)(1500.0f + 2000.0f * kin->duo_ji_jiao[2] / 270.0f);
    kin->duo_ji_pwm[3] = (float)(int)(1500.0f + 2000.0f * kin->duo_ji_jiao[3] / 270.0f);

    return 0;
}

/** 普通逆解从 0 号开始下发，视觉对准后从 1 号开始，保持底座方向。 **/
static int ni_yun_dong_qu_dong(float x, float y, float z, int time_ms, int qi_shi_zhou)
{
    int i;
    int min_alpha = 0;
    u8  found     = 0;

    if (y < 0.0f) {
        return 0;
    }

    /** 从 0 到 -135° 逐度试探，记录可行解中绝对值最小的 Alpha **/
    for (i = 0; i >= -135; i--) {
        if (ni_yun_dong_jie_suan(x, y, z, (float)i, &ni_yun_dong_jie_guo) == 0) {
            if (i < min_alpha) {
                min_alpha = i;
            }
            found = 1;
        }
    }

    if (!found) {
        return 0;
    }

    (void)ni_yun_dong_jie_suan(x, y, z, (float)min_alpha, &ni_yun_dong_jie_guo);

    for (i = qi_shi_zhou; i < 4; i++) {
        she_zhi_duo_ji(i, (int)ni_yun_dong_jie_guo.duo_ji_pwm[i], time_ms);
    }
    return 1;
}

int ni_yun_dong_yi_dong(float x, float y, float z, int time_ms)
{
    return ni_yun_dong_qu_dong(x, y, z, time_ms, 0);
}

int ni_yun_dong_qian_shen(float y, float z, int time_ms)
{
    return ni_yun_dong_qu_dong(0.0f, y, z, time_ms, 1);
}
