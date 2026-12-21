/* 主机离线回归。使用 App 的串口中断入口、动作队列、Flash 驱动和视觉状态机。 */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "app_action.h"
#include "app_adc.h"
#include "app_delay.h"
#include "app_flash.h"
#include "app_global.h"
#include "app_gpio.h"
#include "app_k210.h"
#include "app_kinematics.h"
#include "app_main.h"
#include "app_ps2.h"
#include "app_sensor.h"
#include "app_servo.h"
#include "app_usart.h"
#include "app_vision.h"

MockUart us1, us3;
UART_HandleTypeDef huart1 = {USART1}, huart3 = {USART3};
SPI_HandleTypeDef hspi2;
TIM_HandleTypeDef htim2;
static u32 ticks;

u32 hao_miao(void) { return ticks; }
u16 dian_chi_mV(void) { return 7400; }
int chao_sheng_bo_du_cm_zhong_zhi(void) { return 8; }
void GPIO_chu_shi(void) {}
void shi_jian_chu_shi(void) {}
void PS2_chu_shi(void) {}
void ADC_chu_shi(void) {}
void chuan_gan_qi_chu_shi(void) {}
void yan_shi_ms(u32 ms) {}
void yan_shi_us(u32 us) {}
void NLED_kai_guan(void) {}
void PS2_xie_du(u8 *buf) {}
void duo_ji_IO_she_zhi(u8 index, u8 level) {}
u8 duo_ji_IO_du_zhi(u8 index) { return 0; }
void feng_ming_xiang_ci(int times, int delay_ms) {}

/* W25Q64 仅模拟本次测试用到的指令。页编程只能清位，擦除恢复整个扇区。 */
static u8 flash[W25Q64_ZONG_SIZE];
static int selected, offset, opcode, wel, deny_wel, write_protected;
static u32 address, read_failure = W25Q64_ZONG_SIZE;
static int erases, writes;

void HAL_GPIO_WritePin(int port, int pin, int value)
{
    if (pin != GPIO_PIN_12) return;
    if (value == GPIO_PIN_RESET) {
        selected = 1;
        offset = opcode = address = 0;
        return;
    }
    if (!selected) return;
    selected = 0;
    if (opcode == W25X_WriteEnable) {
        wel = !deny_wel;
    } else if (opcode == W25X_SectorErase || opcode == W25X_PageProgram) {
        assert(wel);
        wel = 0;
        if (write_protected) return;
        if (opcode == W25X_SectorErase) {
            assert(address < sizeof(flash));
            memset(flash + address - address % W25Q64_SHAN_QU_SIZE, 0xFF, W25Q64_SHAN_QU_SIZE);
            erases++;
        } else {
            writes++;
        }
    }
}

int HAL_SPI_TransmitReceive(SPI_HandleTypeDef *dev, u8 *tx, u8 *rx, int len, int timeout)
{
    assert(dev == &hspi2 && len == 1);
    *rx = 0xFF;
    if (!selected) return HAL_OK;
    if (offset == 0) {
        opcode = *tx;
    } else if (opcode == W25X_ReadStatusReg) {
        *rx = wel ? 2 : 0;
    } else if (offset < 4) {
        address = (address << 8) | *tx;
    } else {
        assert(address < sizeof(flash));
        if (opcode == W25X_ReadData) {
            if (address == read_failure) {
                read_failure = W25Q64_ZONG_SIZE;  /* 只模拟一次 SPI 读失败 */
                return 1;
            }
            *rx = flash[address++];
        } else {
            assert(opcode == W25X_PageProgram && wel);
            assert(offset == 4 || address % W25Q64_YE_SIZE != 0);
            if (!write_protected) flash[address] &= *tx;
            address++;
        }
    }
    offset++;
    return HAL_OK;
}

/* 两个串口各自收发。可在主控发送动作帧的过程中模拟一次串口停止中断。 */
static char host[2048], bus[2048];
static UART_HandleTypeDef *stop_on_tx;
static int stop_after_base;
static int echo_on_bus;

static void receive(UART_HandleTypeDef *port, const char *text)
{
    while (*text) {
        port->Instance->SR = USART_SR_RXNE;
        port->Instance->DR = *text++;
        chuan_kou_zhong_duan_chu_li(port);
    }
}

void HAL_UART_Transmit(UART_HandleTypeDef *port, u8 *data, u16 len, int timeout)
{
    char *out = port == &huart1 ? host : bus;
    size_t used = strlen(out);
    assert(used + len < sizeof(host));
    memcpy(out + used, data, len);
    out[used + len] = 0;
    if (port == &huart3 && echo_on_bus) {
        receive(&huart3, out + used);
        receive(&huart1, "$CAP!");  /* 总线发送期间，主机仍可送入下一帧 */
    }
    if (stop_after_base && port == &huart3 && len >= 5 && memcmp(data, "#000P", 5) == 0) {
        stop_after_base = 0;
        receive(&huart1, "$DST!");
    }
    if (port == stop_on_tx && len >= 6 && memcmp(data, "{G0003", 6) == 0) {
        stop_on_tx = NULL;
        receive(&huart1, "$DST!");
    }
}

static void clear_output(void)
{
    host[0] = bus[0] = 0;
}

static void send(UART_HandleTypeDef *port, const char *cmd)
{
    clear_output();
    receive(port, cmd);
    xun_huan_chuan_kou();
}

static void host_only(const char *cmd, const char *expected)
{
    send(&huart1, cmd);
    if (strcmp(host, expected) != 0 || *bus) {
        fprintf(stderr, "Unexpected reply to %s\n", cmd);
        assert(0);
    }
}

static void advance(int ms)
{
    while (ms-- > 0) {
        ticks++;
        if (ticks % 20 == 0) {
            for (int ch = 0; ch < DUO_JI_NUM; ch++) duo_ji_bu_jin_tui_jin(ch);
        }
        xun_huan_dong_zuo();
    }
}

static void init_groups(void)
{
    memset(flash, 0xFF, sizeof(flash));
    quan_ju_chu_shi();
    dong_zuo_chu_shi();
    host_only("<G0003#000P1800T0100!>", "A");
    host_only("<G0004#000P1000T0100!>", "A");
}

static void test_queries(void)
{
    init_groups();
    host_only("$CAP!", "@CAP:JIBOT-2!");
    send(&huart3, "$CAP!");
    assert(!*host && strcmp(bus, "@CAP:JIBOT-2!") == 0);
    host_only("$PTG:2-5!", "\r\n{G0003#000P1800T0100!}\r\n{G0004#000P1000T0100!}\r\n\r\n");
    send(&huart3, "$PTG:3-4!");
    assert(!*host && strcmp(bus, "@PTG:USART1_ONLY!\r\n") == 0);
    read_failure = 3 * DONG_ZUO_ZU_SIZE + 1;
    host_only("$PTG:3-4!", "@PTG E!\r\n");
    host_only("<$DGT:3-4,1!>", "@SET PRE_CMD OK!");
    send(&huart3, "$DRS!");
    assert(!*host && strstr(bus, "preCmd:ENABLED") && !strstr(bus, "$DGT:"));
    host_only("<$DGT:3-3,1!>", "@SET PRE_CMD OK!");
    send(&huart3, "$DRS!");
    assert(!*host && strstr(bus, "preCmd:ENABLED") && !strstr(bus, "{G") && !strstr(bus, "#000"));
    send(&huart1, "$DRS!");
    assert(!*bus && strstr(host, "preCmd:{G0003#000P1800T0100!}"));
}

static void test_id_reply(void)
{
    echo_on_bus = 1;
    send(&huart1, "#003PID!");
    echo_on_bus = 0;
    assert(strcmp(host, "#003PID!") == 0 && strcmp(bus, "#003PID!") == 0);
    clear_output();
    xun_huan_chuan_kou();
    assert(strcmp(host, "@CAP:JIBOT-2!") == 0 && !*bus);

    send(&huart3, "#003P");  /* 无结束符，收到最后一字节后等满 5 ms */
    ticks += 4;
    xun_huan_chuan_kou();
    assert(!*host && !*bus);
    ticks++;
    xun_huan_chuan_kou();
    assert(strcmp(host, "#003P") == 0 && !*bus);
    send(&huart1, "#004PID!");
    assert(strcmp(bus, "#004PID!") == 0);
    send(&huart3, "#004P!");
    assert(strcmp(host, "#004P!") == 0 && !*bus);
}

static void test_flash(void)
{
    init_groups();
    erases = writes = 0;
    host_only("<G0003#000P1800T0100!>", "A");
    assert(erases == 0 && writes == 0);
    deny_wel = 1;
    host_only("<G0003#000P1801T0100!>", "E");
    deny_wel = 0;
    assert(erases == 0 && writes == 0);
    read_failure = 4 * DONG_ZUO_ZU_SIZE + 4;  /* 同扇区相邻槽的旧数据未读全 */
    host_only("<G0003#000P1801T0100!>", "E");
    assert(erases == 0 && writes == 0);
    host_only("$PTG:3-4!", "{G0003#000P1800T0100!}\r\n{G0004#000P1000T0100!}\r\n");
    host_only("<G0003#000P1801T0100!>", "A");
    assert(erases == 1);
    host_only("$PTG:3-4!", "{G0003#000P1801T0100!}\r\n{G0004#000P1000T0100!}\r\n");
    write_protected = 1;
    host_only("$DEG:3-3!", "@DEG:3-3 E!");
    host_only("$DEA!", "@DEA E!");
    write_protected = 0;
    host_only("$PTG:3-3!", "{G0003#000P1801T0100!}\r\n");
    host_only("$DEG:3-3!", "@DEG:3-3 OK!");
    host_only("$PTG:3-4!", "\r\n{G0004#000P1000T0100!}\r\n");
    host_only("<G0255#000P1000T0100!>", "A");
    host_only("<G0256#000P1000T0100!>", "A");
    host_only("$DEA!", "@DEA OK!");
    host_only("$PTG:255-256!", "\r\n{G0256#000P1000T0100!}\r\n");
}

static void load_boot(void)
{
    clear_output();
    quan_ju_chu_shi();
    dong_zuo_chu_shi();
    she_zhi_kai_ji_dong_zuo();
}

static void test_boot(void)
{
    init_groups();
    host_only("<G0003#000P1800T1000!>", "A");
    host_only("<G0005#000P1700T1000!>", "A");
    host_only("<$DGT:3-3,1!>", "@SET PRE_CMD OK!");
    host_only("<$DGT:6-6,1!>", "@SET PRE_CMD E!");  /* 空组不能覆盖已有配置 */
    write_protected = 1;
    host_only("<$!>", "@CLEAR PRE_CMD E!");
    write_protected = 0;
    send(&huart1, "$DRS!");
    assert(strstr(host, "preCmd:{G0003"));
    load_boot();
    assert(strstr(bus, "{G0003#000P1800T1000!}") && duo_ji_zhuang_tai[0].shi_jian == 1000);

    send(&huart1, "$DGT:3-4,1!");
    advance(1);
    assert(strstr(bus, "{G0003"));
    host_only("<$DGT:8-12,1!>", "@SET PRE_CMD OK!");
    advance(2000);
    assert(strstr(bus, "{G0004") && !strstr(bus, "{G0005") && strstr(bus, "@GroupDone!"));
    read_failure = W25Q64_XIN_XI_DI_ZHI + 128;
    load_boot();
    assert(!*bus && zu_zhi_xing_wan);
    send(&huart3, "$DRS!");
    assert(strstr(bus, "preCmd:UNKNOWN"));
    host_only("<$!>", "@CLEAR PRE_CMD OK!");
    load_boot();
    assert(!*bus && zu_zhi_xing_wan);
}

static void test_timing(void)
{
    init_groups();
    assert(qu_zui_da_shi_jian((u8 *)"{G0004#000P1000T0499!#001P1300T0500!}") == 799);
    send(&huart1, "$DGT:3-4,1!");
    advance(1);
    assert(strstr(bus, "{G0003"));
    clear_output();
    advance(400);  /* T0100 在本地 PWM 插补时增加 300 ms */
    assert(!*bus && duo_ji_zhuang_tai[0].dang_qian == 1800);
    advance(1);
    assert(strstr(bus, "{G0004"));
    clear_output();
    advance(400);
    assert(!*bus && duo_ji_zhuang_tai[0].dang_qian == 1000);
    advance(1);
    assert(strstr(bus, "@GroupDone!") && zu_zhi_xing_wan);

    send(&huart1, "$DGT:3-4,1!");
    advance(1);
    send(&huart1, "$DGT:3-3,1!");
    assert(strstr(bus, "{G0003"));
    clear_output();
    advance(1000);
    assert(!*bus && zu_zhi_xing_wan);
    send(&huart1, "$DGT:4-5,1!");  /* G0005 缺失，不能回完成 */
    advance(1000);
    assert(strstr(host, "@GroupError!") && !strstr(host, "@GroupDone!") && zu_zhi_xing_wan);
}

static void test_stop(void)
{
    UART_HandleTypeDef *ports[] = {&huart3, &huart1};
    init_groups();
    host_only("<G0003#000P1800T1000!#001P1500T1000!#002P1980T1000!"
              "#003P0850T1000!#004P1500T1000!#005P1500T1000!>", "A");
    for (int i = 0; i < 2; i++) {
        send(&huart1, "$DGT:3-4,1!");
        stop_on_tx = ports[i];
        advance(1);
        assert(!stop_on_tx && strstr(bus, "{G0003"));
        xun_huan_chuan_kou();
        advance(2000);
        assert(strstr(bus, "#255PDST!") && strstr(host, "@STOP OK!"));
        assert(!strstr(bus, "{G0004") && zu_zhi_xing_wan && !duo_ji_zai_yun_dong());
    }
    /* 两路串口都有待处理命令时，停止优先，旧运动不能在下一轮恢复。 */
    clear_output();
    receive(&huart1, "$DGS:3!");
    receive(&huart3, "$DGS:4!");
    receive(&huart1, "$DST!");
    xun_huan_chuan_kou();
    xun_huan_chuan_kou();
    assert(strstr(bus, "#255PDST!") && strstr(host, "@STOP OK!"));
    assert(!strstr(bus, "{G") && !duo_ji_zai_yun_dong());

    send(&huart3, "$DST!");
    assert(strcmp(host, "#255PDST!\r\n") == 0 && strcmp(bus, "#255PDST!\r\n@STOP OK!") == 0);
    send(&huart1, "#003P12$DG$DST!");  /* 残缺的舵机帧和命令前缀不能吞掉停止 */
    assert(strcmp(host, "#255PDST!\r\n@STOP OK!") == 0 && strcmp(bus, "#255PDST!\r\n") == 0);
    send(&huart3, "\xAA$DST!");  /* K210 的单字节帧头后紧跟 ASCII */
    assert(strcmp(host, "#255PDST!\r\n") == 0 && strcmp(bus, "#255PDST!\r\n@STOP OK!") == 0);
    send(&huart1, "$DST:0!");
    assert(strcmp(bus, "#000PDST!\r\n") == 0 && !strstr(host, "@STOP OK!"));

    stop_on_tx = &huart1;
    send(&huart1, "$PTG:3-255!");
    assert(!stop_on_tx && strstr(host, "{G0003") && !strstr(host, "{G0004"));
    assert(strstr(host, "@PTG E!") && !*bus);
    xun_huan_chuan_kou();
    assert(strstr(host, "@STOP OK!") && strcmp(bus, "#255PDST!\r\n") == 0);
}

static void test_vision_cancel(void)
{
    const char *cancel[] = {"$DST!", "$VSTOP!", "$RESET!", "$AUTO!"};
    for (size_t i = 0; i < sizeof(cancel) / sizeof(cancel[0]); i++) {
        shi_jue_chu_shi();
        shi_jue_she_zhi_ce_ju_yuan(CE_JU_YUAN_CHUAN_GAN_QI);
        if (strcmp(cancel[i], "$AUTO!") == 0) send(&huart1, "$AUTO!");
        send(&huart1, "$GRAB!");
        ticks += 100;
        shi_jue_ren_wu();
        assert(strstr(bus, "#005P1200") && shi_jue_mang());
        send(&huart1, cancel[i]);
        assert(strstr(bus, "#255PDST!") && !shi_jue_zi_dong() && !shi_jue_mang());
        clear_output();
        ticks += 600;
        shi_jue_ren_wu();
        ticks += 2000;
        shi_jue_ren_wu();
        assert(!*bus && !duo_ji_zai_yun_dong());
    }
}

/* 模拟 K210 上报 140 x 90 像素的目标，按默认标定对应距离 80 mm。 */
static void target(u8 x, u32 elapsed)
{
    u8 frame[] = {0xAA, 0x55, 1, 0, x, 0, 120, 0, 140, 0, 90, 0};
    ticks += elapsed;
    for (int i = 2; i <= 10; i++) frame[11] ^= frame[i];
    for (size_t i = 0; i < sizeof(frame); i++) K210_song_zi_jie(frame[i]);
    shi_jue_ren_wu();
}

static void start_alignment(void)
{
    quan_ju_chu_shi();
    shi_jue_chu_shi();
    shi_jue_she_zhi_ce_ju_yuan(CE_JU_YUAN_DAN_MU);
    send(&huart1, "$GRAB!");
    target(205, 100);
    target(205, SHI_JUE_ZHUA_DONG_MS);
    assert(strcmp(shi_jue_zhuang_tai_ming(), "ALIGN") == 0);
    target(205, SHI_JUE_DUI_ZHUN_BU_CHANG_MS);
    assert(duo_ji_zhuang_tai[0].mu_biao == 1388 && strstr(bus, "#000P1388"));
    clear_output();
}

static void check_cancelled(void)
{
    assert(!shi_jue_mang() && !shi_jue_zi_dong() && !duo_ji_zai_yun_dong());
    assert(strstr(bus, "#255PDST!") && !strstr(bus, "#000P") && !strstr(bus, "#001P"));
}

static void test_alignment(void)
{
    start_alignment();
    target(160, SHI_JUE_DUI_ZHUN_BU_CHANG_MS);
    assert(strcmp(shi_jue_zhuang_tai_ming(), "APPROACH") == 0);
    assert(duo_ji_zhuang_tai[0].mu_biao == 1388 && !strstr(bus, "#000P"));
    assert(strstr(bus, "#001P") && strstr(bus, "#002P") && strstr(bus, "#003P"));
    start_alignment();
    target(205, SHI_JUE_DUI_ZHUN_CHAO_SHI_MS + 1);
    check_cancelled();
    start_alignment();
    target(160, SHI_JUE_DUI_ZHUN_CHAO_SHI_MS - SHI_JUE_DUI_ZHUN_BU_CHANG_MS);
    check_cancelled();  /* 恰好超时的居中帧也不能触发前伸 */
    start_alignment();
    ticks += K210_MU_BIAO_CHAO_SHI_MS + 1;
    K210_lun_xun();
    shi_jue_ren_wu();
    check_cancelled();

    send(&huart1, "$GRAB!");
    target(160, 100);
    assert(strcmp(shi_jue_zhuang_tai_ming(), "OPEN") == 0);
    clear_output();
    ticks += K210_MU_BIAO_CHAO_SHI_MS + 1;
    K210_lun_xun();
    shi_jue_ren_wu();
    check_cancelled();

    /* 普通逆解仍需输出底座。 */
    send(&huart1, "$KMS:0,200,15,1500!");
    assert(strstr(bus, "#000P1500") && strstr(bus, "#001P"));
    stop_after_base = 1;
    send(&huart1, "$KMS:0,200,15,1500!");
    xun_huan_chuan_kou();
    assert(!stop_after_base && strstr(host, "@STOP OK!") && !strstr(bus, "#001P"));
}

int main(void)
{
    ticks = SHI_JUE_SHANG_DIAN_YAN_SHI_MS + 1000;
    chuan_kou_chu_shi();
    ni_yun_dong_chu_shi(110, 105, 75, 190);
    test_queries();
    test_id_reply();
    test_flash();
    test_boot();
    test_timing();
    test_stop();
    test_vision_cancel();
    test_alignment();
    puts("PASS: queries, ID replies, flash, boot, timing, stop, vision cancellation, K210 alignment");
    return 0;
}
