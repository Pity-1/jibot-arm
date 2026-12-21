/**
  ******************************************************************************
  * @file    app_k210.c
  * @brief   K210 视觉模块串口帧解析与单目测距
  ******************************************************************************
  **/
#include "app_k210.h"
#include "app_delay.h"
#include "app_usart.h"
#include <string.h>

/** 解析状态 **/
static u8  s_jie_xi_zhuang_tai = 0;          /* 0 空闲 1 收到 0xAA 2 收帧体中 */
static u8  s_huan_cun[K210_ZHEN_CHANG];
static u8  s_ji_shu            = 0;
static u32 s_zui_hou_jie_shou  = 0;          /* 最近一次收到 K210 任何字节的时刻 */

/** 目标数据 **/
static K210_mu_biao_t s_mu_biao;
static float         s_jiao_ju_px = K210_JIAO_JU_PX_MO_REN;

static u16 s_zhen_ji_shu   = 0;
static u16 s_cuo_wu_ji_shu = 0;

/** 初始化 **/
void K210_chu_shi(void)
{
    memset(&s_mu_biao, 0, sizeof(s_mu_biao));
    s_jie_xi_zhuang_tai   = 0;
    s_ji_shu     = 0;
    s_zui_hou_jie_shou = hao_miao();

#if (K210_CHUAN_KOU_HAO == 3)
    /** 告诉 K210 开始工作（K210 没上电也不影响，只是没人应答） **/
    K210_fa_zi_jie(K210_MING_LING_YUN_XING);
#endif
}

/** 逐字节解析 **/
u8 K210_song_zi_jie(u8 ch)
{
    u8  i, chk;
    u32 now = hao_miao();

    /* 帧内字节间隔超时：说明这一帧断了，赶紧复位状态机，
       避免把后续的 ASCII 指令误当成帧体吃掉 */
    if ((s_jie_xi_zhuang_tai != 0) && ((now - s_zui_hou_jie_shou) > K210_ZI_JIE_JIAN_CHAO_SHI_MS)) {
        s_jie_xi_zhuang_tai = 0;
        s_ji_shu   = 0;
    }
    s_zui_hou_jie_shou = now;

    /** 空闲状态下只认帧头第一字节，其余一律放行给 ASCII 解析 **/
    if (s_jie_xi_zhuang_tai == 0) {
        if (ch == K210_ZHEN_TOU0) {
            s_jie_xi_zhuang_tai = 1;
            return 1;
        }
        return 0;
    }

    if (s_jie_xi_zhuang_tai == 1) {
        if (ch == K210_ZHEN_TOU1) {
            s_jie_xi_zhuang_tai       = 2;
            s_huan_cun[0]      = K210_ZHEN_TOU0;
            s_huan_cun[1]      = K210_ZHEN_TOU1;
            s_ji_shu         = 2;
            return 1;
        }
        if (ch == K210_ZHEN_TOU0) {
            /** 连续两个 0xAA，仍等待 0x55 **/
            return 1;
        }

        /**
         * 关键修复：这个字节既不是 0x55 也不是 0xAA，说明上一个 0xAA 只是
         * 总线上的偶发噪声（或 ASCII 指令里正好出现 0xAA）。
         * 复位状态机，并把这个字节 **交还给 ASCII 解析**（return 0）。
         *
         * 旧写法在这里 `return 1` 直接吞掉一个字节 —— 只要噪声里冒出一个 0xAA，
         * 后面紧跟的那个字符就没了。如果它正好是 `$QC!` 的 '$' 或 `<G0003#` 的 '<'，
         * 整条语音/下装指令就废了，而总线（USART3）上噪声是常态。
         **/
        s_jie_xi_zhuang_tai = 0;
        return 0;
    }

    /** s_jie_xi_zhuang_tai == 2：收帧体 **/
    s_huan_cun[s_ji_shu++] = ch;
    if (s_ji_shu < K210_ZHEN_CHANG) {
        return 1;
    }

    s_jie_xi_zhuang_tai   = 0;
    s_zui_hou_jie_shou = hao_miao();

    chk = 0;
    for (i = 2; i <= 10; i++) {
        chk ^= s_huan_cun[i];
    }
    if (chk != s_huan_cun[11]) {
        s_cuo_wu_ji_shu++;
        return 1;
    }

    s_zhen_ji_shu++;
    s_mu_biao.lei_bie      = s_huan_cun[2];
    s_mu_biao.zhong_xin_x       = ((u16)s_huan_cun[3] << 8) | s_huan_cun[4];
    s_mu_biao.zhong_xin_y       = ((u16)s_huan_cun[5] << 8) | s_huan_cun[6];
    s_mu_biao.kuan        = ((u16)s_huan_cun[7] << 8) | s_huan_cun[8];
    s_mu_biao.gao        = ((u16)s_huan_cun[9] << 8) | s_huan_cun[10];
    s_mu_biao.shi_ke_ms = hao_miao();
    s_mu_biao.you_xiao    = (s_mu_biao.lei_bie == K210_LEI_BIE_WU) ? 0u : 1u;

    return 1;
}

/** 超时轮询 **/
void K210_lun_xun(void)
{
    if (s_mu_biao.you_xiao && (hao_miao() - s_mu_biao.shi_ke_ms > K210_MU_BIAO_CHAO_SHI_MS)) {
        s_mu_biao.you_xiao = 0;
        s_mu_biao.lei_bie   = K210_LEI_BIE_WU;
    }
}

/** 访问接口 **/
const K210_mu_biao_t *K210_mu_biao_zhi_zhen(void)
{
    return &s_mu_biao;
}

/** 当前是否有有效目标 **/
u8 K210_you_mu_biao(void)
{
    return (s_mu_biao.you_xiao) ? 1u : 0u;
}

/** K210 是否在线（最近 1.5s 内收到过帧） **/
u8 K210_zai_xian(void)
{
    return (hao_miao() - s_zui_hou_jie_shou < 1500u) ? 1u : 0u;
}

/*==============================================================================
 * 单目测距
 *   d = f(px) * W(mm) / w(px)
 *============================================================================*/
int K210_ce_ju_mm(u16 pixel_w)
{
    float d;

    if (pixel_w == 0) {
        return -1;
    }
    d = s_jiao_ju_px * K210_WU_KUAN_MM / (float)pixel_w;

    if (d < (float)K210_JU_LI_ZUI_XIAO_MM) {
        d = (float)K210_JU_LI_ZUI_XIAO_MM;
    }
    if (d > (float)K210_JU_LI_ZUI_DA_MM) {
        d = (float)K210_JU_LI_ZUI_DA_MM;
    }
    return (int)d;
}

/** 用已知距离与像素宽标定焦距（d = f·W / 像素宽） **/
void K210_jiao_zhun(float pixel_w, float known_dist_mm)
{
    if (pixel_w > 0.5f && known_dist_mm > 1.0f) {
        s_jiao_ju_px = pixel_w * known_dist_mm / K210_WU_KUAN_MM;
    }
}

/** 读当前标定出的焦距（像素） **/
float K210_jiao_ju_px(void)
{
    return s_jiao_ju_px;
}

/** 下发 **/
void K210_fa_zi_jie(u8 cmd)
{
    UART3_fa_zi_jie(cmd);
}

/** 向 K210 下发字符串（调试 / 透传用） **/
void K210_fa_zi_fu_chuan(const char *s)
{
    u16 len = (u16)strlen(s);
    if (len) {
        UART3_fa_duo_zi_jie((u8 *)s, len);
    }
}

/** 统计累计收到过多少帧 **/
u16 K210_zhen_shu(void)
{
    return s_zhen_ji_shu;
}

/** 统计累计多少帧校验错误（排查接线用） **/
u16 K210_cuo_wu_shu(void)
{
    return s_cuo_wu_ji_shu;
}
