/**
  ******************************************************************************
  * @file    app_usart.h
  * @brief   两路串口收发 + 帧解析状态机（HAL）
  *
  * 端口分配（与 ZL-KPZ51 控制板一致）：
  *   USART1 (PA9 / PA10)  —— 上位机 / 动作组下载口（Zide 图形化上位机）
  *   USART3 (PB10 / PB11) —— 统一总线口：总线舵机、蓝牙、LoRa
  *                          本工程额外把 **K210 视觉模块** 也接在这里
  *   USART2 未使用（PA2 被超声波 ECHO 占用，与 USART2_TX 冲突）
  *
  * 帧格式（与 Zide 上位机协议兼容）：
  *   $XXXX!     命令帧         → chuan_kou_zhen_mo_shi = 1
  *   #000P1500T1000!  单舵机帧 → chuan_kou_zhen_mo_shi = 2
  *   {……}       多舵机帧       → chuan_kou_zhen_mo_shi = 3
  *   <G0000……>  动作组保存帧   → chuan_kou_zhen_mo_shi = 4
  *   0xAA 0x55 …  K210 二进制帧 → chuan_kou_zhen_mo_shi = 5（仅 USART3，由 app_k210 解析）
  *
  * 实现方式：
  *   不使用 HAL_UART_Receive_IT 内部 RxState 状态机，而是在中断里直接读
  *   数据寄存器并喂帧状态机，避免 HAL_BUSY 丢字节。
  *   stm32f1xx_it.c 的 USART1_IRQHandler / USART3_IRQHandler 调用
  *   chuan_kou_zhong_duan_chu_li()。
  ******************************************************************************
  **/
#ifndef __APP_USART_H__
#define __APP_USART_H__

#include "app_types.h"

/** K210 视觉模块所接串口（3 = USART3） **/
#define K210_CHUAN_KOU_HAO    3

/** 当前命令来自哪一路串口：1 = USART1，3 = USART3 **/
extern u8 chuan_kou_lai_yuan;

/** 只回给发起本次请求的串口（诊断/读回等需要按来源回复时使用） **/
void hui_fu_fa_zi_fu_chuan(u8 *str);

/** 初始化 **/
void chuan_kou_chu_shi(void);                                  /* 启动两路串口接收中断 */

/**
  * @brief  串口中断统一入口
  *         由 stm32f1xx_it.c 的 USART1_IRQHandler / USART3_IRQHandler 调用
  **/
void chuan_kou_zhong_duan_chu_li(UART_HandleTypeDef *huart);

/* 两个串口各自记录停止请求。中断只置标志，主循环统一处理。 */
#define TING_DST   1u
#define TING_RESET 2u
#define TING_VSTOP 4u
u8 chuan_kou_dai_ting(void);
u8 chuan_kou_qu_ting(u8 *kou1, u8 *kou3);
void chuan_kou_jian_cha_id(void);

/** 接收使能 **/
void UART1_kai(void);
void UART1_guan(void);
void UART3_kai(void);
void UART3_guan(void);

/** 发送 **/
void UART1_fa_zi_jie(u8 data);
void UART1_fa_duo_zi_jie(u8 *Data, u16 size);
void UART1_fa_zi_fu_chuan(u8 *str);

void UART3_fa_zi_jie(u8 data);
void UART3_fa_duo_zi_jie(u8 *Data, u16 size);
void UART3_fa_zi_fu_chuan(u8 *str);

/** 总线口发送期间只过滤本口回显，USART1 继续收帧。 **/
void zong_xian_fa_zi_fu_chuan(u8 *str);
/** 仅用于允许两路同时收到的通知，如 @GroupDone!。 **/
void ming_ling_fa_zi_fu_chuan(u8 *str);

/** printf 重定向用的底层输出（可由 usart1 输出调试信息） **/
void chuan_kou_fa_zi_jie(char c);

#endif /* __APP_USART_H__ */
