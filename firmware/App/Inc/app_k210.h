/**
  ******************************************************************************
  * @file    app_k210.h
  * @brief   K210 视觉模块串口通信协议与解析（HAL 版）
  *
  * ---------------- 通信链路 ----------------
  *   K210 (MaixPy)  --UART-->  STM32 USART3 (PB11 = RX)
  *   STM32 (PB10 = TX) --> K210 RX（可选，用于下发模式切换命令）
  *   波特率 115200 8N1
  *
  * ---------------- 二进制帧格式（12 字节，定长） ----------------
  *   Byte0  Byte1  Byte2  Byte3  Byte4  Byte5  Byte6  Byte7  Byte8  Byte9  Byte10 Byte11
  *   0xAA   0x55   CLS    CXH    CXL    CYH    CYL    WH     WL     HH     HL     CHK
  *
  *   CLS  ：识别到的类别（1..N，0 表示本帧无目标）
  *   CX   ：目标包围框中心 X（像素，0..319，高字节在前）
  *   CY   ：目标包围框中心 Y（像素，0..239）
  *   W    ：包围框宽度（像素）
  *   H    ：包围框高度（像素）
  *   CHK  ：Byte2..Byte10 逐字节异或
  *
  *   帧头 0xAA 0x55 不会与 ASCII 指令帧（$ # { <）冲突，因此可以和
  *   总线舵机指令共用一路串口。
  *
  * ---------------- 与 MaixPy 端对应 ----------------
  *   见 03-K210-MaixPy/k210_vision.py，其中的 zu_zhen() 与本文件完全一致。
  ******************************************************************************
  **/
#ifndef __APP_K210_H__
#define __APP_K210_H__

#include "app_types.h"

/** 协议常量 **/
#define K210_ZHEN_TOU0  0xAAu
#define K210_ZHEN_TOU1  0x55u
#define K210_ZHEN_CHANG 12u
#define K210_LEI_BIE_WU 0u

/** STM32 → K210 单字节命令 **/
#define K210_MING_LING_YUN_XING        0x01u   /* 开始识别 */
#define K210_MING_LING_TING            0x02u   /* 暂停识别（省电） */
#define K210_MING_LING_SHE_YAN_SE      0x10u   /* 切换到颜色/色块识别 */
#define K210_MING_LING_SHE_ER_WEI_MA   0x11u   /* 切换到二维码识别 */
#define K210_MING_LING_CHONG_JIAO_ZHUN 0x20u   /* 重新标定焦距 */

/*==============================================================================
 * 单目测距参数（d = FOCAL_PX * 实际宽度 / 像素宽度）
 *   —— 用 02-标定工具 或 app_vision 的标定命令测出 FOCAL_PX 后填这里
 *============================================================================*/
#define K210_JIAO_JU_PX_MO_REN 280.0f   /* 焦距（像素），320x240 下典型值 */
#define K210_WU_KUAN_MM        40.0f    /* 目标（物块）实际宽度 mm */
#define K210_JU_LI_ZUI_XIAO_MM 60       /* 有效测距下限 mm */
#define K210_JU_LI_ZUI_DA_MM   600      /* 有效测距上限 mm */

/** 目标数据有效期：超过该毫秒数认为目标丢失 **/
#define K210_MU_BIAO_CHAO_SHI_MS  400u

/** 帧内相邻字节的最大间隔：超过就认为这一帧断了，复位解析状态机 **/
#define K210_ZI_JIE_JIAN_CHAO_SHI_MS  50u

/** K210 中心像素坐标（320x240），用于把像素偏差折算成舵机补偿 **/
#define K210_TU_KUAN        320u
#define K210_TU_GAO         240u
#define K210_TU_ZHONG_XIN_X (K210_TU_KUAN / 2u)
#define K210_TU_ZHONG_XIN_Y (K210_TU_GAO / 2u)

/** 解析与应用接口 **/

/**
  * @brief  送入一个串口字节，尝试解析 K210 帧
  * @retval 1 = 该字节属于 K210 帧（已被消费，不要再交给 ASCII 帧解析）
  *         0 = 与 K210 无关，请继续走 ASCII 帧解析
  **/
u8   K210_song_zi_jie(u8 ch);

void K210_chu_shi(void);

/**
  * @brief  主循环轮询：超时未收到目标则把目标标记为失效
  **/
void K210_lun_xun(void);

/** 目标信息访问 **/
const K210_mu_biao_t *K210_mu_biao_zhi_zhen(void);
u8   K210_you_mu_biao(void);   /* 1 = 当前有有效目标 */
u8   K210_zai_xian(void);      /* 1 = 最近 1.5s 内收到过任何帧 */

/**
  * @brief  单目像素测距
  * @param  pixel_w  目标包围框宽度（像素）
  * @retval 距离 mm；无法测距返回 -1
  **/
int  K210_ce_ju_mm(u16 pixel_w);

/**
  * @brief  用给定的目标宽度标定焦距
  *         （把物块放在 known_dist_mm 处，输入其像素宽 pixel_w 即可）
  **/
void K210_jiao_zhun(float pixel_w, float known_dist_mm);
float K210_jiao_ju_px(void);

/** 下发命令给 K210 **/
void K210_fa_zi_jie(u8 cmd);
void K210_fa_zi_fu_chuan(const char *s);   /* 调试/透传用 */

/** 统计：收到过多少帧、多少帧校验错误（用于排查接线） **/
u16  K210_zhen_shu(void);
u16  K210_cuo_wu_shu(void);

#endif /* __APP_K210_H__ */
