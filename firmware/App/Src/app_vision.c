/**
  ******************************************************************************
  * @file    app_vision.c
  * @brief   K210 视觉 + 测距 自动夹取状态机
  ******************************************************************************
  **/
#include "app_vision.h"
#include "app_main.h"
#include "app_k210.h"
#include "app_sensor.h"
#include "app_servo.h"
#include "app_action.h"
#include "app_kinematics.h"
#include "app_gpio.h"
#include "app_global.h"
#include "app_delay.h"
#include "app_usart.h"
#include <stdio.h>

/** 状态 **/
enum {
    VS_IDLE = 0,
    VS_OPEN,
    VS_ALIGN,
    VS_APPROACH,
    VS_CLOSE,
    VS_LIFT,
    VS_PLACE
};

static u8  s_zhuang_tai     = VS_IDLE;
static u8  s_zi_dong      = 0;
static u8  s_dan_ci      = 0;
static u8  s_ce_ju_yuan       = CE_JU_YUAN_CHUAN_GAN_QI;

static u32 s_bu_chang_ms   = 0;   /* 当前步骤起始时刻 */
static u32 s_dui_zhun_ms  = 0;    /* 对准开始时刻（用于超时） */
static u32 s_cai_yang_ms = 0;

static int  s_shang_ci_cm  = -1;
static u16  s_wen_ding_ji_shu   = 0;
static int  s_zui_hou_cm  = -1;
static int  s_Y_mm     = 0;

/** 对外设置 **/
void shi_jue_chu_shi(void)
{
    s_zhuang_tai     = VS_IDLE;
    s_zi_dong      = 0;
    s_dan_ci      = 0;
    s_wen_ding_ji_shu    = 0;
    s_shang_ci_cm   = -1;
    s_zui_hou_cm   = -1;
    s_bu_chang_ms   = hao_miao();
    s_cai_yang_ms = hao_miao();
}

/** 设置连续自动夹取开关（关闭时同时清稳定性计数） **/
void shi_jue_she_zhi_zi_dong(u8 on)
{
    s_zi_dong = (on) ? 1u : 0u;
    if (!s_zi_dong) {
        s_wen_ding_ji_shu = 0;
    }
}

/** 取消当前夹取：回 IDLE、清自动/单次请求与计数，不产生任何舵机动作 **/
void shi_jue_qu_xiao(void)
{
    s_zhuang_tai     = VS_IDLE;
    s_zi_dong        = 0;
    s_dan_ci         = 0;
    s_wen_ding_ji_shu = 0;
    s_shang_ci_cm    = -1;
    s_zui_hou_cm     = -1;
    s_Y_mm           = 0;
    s_bu_chang_ms    = hao_miao();
    s_dui_zhun_ms    = hao_miao();
    s_cai_yang_ms    = hao_miao();
}

/** 读连续自动夹取开关状态 **/
u8 shi_jue_zi_dong(void)
{
    return s_zi_dong;
}

/** 请求单次夹取（仅 IDLE 时生效） **/
void shi_jue_chu_fa_yi_ci(void)
{
    if (s_zhuang_tai == VS_IDLE) {
        s_dan_ci = 1;
    }
}

/** 是否正在执行夹取序列 **/
u8 shi_jue_mang(void)
{
    return (s_zhuang_tai != VS_IDLE) ? 1u : 0u;
}

/** 切换测距来源并复位稳定性计数 **/
void shi_jue_she_zhi_ce_ju_yuan(u8 src)
{
    s_ce_ju_yuan = (src == CE_JU_YUAN_DAN_MU) ? CE_JU_YUAN_DAN_MU : CE_JU_YUAN_CHUAN_GAN_QI;
    s_wen_ding_ji_shu  = 0;
    s_shang_ci_cm = -1;
}

/** 读当前测距来源 **/
u8 shi_jue_ce_ju_yuan(void)
{
    return s_ce_ju_yuan;
}

/** 最近一次测距结果（cm），-1 = 无效 **/
int shi_jue_zui_hou_ju_li_cm(void)
{
    return s_zui_hou_cm;
}

/** 返回状态机当前状态名（便于串口回显 / 上位机显示） **/
const char *shi_jue_zhuang_tai_ming(void)
{
    switch (s_zhuang_tai) {
    case VS_IDLE:     return "IDLE";
    case VS_OPEN:     return "OPEN";
    case VS_ALIGN:    return "ALIGN";
    case VS_APPROACH: return "APPROACH";
    case VS_CLOSE:    return "CLOSE";
    case VS_LIFT:     return "LIFT";
    case VS_PLACE:    return "PLACE";
    default:          return "?";
    }
}

/** 内部 **/
static int shi_jue_du_ju_li_cm(void)
{
    if (s_ce_ju_yuan == CE_JU_YUAN_DAN_MU) {
        const K210_mu_biao_t *t = K210_mu_biao_zhi_zhen();
        int mm;

        if (!K210_you_mu_biao()) {
            return -1;
        }
        mm = K210_ce_ju_mm(t->kuan);
        if (mm < 0) {
            return -1;
        }
        return mm / 10;
    }
    return chao_sheng_bo_du_cm_zhong_zhi();
}

/**
 * 同时更新本地 PWM 目标并把同一动作帧发到舵机总线。
 * 这样 PWM 舵机与总线舵机两种接线都能执行视觉流程里的张爪/合爪/对准动作。
 **/
static void shi_jue_she_duo_ji(u8 index, u16 pwm, u16 time_ms)
{
    char ming_ling[24];

    if (chuan_kou_dai_ting()) { return; }
    duo_ji_shu_ru_pwm(index, pwm, time_ms);
    sprintf(ming_ling, "#%03uP%04uT%04u!", (unsigned int)index,
            (unsigned int)pwm, (unsigned int)time_ms);
    zong_xian_fa_zi_fu_chuan((u8 *)ming_ling);
}

/** 放弃本次夹取：回 IDLE、张开爪子并蜂鸣提示 **/
static void shi_jue_zhong_zhi(void)
{
    s_zhuang_tai   = VS_IDLE;
    s_wen_ding_ji_shu  = 0;
    s_shang_ci_cm = -1;
    s_dan_ci    = 0;
    shi_jue_she_duo_ji(SHI_JUE_JIA_ZHAO_ID, SHI_JUE_ZHUA_KAI_PWM, SHI_JUE_ZHUA_DONG_MS);
    feng_ming_xiang_ci(2, 60);
}

/**
  * @brief  前伸：把距离折算成 y 坐标做逆运动学
  **/
static void shi_jue_kao_jin(u32 now)
{
    int ok;

    if (s_ce_ju_yuan == CE_JU_YUAN_DAN_MU) {
        const K210_mu_biao_t *t = K210_mu_biao_zhi_zhen();
        int mm = K210_you_mu_biao() ? K210_ce_ju_mm(t->kuan) : -1;

        if (mm < 0) {
            shi_jue_zhong_zhi();
            return;
        }
        s_Y_mm = mm + SHI_JUE_Y_JI_MM;
    } else {
        if (s_zui_hou_cm <= 0) {
            shi_jue_zhong_zhi();
            return;
        }
        s_Y_mm = s_zui_hou_cm * 10 + SHI_JUE_Y_JI_MM;
    }

    if ((s_Y_mm < SHI_JUE_Y_ZUI_XIAO_MM) || (s_Y_mm > SHI_JUE_Y_ZUI_DA_MM)) {
        shi_jue_zhong_zhi();          /* 超出机械臂可达范围，不硬顶 */
        return;
    }

    if (s_ce_ju_yuan == CE_JU_YUAN_DAN_MU) {
        ok = ni_yun_dong_qian_shen((float)s_Y_mm, (float)SHI_JUE_Z_MM, SHI_JUE_YI_DONG_MS);
    } else {
        ok = ni_yun_dong_yi_dong(0.0f, (float)s_Y_mm, (float)SHI_JUE_Z_MM, SHI_JUE_YI_DONG_MS);
    }
    if (!ok) {
        shi_jue_zhong_zhi();
        return;
    }

    s_bu_chang_ms = now;
    s_zhuang_tai   = VS_APPROACH;
}

/** 主循环任务（非阻塞） **/
void shi_jue_ren_wu(void)
{
    u32 now = hao_miao();
    int d;
    u8  want;

    switch (s_zhuang_tai) {

    /** 等待触发 **/
    case VS_IDLE:
        if (zu_zhi_xing_wan == 0) {
            return;                           /* 有动作组在跑，让路 */
        }
        want = (s_zi_dong || s_dan_ci) ? 1u : 0u;
        if (!want) {
            return;
        }
        if (now < SHI_JUE_SHANG_DIAN_YAN_SHI_MS) {
            return;                           /* 上电稳定期 */
        }
        if (now - s_cai_yang_ms < SHI_JUE_CAI_YANG_MS) {
            return;
        }
        s_cai_yang_ms = now;

        d = shi_jue_du_ju_li_cm();
        s_zui_hou_cm = d;

        if (s_dan_ci) {
            /** 单次触发：只要测到一个有效距离就开始 **/
            if (d > 0) {
                s_dan_ci    = 0;
                s_bu_chang_ms = now;
                s_zhuang_tai   = VS_OPEN;
                shi_jue_she_duo_ji(SHI_JUE_JIA_ZHAO_ID, SHI_JUE_ZHUA_KAI_PWM, SHI_JUE_ZHUA_DONG_MS);
                feng_ming_xiang_ci(1, 60);
            }
            return;
        }

        /** 连续触发：要求距离稳定 **/
        if ((d > SHI_JUE_JU_LI_ZUI_XIAO_cm) && (d < SHI_JUE_JU_LI_ZUI_DA_cm)) {
            if ((s_shang_ci_cm >= 0) && (jue_dui_zhi_int(d - s_shang_ci_cm) < SHI_JUE_WEN_DING_CHA_cm)) {
                s_wen_ding_ji_shu++;
            } else {
                s_wen_ding_ji_shu = 0;
            }
        } else {
            s_wen_ding_ji_shu = 0;
        }
        s_shang_ci_cm = d;

        if (s_wen_ding_ji_shu > SHI_JUE_WEN_DING_CI_SHU) {
            s_wen_ding_ji_shu  = 0;
            s_bu_chang_ms = now;
            s_zhuang_tai   = VS_OPEN;
            shi_jue_she_duo_ji(SHI_JUE_JIA_ZHAO_ID, SHI_JUE_ZHUA_KAI_PWM, SHI_JUE_ZHUA_DONG_MS);
            feng_ming_xiang_ci(1, 60);
        }
        return;

    /** 张开爪子 **/
    case VS_OPEN:
        if (s_ce_ju_yuan == CE_JU_YUAN_DAN_MU && !K210_you_mu_biao()) {
            quan_ju_ting_zhi();
            return;
        }
        if (now - s_bu_chang_ms < SHI_JUE_ZHUA_DONG_MS) {
            return;
        }
        if (s_ce_ju_yuan == CE_JU_YUAN_DAN_MU) {
            s_dui_zhun_ms = now;
            s_bu_chang_ms  = now;
            s_zhuang_tai    = VS_ALIGN;
        } else {
            shi_jue_kao_jin(now);
        }
        return;

    /** K210 像素对准 **/
    case VS_ALIGN:
        /* 先判失效和超时，即便此时刚收到居中帧也不能继续前伸。 */
        if (s_ce_ju_yuan != CE_JU_YUAN_DAN_MU || !K210_you_mu_biao() ||
            now - s_dui_zhun_ms >= SHI_JUE_DUI_ZHUN_CHAO_SHI_MS) {
            quan_ju_ting_zhi();
            return;
        }
        if (now - s_bu_chang_ms < SHI_JUE_DUI_ZHUN_BU_CHANG_MS) {
            return;
        }
        s_bu_chang_ms = now;

        {
            const K210_mu_biao_t *t = K210_mu_biao_zhi_zhen();
            int err = (int)t->zhong_xin_x - (int)K210_TU_ZHONG_XIN_X;

            if (jue_dui_zhi_int(err) <= SHI_JUE_DUI_ZHUN_RONG_CHA_px) {
                shi_jue_kao_jin(now);
                return;
            }

            {
                float stepf = SHI_JUE_DUI_ZHUN_KP * (float)err * SHI_JUE_DUI_ZHUN_FANG_XIANG;
                int   step;

                if (stepf > (float)SHI_JUE_DUI_ZHUN_ZUI_DA_BU) {
                    stepf = (float)SHI_JUE_DUI_ZHUN_ZUI_DA_BU;
                }
                if (stepf < -(float)SHI_JUE_DUI_ZHUN_ZUI_DA_BU) {
                    stepf = -(float)SHI_JUE_DUI_ZHUN_ZUI_DA_BU;
                }
                step = (int)stepf;

                {
                    int nv = (int)duo_ji_zhuang_tai[0].mu_biao + step;
                    if (nv < PWM_ZUI_XIAO) {
                        nv = PWM_ZUI_XIAO;
                    }
                    if (nv > PWM_AN_QUAN_SHANG_XIAN) {
                        nv = PWM_AN_QUAN_SHANG_XIAN;
                    }
                    shi_jue_she_duo_ji(0, (u16)nv, SHI_JUE_DUI_ZHUN_BU_CHANG_MS);
                }
            }
        }

        return;

    /** 前伸到位后的等待 **/
    case VS_APPROACH:
        if (now - s_bu_chang_ms < (u32)(SHI_JUE_YI_DONG_MS + 300)) {
            return;
        }
        shi_jue_she_duo_ji(SHI_JUE_JIA_ZHAO_ID, SHI_JUE_ZHUA_HE_PWM, SHI_JUE_ZHUA_DONG_MS);
        s_bu_chang_ms = now;
        s_zhuang_tai   = VS_CLOSE;
        return;

    /** 合爪 **/
    case VS_CLOSE:
        if (now - s_bu_chang_ms < SHI_JUE_ZHUA_DONG_MS) {
            return;
        }
        jie_xi_dong_zuo_zhen((u8 *)SHI_JUE_TAI_QI_MING_LING);
        s_bu_chang_ms = now;
        s_zhuang_tai   = VS_LIFT;
        return;

    /** 抬起 **/
    case VS_LIFT:
        if (now - s_bu_chang_ms < 2200u) {
            return;
        }
        jie_xi_ming_ling_zhen((u8 *)SHI_JUE_FANG_XIA_MING_LING);
        s_bu_chang_ms = now;
        s_zhuang_tai   = VS_PLACE;
        return;

    /** 放置 **/
    case VS_PLACE:
        if ((zu_zhi_xing_wan == 1) && (now - s_bu_chang_ms > 300u)) {
            s_zhuang_tai   = VS_IDLE;
            s_bu_chang_ms = now;
            s_wen_ding_ji_shu  = 0;
            s_shang_ci_cm = -1;
            feng_ming_xiang_ci(1, 80);
        }
        return;

    default:
        s_zhuang_tai = VS_IDLE;
        return;
    }
}
