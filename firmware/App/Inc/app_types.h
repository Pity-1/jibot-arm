/**
  ******************************************************************************
  * @file    app_types.h
  * @brief   应用层公共类型
  ******************************************************************************
  **/
#ifndef __APP_TYPES_H__
#define __APP_TYPES_H__

#include "app_config.h"

typedef uint8_t  u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int8_t   s8;
typedef int16_t  s16;
typedef int32_t  s32;

#define U8  unsigned char
#define U16 unsigned short
#define U32 unsigned int
#define S32 int
#define S16 short int
#define S8  char

/**
  * @brief 单路舵机运行状态
  **/
typedef struct {
    u8      you_xiao;    /* 预留：该通道是否有效 */
    u16     mu_biao;     /* 目标 PWM（us） */
    u16     shi_jian;    /* 到位时间（ms） */
    float   dang_qian;   /* 当前 PWM（us），由 TIM2 中断按 bu_jin 递增 */
    float   bu_jin;      /* 每 20ms 的增量（us/帧），0 表示停止 */
} duo_ji_t;

/**
  * @brief 掉电保存区（存放在 W25Q64）
  **/
typedef struct {
    u32 ban_ben;
    u32 ji_lu_num;
    u8  kai_ji_ming_ling[KAI_JI_MING_LING_SIZE + 1];   /* 开机动作组命令 */
    int pian_cha_pwm[DUO_JI_NUM + 1];                  /* 每路舵机机械偏差；[DUO_JI_NUM] 为校验标志 */
    u8  yan_se_ji_zhun_biao;
    int hong_ji_zhun;
    int lv_ji_zhun;
    int lan_ji_zhun;
} diao_dian_xin_xi_t;

/**
  * @brief 逆运动学中间量
  **/
typedef struct {
    float bi_chang_L0, bi_chang_L1, bi_chang_L2, bi_chang_L3;   /* 各连杆长度（单位 0.1mm，内部放大 10 倍） */
    float duo_ji_jiao[6];                                       /* 0~3 号舵机角度 */
    float duo_ji_xing_cheng[6];
    float duo_ji_pwm[6];          /* 0~3 号舵机 PWM */
} ni_yun_dong_t;

/**
  * @brief K210 视觉上报的目标信息
  **/
typedef struct {
    u8      lei_bie;                    /* 类别：0 = 无目标，1..N = 类别编号 */
    u16     zhong_xin_x, zhong_xin_y;   /* 目标包围框中心（像素） */
    u16     kuan, gao;                  /* 目标包围框宽高（像素） */
    u32     shi_ke_ms;                  /* 最近一次收到目标的时刻（hao_miao） */
    u8      you_xiao;                   /* 1 = 数据有效 */
} K210_mu_biao_t;

#endif /* __APP_TYPES_H__ */
