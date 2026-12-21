/**
  ******************************************************************************
  * @file    app_global.c
  * @brief   全局变量定义与通用小工具实现
  ******************************************************************************
  **/
#include "app_global.h"
#include <string.h>

duo_ji_t       duo_ji_zhuang_tai[DUO_JI_NUM];
u8            ming_ling_huan_cun[HUI_FU_HUAN_CUN_SIZE];

/* USART1（上位机口）接收状态 */
u8            chuan_kou_jie_shou_huan_cun[CHUAN_KOU_HUAN_CUN_SIZE];
volatile u8            chuan_kou_zhen_dao = 0;
volatile u8            chuan_kou_zhen_mo_shi   = 0;

/* USART3（总线口：语音模块 / K210 / 蓝牙）接收状态，与 USART1 完全隔离 */
u8            chuan_kou3_jie_shou_huan_cun[CHUAN_KOU_HUAN_CUN_SIZE];
volatile u8            chuan_kou3_zhen_dao   = 0;
volatile u8            chuan_kou3_zhen_mo_shi = 0;
diao_dian_xin_xi_t diao_dian_xin_xi;
u8            AI_mo_shi       = 255;
u8            zu_zhi_xing_wan   = 1;

/** 全局变量初始化：清空掉电保存区并把 8 路舵机置中位 **/
void quan_ju_chu_shi(void)
{
    u8 i;
    memset(&diao_dian_xin_xi, 0, sizeof(diao_dian_xin_xi));
    for (i = 0; i < DUO_JI_NUM; i++) {
        duo_ji_zhuang_tai[i].you_xiao = 1;
        duo_ji_zhuang_tai[i].mu_biao   = 1500;
        duo_ji_zhuang_tai[i].dang_qian   = 1500;
        duo_ji_zhuang_tai[i].shi_jian  = 1000;
        duo_ji_zhuang_tai[i].bu_jin   = 0;
    }
}

/**
  * @brief  在 str 中查找子串 str2
  * @retval 返回子串首字符在 str 中的 1-based 下标；找不到返回 0
  **/
u16 zi_fu_chuan_cha_zhao(unsigned char *str, unsigned char *str2)
{
    unsigned char *p  = str;
    unsigned char *q  = str2;

    if (str == NULL || str2 == NULL || *str2 == '\0') {
        return 0;
    }
    while (*p) {
        if (*p == *q) {
            unsigned char *pp = p;
            unsigned char *qq = q;
            while (*qq && *pp && (*pp == *qq)) {
                pp++;
                qq++;
            }
            if (*qq == '\0') {
                return (u16)(p - str) + 1u;
            }
        }
        p++;
    }
    return 0;
}

/** 把字符串里所有 ch1 原地替换成 ch2 **/
void zi_fu_chuan_ti_huan(u8 *str, u8 ch1, u8 ch2)
{
    while (*str) {
        if (*str == ch1) {
            *str = ch2;
        }
        str++;
    }
}

/** 取整型绝对值 **/
int jue_dui_zhi_int(int v)
{
    return (v > 0) ? v : (-v);
}

/** 选择排序（升序），供超声波多次采样取中位数 **/
void xuan_ze_pai_xu(int *a, int len)
{
    int i, j, mi, t;
    for (i = 0; i < len - 1; i++) {
        mi = i;
        for (j = i + 1; j < len; j++) {
            if (a[mi] > a[j]) {
                mi = j;
            }
        }
        if (mi != i) {
            t = a[mi];
            a[mi] = a[i];
            a[i] = t;
        }
    }
}

/** 交换两个 int 的值 **/
void jiao_huan_int(int *a, int *b)
{
    int t = *a;
    *a = *b;
    *b = t;
}
