/**
  ******************************************************************************
  * @file    app_main.h
  * @brief   应用层总入口：初始化序列与主循环
  *
  * main.c 里只保留两行调用：
  *   main() 的 USER CODE BEGIN 2   →   xi_tong_chu_shi();
  *   main() 的 while(1)            →   zhu_xun_huan();
  *
  * 这样 CubeMX 重新生成代码也不会冲掉应用逻辑。
  ******************************************************************************
  **/
#ifndef __APP_MAIN_H__
#define __APP_MAIN_H__

#include "app_types.h"
#include "app_ps2.h"

/** PS2 手柄 16 个按键对应的指令表（红灯模式） **/
extern u8  PS2_huan_cun[PS2_HUAN_CUN_SIZE];
extern u8  PS2_mo_shi;               /* 0 = 普通按键表  1 = 智能(AI)按键表 */

void xi_tong_chu_shi(void);   /* 上电初始化（放在 HAL 外设初始化之后） */
void zhu_xun_huan(void);      /* 主循环体 */
void quan_ju_ting_zhi(void);  /* 统一软件停止：动作组 / PWM / 视觉 / 总线，不断电 */

/** 主循环子任务 **/
void xun_huan_NLED(void);
void xun_huan_chuan_kou(void);
void xun_huan_PS2_shu_ju(void);
void xun_huan_PS2_an_jian(void);

/** 命令解析 **/
void jie_xi_ming_ling(u8 *cmd);                                  /* 扩展指令（逆运动学 / 智能） */
void jie_xi_PS2_huan_cun(unsigned char *buf, unsigned char mode);

/** 看门狗 **/
void IWDG_chu_shi(void);
void IWDG_wei_gou(void);

/** 软件复位 **/
void ruan_fu_wei(void);

/** 启动提示音 **/
void kai_ji_ti_shi(void);

#endif /* __APP_MAIN_H__ */
