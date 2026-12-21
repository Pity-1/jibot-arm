/**
  ******************************************************************************
  * @file    app_flash.c
  * @brief   W25Q64 SPI Flash 驱动
  ******************************************************************************
  **/
#include "app_flash.h"
#include "app_delay.h"
#include <string.h>

extern SPI_HandleTypeDef hspi2;

/** CS = PB12，低有效 **/
#define FLASH_CS_DI()  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_12, GPIO_PIN_RESET)
#define FLASH_CS_GAO() HAL_GPIO_WritePin(GPIOB, GPIO_PIN_12, GPIO_PIN_SET)

/** 4KB 扇区缓冲使用静态数组，避免占用栈空间 **/
static u8 s_shan_qu_huan_cun[W25Q64_SHAN_QU_SIZE];
static u8 s_flash_cuo_wu = 0;

u8 FLASH_you_cuo_wu(void)
{
    return s_flash_cuo_wu;
}

void FLASH_qing_cuo_wu(void)
{
    s_flash_cuo_wu = 0;
}

/** 低层 SPI **/

/**
  * @brief  SPI 单字节收发（阻塞）
  *         只用 HAL，不碰寄存器，超时 10ms 足够（9MHz 下 1 字节约 1us）
  **/
u8 FLASH_SPI_du_xie(u8 d)
{
    u8 rx = 0xFF;
    if (s_flash_cuo_wu) {
        return 0xFF;         /* 本次事务已失败，不再发送其余字节 */
    }
    if (HAL_SPI_TransmitReceive(&hspi2, &d, &rx, 1, 10) != HAL_OK) {
        s_flash_cuo_wu = 1;
        return 0xFF;
    }
    return rx;
}

/**
  * @brief  PB13 功能切换（SPI_SCK <-> NLED 普通 IO）
  **/
void FLASH_SPI_shi_neng(u8 on)
{
    GPIO_InitTypeDef g = {0};

    if (on) {
        g.Pin   = GPIO_PIN_13;
        g.Mode  = GPIO_MODE_AF_PP;
        g.Pull  = GPIO_NOPULL;
        g.Speed = GPIO_SPEED_FREQ_HIGH;
        HAL_GPIO_Init(GPIOB, &g);

        __HAL_SPI_ENABLE(&hspi2);
        FLASH_SPI_du_xie(0xFF);          /* 启动一次传输，把 SCK 拉起来 */
    } else {
        __HAL_SPI_DISABLE(&hspi2);

        g.Pin   = GPIO_PIN_13;
        g.Mode  = GPIO_MODE_OUTPUT_PP;
        g.Pull  = GPIO_NOPULL;
        g.Speed = GPIO_SPEED_FREQ_HIGH;
        HAL_GPIO_Init(GPIOB, &g);
    }
}

/** 指令层 **/
void FLASH_xie_shi_neng(void)
{
    FLASH_CS_DI();
    FLASH_SPI_du_xie(W25X_WriteEnable);
    FLASH_CS_GAO();
}

/** 写禁止：清 WEL 位 **/
void FLASH_xie_jin_zhi(void)
{
    FLASH_CS_DI();
    FLASH_SPI_du_xie(W25X_WriteDisable);
    FLASH_CS_GAO();
}

/** 读状态寄存器 1（bit0 = BUSY） **/
u8 FLASH_du_zhuang_tai_zi(void)
{
    u8 sr;
    FLASH_CS_DI();
    FLASH_SPI_du_xie(W25X_ReadStatusReg);
    sr = FLASH_SPI_du_xie(0xFF);
    FLASH_CS_GAO();
    return sr;
}

/** 等 Flash 内部操作结束（BUSY=0），留 2s 兜底避免死等 **/
u8 FLASH_deng_mang(void)
{
    u32 guard = 0;
    /** BUSY = bit0。留 2s 兜底，避免 Flash 损坏时死等 **/
    while ((FLASH_du_zhuang_tai_zi() & 0x01) == 0x01) {
        if (s_flash_cuo_wu) {
            return 0;
        }
        yan_shi_us(50);
        if (++guard > 40000u) {
            s_flash_cuo_wu = 1;
            return 0;
        }
    }
    return 1;
}

/** 读 JEDEC 厂商 / 器件 ID，0xEF16 = W25Q64 **/
u16 FLASH_du_ID(void)
{
    u16 id = 0;

    FLASH_SPI_shi_neng(1);
    FLASH_CS_DI();
    FLASH_SPI_du_xie(W25X_ManufactDeviceID);
    FLASH_SPI_du_xie(0x00);
    FLASH_SPI_du_xie(0x00);
    FLASH_SPI_du_xie(0x00);
    id  = (u16)FLASH_SPI_du_xie(0xFF) << 8;
    id |= (u16)FLASH_SPI_du_xie(0xFF);
    FLASH_CS_GAO();
    return id;
}

/** 读 **/
void FLASH_du(u8 *buf, u32 addr, u16 len)
{
    u16 i;

    FLASH_SPI_shi_neng(1);
    if (!FLASH_deng_mang()) {
        return;
    }
    FLASH_CS_DI();
    FLASH_SPI_du_xie(W25X_ReadData);
    FLASH_SPI_du_xie((u8)(addr >> 16));
    FLASH_SPI_du_xie((u8)(addr >> 8));
    FLASH_SPI_du_xie((u8)(addr));
    for (i = 0; i < len && !s_flash_cuo_wu; i++) {
        buf[i] = FLASH_SPI_du_xie(0xFF);
    }
    FLASH_CS_GAO();
}

/** 分段读回，避免再占一个 4KB 扇区缓冲。qi_wang 为空时检查擦除态。 **/
static u8 FLASH_he_dui(u32 addr, const u8 *qi_wang, u16 len)
{
    u8 du_hui[32];
    u16 i, n;

    while (len) {
        n = (len < sizeof(du_hui)) ? len : sizeof(du_hui);
        FLASH_du(du_hui, addr, n);
        if (s_flash_cuo_wu) {
            return 0;
        }
        for (i = 0; i < n; i++) {
            if (du_hui[i] != (qi_wang ? qi_wang[i] : 0xFF)) {
                s_flash_cuo_wu = 1;
                return 0;
            }
        }
        if (qi_wang) {
            qi_wang += n;
        }
        addr += n;
        len -= n;
    }
    return 1;
}

/** 写入前先等空闲，再确认写使能位 WEL。 **/
static u8 FLASH_zhun_bei_xie(void)
{
    FLASH_SPI_shi_neng(1);
    if (!FLASH_deng_mang()) {
        return 0;
    }
    FLASH_xie_shi_neng();
    if (!(FLASH_du_zhuang_tai_zi() & 0x02)) {
        s_flash_cuo_wu = 1;
    }
    return !s_flash_cuo_wu;
}

/** 写 **/
void FLASH_xie_ye(u8 *buf, u32 addr, u16 len)
{
    u16 i;
    u16 pageremain = (u16)(W25Q64_YE_SIZE - (addr % W25Q64_YE_SIZE));

    if (len > pageremain) {
        len = pageremain;      /* 一页写不完的由 FLASH_xie_wu_jiao_yan 拆 */
    }

    if (!FLASH_zhun_bei_xie()) {
        return;
    }
    FLASH_CS_DI();
    FLASH_SPI_du_xie(W25X_PageProgram);
    FLASH_SPI_du_xie((u8)(addr >> 16));
    FLASH_SPI_du_xie((u8)(addr >> 8));
    FLASH_SPI_du_xie((u8)(addr));
    for (i = 0; i < len && !s_flash_cuo_wu; i++) {
        FLASH_SPI_du_xie(buf[i]);
    }
    FLASH_CS_GAO();
    FLASH_deng_mang();
}

/** 不带安全检查的连续写入，自动按页拆分 **/
void FLASH_xie_wu_jiao_yan(u8 *buf, u32 addr, u16 len)
{
    u16 pageremain = (u16)(W25Q64_YE_SIZE - (addr % W25Q64_YE_SIZE));

    if (len <= pageremain) {
        pageremain = len;
    }
    while (1) {
        FLASH_xie_ye(buf, addr, pageremain);
        if (s_flash_cuo_wu || len == pageremain) {
            break;
        }
        buf        += pageremain;
        addr       += pageremain;
        len        -= pageremain;
        pageremain  = (len > W25Q64_YE_SIZE) ? W25Q64_YE_SIZE : len;
    }
}

/** 擦除一个 4KB 扇区，参数是扇区号 **/
u8 FLASH_ca_shan_qu(u32 sector)
{
    u32 addr = sector * W25Q64_SHAN_QU_SIZE;

    if (sector >= W25Q64_SHAN_QU_NUM || !FLASH_zhun_bei_xie()) {
        return 0;
    }
    FLASH_CS_DI();
    FLASH_SPI_du_xie(W25X_SectorErase);
    FLASH_SPI_du_xie((u8)(addr >> 16));
    FLASH_SPI_du_xie((u8)(addr >> 8));
    FLASH_SPI_du_xie((u8)(addr));
    FLASH_CS_GAO();
    return FLASH_deng_mang() && FLASH_he_dui(addr, NULL, W25Q64_SHAN_QU_SIZE);
}

/** 整片擦除（耗时较长，谨慎使用） **/
void FLASH_ca_zheng_pian(void)
{
    if (!FLASH_zhun_bei_xie()) {
        return;
    }
    FLASH_CS_DI();
    FLASH_SPI_du_xie(W25X_ChipErase);
    FLASH_CS_GAO();
    FLASH_deng_mang();
}

/** 带安全检查的写入：只有 0 位要改为 1 才需要擦除并重写整个扇区 **/
u8 FLASH_an_quan_xie(u8 *buf, u32 addr, u16 len)
{
    u32 secpos    = addr / W25Q64_SHAN_QU_SIZE;
    u16 secoff    = (u16)(addr % W25Q64_SHAN_QU_SIZE);
    u16 secremain = (u16)(W25Q64_SHAN_QU_SIZE - secoff);
    u16 i;
    u8 *p = buf;
    u32 waddr = addr;
    u16 wlen  = len;

    FLASH_qing_cuo_wu();
    if (!len || addr >= W25Q64_ZONG_SIZE || len > W25Q64_ZONG_SIZE - addr) {
        return 0;
    }

    if (wlen <= secremain) {
        secremain = wlen;
    }

    while (1) {
        u32 di_zhi = secpos * W25Q64_SHAN_QU_SIZE;
        FLASH_du(s_shan_qu_huan_cun, di_zhi, W25Q64_SHAN_QU_SIZE);
        if (s_flash_cuo_wu) {
            return 0;       /* 旧数据不完整时严禁擦除或写入 */
        }
        for (i = 0; i < secremain; i++) {
            if ((s_shan_qu_huan_cun[secoff + i] & p[i]) != p[i]) {
                break;
            }
        }
        if (i < secremain) {
            if (!FLASH_ca_shan_qu(secpos)) {
                return 0;
            }
            memcpy(s_shan_qu_huan_cun + secoff, p, secremain);
            FLASH_xie_wu_jiao_yan(s_shan_qu_huan_cun, di_zhi, W25Q64_SHAN_QU_SIZE);
            if (s_flash_cuo_wu || !FLASH_he_dui(di_zhi, s_shan_qu_huan_cun, W25Q64_SHAN_QU_SIZE)) {
                return 0;
            }
        } else if (memcmp(s_shan_qu_huan_cun + secoff, p, secremain) != 0) {
            FLASH_xie_wu_jiao_yan(p, waddr, secremain);
            if (s_flash_cuo_wu || !FLASH_he_dui(waddr, p, secremain)) {
                return 0;
            }
        }

        if (wlen == secremain) {
            break;
        }
        secpos++;
        secoff      = 0;
        p          += secremain;
        waddr      += secremain;
        wlen       -= secremain;
        secremain   = (wlen > W25Q64_SHAN_QU_SIZE) ? W25Q64_SHAN_QU_SIZE : wlen;
    }
    return FLASH_you_cuo_wu() ? 0u : 1u;
}

/** 写入（带安全检查，封装 FLASH_an_quan_xie） **/
u8 FLASH_xie(u8 *buf, u32 addr, u16 len)
{
    return FLASH_an_quan_xie(buf, addr, len);
}

/** 初始化 **/
void FLASH_chu_shi(void)
{
    GPIO_InitTypeDef g = {0};

    /** CS 先拉高（未选中），再让 SPI 上线 **/
    g.Pin   = GPIO_PIN_12;
    g.Mode  = GPIO_MODE_OUTPUT_PP;
    g.Pull  = GPIO_NOPULL;
    g.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(GPIOB, &g);
    FLASH_CS_GAO();

    FLASH_SPI_shi_neng(1);
    FLASH_deng_mang();
}
