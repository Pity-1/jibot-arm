/**
  ******************************************************************************
  * @file    app_action.h
  * @brief   动作组：解析、执行、存储
  *
  * ---------------- 指令表（与 Zide 上位机协议兼容） --------
  *   $DST!              所有舵机停在当前位置
  *   $DST:x!            x 号舵机停在当前位置
  *   $RST!              软件复位
  *   $PTG:%d-%d!        把存储器中的第 a~b 组动作组打印出来（读回上位机）
  *   $DGS:x!            执行第 x 组动作组
  *   $DGT:a-b,n!        执行第 a~b 组动作组，共 n 次
  *   $DJR!              所有舵机回中位（1500 + 偏差）
  *   $GETA!             握手，回 "AAA"
  *   $CAP!              查询协议能力，回 @CAP:JIBOT-2!
  *   $DRS!              回显固件信息（总线口 preCmd 仅显示状态）
  *   $DEG:a-b!          擦除第 a~b 组动作组
 *   $DEA!              擦除下位机动作组区（G0000~G0255）
 *   #000P1500T1000!    单舵机：0 号舵机 1000ms 内转到 1500us
  *   {#000P1500T1000!#001P1500T1000!}   多舵机（同步）
  *   <G0000#000P1500T1000!……>           保存为第 0 组动作组
  *   <$DGT:3-7,1!>                      设置开机自动执行的动作组
  *   <$!>                               清除开机动作组
  *
  * 存储布局：第 n 组动作组 → 地址 n*256，长度 ≤256 字节
  *           diao_dian_xin_xi      → 地址 0x7FF000（最后一个 4KB 扇区）
  ******************************************************************************
  **/
#ifndef __APP_ACTION_H__
#define __APP_ACTION_H__

#include "app_types.h"
#include "app_flash.h"

/** 全局状态（供上位机调试查看） **/
extern int dong_zuo_xu_hao;   /* 动作组执行：当前序号 */
extern int sheng_yu_ci_shu;   /* 动作组执行：剩余次数（0 = 无限） */
extern int zu_qi_shi;
extern int zu_jie_shu;
extern int zu_xun_huan_ci;
extern u32 dong_zuo_zhou_qi_ms;         /* 当前动作组的最大有效 PWM 时长（ms），也是组间间隔 */

/** 初始化 **/
void dong_zuo_chu_shi(void);          /* 读 diao_dian_xin_xi、校验版本与偏差标志 */
void she_zhi_duo_ji_pian_cha(void);   /* 把偏差带入舵机初始位置 */
void she_zhi_kai_ji_dong_zuo(void);   /* 执行开机动作组 */

/** 主循环 **/
void xun_huan_dong_zuo(void);         /* 动作组批量执行（非阻塞，按 dong_zuo_zhou_qi_ms 推进） */
u8   jian_cha_duo_ji_dao_wei(void);   /* 是否所有舵机都到位 */

/** 指令解析 **/
void jie_xi_ming_ling_zhen(u8 *cmd);   /* $……! 命令帧 */
void jie_xi_dong_zuo_zhen(u8 *buf);    /* #……! / {……} 动作帧 */

/** 动作组存取 **/
void bao_cun_dong_zuo_zu(u8 *str);   /* <……> 保存帧 */
int  qu_dong_zuo_zu_hao(u8 *str);    /* 从 "<G0001#" 里取出 1 */
void da_yin_dong_zuo_zu(int start, int end);
void shan_chu_dong_zuo_zu(int qi, int zhi);   /* $DEG:起-止! 擦除一段动作组 */
void shan_chu_quan_bu_zu(void);               /* $DEA! 擦除动作组区（前 256 组） */
void zhi_xing_yi_zu(int group_num);
int  qu_zui_da_shi_jian(u8 *str);

/** 掉电保存 **/
u8   bao_cun_diao_dian_qu(void);        /* 把 diao_dian_xin_xi 写回 Flash，并读回校验；1 = 成功 */

/** 舵机控制 **/
void she_zhi_duo_ji(int index, int pwm, int time_ms);

#endif /* __APP_ACTION_H__ */
