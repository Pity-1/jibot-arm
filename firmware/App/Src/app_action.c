/**
  ******************************************************************************
  * @file    app_action.c
  * @brief   动作组：解析、执行、存储
  ******************************************************************************
  **/
#include "app_action.h"
#include "app_global.h"
#include "app_flash.h"
#include "app_delay.h"
#include "app_servo.h"
#include "app_gpio.h"
#include "app_usart.h"
#include "app_main.h"
#include "app_adc.h"
#include <stdio.h>
#include <string.h>

/** 模块内全局 **/
static int  s_pian_cha = 0;
static u8 s_pei_zhi_wei_zhi = 0;   /* 未能从掉电区取得有效数据，禁止执行开机动作 */

/**
 * 动作组读写的临时缓冲。
 * 注意：**不要**再用 chuan_kou_jie_shou_huan_cun（串口接收缓冲）来放这些数据 ——
 * 主循环收到整帧后会立刻放行接收中断，再往接收缓冲里写会和中断抢数据。
 */
static u8 s_dong_zuo_huan_cun[CHUAN_KOU_HUAN_CUN_SIZE];

int  dong_zuo_xu_hao   = 0;
int  sheng_yu_ci_shu         = 0;
int  zu_qi_shi  = 0;
int  zu_jie_shu    = 0;
int  zu_xun_huan_ci  = 0;
u32  dong_zuo_zhou_qi_ms      = 0;

/** 启动和保存失败时从闪存重新加载，不把临时配置当作已落盘。 **/
static u8 du_diao_dian_qu(void)
{
    u8 i;
    u8 *cmd = diao_dian_xin_xi.kai_ji_ming_ling;

    FLASH_qing_cuo_wu();
    FLASH_du(s_dong_zuo_huan_cun, W25Q64_XIN_XI_DI_ZHI, sizeof(diao_dian_xin_xi));
    s_pei_zhi_wei_zhi = FLASH_you_cuo_wu();
    if (s_pei_zhi_wei_zhi) {
        return 0;
    }
    memcpy(&diao_dian_xin_xi, s_dong_zuo_huan_cun, sizeof(diao_dian_xin_xi));
    if (cmd[KAI_JI_MING_LING_SIZE] == JIAO_YAN_BIAO_ZHI &&
        memchr(cmd, 0, KAI_JI_MING_LING_SIZE) == NULL) {
        s_pei_zhi_wei_zhi = 1;
    }

    if (diao_dian_xin_xi.ban_ben != BAN_BEN_HAO) {
        diao_dian_xin_xi.ban_ben       = BAN_BEN_HAO;
        diao_dian_xin_xi.ji_lu_num = 0;
    }

    if (diao_dian_xin_xi.pian_cha_pwm[DUO_JI_NUM] != JIAO_YAN_BIAO_ZHI) {
        for (i = 0; i < DUO_JI_NUM; i++) {
            diao_dian_xin_xi.pian_cha_pwm[i] = 0;
        }
        diao_dian_xin_xi.pian_cha_pwm[DUO_JI_NUM] = JIAO_YAN_BIAO_ZHI;
    }

    return 1;
}

void dong_zuo_chu_shi(void)
{
    if (du_diao_dian_qu()) {
        she_zhi_duo_ji_pian_cha();
    }
}

/** 把每路舵机偏差带入当前位置（中位 = 1500 + 偏差） **/
void she_zhi_duo_ji_pian_cha(void)
{
    u8 i;
    for (i = 0; i < DUO_JI_NUM; i++) {
        duo_ji_zhuang_tai[i].mu_biao = (u16)(1500 + diao_dian_xin_xi.pian_cha_pwm[i]);
        duo_ji_zhuang_tai[i].dang_qian = (float)duo_ji_zhuang_tai[i].mu_biao;
        duo_ji_zhuang_tai[i].bu_jin = 0.0f;
    }
}

/**
  * @brief  执行开机动作组
  *         kai_ji_ming_ling 由上位机用 <$DGT:...!> 或 <G0000……> 写入
  **/
void she_zhi_kai_ji_dong_zuo(void)
{
    u8 *cmd = diao_dian_xin_xi.kai_ji_ming_ling;

    if (s_pei_zhi_wei_zhi || cmd[KAI_JI_MING_LING_SIZE] != JIAO_YAN_BIAO_ZHI) {
        return;
    }
    if (cmd[0] == '$') {
        jie_xi_ming_ling_zhen(cmd);
    } else if (cmd[0] == '{' || cmd[0] == '#') {
        /* 旧单组格式直接保存动作快照，按原帧的时间执行。 */
        jie_xi_dong_zuo_zhen(cmd);
    }
}

/** 主循环 **/
u8 jian_cha_duo_ji_dao_wei(void)
{
    u8 i;
    for (i = 0; i < DUO_JI_NUM; i++) {
        if (duo_ji_zhuang_tai[i].bu_jin != 0.0f) {
            return 0;
        }
    }
    return 1;
}

/** 动作组批量执行（非阻塞，按 dong_zuo_zhou_qi_ms 推进） **/
void xun_huan_dong_zuo(void)
{
    static u32 s_hao_miao_ji = 0;

    if (chuan_kou_dai_ting()) { return; }
    if (zu_zhi_xing_wan != 0) {
        dong_zuo_zhou_qi_ms = 10;
        return;
    }

    if (hao_miao() - s_hao_miao_ji <= dong_zuo_zhou_qi_ms) {
        return;
    }
    if ((zu_xun_huan_ci != 0) && (sheng_yu_ci_shu == 0)) {
        zu_zhi_xing_wan = 1;
        /* 动作组跑完：回包同时播给上位机和总线（AI 智控板靠它做闭环） */
        ming_ling_fa_zi_fu_chuan((u8 *)"@GroupDone!");
        return;
    }

    zhi_xing_yi_zu(dong_zuo_xu_hao);
    if (zu_zhi_xing_wan) {
        return;    /* 读取失败，队列已停止 */
    }
    s_hao_miao_ji = hao_miao();   /* 从总线发送和本地 PWM 目标设置完成后计时 */

    if (zu_qi_shi < zu_jie_shu) {
        if (dong_zuo_xu_hao == zu_jie_shu) {
            dong_zuo_xu_hao = zu_qi_shi;
            if (zu_xun_huan_ci != 0) {
                sheng_yu_ci_shu--;
            }
            return;
        }
        dong_zuo_xu_hao++;
    } else {
        if (dong_zuo_xu_hao == zu_jie_shu) {
            dong_zuo_xu_hao = zu_qi_shi;
            if (zu_xun_huan_ci != 0) {
                sheng_yu_ci_shu--;
            }
            return;
        }
        dong_zuo_xu_hao--;
    }
}

static u8 zu_hao_you_xiao(int hao)
{
    return hao >= 0 && hao < (int)DONG_ZUO_ZU_ZUI_DA;
}

/** 命令帧解析 **/
void jie_xi_ming_ling_zhen(u8 *cmd)
{
    int i, index, int1, int2, ci_shu;

    if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$CAP!")) {
        hui_fu_fa_zi_fu_chuan((u8 *)"@CAP:JIBOT-2!");
    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$DRS!")) {
        /** 状态回包只发回发起本请求的那一路串口 **/
        hui_fu_fa_zi_fu_chuan((u8 *)"module:Jibot1-32(HAL)\r\n");

        hui_fu_fa_zi_fu_chuan((u8 *)"bias:");
        for (i = 0; i < DUO_JI_NUM; i++) {
            sprintf((char *)ming_ling_huan_cun, "%d  ", diao_dian_xin_xi.pian_cha_pwm[i]);
            hui_fu_fa_zi_fu_chuan(ming_ling_huan_cun);
        }
        hui_fu_fa_zi_fu_chuan((u8 *)"\r\n");

        hui_fu_fa_zi_fu_chuan((u8 *)"preCmd:");
        if (s_pei_zhi_wei_zhi) {
            hui_fu_fa_zi_fu_chuan((u8 *)"UNKNOWN");
        } else if (diao_dian_xin_xi.kai_ji_ming_ling[KAI_JI_MING_LING_SIZE] == JIAO_YAN_BIAO_ZHI) {
            /* 总线端只报状态，不能把动作帧或执行指令作为查询结果转发。 */
            hui_fu_fa_zi_fu_chuan(chuan_kou_lai_yuan == 1 ?
                              diao_dian_xin_xi.kai_ji_ming_ling : (u8 *)"ENABLED");
        }
        hui_fu_fa_zi_fu_chuan((u8 *)"\r\n");

        /** 舵机电源（电池）电压：接 6V 电池应读到 6000~8400mV 左右 **/
        sprintf((char *)ming_ling_huan_cun, "battery:%umV\r\n",
                (unsigned int)dian_chi_mV());
        hui_fu_fa_zi_fu_chuan(ming_ling_huan_cun);

    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$PIN!")) {
        /**
         * 舵机引脚自检（不改动任何 Flash，也不产生 PWM 动作）：
         *   暂停 PWM 中断 → 每路先拉高读回、再拉低读回 →
         *   回 "@PIN:0=1/0 1=1/0 …!"，每项是"写1时读回 / 写0时读回"。
         *   正常引脚 = 1/0（能被拉高也能被拉低）；
         *   读回和写出去不一致 = 该路引脚被外部短路/损坏（板子侧问题）；
         *   全部正常 = MCU 输出级没问题 → 问题在舵机/线/供电那一侧。
         **/
        u8 gi;
        u8 gao[DUO_JI_NUM], di[DUO_JI_NUM];
        char buf[10];

        duo_ji_PWM_zan_ting();
        for (gi = 0; gi < DUO_JI_NUM; gi++) {
            duo_ji_IO_she_zhi(gi, 1);
            yan_shi_us(300);
            gao[gi] = duo_ji_IO_du_zhi(gi);
            duo_ji_IO_she_zhi(gi, 0);
            yan_shi_us(300);
            di[gi] = duo_ji_IO_du_zhi(gi);
        }
        duo_ji_PWM_ji_xu();

        sprintf((char *)ming_ling_huan_cun, "@PIN:");
        for (gi = 0; gi < DUO_JI_NUM; gi++) {
            sprintf(buf, " %u=%u/%u", (unsigned int)gi,
                    (unsigned int)gao[gi], (unsigned int)di[gi]);
            strcat((char *)ming_ling_huan_cun, buf);
        }
        strcat((char *)ming_ling_huan_cun, "!");
        hui_fu_fa_zi_fu_chuan(ming_ling_huan_cun);

    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$RESET!")) {
        /**
         * $RESET!：停住当前动作。
         * 与 $DST! 使用同一个软件停止入口：动作组、PWM、视觉、总线一起停。
        **/
        quan_ju_ting_zhi();
        hui_fu_fa_zi_fu_chuan((u8 *)"@RESET OK!");

    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$DST!")) {
        quan_ju_ting_zhi();
        hui_fu_fa_zi_fu_chuan((u8 *)"@STOP OK!");

    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$DST:")) {
        if (sscanf((char *)cmd, "$DST:%d!", &index)) {
            if (index >= 0 && index < DUO_JI_NUM) {
                duo_ji_zhuang_tai[index].bu_jin = 0.0f;
                duo_ji_zhuang_tai[index].mu_biao = (u16)duo_ji_zhuang_tai[index].dang_qian;
            }
            sprintf((char *)ming_ling_huan_cun, "#%03dPDST!\r\n", index);
            zong_xian_fa_zi_fu_chuan(ming_ling_huan_cun);
            memset(ming_ling_huan_cun, 0, sizeof(ming_ling_huan_cun));
        }

    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$RST!")) {
        ruan_fu_wei();

    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$PTG:")) {
        if (sscanf((char *)cmd, "$PTG:%d-%d!", &int1, &int2) == 2) {
            da_yin_dong_zuo_zu(int1, int2);
        }

    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$DEG:")) {
        /** 擦除一段动作组（见 shan_chu_dong_zuo_zu 注释） **/
        if (sscanf((char *)cmd, "$DEG:%d-%d!", &int1, &int2) == 2) {
            shan_chu_dong_zuo_zu(int1, int2);
        }

    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$DEA!")) {
        /** 擦除下位机动作组区 **/
        shan_chu_quan_bu_zu();

    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$DGS:")) {
        if (sscanf((char *)cmd, "$DGS:%d!", &int1) == 1 && zu_hao_you_xiao(int1)) {
            zu_zhi_xing_wan = 1;
            zhi_xing_yi_zu(int1);
        }

    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$DGT:")) {
        if (sscanf((char *)cmd, "$DGT:%d-%d,%d!", &int1, &int2, &ci_shu) == 3 &&
            zu_hao_you_xiao(int1) && zu_hao_you_xiao(int2) && ci_shu >= 0) {
            if (int1 == int2) {
                zu_zhi_xing_wan = 1;      /* 单组取代正在运行的旧队列 */
                zhi_xing_yi_zu(int1);
            } else {
                zu_qi_shi = int1;
                zu_jie_shu = int2;
                zu_xun_huan_ci = ci_shu;
                dong_zuo_xu_hao = int1;
                sheng_yu_ci_shu = ci_shu;
                dong_zuo_zhou_qi_ms = 0;
                zu_zhi_xing_wan = 0;
            }
        }

    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$DJR!")) {
        zong_xian_fa_zi_fu_chuan((u8 *)"#255P1500T2000!\r\n");
        for (i = 0; i < DUO_JI_NUM; i++) {
            duo_ji_zhuang_tai[i].mu_biao = (u16)(1500 + diao_dian_xin_xi.pian_cha_pwm[i]);
            duo_ji_zhuang_tai[i].shi_jian = 2000;
            duo_ji_zhuang_tai[i].bu_jin =
                ((float)duo_ji_zhuang_tai[i].mu_biao - duo_ji_zhuang_tai[i].dang_qian) / (2000.0f / 20.0f);
        }

    } else if (zi_fu_chuan_cha_zhao(cmd, (u8 *)"$GETA!")) {
        /* 心跳/在线探测：只回发起请求的串口 */
        hui_fu_fa_zi_fu_chuan((u8 *)"AAA");
    }
}

/** 短帧本地 PWM 补 300ms 防抖。调度器也要对每个轴分别换算后取最大值。 **/
static u16 pwm_shi_jian(u16 t)
{
    return (t < 500u) ? (u16)(t + 300u) : t;
}

/** 动作帧解析  #000P1500T1000!  或  {#000…!#001…!} **/
void jie_xi_dong_zuo_zhen(u8 *buf)
{
    u16 index, shi_jian;
    u16 i = 0, j, step = 0;
    float pwm;
    float aim_temp;
    u16 len = (u16)strlen((char *)buf);

    if (chuan_kou_dai_ting() || (s_pei_zhi_wei_zhi && len >= 13 &&
        buf[0] == '#' && memcmp(buf + 4, "PSCK", 4) == 0)) {
        return;
    }
    zong_xian_fa_zi_fu_chuan(buf);       /* 回显，方便上位机/总线同步 */
    if (chuan_kou_dai_ting()) { return; }

    /** 偏差调节： #000PSCK+001! **/
    if ((len >= 13) && (buf[0] == '#') && (buf[4] == 'P') && (buf[5] == 'S') &&
        (buf[6] == 'C') && (buf[7] == 'K') && (buf[12] == '!')) {
        index = (u16)((buf[1] - '0') * 100 + (buf[2] - '0') * 10 + (buf[3] - '0'));
        s_pian_cha = (buf[9] - '0') * 100 + (buf[10] - '0') * 10 + (buf[11] - '0');

        if ((s_pian_cha >= -500) && (s_pian_cha <= 500) && (index < DUO_JI_NUM)) {
            if (buf[8] == '-') {
                s_pian_cha = -s_pian_cha;
            }
            aim_temp = duo_ji_zhuang_tai[index].dang_qian - (float)(diao_dian_xin_xi.pian_cha_pwm[index] - s_pian_cha);
            diao_dian_xin_xi.pian_cha_pwm[index] = s_pian_cha;

            if (aim_temp > 2497.0f) {
                aim_temp = 2497.0f;
            } else if (aim_temp < 500.0f) {
                aim_temp = 500.0f;
            }
            duo_ji_zhuang_tai[index].mu_biao = (u16)aim_temp;
            duo_ji_zhuang_tai[index].bu_jin = (aim_temp - duo_ji_zhuang_tai[index].dang_qian) / 5.0f;
            bao_cun_diao_dian_qu();
        }
        return;
    }

    /** 停止： #000PDST! **/
    if ((len >= 9) && (buf[0] == '#') && (buf[4] == 'P') && (buf[5] == 'D') &&
        (buf[6] == 'S') && (buf[7] == 'T') && (buf[8] == '!')) {
        index = (u16)((buf[1] - '0') * 100 + (buf[2] - '0') * 10 + (buf[3] - '0'));
        if (index < DUO_JI_NUM) {
            duo_ji_zhuang_tai[index].bu_jin = 0.0f;
            duo_ji_zhuang_tai[index].mu_biao = (u16)duo_ji_zhuang_tai[index].dang_qian;
        }
        return;
    }

    /** 通用解析 **/
    step = 1;
    while (buf[i]) {
        if ((buf[i] == '#') && (step == 1)) {
            j     = i;
            index = 0;
            i++;
            while (buf[i] && (buf[i] != 'P')) {
                index = (u16)(index * 10 + (u8)(buf[i] - '0'));
                i++;
            }
            step = ((i - j - 1) == 3) ? 2 : 1;

        } else if ((buf[i] == 'P') && (step == 2)) {
            j   = i;
            pwm = 0.0f;
            i++;
            while (buf[i] && (buf[i] != 'T')) {
                pwm = pwm * 10.0f + (float)(buf[i] - '0');
                i++;
            }
            step = ((i - j - 1) == 4) ? 3 : 1;

        } else if ((buf[i] == 'T') && (step == 3)) {
            j    = i;
            shi_jian = 0;
            i++;
            while (buf[i] && (buf[i] != '!')) {
                shi_jian = (u16)(shi_jian * 10 + (u8)(buf[i] - '0'));
                i++;
            }

            shi_jian = pwm_shi_jian(shi_jian);

            step = 1;
            if ((i - j - 1) == 4) {
                if ((index < DUO_JI_NUM) && (pwm <= 2500.0f) && (pwm >= 500.0f) && (shi_jian <= 10000)) {
                    pwm += (float)diao_dian_xin_xi.pian_cha_pwm[index];
                    if (pwm > 2497.0f) {
                        pwm = 2497.0f;
                    }
                    if (pwm < 500.0f) {
                        pwm = 500.0f;
                    }

                    if (shi_jian < 20) {
                        duo_ji_zhuang_tai[index].mu_biao = (u16)pwm;
                        duo_ji_zhuang_tai[index].dang_qian = pwm;
                        duo_ji_zhuang_tai[index].bu_jin = 0.0f;
                    } else {
                        duo_ji_zhuang_tai[index].mu_biao = (u16)pwm;
                        duo_ji_zhuang_tai[index].shi_jian = shi_jian;
                        duo_ji_zhuang_tai[index].bu_jin =
                            (pwm - duo_ji_zhuang_tai[index].dang_qian) / ((float)shi_jian / 20.0f);
                    }
                }

                /** index == 255：所有舵机一起回中位（总线玩法） **/
                if (index == 255) {
                    u8 k;
                    for (k = 0; k < DUO_JI_NUM; k++) {
                        pwm = 1500.0f + (float)diao_dian_xin_xi.pian_cha_pwm[k];
                        duo_ji_zhuang_tai[k].mu_biao  = (u16)pwm;
                        duo_ji_zhuang_tai[k].shi_jian = shi_jian;
                        duo_ji_zhuang_tai[k].bu_jin =
                            (pwm - duo_ji_zhuang_tai[k].dang_qian) / ((float)shi_jian / 20.0f);
                    }
                }
            }
        } else {
            i++;
        }
    }
}

/** 保存帧 <G0000#000P1500T1000!……> **/
int qu_dong_zuo_zu_hao(u8 *str)
{
    int i, index = 0;
    if ((str[0] != '<' && str[0] != '{') || str[1] != 'G') {
        return -1;
    }
    for (i = 2; i < 6; i++) {
        if (str[i] < '0' || str[i] > '9') {
            return -1;
        }
        index = index * 10 + (str[i] - '0');
    }
    return str[6] == '#' ? index : -1;
}

/** 读取一槽。物理空槽和逻辑清零都用空串表示，失败则不使用任何内容。 **/
static u8 du_dong_zuo_zu(int hao)
{
    u8 *buf = s_dong_zuo_huan_cun;
    size_t len;
    if (!zu_hao_you_xiao(hao)) {
        return 0;
    }
    FLASH_qing_cuo_wu();
    FLASH_du(buf, (u32)hao * DONG_ZUO_ZU_SIZE, DONG_ZUO_ZU_SIZE);
    if (FLASH_you_cuo_wu()) {
        return 0;
    }
    if (buf[0] == 0 || buf[0] == 0xFF) {
        buf[0] = 0;
        return 1;
    }
    buf[DONG_ZUO_ZU_SIZE] = 0;
    len = strlen((char *)buf);
    return len < DONG_ZUO_ZU_SIZE && buf[0] == '{' && buf[len - 1] == '}' &&
           qu_dong_zuo_zu_hao(buf) == hao;
}

/** 保存用的起止组和次数只属于下次启动，不能改写当前播放队列。 **/
static u8 she_kai_ji_zu(u8 *str)
{
    int qi, zhi, ci;
    u8 *cmd = diao_dian_xin_xi.kai_ji_ming_ling;
    u8 *nei_rong = str + 1;
    size_t len = strlen((char *)str);

    if (sscanf((char *)str, "<$DGT:%d-%d,%d!", &qi, &zhi, &ci) != 3 ||
        !zu_hao_you_xiao(qi) || !zu_hao_you_xiao(zhi) || ci < 0 ||
        str[len - 2] != '!' || str[len - 1] != '>') {
        return 0;
    }
    len -= 2;          /* 去掉外层尖括号 */
    if (qi == zhi) {
        if (!du_dong_zuo_zu(qi)) {
            return 0;
        }
        nei_rong = s_dong_zuo_huan_cun;
        len = strlen((char *)nei_rong);
    }
    if (len == 0 || len >= KAI_JI_MING_LING_SIZE) {
        return 0;     /* 空槽或快照过长，不覆盖原配置 */
    }
    memset(cmd, 0, KAI_JI_MING_LING_SIZE);
    memcpy(cmd, nei_rong, len);
    cmd[KAI_JI_MING_LING_SIZE] = JIAO_YAN_BIAO_ZHI;
    return bao_cun_diao_dian_qu();
}

/** 保存动作组帧：<$DGT:...!> 设开机组，<G0000#...!> 存普通组 **/
void bao_cun_dong_zuo_zu(u8 *str)
{
    int action_index;
    u8 ok;

    if (str[1] == '$') {
        u8 qing_chu = (strcmp((char *)str, "<$!>") == 0);
        ok = !s_pei_zhi_wei_zhi || du_diao_dian_qu();
        if (qing_chu) {
            if (ok) {
                memset(diao_dian_xin_xi.kai_ji_ming_ling, 0, sizeof(diao_dian_xin_xi.kai_ji_ming_ling));
                ok = bao_cun_diao_dian_qu();
            }
            UART1_fa_zi_fu_chuan((u8 *)(ok ? "@CLEAR PRE_CMD OK!" : "@CLEAR PRE_CMD E!"));
        } else {
            ok = ok && she_kai_ji_zu(str);
            UART1_fa_zi_fu_chuan((u8 *)(ok ? "@SET PRE_CMD OK!" : "@SET PRE_CMD E!"));
        }
        return;
    }

    /** 保存普通动作组 **/
    action_index = qu_dong_zuo_zu_hao(str);
    if (!zu_hao_you_xiao(action_index) || strlen((char *)str) >= DONG_ZUO_ZU_SIZE) {
        UART1_fa_zi_fu_chuan((u8 *)"E");
        return;
    }

    /** 尖括号 → 大括号：以后从 Flash 取出来就能直接当多舵机帧执行 **/
    zi_fu_chuan_ti_huan(str, '<', '{');
    zi_fu_chuan_ti_huan(str, '>', '}');

    /* 用带"读-擦-改-写"的安全写，并读回逐字节校验；失败回 E，不假装成功 */
    {
        u16 chang = (u16)(strlen((char *)str) + 1);
        u32 dizhi = (u32)action_index * DONG_ZUO_ZU_SIZE;
        ok = FLASH_xie(str, dizhi, chang);
        if (ok) {
            FLASH_du(s_dong_zuo_huan_cun, dizhi, chang);
            if (FLASH_you_cuo_wu() || memcmp(s_dong_zuo_huan_cun, str, chang) != 0) {
                ok = 0;
            }
        }
    }
    UART1_fa_zi_fu_chuan((u8 *)(ok ? "A" : "E"));
}

/** 把 Flash 里第 start~end 组动作组读回并打到串口 **/
void da_yin_dong_zuo_zu(int start, int end)
{
    int i;

    /** 读回内容是动作帧（{G....}），绝不能发到舵机总线。
     *  从 USART3 请求时只回一条提示，真正的读回只能从 USART1 发起。 **/
    if (chuan_kou_lai_yuan != 1) {
        UART3_fa_zi_fu_chuan((u8 *)"@PTG:USART1_ONLY!\r\n");
        return;
    }

    if (start > end) {
        jiao_huan_int(&start, &end);
    }
    if (start < 0) {
        start = 0;
    }
    if (end >= (int)DONG_ZUO_ZU_ZUI_DA) {
        end = (int)DONG_ZUO_ZU_ZUI_DA - 1;
    }

    for (i = start; i <= end; i++) {
        if (chuan_kou_dai_ting() || !du_dong_zuo_zu(i)) {
            UART1_fa_zi_fu_chuan((u8 *)"@PTG E!\r\n");
            return;
        }
        IWDG_wei_gou();
        UART1_fa_zi_fu_chuan(s_dong_zuo_huan_cun);
        UART1_fa_zi_fu_chuan((u8 *)"\r\n");
    }
}

/**
 * 擦除一段动作组： $DEG:起-止!
 *
 * Flash 最小可擦单位是 4KB 扇区（= 16 个组槽），整扇区擦会误伤范围外的邻居，
 * 所以采用"往每组起始地址写一个 0x00"做逻辑清空 —— 该组内容长度变 0，
 * 执行时自然什么都不做，且不会动到相邻组。
 * Zide 上位机的【擦除动作组】按钮可直接使用这条指令。
 */
void shan_chu_dong_zuo_zu(int qi, int zhi)
{
    u8 ling = 0x00;
    u8 ok;
    int i;

    if (qi > zhi) {
        jiao_huan_int(&qi, &zhi);
    }
    if (qi < 0) {
        qi = 0;
    }
    if (zhi >= (int)DONG_ZUO_ZU_ZUI_DA) {
        zhi = (int)DONG_ZUO_ZU_ZUI_DA - 1;
    }

    ok = 1;
    for (i = qi; i <= zhi; i++) {
        if (chuan_kou_dai_ting() || !FLASH_xie(&ling, (u32)i * DONG_ZUO_ZU_SIZE, 1)) {
            ok = 0;
            break;
        }
        IWDG_wei_gou();
    }

    if (ok) {
        sprintf((char *)ming_ling_huan_cun, "@DEG:%d-%d OK!", qi, zhi);
    } else {
        sprintf((char *)ming_ling_huan_cun, "@DEG:%d-%d E!", qi, zhi);
    }
    UART1_fa_zi_fu_chuan(ming_ling_huan_cun);
}

/**
 * 擦除下位机动作组区： $DEA!
 *
 * 直接按扇区擦，只擦 G0000~G0255 覆盖的前 64KB（16 个扇区）——
 * 这是机械臂实际会用到的范围（随附动作组最大到 G0038），再往后擦要好几秒，没必要。
 * 掉电保存区在 0x7FF000，离得很远，不会受影响。
 */
void shan_chu_quan_bu_zu(void)
{
    u32 s;
    u32 shan_qu_shu = (256u * DONG_ZUO_ZU_SIZE) / W25Q64_SHAN_QU_SIZE;   /* = 16 */
    u8 ok = 1;

    FLASH_qing_cuo_wu();
    for (s = 0; s < shan_qu_shu; s++) {
        if (chuan_kou_dai_ting() || !FLASH_ca_shan_qu(s)) {
            ok = 0;
            break;
        }
        IWDG_wei_gou();
    }

    UART1_fa_zi_fu_chuan((u8 *)(ok ? "@DEA OK!" : "@DEA E!"));
}

/** 从动作组字符串里找出最大有效 PWM 时间（ms），作为组执行周期 **/
int qu_zui_da_shi_jian(u8 *str)
{
    int i = 0;
    int max_time = 0;
    int tmp_time;

    while (str[i]) {
        if (str[i] == 'T') {
            tmp_time = (str[i + 1] - '0') * 1000 + (str[i + 2] - '0') * 100 +
                       (str[i + 3] - '0') * 10 + (str[i + 4] - '0');
            tmp_time = pwm_shi_jian((u16)tmp_time);
            if (tmp_time > max_time) {
                max_time = tmp_time;
            }
            i += 4;
            continue;
        }
        i++;
    }
    return max_time;
}

/** 读出一组动作组并立即执行 **/
void zhi_xing_yi_zu(int group_num)
{
    if (!du_dong_zuo_zu(group_num) || !s_dong_zuo_huan_cun[0]) {
        quan_ju_ting_zhi();
        UART1_fa_zi_fu_chuan((u8 *)"@GroupError!");
        return;
    }
    dong_zuo_zhou_qi_ms = (u32)qu_zui_da_shi_jian(s_dong_zuo_huan_cun);
    jie_xi_dong_zuo_zhen(s_dong_zuo_huan_cun);
}

/** 掉电保存并读回校验。先保留旧扇区，写入失败时恢复持久状态。 **/
u8 bao_cun_diao_dian_qu(void)
{
    if (FLASH_an_quan_xie((u8 *)&diao_dian_xin_xi, W25Q64_XIN_XI_DI_ZHI,
                           sizeof(diao_dian_xin_xi))) {
        s_pei_zhi_wei_zhi = 0;
        return 1;
    }
    du_diao_dian_qu();
    return 0;
}

/** 舵机控制 **/
void she_zhi_duo_ji(int index, int pwm, int time_ms)
{
    if (chuan_kou_dai_ting() || index < 0 || index >= DUO_JI_NUM) {
        return;
    }
    if (pwm > PWM_AN_QUAN_SHANG_XIAN) {
        pwm = PWM_AN_QUAN_SHANG_XIAN;
    }
    if (pwm < PWM_ZUI_XIAO) {
        pwm = PWM_ZUI_XIAO;
    }

    duo_ji_zhuang_tai[index].mu_biao  = (u16)pwm;
    duo_ji_zhuang_tai[index].shi_jian = (u16)time_ms;
    if (time_ms < 20) {
        duo_ji_zhuang_tai[index].dang_qian = (float)pwm;
        duo_ji_zhuang_tai[index].bu_jin = 0.0f;
    } else {
        duo_ji_zhuang_tai[index].bu_jin =
            ((float)pwm - duo_ji_zhuang_tai[index].dang_qian) / ((float)time_ms / 20.0f);
    }

    sprintf((char *)ming_ling_huan_cun, "#%03dP%04dT%04d!\r\n", index, pwm, time_ms);
    zong_xian_fa_zi_fu_chuan(ming_ling_huan_cun);
}
