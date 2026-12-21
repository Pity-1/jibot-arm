/**
  ******************************************************************************
  * @file    app_delay.c
  * @brief   延时与时间基准实现
  *
  * 说明：`yan_shi_us()` 使用内核 DWT 周期计数器，得到与编译优化等级无关的
  *       µs 级延时；超声波与 PS2 手柄都要求这一精度。
  ******************************************************************************
  **/
#include "app_delay.h"

static u8 s_DWT_jiu_xu = 0;

/** 初始化 DWT 周期计数器，作为 us 级延时基准 **/
void shi_jian_chu_shi(void)
{
    /* DWT 需要先打开调试跟踪（TRCENA），否则 CYCCNT 不计数。
       注意：本工程把 PA13/PA14 给了 PS2 手柄，SWD 口是关掉的，
       但"关 SWD"只影响引脚复用，不影响内核 DWT 计数。 */
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0;
    DWT->CTRL  |= DWT_CTRL_CYCCNTENA_Msk;
    s_DWT_jiu_xu = (DWT->CTRL & DWT_CTRL_CYCCNTENA_Msk) ? 1 : 0;
}

/** 系统运行毫秒数（HAL_GetTick 封装） **/
u32 hao_miao(void)
{
    return HAL_GetTick();
}

/** us 级延时：优先用 DWT 周期计数，不可用时退化为空循环 **/
void yan_shi_us(u32 us)
{
    if (us == 0u) {
        return;
    }
    if (!s_DWT_jiu_xu) {
        /** DWT 不可用时退化为校准过的空循环 **/
        volatile u32 n = us * (SystemCoreClock / 4000000u);
        while (n--) { }
        return;
    }
    {
        u32 start  = DWT->CYCCNT;
        u32 cycles = us * (SystemCoreClock / 1000000u);
        /** 处理计数器回绕 **/
        while ((u32)(DWT->CYCCNT - start) < cycles) { }
    }
}

/** ms 级延时（循环调用 yan_shi_us） **/
void yan_shi_ms(u32 ms)
{
    while (ms--) {
        yan_shi_us(1000);
    }
}
