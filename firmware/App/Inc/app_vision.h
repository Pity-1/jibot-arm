/**
  ******************************************************************************
  * @file    app_vision.h
  * @brief   K210 视觉 + 测距 自动夹取状态机（HAL）
  *
  * ---------------- 功能 ----------------
  *   功能：
  *     · 测距来源可在运行时切换：
  *         CE_JU_YUAN_CHUAN_GAN_QI —— 超声波/红外模块（app_sensor）
  *         CE_JU_YUAN_DAN_MU   —— K210 单目像素测距（物块像素宽 → 距离）
  *     · 增加 K210 目标"对准"环节：用目标包围框中心与画面中心的像素偏差
  *       微调 0 号舵机（底座旋转），把物块摆到爪子正前方再前伸，
  *       解决纯测距方案"只知道多远、不知道偏左偏右"的问题。
  *
  * ---------------- 状态机 ----------------
  *   IDLE   等待：采集距离 → 连续 N 次稳定且落在可抓区间 → 启动
  *   OPEN   张开爪子
  *   ALIGN  （仅 K210 模式）按像素偏差对准，丢失目标或超时即停止
  *   APPROACH  把距离折算成逆运动学 y 坐标，K210 模式保持已对准的底座方向
  *   CLOSE  合上爪子
  *   LIFT   抬起
  *   PLACE  执行放置动作组（默认 $DGT:22-26,1! 左放）
  *   FINISH 等动作组跑完，回到 IDLE
  *
  * ---------------- 可调参数 ----------------
  *   全部集中在下面的宏里，按实机标定即可。
  ******************************************************************************
  **/
#ifndef __APP_VISION_H__
#define __APP_VISION_H__

#include "app_types.h"

/** 抓手 **/
#define SHI_JUE_JIA_ZHAO_ID  5
#define SHI_JUE_ZHUA_KAI_PWM 1200
#define SHI_JUE_ZHUA_HE_PWM  1700
#define SHI_JUE_ZHUA_DONG_MS 500

/*==============================================================================
 * 距离 → 逆运动学 y 坐标
 *   y_mm = d_cm * 10 + 补偿
 *============================================================================*/
#define SHI_JUE_Z_MM          15     /* 抓取高度（mm） */
#define SHI_JUE_Y_JI_MM       120    /* 固定补偿 +120mm */
#define SHI_JUE_Y_ZUI_XIAO_MM 120
#define SHI_JUE_Y_ZUI_DA_MM   330
#define SHI_JUE_YI_DONG_MS    1500

/** 可抓距离窗口（cm）：5 ~ 20 **/
#define SHI_JUE_JU_LI_ZUI_XIAO_cm 5
#define SHI_JUE_JU_LI_ZUI_DA_cm   20

/** 稳定性判定：每 SHI_JUE_CAI_YANG_MS 采一次，连续 SHI_JUE_WEN_DING_CI_SHU 次差值 < 2cm 才动手 **/
#define SHI_JUE_CAI_YANG_MS           50
#define SHI_JUE_WEN_DING_CI_SHU       20
#define SHI_JUE_WEN_DING_CHA_cm       2
#define SHI_JUE_SHANG_DIAN_YAN_SHI_MS 3000   /* 上电 3s 内不动作，等系统稳住 */

/*==============================================================================
 * K210 对准
 *   像素偏差 → 舵机 0 的 PWM 增量
 *   kp 单位 us/px：320px / 约 60° FOV → 0.1875°/px → 2.78us/px
 *   符号按摄像头安装方向确定，装反了就改 SHI_JUE_DUI_ZHUN_FANG_XIANG
 *============================================================================*/
#define SHI_JUE_DUI_ZHUN_KP          2.5f
#define SHI_JUE_DUI_ZHUN_FANG_XIANG  (-1.0f)
#define SHI_JUE_DUI_ZHUN_RONG_CHA_px 25        /* |zhong_xin_x-160| 小于该值认为已对准 */
#define SHI_JUE_DUI_ZHUN_BU_CHANG_MS 80
#define SHI_JUE_DUI_ZHUN_CHAO_SHI_MS 3000      /* 对准超时，取消夹取 */

/** 对准时只调 0 号舵机，且限制单次增量，避免猛甩 **/
#define SHI_JUE_DUI_ZHUN_ZUI_DA_BU    120

/** 动作组 **/
#define SHI_JUE_TAI_QI_MING_LING   "#001P2200T2000!#002P2150T2000!#003P0850T2000!"
#define SHI_JUE_FANG_XIA_MING_LING "$DGT:22-26,1!"

/** 接口 **/
void shi_jue_chu_shi(void);   /* 复位状态机 */
void shi_jue_ren_wu(void);    /* 主循环调用（非阻塞） */
void shi_jue_qu_xiao(void);   /* 取消当前夹取并清掉自动/单次请求，不产生任何动作 */

void shi_jue_she_zhi_zi_dong(u8 on);   /* 1 = 开启连续自动夹取 */
u8   shi_jue_zi_dong(void);

void shi_jue_chu_fa_yi_ci(void);   /* 单次触发（手柄按键 / $GRAB!） */
u8   shi_jue_mang(void);           /* 1 = 正在执行夹取序列 */

void shi_jue_she_zhi_ce_ju_yuan(u8 src);   /* CE_JU_YUAN_DAN_MU / CE_JU_YUAN_CHUAN_GAN_QI */
u8   shi_jue_ce_ju_yuan(void);

int  shi_jue_zui_hou_ju_li_cm(void);         /* 最近一次测距结果（cm），-1 = 无效 */
const char *shi_jue_zhuang_tai_ming(void);   /* 状态名，便于串口回显/上位机显示 */

#endif /* __APP_VISION_H__ */
