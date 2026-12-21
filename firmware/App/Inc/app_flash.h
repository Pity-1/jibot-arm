/**
  ******************************************************************************
  * @file    app_flash.h
  * @brief   W25Q64 SPI Flash 驱动（HAL 版）
  *
  * 主要接口：FLASH_chu_shi / FLASH_du / FLASH_xie / FLASH_an_quan_xie /
  *           FLASH_ca_shan_qu / FLASH_SPI_shi_neng
  *
  * 硬件：SPI2 (SCK=PB13 / MISO=PB14 / MOSI=PB15 / CS=PB12)
  *       CPOL=High, CPHA=2Edge, MSB first, NSS 软件控制
  *
  * 注意：PB13 同时是板上工作指示灯 NLED。用 Flash 时把 PB13 切成 SPI_SCK，
  *       不用时切成普通 IO 闪灯；本文件用 FLASH_SPI_shi_neng() 实现这一切换，
  *       因此 app_gpio.c 里的 NLED_kai_guan() 才能生效。
  ******************************************************************************
  **/
#ifndef __APP_FLASH_H__
#define __APP_FLASH_H__

#include "app_types.h"

/** W25Q 系列 JEDEC ID **/
#define W25Q80_ID 0xEF13
#define W25Q16_ID 0xEF14
#define W25Q32_ID 0xEF15
#define W25Q64_ID 0xEF16

/** 芯片几何 **/
#define W25Q64_SHAN_QU_SIZE 4096u       /* 4KB / 扇区 */
#define W25Q64_SHAN_QU_NUM  2048u       /* 8MByte / 4KB */
#define W25Q64_YE_SIZE      256u
#define W25Q64_ZONG_SIZE    0x800000u   /* 8MByte */

/** 掉电保存区（diao_dian_xin_xi 结构体）地址：最后一个 4KB 扇区 **/
#define W25Q64_XIN_XI_DI_ZHI  0x7FF000u
#define W25Q64_XIN_XI_SHAN_QU (W25Q64_XIN_XI_DI_ZHI / W25Q64_SHAN_QU_SIZE)

/** 动作组存储上限（1 组 = DONG_ZUO_ZU_SIZE = 256 字节） **/
#define DONG_ZUO_ZU_ZUI_DA   2048u     /* 允许 G0000 ~ G2047 */

/** W25Q 指令 **/
#define W25X_WriteEnable      0x06
#define W25X_WriteDisable     0x04
#define W25X_ReadStatusReg    0x05
#define W25X_WriteStatusReg   0x01
#define W25X_ReadData         0x03
#define W25X_PageProgram      0x02
#define W25X_SectorErase      0x20
#define W25X_BlockErase       0xD8
#define W25X_ChipErase        0xC7
#define W25X_PowerDown        0xB9
#define W25X_ReleasePowerDown 0xAB
#define W25X_ManufactDeviceID 0x90
#define W25X_JedecDeviceID    0x9F

/** 接口 **/
void  FLASH_chu_shi(void);      /* 上电初始化并读取 ID */
u16   FLASH_du_ID(void);        /* 0xEF16 = W25Q64 */
u8    FLASH_SPI_du_xie(u8 d);   /* 单字节收发 */

/**
  * @brief  切换 PB13 功能：1 = SPI2_SCK（访存）  0 = 普通 IO（NLED 闪灯）
  **/
void  FLASH_SPI_shi_neng(u8 on);

/** 低层：无安全检查 **/
void  FLASH_xie_shi_neng(void);
void  FLASH_xie_jin_zhi(void);
u8    FLASH_deng_mang(void);
void  FLASH_du(u8 *buf, u32 addr, u16 len);
void  FLASH_xie_wu_jiao_yan(u8 *buf, u32 addr, u16 len);
void  FLASH_xie_ye(u8 *buf, u32 addr, u16 len);
u8    FLASH_ca_shan_qu(u32 sector);                    /* 按扇区号擦除，读回全 0xFF 返回 1 */
void  FLASH_ca_zheng_pian(void);

/** 低层读写前清错，完成后检查。HAL 失败、超时或读回不符则终止本次事务 **/
u8    FLASH_you_cuo_wu(void);
void  FLASH_qing_cuo_wu(void);

/** 高层：自动清错，按需擦除，逐段读回校验，返回 1 = 成功 **/
u8    FLASH_xie(u8 *buf, u32 addr, u16 len);
u8    FLASH_an_quan_xie(u8 *buf, u32 addr, u16 len);

#endif /* __APP_FLASH_H__ */
