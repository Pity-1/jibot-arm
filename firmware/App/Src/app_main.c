/**
  ******************************************************************************
  * @file    app_main.c
  * @brief   应用层总入口：初始化序列、主循环、命令解析、PS2 手柄按键表
  *
  * 主要部分：
  *   xi_tong_chu_shi()      应用层初始化（CubeMX 生成的 MX_xxx_Init() 之后调用）
  *   zhu_xun_huan()         主循环
  *   jie_xi_ming_ling()     $……! 命令解析（含 K210 视觉指令）
  *   jie_xi_PS2_huan_cun()  PS2 手柄数据处理
  ******************************************************************************
  **/
#include "app_main.h"
#include "app_config.h"
#include "app_global.h"
#include "app_gpio.h"
#include "app_delay.h"
#include "app_servo.h"
#include "app_flash.h"
#include "app_action.h"
#include "app_usart.h"
#include "app_adc.h"
#include "app_sensor.h"
#include "app_ps2.h"
#include "app_k210.h"
#include "app_vision.h"
#include "app_kinematics.h"
#include <stdio.h>
#include <string.h>

/** 全局 **/
u8 PS2_huan_cun[PS2_HUAN_CUN_SIZE] = {0};
u8 PS2_mo_shi = 0;

/**
 * 一条收全的帧先抄到这里再慢慢处理。
 * 原因：处理一帧可能要写 Flash（擦一个 4KB 扇区最坏 400ms），如果处理期间还占着
 * 串口接收缓冲、并且让中断把后来的字节丢掉，上位机连着下装多帧就会串帧/丢帧。
 * 所以流程改成：抄走 → 立刻放行接收 → 再处理。
 */
static u8 s_gong_zuo_huan_cun[CHUAN_KOU_HUAN_CUN_SIZE];

/** USART3（总线/语音口）的独立工作缓冲：别和 USART1、PS2 抢同一个变量 */
static u8 s_gong_zuo_huan_cun3[CHUAN_KOU_HUAN_CUN_SIZE];

/** 红灯模式 · 普通按键表 **/
static const char *const PS2_an_jian_biao[PS2_AN_JIAN_NUM] = {
    "<PS2_RED01:#005P0600T2000!^#005PDST!>",   /* bi_chang_L2 */
    "<PS2_RED02:#005P2400T2000!^#005PDST!>",   /* R2 */
    "<PS2_RED03:#004P0600T2000!^#004PDST!>",   /* bi_chang_L1 */
    "<PS2_RED04:#004P2400T2000!^#004PDST!>",   /* R1 */
    "<PS2_RED05:#002P2400T2000!^#002PDST!>",   /* 上 */
    "<PS2_RED06:#003P2400T2000!^#003PDST!>",   /* 右 */
    "<PS2_RED07:#002P0600T2000!^#002PDST!>",   /* 下 */
    "<PS2_RED08:#003P0600T2000!^#003PDST!>",   /* 左 */
    "<PS2_RED09:$MODE!>",                      /* SELECT 切换普通/智能 */
    "<PS2_RED10:>",                            /* 左摇杆按下 */
    "<PS2_RED11:>",                            /* 右摇杆按下 */
    "<PS2_RED12:$DJR!>",                       /* START 回中位 */
    "<PS2_RED13:#001P0600T2000!^#001PDST!>",   /* 三角 */
    "<PS2_RED14:#000P0600T2000!^#000PDST!>",   /* 方框 */
    "<PS2_RED15:#001P2400T2000!^#001PDST!>",   /* 叉 */
    "<PS2_RED16:#000P2400T2000!^#000PDST!>",   /* 圆 */
};

/** 红灯模式 · 智能(AI)按键表 **/
static const char *const PS2_AI_an_jian_biao[PS2_AN_JIAN_NUM] = {
    "<PS2_RED01:#005P0600T2000!^#005PDST!>",   /* L2 */
    "<PS2_RED02:#005P2400T2000!^#005PDST!>",   /* R2 */
    "<PS2_RED03:#004P0600T2000!^#004PDST!>",   /* L1 */
    "<PS2_RED04:#004P2400T2000!^#004PDST!>",   /* R1 */
    "<PS2_RED05:$DGT:18-21,1!>",               /* 上  前放 */
    "<PS2_RED06:$DGT:27-31,1!>",               /* 右  右放 */
    "<PS2_RED07:$DGT:1-1,1!>",                 /* 下  蜷缩 */
    "<PS2_RED08:$DGT:22-26,1!>",               /* 左  左放 */
    "<PS2_RED09:$MODE!>",                      /* SELECT 切模式 */
    "<PS2_RED10:>",
    "<PS2_RED11:>",
    "<PS2_RED12:$DJR!>",                       /* START 回中位 */
    "<PS2_RED13:$DGT:3-7,1!>",                 /* 三角 前抓 */
    "<PS2_RED14:$DGT:13-17,1!>",               /* 方框 右抓 */
    "<PS2_RED15:$DGT:1-1,1!>",                 /* 叉   蜷缩 */
    "<PS2_RED16:$DGT:8-12,1!>",                /* 圆   左抓 */
};

/**
 * 红灯模式 · 视觉模式按键表（第三档）
 *
 * 三个档位：普通 / 智能(AI) / 视觉。
 * 视觉命令单独使用第三档，不占用普通档和智能档的按键；
 * SELECT 键循环 普通 → 智能 → 视觉 → 普通，蜂鸣次数报当前档位。
 */
static const char *const PS2_SHI_JUE_an_jian_biao[PS2_AN_JIAN_NUM] = {
    "<PS2_RED01:#005P0600T2000!^#005PDST!>",   /* L2 张爪 */
    "<PS2_RED02:#005P2400T2000!^#005PDST!>",   /* R2 合爪 */
    "<PS2_RED03:#004P0600T2000!^#004PDST!>",   /* L1 */
    "<PS2_RED04:#004P2400T2000!^#004PDST!>",   /* R1 */
    "<PS2_RED05:$DGT:18-21,1!>",               /* 上  前放 */
    "<PS2_RED06:$DGT:27-31,1!>",               /* 右  右放 */
    "<PS2_RED07:$DGT:1-1,1!>",                 /* 下  蜷缩 */
    "<PS2_RED08:$DGT:22-26,1!>",               /* 左  左放 */
    "<PS2_RED09:$MODE!>",                      /* SELECT 切模式 */
    "<PS2_RED10:>",
    "<PS2_RED11:>",
    "<PS2_RED12:$GRAB!>",                      /* START 触发一次自动夹取 */
    "<PS2_RED13:$AUTO!>",                      /* 三角 连续自动夹取 开/关 */
    "<PS2_RED14:$VDM!>",                       /* 方框 切 K210 单目测距 */
    "<PS2_RED15:$VDS!>",                       /* 叉   切超声波测距 */
    "<PS2_RED16:$DGT:8-12,1!>",                /* 圆   左抓 */
};

/** 初始化 **/
void kai_ji_ti_shi(void)
{
    /** 上电三短声 + 三闪灯，示意系统启动 **/
    u8 i;
    for (i = 0; i < 3; i++) {
        feng_ming_kai();
        NLED_kai_guan();
        yan_shi_ms(100);
        feng_ming_guan();
        NLED_kai_guan();
        yan_shi_ms(100);
    }
}

/** 应用层初始化：时间基准 → IO → 通信 → 存储 → 传感器 → 运动学 → 看门狗 **/
void xi_tong_chu_shi(void)
{
    /** 1) 最底层：时间基准 **/
    shi_jian_chu_shi();                       /* DWT 周期计数器，用于 us 级延时 */

    /** 2) IO 与外设引脚 **/
    GPIO_chu_shi();      /* 关 SWJ、舵机/PS2 提速、S3 口 */
    quan_ju_chu_shi();   /* duo_ji_zhuang_tai / diao_dian_xin_xi 清零 */

    /** 3) 通信 **/
    chuan_kou_chu_shi();                      /* 打开 USART1 / USART3 接收中断 */

    /** 4) 存储 **/
    FLASH_chu_shi();
    dong_zuo_chu_shi();                     /* 读 diao_dian_xin_xi、校版本、带偏差初值 */

    /** 5) 传感器 **/
#if (KAI_QI_ADC)
    ADC_chu_shi();                        /* 电池电压 */
#endif
#if (KAI_QI_CHAO_SHENG_BO)
    chuan_gan_qi_chu_shi();                     /* TIM3 + 超声波 */
#endif
#if (KAI_QI_PS2)
    PS2_chu_shi();                        /* PS2 手柄 IO */
#endif
#if (KAI_QI_SHI_JUE)
    K210_chu_shi();                       /* K210 串口 */
#endif

    /** 6) 运动学与舵机 **/
    ni_yun_dong_chu_shi(110.0f, 105.0f, 75.0f, 190.0f);
    she_zhi_duo_ji_pian_cha();
    duo_ji_PWM_chu_shi();                      /* 启动 TIM2，舵机开始输出 PWM */

#if (KAI_QI_SHI_JUE)
    shi_jue_chu_shi();
#endif

    /** 7) 看门狗与提示 **/
#if (KAI_QI_IWDG)
    IWDG_chu_shi();
#endif
    kai_ji_ti_shi();

    UART1_fa_zi_fu_chuan((u8 *)"\r\n");
    UART1_fa_zi_fu_chuan((u8 *)"=== ");
    UART1_fa_zi_fu_chuan((u8 *)GU_JIAN_BAN_BEN);
    UART1_fa_zi_fu_chuan((u8 *)" ready ===\r\n");

    /**
     * 总线口归属提示：这条口现在归谁（见 app_config.h 的 ZONG_XIAN_ZHU_REN）。
     * 主控本身不做唤醒识别，只是把总线收到的 $ 指令解析执行；
     * 打这一行是为了接线/排障时能一眼确认"现在说话的是哪个模块"。
     **/
#if (ZONG_XIAN_ZHU_REN == ZONG_XIAN_ZHU_REN_XIAO_ZHI)
    UART1_fa_zi_fu_chuan((u8 *)"Bus(USART3 PB10/11): XiaoZhi AI (ESP32-S3)\r\n");
#else
    UART1_fa_zi_fu_chuan((u8 *)"Bus(USART3 PB10/11): offline voice module\r\n");
#endif

    /** 8) 开机动作组 **/
    if (!chuan_kou_dai_ting()) {
        she_zhi_kai_ji_dong_zuo();
    }
}

/** 主循环 **/
void zhu_xun_huan(void)
{
#if (KAI_QI_IWDG)
    IWDG_wei_gou();
#endif

    xun_huan_NLED();        /* 工作指示灯（与 SPI2_SCK 共用 PB13） */
    xun_huan_chuan_kou();   /* 串口帧解析 → 命令/动作/保存 */
    if (chuan_kou_dai_ting()) { return; }
    xun_huan_dong_zuo();    /* 动作组队列推进（非阻塞） */
    if (chuan_kou_dai_ting()) { return; }
#if (KAI_QI_PS2)
    xun_huan_PS2_shu_ju();    /* 每 50ms 读一次手柄 */
    xun_huan_PS2_an_jian();   /* 按键变化 → 执行指令 */
#endif
#if (KAI_QI_SHI_JUE)
    if (chuan_kou_dai_ting()) { return; }
    K210_lun_xun();     /* K210 目标超时检测 */
    shi_jue_ren_wu();   /* 视觉自动夹取状态机 */
#endif
}

/**
 * 统一软件停止：停动作组、PWM 插补、视觉状态机，并通知总线舵机停止。
 * 这只是软件停止，不会切断舵机电源；需要重新发运动指令才会再次动作。
 **/
void quan_ju_ting_zhi(void)
{
    u8 i;

    zu_zhi_xing_wan = 1;
    zu_xun_huan_ci  = 0;
    sheng_yu_ci_shu = 0;
    for (i = 0; i < DUO_JI_NUM; i++) {
        duo_ji_zhuang_tai[i].bu_jin = 0.0f;
        duo_ji_zhuang_tai[i].mu_biao = (u16)duo_ji_zhuang_tai[i].dang_qian;
    }
#if (KAI_QI_SHI_JUE)
    shi_jue_qu_xiao();
#endif
    zong_xian_fa_zi_fu_chuan((u8 *)"#255PDST!\r\n");
}

/**
 * 处理一条已经收全的帧（缓冲由调用方给，不再直接用串口接收缓冲）
 * mo_shi：1 = $……!  2 = #……!  3 = {……}  4 = <……>
 **/
static void chu_li_yi_zhen(u8 mo_shi, u8 *huan_cun)
{
    if (chuan_kou_dai_ting()) {
        return;
    }
    if (chuan_kou_lai_yuan == 3 && mo_shi == 2 && huan_cun[4] == 'P' &&
        (huan_cun[5] == 0 || (huan_cun[5] == '!' && huan_cun[6] == 0))) {
        /* ID 短回复只交给上位机，不能当作动作再发回总线。 */
        UART1_fa_zi_fu_chuan(huan_cun);
        return;
    }
    if (mo_shi == 1) {                                /* $……!  命令帧 */
        jie_xi_ming_ling_zhen(huan_cun);
        jie_xi_ming_ling(huan_cun);
    } else if ((mo_shi == 2) || (mo_shi == 3)) {      /* #……! / {……} 动作帧 */
        jie_xi_dong_zuo_zhen(huan_cun);
    } else if (mo_shi == 4) {                         /* <……>  保存动作组 */
        bao_cun_dong_zuo_zu(huan_cun);
    }
}

/**
 * 串口帧分发（USART1 与 USART3 各处理各的）
 *
 * 关键：先整帧抄走、立刻放行接收，再去干重活。
 * 存动作组要擦写 W25Q64 的 4KB 扇区（最坏 400ms），
 * 如果这段时间还压着"到帧"标志，中断会把后面的字节全丢掉，
 * 上位机连续下装多帧就会丢帧/串帧 —— 表现就是"下装了但点了不执行"。
 *
 * 两路必须分开抄、分开处理：USART3 上挂着语音模块 / K210，
 * 合在一起就会出现"总线来一个字节就把上位机那条 `<G0003#…>` 撕碎"。
 **/
void xun_huan_chuan_kou(void)
{
    u8 mo_shi, kou1, kou3;

    if (chuan_kou_qu_ting(&kou1, &kou3)) {
        quan_ju_ting_zhi();
        if (kou1 & TING_DST) { UART1_fa_zi_fu_chuan((u8 *)"@STOP OK!"); }
        if (kou3 & TING_DST) { UART3_fa_zi_fu_chuan((u8 *)"@STOP OK!"); }
        if (kou1 & TING_RESET) { UART1_fa_zi_fu_chuan((u8 *)"@RESET OK!"); }
        if (kou3 & TING_RESET) { UART3_fa_zi_fu_chuan((u8 *)"@RESET OK!"); }
        if ((kou1 | kou3) & TING_VSTOP) { UART1_fa_zi_fu_chuan((u8 *)"@AUTO=OFF!"); }
        return;
    }
    chuan_kou_jian_cha_id();

    /** ---- USART1：上位机 / 动作组下载口 ---- */
    if (chuan_kou_zhen_dao) {
        mo_shi = chuan_kou_zhen_mo_shi;
        /* 只抄这一条帧本身（几十~一百来字节），抄写窗口做到最小 */
        memcpy(s_gong_zuo_huan_cun, chuan_kou_jie_shou_huan_cun,
               strlen((char *)chuan_kou_jie_shou_huan_cun) + 1);
        chuan_kou_zhen_mo_shi = 0;
        chuan_kou_zhen_dao    = 0;      /* 立刻放行接收，后面处理多久都不再丢字节 */
        UART1_kai();

        chuan_kou_lai_yuan = 1;
        chu_li_yi_zhen(mo_shi, s_gong_zuo_huan_cun);
    }

    /** ---- USART3：总线口（离线语音模块就在这里发 $QC! 等指令）---- */
    if (!chuan_kou_dai_ting() && chuan_kou3_zhen_dao) {
        mo_shi = chuan_kou3_zhen_mo_shi;
        memcpy(s_gong_zuo_huan_cun3, chuan_kou3_jie_shou_huan_cun,
               strlen((char *)chuan_kou3_jie_shou_huan_cun) + 1);
        chuan_kou3_zhen_mo_shi = 0;
        chuan_kou3_zhen_dao    = 0;
        UART3_kai();

        chuan_kou_lai_yuan = 3;
        chu_li_yi_zhen(mo_shi, s_gong_zuo_huan_cun3);
    }
}

/** 工作指示灯：每 1s 翻转一次 PB13 **/
void xun_huan_NLED(void)
{
    static u32 t = 0;
    static u8  s_biao_zhi = 0;

    if (hao_miao() - t > 1000u) {
        t = hao_miao();
        if (s_biao_zhi) {
            NLED_kai();
        } else {
            NLED_guan();
        }
        s_biao_zhi = (u8)(!s_biao_zhi);
    }
}

/** PS2 **/
void xun_huan_PS2_shu_ju(void)
{
    static u32 t = 0;

    if (hao_miao() - t < 50u) {
        return;
    }
    t = hao_miao();
    PS2_xie_du(PS2_huan_cun);
}

/** 检测手柄按键变化，有变化才交给按键表解析 **/
void xun_huan_PS2_an_jian(void)
{
    static u8 s_shang_ci[2] = {0};

    if ((s_shang_ci[0] == PS2_huan_cun[3]) && (s_shang_ci[1] == PS2_huan_cun[4])) {
        return;
    }
    jie_xi_PS2_huan_cun(PS2_huan_cun + 3, PS2_huan_cun[1]);
    s_shang_ci[0] = PS2_huan_cun[3];
    s_shang_ci[1] = PS2_huan_cun[4];
}

/** 把 PS2 原始按键位按按键表转成指令并执行 **/
void jie_xi_PS2_huan_cun(unsigned char *buf, unsigned char mode)
{
    u8  i;
    u16 pos;
    static u16 s_shang_ci = 0xFFFF;
    u16 temp, temp2;
    u16 len;

    temp = (u16)((buf[0] << 8) + buf[1]);
    if (s_shang_ci == temp) {
        return;
    }

    temp2 = temp;
    temp &= s_shang_ci;

    for (i = 0; i < 16; i++) {
        if (temp & (1u << i)) {
            continue;                       /* 状态没变 */
        }

        memset(s_gong_zuo_huan_cun, 0, sizeof(s_gong_zuo_huan_cun));
        if (mode == PS2_HONG_DENG) {
            const char *src = (PS2_mo_shi == 0) ? PS2_an_jian_biao[i]
                           : ((PS2_mo_shi == 1) ? PS2_AI_an_jian_biao[i]
                                                : PS2_SHI_JUE_an_jian_biao[i]);
            if (src) {
                memcpy(s_gong_zuo_huan_cun, src, strlen(src));
            }
        }

        if (s_shang_ci & (1u << i)) {
            /** 按下 **/
            pos = zi_fu_chuan_cha_zhao(s_gong_zuo_huan_cun, (u8 *)"^");
            if (pos) {
                s_gong_zuo_huan_cun[pos - 1] = '\0';
            }

            len = (u16)strlen((char *)s_gong_zuo_huan_cun);
            if (len > 11) {
                if (zi_fu_chuan_cha_zhao(s_gong_zuo_huan_cun, (u8 *)"$")) {
                    strcpy((char *)ming_ling_huan_cun, (char *)s_gong_zuo_huan_cun + 11);
                    strcpy((char *)s_gong_zuo_huan_cun, (char *)ming_ling_huan_cun);
                    chu_li_yi_zhen(1, s_gong_zuo_huan_cun);
                } else if (zi_fu_chuan_cha_zhao(s_gong_zuo_huan_cun, (u8 *)"#")) {
                    strcpy((char *)ming_ling_huan_cun, (char *)s_gong_zuo_huan_cun + 11);
                    strcpy((char *)s_gong_zuo_huan_cun, (char *)ming_ling_huan_cun);
                    chu_li_yi_zhen(2, s_gong_zuo_huan_cun);
                }
            }
            s_shang_ci = 0xFFFF;

        } else {
            /** 松开 **/
            pos = zi_fu_chuan_cha_zhao(s_gong_zuo_huan_cun, (u8 *)"^");
            if (pos && (pos < strlen((char *)s_gong_zuo_huan_cun))) {
                u8 *tail = s_gong_zuo_huan_cun + pos;

                if (zi_fu_chuan_cha_zhao(tail, (u8 *)"$")) {
                    strcpy((char *)ming_ling_huan_cun, (char *)tail);
                    ming_ling_huan_cun[strlen((char *)ming_ling_huan_cun) - 1] = '\0';
                    strcpy((char *)s_gong_zuo_huan_cun, (char *)ming_ling_huan_cun);
                    jie_xi_ming_ling_zhen(s_gong_zuo_huan_cun);
                    jie_xi_ming_ling(s_gong_zuo_huan_cun);
                } else if (zi_fu_chuan_cha_zhao(tail, (u8 *)"#")) {
                    strcpy((char *)ming_ling_huan_cun, (char *)tail);
                    ming_ling_huan_cun[strlen((char *)ming_ling_huan_cun) - 1] = '\0';
                    strcpy((char *)s_gong_zuo_huan_cun, (char *)ming_ling_huan_cun);
                    jie_xi_dong_zuo_zhen(s_gong_zuo_huan_cun);
                }
            }
        }
    }

    s_shang_ci = temp2;
    feng_ming_xiang_ci(1, 100);
}

/** 扩展命令解析（$KMS: / $QC! / … / K210 视觉指令） **/
void jie_xi_ming_ling(u8 *cmd)
{
    int int1, int2, int3, int4;
    float f1, f2;

    /** 逆运动学： $KMS:x,y,z,t! **/
    if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$KMS:")) {
        if (sscanf((char *)cmd, "$KMS:%d,%d,%d,%d!", &int1, &int2, &int3, &int4) == 4) {
            UART1_fa_zi_fu_chuan((u8 *)"Try to find best pos:\r\n");
            if (!ni_yun_dong_yi_dong((float)int1, (float)int2, (float)int3, int4)) {
                UART1_fa_zi_fu_chuan((u8 *)"Can't find best pos!!!\r\n");
            }
        }
        return;
    }

    /** 脱机动作组快捷指令**/
    if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$QC!")) {
        feng_ming_xiang_ci(1, 100);
        jie_xi_ming_ling_zhen((u8 *)"$DGT:3-7,1!");
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$ZC!")) {
        feng_ming_xiang_ci(1, 100);
        jie_xi_ming_ling_zhen((u8 *)"$DGT:8-12,1!");
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$YC!")) {
        feng_ming_xiang_ci(1, 100);
        jie_xi_ming_ling_zhen((u8 *)"$DGT:13-17,1!");
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$QP!")) {
        feng_ming_xiang_ci(1, 100);
        jie_xi_ming_ling_zhen((u8 *)"$DGT:18-21,1!");
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$ZP!")) {
        feng_ming_xiang_ci(1, 100);
        jie_xi_ming_ling_zhen((u8 *)"$DGT:22-26,1!");
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$YP!")) {
        feng_ming_xiang_ci(1, 100);
        jie_xi_ming_ling_zhen((u8 *)"$DGT:27-31,1!");
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$QS!")) {
        feng_ming_xiang_ci(1, 100);
        jie_xi_ming_ling_zhen((u8 *)"$DGT:1-1,1!");
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$JQ!")) {
        feng_ming_xiang_ci(1, 100);
        jie_xi_dong_zuo_zhen((u8 *)"#005P1700T1500!");
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$FX!")) {
        feng_ming_xiang_ci(1, 100);
        jie_xi_dong_zuo_zhen((u8 *)"#005P1200T1500!");
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$DJR!")) {
        /**
         * $DJR! 的蜂鸣提示放在这里；
         * 回中位和总线广播由 app_action.c 的 jie_xi_ming_ling_zhen() 执行。
         **/
        feng_ming_xiang_ci(1, 100);

    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$MODE!")) {
        /**
         * 手柄按键表循环：普通 → 智能 → 视觉 → 普通。
         * 第三档「视觉」使用 K210 视觉相关命令，单独占一档；
         * SELECT 用蜂鸣次数报当前档位。
         **/
        PS2_mo_shi = (u8)((PS2_mo_shi + 1) % 3);
        feng_ming_xiang_ci((u8)(PS2_mo_shi + 1), 100);

    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$PM:")) {
        /** 直接设定手柄档位： $PM:0! 普通 / $PM:1! 智能 / $PM:2! 视觉 **/
        if (sscanf((char *)cmd, "$PM:%d!", &int1) == 1) {
            if (int1 >= 0 && int1 <= 2) {
                PS2_mo_shi = (u8)int1;
                feng_ming_xiang_ci((u8)(PS2_mo_shi + 1), 100);
                sprintf((char *)ming_ling_huan_cun, "@PS2MODE=%d!", (int)PS2_mo_shi);
                UART1_fa_zi_fu_chuan(ming_ling_huan_cun);
            }
        }

    /** K210 视觉相关 **/
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$VDM!")) {   /* 单目像素测距 */
        shi_jue_she_zhi_ce_ju_yuan(CE_JU_YUAN_DAN_MU);
        UART1_fa_zi_fu_chuan((u8 *)"@dist=MONO(K210)!");
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$VDS!")) {   /* 超声波/红外测距 */
        shi_jue_she_zhi_ce_ju_yuan(CE_JU_YUAN_CHUAN_GAN_QI);
        UART1_fa_zi_fu_chuan((u8 *)"@dist=SENSOR!");
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$AUTO!")) {  /* 连续自动夹取 开/关 */
        if (shi_jue_zi_dong()) {
            quan_ju_ting_zhi();                 /* 关闭时也停住当前阶段 */
            UART1_fa_zi_fu_chuan((u8 *)"@AUTO=OFF!");
        } else {
            shi_jue_she_zhi_zi_dong(1);
            UART1_fa_zi_fu_chuan((u8 *)"@AUTO=ON!");
        }
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$VSTOP!")) { /* 停自动夹取 */
        quan_ju_ting_zhi();
        UART1_fa_zi_fu_chuan((u8 *)"@AUTO=OFF!");
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$GRAB!")) {  /* 单次触发夹取 */
        shi_jue_chu_fa_yi_ci();
        UART1_fa_zi_fu_chuan((u8 *)"@GRAB ONCE!");
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$VCAL:")) {  /* 标定焦距 $VCAL:像素宽,已知距离mm! */
        if (sscanf((char *)cmd, "$VCAL:%f,%f!", &f1, &f2) == 2) {
            K210_jiao_zhun(f1, f2);
            sprintf((char *)ming_ling_huan_cun, "@focal=%.1f!", (double)K210_jiao_ju_px());
            UART1_fa_zi_fu_chuan(ming_ling_huan_cun);
        }
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$VSTA!")) {  /* 回视觉状态 */
        const K210_mu_biao_t *t = K210_mu_biao_zhi_zhen();
        sprintf((char *)ming_ling_huan_cun,
                "@VSTA:src=%s,state=%s,dis=%dcm,lei_bie=%d,zhong_xin_x=%d,w=%d,frames=%d,err=%d!\r\n",
                (shi_jue_ce_ju_yuan() == CE_JU_YUAN_DAN_MU) ? "MONO" : "SENSOR",
                shi_jue_zhuang_tai_ming(),
                shi_jue_zui_hou_ju_li_cm(),
                (int)t->lei_bie, (int)t->zhong_xin_x, (int)t->kuan,
                (int)K210_zhen_shu(), (int)K210_cuo_wu_shu());
        UART1_fa_zi_fu_chuan(ming_ling_huan_cun);
    }
}

/** 看门狗 **/
static IWDG_HandleTypeDef s_IWDG_ju_bing;

/** 独立看门狗初始化，溢出约 3s **/
void IWDG_chu_shi(void)
{
    s_IWDG_ju_bing.Instance       = IWDG;
    s_IWDG_ju_bing.Init.Prescaler = IWDG_PRESCALER_256;   /* 40kHz/256 = 156Hz → 6.4ms */
    s_IWDG_ju_bing.Init.Reload    = 468;                  /* 468 × 6.4ms ≈ 3s */
    HAL_IWDG_Init(&s_IWDG_ju_bing);
}

/** 喂狗（主循环每轮调用一次） **/
void IWDG_wei_gou(void)
{
    HAL_IWDG_Refresh(&s_IWDG_ju_bing);
}

/** 软件复位 **/
void ruan_fu_wei(void)
{
    __set_FAULTMASK(1);
    NVIC_SystemReset();
}
