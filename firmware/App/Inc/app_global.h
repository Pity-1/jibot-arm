/**
  ******************************************************************************
  * @file    app_global.h
  * @brief   全局变量与通用小工具
  ******************************************************************************
  **/
#ifndef __APP_GLOBAL_H__
#define __APP_GLOBAL_H__

#include "app_types.h"

/** 全局变量（定义在 app_global.c） **/
extern duo_ji_t       duo_ji_zhuang_tai[DUO_JI_NUM];
extern u8            ming_ling_huan_cun[HUI_FU_HUAN_CUN_SIZE];

/**
 * 串口接收状态：**USART1 与 USART3 各用一套**。
 *
 * 两路串口若共用一个 uart_receive_buf + uart1_mode，实际接线里容易出问题：
 *   USART3 是"总线口"，上面挂着离线语音模块 / K210 / 蓝牙，
 *   其中 K210 上电就会吐二进制帧，PB11 不接东西时还是浮空输入（收噪声）。
 *   只要 USART3 来一个字节，它就会往 USART1 正在拼的帧里插一脚，
 *   轻则把下装帧 `<G0003#…>` 撕碎（固件回 'E'），重则把帧模式改掉。
 *   ——表现就是"上位机下装了但没反应""语音喊了不动"。
 * 所以这里拆成两套：chuan_kou_* 给 USART1，chuan_kou3_* 给 USART3。
 **/
extern u8            chuan_kou_jie_shou_huan_cun[CHUAN_KOU_HUAN_CUN_SIZE];
extern volatile u8            chuan_kou_zhen_dao;      /* 1 = 已收到一条完整帧，等待主循环处理 */
extern volatile u8            chuan_kou_zhen_mo_shi;   /* 0 空闲 1 $..!  2 #..!  3 {..}  4 <..>  5 K210 二进制帧 */

extern u8            chuan_kou3_jie_shou_huan_cun[CHUAN_KOU_HUAN_CUN_SIZE];
extern volatile u8            chuan_kou3_zhen_dao;     /* USART3 版，语义同上 */
extern volatile u8            chuan_kou3_zhen_mo_shi;
extern diao_dian_xin_xi_t diao_dian_xin_xi;
extern u8            AI_mo_shi;         /* 手柄智能模式开关（0=普通 1=智能预设） */
extern u8            zu_zhi_xing_wan;   /* 1 = 当前没有动作组在跑 */

/** 通用工具 **/
void     quan_ju_chu_shi(void);
u16      zi_fu_chuan_cha_zhao(unsigned char *str, unsigned char *str2); /* 返回 1-based 位置，0 = 未找到 */
void     zi_fu_chuan_ti_huan(u8 *str, u8 ch1, u8 ch2);
int      jue_dui_zhi_int(int v);
void     xuan_ze_pai_xu(int *a, int len);
void     jiao_huan_int(int *a, int *b);

#endif /* __APP_GLOBAL_H__ */
