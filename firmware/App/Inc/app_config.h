/**
  ******************************************************************************
  * @file    app_config.h
  * @brief   六轴机械臂 STM32Cube HAL 固件 —— 全局配置
  *
  * 底层初始化由 STM32CubeMX 生成，应用层基于 HAL 实现。
  *
  * 引脚分配与 ZL-KPZ51 控制板一致，串口指令与 Zide 上位机兼容。
  ******************************************************************************
  **/
#ifndef __APP_CONFIG_H__
#define __APP_CONFIG_H__

#include "main.h"

/** 版本与协议常量（与 Zide 上位机协议兼容） **/
#define GU_JIAN_BAN_BEN         "JibotHAL-20261221-r2"
#define BAN_BEN_HAO             20260928u             /* 存入 W25Q64 的版本号 */
#define DUO_JI_NUM              8                     /* 舵机通道数（0~5 为机械臂，5 为爪子） */
#define KAI_JI_MING_LING_SIZE   128                   /* 开机动作组命令最大长度 */
#define CHUAN_KOU_HUAN_CUN_SIZE 1024                  /* 串口接收缓冲 */
#define HUI_FU_HUAN_CUN_SIZE    1024                  /* 串口回复缓冲 */
#define DONG_ZUO_ZU_SIZE        0x100                 /* 单条动作组的 Flash 存储大小（256 字节） */
#define JIAO_YAN_BIAO_ZHI       0x38                  /* diao_dian_xin_xi 校验标志 */
#define PS2_AN_JIAN_NUM         16                    /* PS2 手柄按键数 */
#define PS2_HONG_DENG           0x73                  /* PS2 红灯模式 */
#define PS2_LV_DENG             0x41                  /* PS2 绿灯模式 */

/*==============================================================================
 * 舵机 PWM 时序（硬件层，勿随意修改）
 *   TIM2 时钟 = 72MHz/(71+1) = 1MHz → 1 个计数 = 1us
 *   每个通道占用 "高电平 + 低电平" 两个中断节拍，高+低 = 2500us
 *   共 8 个通道 → 整帧 20000us = 20ms = 50Hz，标准舵机频率
 *============================================================================*/
#define DUO_JI_SHI_XI_us       2500         /* 单通道时隙 */
#define DUO_JI_TONG_DAO_NUM    DUO_JI_NUM   /* 参与整帧的通道数 */
#define PWM_ZUI_XIAO           500
#define PWM_ZUI_DA             2500
#define PWM_AN_QUAN_SHANG_XIAN 2497         /* 内部限幅，留出死区 */
#define PIAN_CHA_SHANG_XIAN    500          /* 偏差可调范围 ±500us */

/** 功能开关 **/
#define KAI_QI_PS2        1   /* PS2 手柄。占用 PA12~PA15，其中 PA13/PA14 是
                                     SWDIO/SWCLK，启用后 SWD 调试口失效；
                                     程序下载请用 USART1 + FlyMcu（BOOT0=1）。 */
#define KAI_QI_ADC           1   /* 电池电压采集（PA5 / ADC1_IN5） */
#define KAI_QI_CHAO_SHENG_BO 1   /* 超声波/红外测距（S3 口：TRIG=PB0, ECHO=PA2） */
#define KAI_QI_SHI_JUE       1   /* K210 视觉 + 自动夹取 */
#define KAI_QI_IWDG          1   /* 独立看门狗，约 3s */

/** S3 传感器口工作模式 **/
#define S3_MO_SHI_CHAO_SHENG_BO 0   /* PB0 作 TRIG 输出，PA2 作 ECHO 输入（超声波） */
#define S3_MO_SHI_SHU_ZI        1   /* PB0 作数字量输入（红外/颜色模块"检出"脚） */

/** 视觉测距来源 **/
#define CE_JU_YUAN_DAN_MU       0   /* K210 单目像素测距：d = f_px * 物宽 / 像素宽 */
#define CE_JU_YUAN_CHUAN_GAN_QI 1   /* 超声波/红外测距模块 */

/*==============================================================================
 * 总线口（USART3 / PB10-PB11）归属
 *
 * 这条口上"谁说话主控就听谁的"，主控本身不做唤醒、不做识别 ——
 * 唤醒与识别都在外挂模块内部完成，模块识别到词之后直接往这条口吐 $ 指令。
 *
 *   0 = 离线语音模块：模块自己听唤醒词，听到就发 $QC! / $ZC! …
 *       （离线语音模块模式。★ 该模块已被移除，本档仅作历史记录保留）
 *
 *   1 = 小智 AI 智控板（ESP32-S3）：唤醒识别全在 ESP32 侧做，
 *       识别结果由 ESP32 通过 UART 下发 $ 指令给主控。
 *       ★ K210 视觉模块若仍挂在这条口上，也会收到 ESP32 发来的 $ 指令，
 *         需要拆掉或改接（当前已拆）。
 *
 * ★ 现况（2026-09-30）：**离线语音能力已并入 ESP32-S3，总线主人固定为小智 AI 智控板**。
 *   原来那个外挂"离线语音模块"已经移除，总线上不再有第二个会主动吐 $ 指令的设备，
 *   所以**不再需要**"给它断电 / 拔掉它的 TX"这类临时办法。
 *   离线唤醒（WakeNet9「你好小智」）与离线命令词（MultiNet，105 条）都在 ESP32 上跑，
 *   命中后仍由 ESP32 经这条口下发 $ 指令，主控侧协议零改动。
 *
 * 无论选哪档，主控固件的行为完全一样（都是收 ASCII 帧 → 解析执行），
 * 这个宏只用于把"当前谁是总线主人"记录清楚，避免接线时搞混。
 *============================================================================*/
#define ZONG_XIAN_ZHU_REN_LI_XIAN_YU_YIN 0   /* 离线语音模块当总线主人 */
#define ZONG_XIAN_ZHU_REN_XIAO_ZHI       1   /* 小智 AI 智控板当总线主人 */

#define ZONG_XIAN_ZHU_REN   ZONG_XIAN_ZHU_REN_XIAO_ZHI

#endif /* __APP_CONFIG_H__ */
