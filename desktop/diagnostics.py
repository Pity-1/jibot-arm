# -*- coding: utf-8 -*-
"""
diagnostics.py —— 机械臂体检（状态查询 + 读回核对）

只发送状态查询、读回类指令，不写 Flash、不主动发运动指令。
但注意：打开串口时部分 USB 转串口驱动会拉 DTR/RTS 复位主控；主控上电后会执行
保存的开机动作组。运行前请确认机械臂空载、周围无障碍，舵机电源可立即断开。

用法（必须指定串口；不传时会在本机串口列表里让你选）：
    python diagnostics.py COM3

体检四项：
    ① 固件自报      ：模块名 / 8 路偏差 / 开机动作组 / 舵机电源电压
    ② 总线舵机 ID   ：扫 0~31，列出有独立应答的 ID。无法由此推断同号舵机数量。
    ③ 动作组对账    ：$PTG 读回机械臂 Flash，和本地 actions.ini 逐轴比对
    ④ 视觉模块      ：K210 是否在线、测距来源、识别状态

前提：上位机/Zide 先把串口【断开】（口不能被占用）。
"""
import os
import sys
import time

try:
    import serial
except ImportError:
    print("缺 pyserial，先跑：python -m pip install pyserial")
    sys.exit(1)

MU_LU = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, MU_LU)
import download_actions as X
from set_servo_id import id_ying_da

DUAN = None


def xuan_duan_kou():
    # /** 不猜固定 COM14：命令行指定，或在列出的本机串口里选 **/
    if len(sys.argv) > 1 and sys.argv[1].strip():
        return sys.argv[1].strip()
    try:
        import serial.tools.list_ports as lp
        kous = list(lp.comports())
        print("本机串口：")
        for p in kous:
            print("   %-8s %s" % (p.device, p.description or ""))
    except Exception:
        pass
    while True:
        kou = input("请输入串口号（例如 COM3）: ").strip()
        if kou:
            return kou


def du_shou(ser, an=0.5, zui=3.0):
    b = bytearray()
    t0 = time.time()
    sh = time.time()
    while time.time() - t0 < zui:
        n = ser.in_waiting
        if n:
            b += ser.read(n)
            sh = time.time()
        else:
            if b and (time.time() - sh) > an:
                break
            time.sleep(0.02)
    return bytes(b)


def wen(ser, cmd):
    # /** 发一条只读指令并收文本 **/
    ser.reset_input_buffer()
    ser.write(cmd.encode("ascii"))
    ser.flush()
    time.sleep(0.25)
    t = du_shou(ser).decode("utf-8", "replace").replace("\r", " ").strip()
    return t.replace(cmd, "").strip()


def main():
    global DUAN
    DUAN = xuan_duan_kou()
    print("⚠ 注意：打开串口可能经 DTR/RTS 复位主控，上电后会执行保存的开机动作组。")
    print("   请确认机械臂空载、周围无障碍，并准备好随时断开舵机电源。")
    input("确认后按回车打开串口（Ctrl+C 取消）…")
    try:
        ser = serial.Serial(DUAN, 115200, timeout=0.2)
    except Exception as e:
        print("打不开 %s：%s" % (DUAN, e))
        print("→ 先把上位机/Zide 的串口断开或关掉。")
        try:
            import serial.tools.list_ports as lp
            print("   本机串口：%s" % ([p.device for p in lp.comports()] or "无"))
        except Exception:
            pass
        return 1

    try:
        print("=" * 68)
        print(" 机械臂一键只读体检      串口 %s" % DUAN)
        print("=" * 68)
        print("打开串口，等 6 秒让单片机启动完（打开串口可能复位并运行开机组）…")
        du_shou(ser, an=0.3, zui=5.0)
        time.sleep(6.0)
        ser.reset_input_buffer()

        # ---- ① 固件自报 ----
        if wen(ser, "$CAP!") != X.NENG_LI_HUI_FU:
            print("未确认固件支持隔离读回，已取消。请先断开舵机电源并核对或升级固件。")
            return 1
        print("\n[1] 固件自报（$DRS!）")
        zben = wen(ser, "$DRS!").splitlines()
        if not any(ln.strip() == "module:Jibot1-32(HAL)" for ln in zben):
            print("未收到预期的固件自报，已停止体检。")
            return 1
        for ln in zben:
            if ln.strip():
                print("    " + ln.strip())
        print("    （battery 那行是舵机电源电压；没用电池供电时可能读 0）")

        # ---- ② 总线舵机 ID ----
        print("\n[2] 总线舵机 ID 扫描（0~31，只读）")
        zai = []
        for i in range(32):
            da = wen(ser, "#%03dPID!" % i)
            if id_ying_da(da, i):
                zai.append(i)
                print("    ID %03d 在线（应答 %s）" % (i, da))
        print("    在线 ID：%s" % (zai if zai else "（一个都没扫到）"))
        if zai == [0]:
            print("    仅收到 000 的应答，请先断电核对接线，并逐只确认 ID。")
        elif zai == list(range(0, 6)):
            print("    ✓ 000~005 均有应答，仍需单独确认没有同号舵机")
        elif zai:
            print("    ⚠ 期望是 000~005 各一个，当前是 %s" % zai)

        # ---- ③ 动作组对账 ----
        print("\n[3] 动作组读回对账（$PTG，与本地 actions.ini 比）")
        try:
            ben = X.du_ini(os.path.join(MU_LU, "actions.ini"))
            if not ben:
                raise ValueError("本地文件没有可对账的组")
            qi, zhi = min(ben), max(ben)
            ser.reset_input_buffer()
            X.fa(ser, "$PTG:%d-%d!" % (qi, zhi))
            hui = X.du_shou(ser, an_jing=1.2, zui_chang=max(30.0, (zhi - qi + 1) * 0.04))
            if not X.hui_bao_wan_zheng(hui, qi, zhi):
                print("读回不完整或数据异常，已停止体检。")
                return 2
            ban = X.qu_zhen_shu_ju(hui)
            dui = cuo = 0
            for h in sorted(ben):
                pb = tuple(ben[h].get(i, (0, 0)) for i in range(6))
                sb = ban.get(h)
                qb = tuple(sb.get(i, (0, 0)) for i in range(6)) if sb else None
                if qb == pb and set(sb) == set(ben[h]):
                    dui += 1
                else:
                    cuo += 1
                    if cuo <= 6:
                        print("    G%04d  板上 %s  本地 %s" % (h, qb, pb))
            print("    一致 %d 组 / 不一致 %d 组（共 %d 组）" % (dui, cuo, len(ben)))
            if cuo:
                print("    → 用 python download_actions.py actions.ini 重新下装")
        except (OSError, ValueError) as e:
            print("    对账失败：%s" % e)
            return 2

        # ---- ④ 视觉 ----
        print("\n[4] K210 视觉（$VSTA!）")
        print("    " + wen(ser, "$VSTA!"))
        print("    （frames=0 表示 K210 没接或没在跑）")

        print("\n" + "=" * 68)
        print(" 体检结束。只发过状态/读回指令，未主动发运动指令；")
        print(" 但打开串口可能已复位主控并执行开机动作组，请以实际观察为准。")
        print("=" * 68)
        return 2 if cuo else 0
    finally:
        ser.close()


if __name__ == "__main__":
    sys.exit(main())
