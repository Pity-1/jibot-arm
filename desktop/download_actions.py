# -*- coding: utf-8 -*-
# /**
#  * ============================================================================
#  *  把 Zide 格式的动作组文件（如 actions.ini）下装进机械臂 Flash
#  * ----------------------------------------------------------------------------
#  *  为什么需要它：
#  *    Zide 的动作组 ini 里一帧是 **32 个槽位**（约 490 字节），
#  *    但固件里单个动作组槽只有 **256 字节**（DONG_ZUO_ZU_SIZE=0x100）。
#  *    直接把 32 槽整帧发过去会**越界覆盖相邻动作组**。
#  *    本工具只渲染前 6 个轴（约 97 字节）——和上位机「下装并执行」走的是同一套报文。
#  *
#  *  用法：
#  *      python download_actions.py "actions.ini"
#  *      python download_actions.py actions.ini --port COM3
#  *      python download_actions.py actions.ini --dry        # 只看要发什么，不连串口
#  *      python download_actions.py actions.ini --no-beifen  # 跳过备份（不建议）
#  *
#  *  安全说明：
#  *    1) 本工具查询状态、下装和读回动作。打开串口可能经 DTR/RTS
#  *       复位主控，上电后会执行保存的开机动作组，运行前务必确认机械臂空载；
#  *    2) 默认写入前发 `$PTG:起-止!` 备份整个范围。回包缺行、异常或保存失败时中止。
#  *    3) 校验预留区间与固件版本，逐帧写入且必须收到独立的 A 确认。
#  *    4) 写完自动 `$PTG` 读回，和源文件逐轴比对。
#  * ============================================================================
#  **/
import argparse
from datetime import datetime
import io
import os
import re
import sys
import time

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    print("缺 pyserial，先跑：python -m pip install pyserial")
    sys.exit(1)

BO_TE_LU = 115200
QI_DONG_DENG_S = 5.0        # 打开串口可能复位单片机，等它启动完
ZHOU_NUM = 6                # 机械臂实际轴数（只写这 6 路）
ZHEN_CHANG_MAX = 255        # 一帧报文的字节上限（固件槽位 256）
JIAN_GE_S = 0.40            # 每帧之间的间隔（Zide 用 0.30，留点余量）

NENG_LI_HUI_FU = "@CAP:JIBOT-2!"
RE_DONG_ZUO = re.compile(r"^G(\d+)=(.*)$")
RE_CAO_WEI = re.compile(r"#(\d{3})P(\d{4})T(\d{4})!")


def du_ini(lu):
    # /** 读出 ini 里的每一组动作：G 号 -> {槽位: (pwm, time)} **/
    with io.open(lu, "r", encoding="utf-8", errors="replace") as f:
        return jie_xi_ini(f)


def jie_xi_ini(hang_lie):
    dong = {}
    for hang in hang_lie:
        pi = RE_DONG_ZUO.match(hang.strip())
        if not pi:
            continue
        hao = int(pi.group(1))
        yuan = pi.group(2).strip()
        if not 0 <= hao <= 2047 or hao in dong or not yuan.startswith("{G%04d#" % hao) or not yuan.endswith("}"):
            raise ValueError("G%04d 组号越界、重复或与帧内容不符" % hao)
        # 与网页端共用槽位顺序。忽略末尾重复 ID 的占位槽，缺轴不能补成回中动作。
        cao = {}
        pos = 6
        for i in range(ZHOU_NUM):
            c = RE_CAO_WEI.match(yuan, pos)
            if not c or int(c.group(1)) != i or not 500 <= int(c.group(2)) <= 2500:
                raise ValueError("G%04d 的前六个槽位需为轴 000~005，脉宽 500~2500" % hao)
            cao[i] = (int(c.group(2)), int(c.group(3)))
            pos = c.end()
        dong[hao] = cao
    return dong


def du_xia_zai_ku(lu):
    import jibot_controller as ui
    ku = ui.Dong_Zuo_Ku(dong_zuo_lu=lu)
    chong = ui.jian_cha_bao_liu_quyu(ku)
    if chong:
        raise ValueError(ui.bao_liu_chong_tu_wen_an(chong))
    # 使用同一次载入的内容，避免区间检查后又从磁盘读取到另一版。
    dong = jie_xi_ini(ku.dong_zuo_hang)
    for g in ui.GU_DING_DONG_ZUO:
        for h in range(g["start"], g["end"] + 1):
            if h not in dong:
                raise ValueError("预留动作%s缺少 G%04d，已阻止下装" % (g["name"], h))
    return dong


def gou_zhen(hao, cao):
    # /** 只渲染前 6 个轴：<G0003#000P1500T1000!…> **/
    s = "<G%04d" % hao
    for i in range(ZHOU_NUM):
        pwm, t = cao[i]
        s += "#%03dP%04dT%04d!" % (i, pwm, t)
    s += ">"
    return s


def zhao_duan_kou():
    kous = list(list_ports.comports())
    if not kous:
        print("没找到串口，确认 USB 线插好、驱动装好。")
        sys.exit(1)
    ch340 = [p for p in kous if "1A86" in (p.hwid or "").upper()]
    if len(ch340) == 1:
        return ch340[0].device
    if len(kous) == 1:
        return kous[0].device
    print("找到多个串口，请用 --port 指定：")
    for p in kous:
        print("   %-8s %s" % (p.device, p.description))
    sys.exit(1)


def du_shou(ser, an_jing=0.8, zui_chang=8.0):
    # /** 读到"安静"为止（连续 an_jing 秒没有新字节就停） **/
    buf = bytearray()
    t0 = time.time()
    shang_ci = time.time()
    while time.time() - t0 < zui_chang:
        n = ser.in_waiting
        if n:
            buf += ser.read(n)
            shang_ci = time.time()
        else:
            if buf and (time.time() - shang_ci) > an_jing:
                break
            time.sleep(0.02)
    return buf.decode("utf-8", "replace")


def fa(ser, wen):
    ser.write(wen.encode("ascii"))
    ser.flush()


def hui_bao_wan_zheng(wen_ben, qi, zhi):
    # 固件为每个槽输出一行，空槽也是一行。禁止用 strip() 消去尾部空槽。
    hang = wen_ben.split("\r\n")
    if len(hang) != zhi - qi + 2 or hang[-1] != "":
        return False
    for h, s in enumerate(hang[:-1], qi):
        if s and not re.fullmatch(r"\{G%04d(?:#[0-9]{3}P[0-9]{4}T[0-9]{4}!)+\}" % h, s):
            return False
    return True


def qu_zhen_shu_ju(wen_ben):
    # /** 从 $PTG 读回的文本里，把每组动作解析成 {组号: {轴: (pwm,time)}} **/
    out = {}
    for hang in wen_ben.splitlines():
        hang = hang.strip()
        m = re.search(r"\{G(\d+)", hang)
        if not m:
            continue
        hao = int(m.group(1))
        cao = {}
        for c in RE_CAO_WEI.finditer(hang):
            i = int(c.group(1))
            if i in cao:
                raise ValueError("G%04d 含重复的轴号 %03d" % (hao, i))
            cao[i] = (int(c.group(2)), int(c.group(3)))
        out[hao] = cao
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ini")
    ap.add_argument("--port", default=None)
    ap.add_argument("--dry", action="store_true", help="只打印报文，不连串口")
    ap.add_argument("--no-beifen", action="store_true", help="不备份旧动作组")
    a = ap.parse_args()

    if not os.path.exists(a.ini):
        print("找不到文件：%s" % a.ini)
        return 1

    try:
        dong = du_xia_zai_ku(a.ini)
    except (ValueError, OSError) as e:
        print("无法下装：%s" % e)
        return 1
    if not dong:
        print("这个文件里没解析到任何 G 组。")
        return 1
    hao_lie = sorted(dong)
    print("=" * 66)
    print(" 要下装：%s" % os.path.basename(a.ini))
    print(" 共 %d 组：G%04d ~ G%04d（只写前 %d 个轴）"
          % (len(hao_lie), hao_lie[0], hao_lie[-1], ZHOU_NUM))
    print("=" * 66)

    # 逐组生成报文，顺便做长度检查
    bao = {h: gou_zhen(h, dong[h]) for h in hao_lie}
    tai_chang = [h for h, s in bao.items() if len(s) > ZHEN_CHANG_MAX]
    if tai_chang:
        print("!! 有帧超过 %d 字节，会被固件拒收：%s" % (ZHEN_CHANG_MAX, tai_chang))
        return 1
    print("报文长度：%d ~ %d 字节（固件槽位 256）"
          % (min(len(s) for s in bao.values()), max(len(s) for s in bao.values())))

    if a.dry:
        for h in hao_lie[:3]:
            print("   G%04d -> %s" % (h, bao[h]))
        print("   ...（--dry 模式，没有连串口、没有写入）")
        return 0

    duan = a.port or zhao_duan_kou()
    print("\n串口：%s @ %d" % (duan, BO_TE_LU))
    print("⚠ 注意：打开串口可能经 DTR/RTS 复位主控，上电后会执行保存的开机动作组。")
    print("   请确认机械臂空载、周围无障碍，并准备好随时断开舵机电源。")
    input("确认后按回车打开串口（Ctrl+C 取消）…")
    try:
        ser = serial.Serial(duan, BO_TE_LU, timeout=0.2)
    except Exception as e:
        print("打不开串口：%s" % e)
        print("（如果 Zide / 上位机正开着这个口，先把它们断开）")
        return 1

    try:
        print("已打开串口，等 %.0f 秒让单片机启动完（打开串口可能复位它）…" % QI_DONG_DENG_S)
        du_shou(ser, an_jing=0.3, zui_chang=QI_DONG_DENG_S)
        time.sleep(QI_DONG_DENG_S)
        ser.reset_input_buffer()

        # ---- 1) 旧版状态查询或读回可能把动作帧送上总线，必须先确认新协议 ----
        fa(ser, "$CAP!")
        if du_shou(ser, an_jing=0.2, zui_chang=2.0).strip() != NENG_LI_HUI_FU:
            print("未确认固件支持隔离读回，已取消。请先断开舵机电源并核对或升级固件。")
            return 1
        fa(ser, "$DRS!")
        zben = du_shou(ser, an_jing=0.6, zui_chang=4.0)
        print("\n[1] 板上固件自报：")
        for ln in zben.strip().splitlines():
            print("    " + ln)
        if "module:Jibot1-32(HAL)" not in zben.splitlines():
            print("未收到预期的固件自报，停止下装。")
            return 1

        # ---- 2) 备份 ----
        qi, zhi = hao_lie[0], hao_lie[-1]
        bei_cmd = "$PTG:%d-%d!" % (qi, zhi)
        chao_shi = max(30.0, (zhi - qi + 1) * 0.04)
        if not a.no_beifen:
            fa(ser, bei_cmd)
            jiu = du_shou(ser, an_jing=1.2, zui_chang=chao_shi)
            if not hui_bao_wan_zheng(jiu, qi, zhi):
                print("旧动作组读回不完整或格式异常，未备份，已取消下装。")
                return 1
            jiu_shu = len(qu_zhen_shu_ju(jiu))
            p = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "actions-backup-%s.txt" % datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
            with io.open(p, "x", encoding="utf-8", newline="") as f:
                f.write("下装前的机械臂 Flash 动作组（%s，空行表示该组为空）\r\n" % bei_cmd)
                f.write("固件自报：%s\r\n\r\n" % zben.strip())
                f.write(jiu)
            print("\n[2] 旧动作组已备份到：%s（%d 个有数据的组）" % (p, jiu_shu))

        # ---- 3) 下装 ----
        print("\n[3] 开始下装（升序，只写前 6 轴）…")
        t0 = time.time()
        for h in hao_lie:
            ser.reset_input_buffer()
            fa(ser, bao[h])
            hui = du_shou(ser, an_jing=0.10, zui_chang=1.5)
            if hui.strip() != "A":
                print("    G%04d 未收到 A 确认（回包=%r）→ 停下，不继续写，也不执行任何动作组" % (h, hui.strip()[:80]))
                return 1
            print("    G%04d  %s   %s" % (h, bao[h][:34] + "…", "OK"))
            time.sleep(JIAN_GE_S)
        print("    共 %d 组，用时 %.1f 秒" % (len(hao_lie), time.time() - t0))

        # ---- 4) 读回校验 ----
        print("\n[4] 读回校验（$PTG）…")
        time.sleep(0.3)
        ser.reset_input_buffer()
        fa(ser, bei_cmd)
        hui = du_shou(ser, an_jing=1.5, zui_chang=chao_shi)
        if not hui_bao_wan_zheng(hui, qi, zhi):
            print("下装后读回不完整或格式异常，未能确认写入结果，请勿执行。")
            return 2
        shi = qu_zhen_shu_ju(hui)

        dui = 0
        cuo = []
        for h in hao_lie:
            ben_di = dong[h]
            shi_cao = shi.get(h)
            if not shi_cao:
                cuo.append("G%04d 读不到" % h)
                continue
            cha = []
            if set(shi_cao) != set(ben_di):
                cha.append("轴号与本地不一致")
            for i in range(ZHOU_NUM):
                a_pwm, a_t = ben_di[i]
                b_pwm, b_t = shi_cao.get(i, (0, 0))
                if a_pwm != b_pwm or a_t != b_t:
                    cha.append("轴%d PWM %d≠%d / 时间 %d≠%d" %
                               (i, a_pwm, b_pwm, a_t, b_t))
            if cha:
                cuo.append("G%04d " % h + " ".join(cha))
            else:
                dui += 1

        print("    逐组逐轴比对：%d / %d 组一致" % (dui, len(hao_lie)))
        if cuo:
            print("    !! 不一致的组：")
            for c in cuo[:12]:
                print("       " + c)
            print("校验失败，请勿执行动作组。")
            return 2
        print("    ✓ 轴号、脉宽和时间均与本次写入的六轴数据一致")
        print("\n" + "=" * 66)
        print(" 完事。本工具没有发运动指令；但打开串口可能已复位主控并执行开机动作组。")
        print(" 要试动作时请单独确认安全后按顺序来：")
        print("   $DGS:16!        单组：跑 G0016")
        print("   $DGT:16-19,1!   区间：跑 G0016~G0019 一遍")
        print("=" * 66)
        return 0
    except ValueError as e:
        print("读回格式异常，已停止，请勿执行动作组。%s" % e)
        return 2
    except OSError as e:
        print("备份或串口操作失败，已停止。请核对设备状态和备份文件：%s" % e)
        return 1
    finally:
        ser.close()


if __name__ == "__main__":
    sys.exit(main())
