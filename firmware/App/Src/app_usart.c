/**
  ******************************************************************************
  * @file    app_usart.c
  * @brief   两路串口收发 + 帧解析状态机（HAL）
  ******************************************************************************
  **/
#include "app_usart.h"
#include "app_global.h"
#include "app_k210.h"
#include "app_delay.h"
#include <string.h>

extern UART_HandleTypeDef huart1;
extern UART_HandleTypeDef huart3;

/** 串口接收使能标志 **/
static u8 s_UART1_jie_shou_kai = 1;
static u8 s_UART3_jie_shou_kai = 1;

/** 每路串口各自维护一个写入下标 **/
static u16 s_UART1_xia_biao = 0;
static volatile u16 s_UART3_xia_biao = 0;
static volatile u8 s_zong_xian_fa_song;
static volatile u32 s_zong_xian_shou_ms;
static u8 s_cha_id[5];
static u32 s_cha_id_ms;

/* 普通缓冲中可能已有一帧等主循环取走，停止命令仍须能到达。 */
typedef struct {
    u8 cmd[7];
    u8 len;
    volatile u8 dai_ting;
} ting_zhi_t;
static ting_zhi_t s_ting1, s_ting3;

static void jie_shou_ting_zhi(ting_zhi_t *t, u8 ch)
{
    if (ch == '$') {
        t->len = 0;
    } else if (t->len == 0) {
        return;
    }
    t->cmd[t->len++] = ch;
    if (ch == '!') {
        if (t->len == 5 && memcmp(t->cmd, "$DST!", 5) == 0) {
            t->dai_ting |= TING_DST;
        } else if (t->len == 7 && memcmp(t->cmd, "$RESET!", 7) == 0) {
            t->dai_ting |= TING_RESET;
        } else if (t->len == 7 && memcmp(t->cmd, "$VSTOP!", 7) == 0) {
            t->dai_ting |= TING_VSTOP;
        }
        t->len = 0;
    } else if (t->len == sizeof(t->cmd)) {
        t->len = 0;
    }
}

u8 chuan_kou_dai_ting(void)
{
    return s_ting1.dai_ting | s_ting3.dai_ting;
}

u8 chuan_kou_qu_ting(u8 *kou1, u8 *kou3)
{
    if (!chuan_kou_dai_ting()) {
        return 0;
    }
    /* 只在取标志、撤销旧帧的几次赋值期间暂停 RXNE，不在这里发送。 */
    UART1_guan();
    UART3_guan();
    *kou1 = s_ting1.dai_ting;
    *kou3 = s_ting3.dai_ting;
    s_ting1.dai_ting = s_ting3.dai_ting = 0;
    chuan_kou_zhen_dao = chuan_kou3_zhen_dao = 0;
    chuan_kou_zhen_mo_shi = chuan_kou3_zhen_mo_shi = 0;
    s_UART1_xia_biao = s_UART3_xia_biao = 0;
    s_cha_id[0] = 0;
    UART1_kai();
    UART3_kai();
    return 1;
}

/* 部分舵机只回 #nnnP，无结束符。只在查询对应 ID 后接收这种短回复。 */
void chuan_kou_jian_cha_id(void)
{
    u32 now = hao_miao();
    if (!s_cha_id[0] || chuan_kou3_zhen_mo_shi != 2 || s_UART3_xia_biao != 5 ||
        now - s_zong_xian_shou_ms < 5u) {
        return;
    }
    UART3_guan();
    if (s_UART3_xia_biao == 5 && !chuan_kou3_zhen_dao &&
        memcmp(chuan_kou3_jie_shou_huan_cun, s_cha_id, 5) == 0) {
        if (s_zong_xian_shou_ms - s_cha_id_ms <= 500u) {
            chuan_kou3_jie_shou_huan_cun[5] = 0;
            chuan_kou3_zhen_dao = 1;
        } else {
            chuan_kou3_zhen_mo_shi = 0;
            s_UART3_xia_biao = 0;
        }
        s_cha_id[0] = 0;
    }
    UART3_kai();
}

/** 当前处理的命令来自哪一路串口（由 xun_huan_chuan_kou() 设置） **/
u8 chuan_kou_lai_yuan = 1;

/** 初始化 **/
void chuan_kou_chu_shi(void)
{
    UART1_kai();
    UART3_kai();
}

/** 使能 USART1 接收中断 **/
void UART1_kai(void)
{
    s_UART1_jie_shou_kai = 1;
    __HAL_UART_ENABLE_IT(&huart1, UART_IT_RXNE);
}

/** 关闭 USART1 接收中断 **/
void UART1_guan(void)
{
    s_UART1_jie_shou_kai = 0;
    __HAL_UART_DISABLE_IT(&huart1, UART_IT_RXNE);
}

/** 使能 USART3 接收中断 **/
void UART3_kai(void)
{
    s_UART3_jie_shou_kai = 1;
    __HAL_UART_ENABLE_IT(&huart3, UART_IT_RXNE);
}

/** 关闭 USART3 接收中断 **/
void UART3_guan(void)
{
    s_UART3_jie_shou_kai = 0;
    __HAL_UART_DISABLE_IT(&huart3, UART_IT_RXNE);
}

/*==============================================================================
 * 帧解析状态机（USART1 / USART3 各调用各的缓冲，互不干扰）
 *   帧解析逻辑：
 *     '<' 无条件重新开一帧（保存动作组帧）
 *     mode==0 时通过首字符决定模式，并把该字符作为帧首字节存入
 *     收满结束符（> / ! / }）后置"到帧"标志，交给主循环 xun_huan_chuan_kou()
 *
 *   buf / pmo（帧模式）/ pdao（到帧标志）全部由调用方给，所以两路天然隔离。
 *============================================================================*/
static void zhen_jie_xi_zhuang_tai_ji(u8 ch, volatile u16 *pidx, u8 *buf, volatile u8 *pmo, volatile u8 *pdao)
{
    u16 idx = *pidx;

    if (ch == '<') {
        *pmo = 4;
        idx  = 0;
    } else if (*pmo == 0) {
        if (ch == '$') {
            *pmo = 1;
        } else if (ch == '#') {
            *pmo = 2;
        } else if (ch == '{') {
            *pmo = 3;
        } else if (ch == '<') {
            *pmo = 4;
        }
        idx = 0;
    }

    buf[idx++] = ch;

    if (((*pmo == 4) && (ch == '>')) ||
        ((*pmo == 1) && (ch == '!')) ||
        ((*pmo == 2) && (ch == '!')) ||
        ((*pmo == 3) && (ch == '}'))) {
        if (idx < CHUAN_KOU_HUAN_CUN_SIZE) {
            buf[idx] = '\0';
        } else {
            buf[CHUAN_KOU_HUAN_CUN_SIZE - 1] = '\0';
        }
        *pdao = 1;
    }

    if (idx >= CHUAN_KOU_HUAN_CUN_SIZE) {
        idx = 0;
    }
    *pidx = idx;
}

/** 中断统一入口 **/
void chuan_kou_zhong_duan_chu_li(UART_HandleTypeDef *huart)
{
    u32 sr = huart->Instance->SR;
    u8  ch;

    if (sr & (USART_SR_RXNE | USART_SR_ORE)) {
        ch = (u8)(huart->Instance->DR & 0x00FFu);   /* 读 DR 同时清 RXNE / ORE */

        if (huart->Instance == USART3) {
            /** K210 二进制帧优先消费：不是 K210 数据才走 ASCII 帧解析 **/
            if (K210_song_zi_jie(ch)) {
                return;
            }
            jie_shou_ting_zhi(&s_ting3, ch);
            if (!s_UART3_jie_shou_kai || s_zong_xian_fa_song || chuan_kou3_zhen_dao || chuan_kou_dai_ting()) {
                return;
            }
            s_zong_xian_shou_ms = hao_miao();
            zhen_jie_xi_zhuang_tai_ji(ch, &s_UART3_xia_biao,
                                      chuan_kou3_jie_shou_huan_cun,
                                      &chuan_kou3_zhen_mo_shi,
                                      &chuan_kou3_zhen_dao);
        } else if (huart->Instance == USART1) {
            jie_shou_ting_zhi(&s_ting1, ch);
            if (!s_UART1_jie_shou_kai || chuan_kou_zhen_dao || chuan_kou_dai_ting()) {
                return;
            }
            zhen_jie_xi_zhuang_tai_ji(ch, &s_UART1_xia_biao,
                                      chuan_kou_jie_shou_huan_cun,
                                      &chuan_kou_zhen_mo_shi,
                                      &chuan_kou_zhen_dao);
        }
        return;
    }

    /** 帧错误 / 噪声 / 校验错：读 DR 清标志，丢弃该字节 **/
    if (sr & (USART_SR_FE | USART_SR_NE | USART_SR_PE)) {
        (void)huart->Instance->DR;
    }
}

/** 发送 **/
void UART1_fa_zi_jie(u8 data)
{
    HAL_UART_Transmit(&huart1, &data, 1, 100);
}

/** USART1 发多字节 **/
void UART1_fa_duo_zi_jie(u8 *Data, u16 size)
{
    if (size) {
        HAL_UART_Transmit(&huart1, Data, size, 100);
    }
}

/** USART1 发字符串 **/
void UART1_fa_zi_fu_chuan(u8 *str)
{
    u16 len = (u16)strlen((char *)str);
    if (len) {
        HAL_UART_Transmit(&huart1, str, len, 100);
    }
}

/** USART3 发单字节（阻塞，超时 100ms） **/
void UART3_fa_zi_jie(u8 data)
{
    HAL_UART_Transmit(&huart3, &data, 1, 100);
}

/** USART3 发多字节 **/
void UART3_fa_duo_zi_jie(u8 *Data, u16 size)
{
    if (size) {
        HAL_UART_Transmit(&huart3, Data, size, 100);
    }
}

/** USART3 发字符串 **/
void UART3_fa_zi_fu_chuan(u8 *str)
{
    u16 len = (u16)strlen((char *)str);
    if (len) {
        HAL_UART_Transmit(&huart3, str, len, 100);
    }
}

/** 只回给发起本次请求的串口 **/
void hui_fu_fa_zi_fu_chuan(u8 *str)
{
    if (chuan_kou_lai_yuan == 3) {
        UART3_fa_zi_fu_chuan(str);
    } else {
        UART1_fa_zi_fu_chuan(str);
    }
}

/** 只有 USART3 可能收到总线回显，普通发送不能占用任一接收缓冲。 **/
void zong_xian_fa_zi_fu_chuan(u8 *str)
{
    if (str[0] == '#' && strlen((char *)str) == 8 && memcmp(str + 4, "PID!", 4) == 0) {
        memcpy(s_cha_id, str, 5);
        s_cha_id_ms = hao_miao();
    }
    s_zong_xian_fa_song = 1;
    UART3_fa_zi_fu_chuan(str);
    s_zong_xian_fa_song = 0;
    UART1_fa_zi_fu_chuan(str);
}

void ming_ling_fa_zi_fu_chuan(u8 *str)
{
    zong_xian_fa_zi_fu_chuan(str);
}

/** 单字节输出到底层串口（printf 重定向 / 调试用） **/
void chuan_kou_fa_zi_jie(char c)
{
    u8 d = (u8)c;
    HAL_UART_Transmit(&huart1, &d, 1, 100);
}
