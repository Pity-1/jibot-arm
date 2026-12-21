# -*- coding: utf-8 -*-
"""
把总线舵机的 ID 改成 000~005（从下往上），修"6 个舵机 ID 全是 000"的问题。

用法：
    python set_servo_id.py COM3

注意：打开串口时部分驱动会拉 DTR/RTS 复位主控，上电后会执行保存的开机动作组。
运行前请确认机械臂空载、周围无障碍、舵机电源可随时断开。

前提：
    * 上位机/Zide 要先把串口"断开"（口不能被占用）
    * 板子上的固件会把收到的指令原样转发到总线，所以从电脑发就能直接改舵机

仅处理原 ID 均为 000 的情况。每一步先断开舵机电源，再单独接一只，恢复供电后查询。
已经是目标 ID 的舵机会跳过写入。仅有主控回显不能确认 ID，需用厂商工具独立核对。
如果单只舵机无法独立接线和固定，请勿运行该工具。
"""
import sys
import time

import serial

from download_actions import NENG_LI_HUI_FU

DUAN = None


def du_shou(ser, an=0.4, zui=3.0):
    buf = bytearray()
    t0 = time.time()
    shang = time.time()
    while time.time() - t0 < zui:
        n = ser.in_waiting
        if n:
            buf += ser.read(n)
            shang = time.time()
        else:
            if buf and (time.time() - shang) > an:
                break
            time.sleep(0.02)
    return bytes(buf)


def fa(ser, wen):
    ser.reset_input_buffer()
    ser.write(wen.encode("ascii"))
    ser.flush()
    hui = du_shou(ser, an=0.5, zui=2.5)
    return hui.decode("utf-8", "replace").strip()


def id_ying_da(hui, ji_id):
    # 回显 #000PID! 与舵机的 #000P 需分开，不能按前缀判断。
    cmd = "#%03dPID!" % ji_id
    da = "#%03dP" % ji_id
    return hui.replace(cmd, "").strip() in (da, da + "!")


def du_id(ser, ji_id):
    return id_ying_da(fa(ser, "#%03dPID!" % ji_id), ji_id)


def gai_yi_zhi(ser, xin):
    if du_id(ser, xin):
        print("已读到目标 ID %03d，跳过写入。" % xin)
        return True
    if xin == 0 or not du_id(ser, 0):
        print("未收到该舵机的独立 ID 应答，未写入。")
        return False
    if input("确认仅接一只，输入 %03d 将 000 改为该 ID，其它输入退出：" % xin).strip() != "%03d" % xin:
        print("未确认，已取消写入。")
        return False
    fa(ser, "#000PID%03d!" % xin)
    time.sleep(0.4)
    if not du_id(ser, xin):
        print("已尝试写入，未读到目标 ID %03d。请勿再接其它舵机。" % xin)
        return False
    print("已读回目标 ID %03d。" % xin)
    return True


def dong(ser, id_, pwm, t):
    return fa(ser, "#%03dP%04dT%04d!" % (id_, pwm, t))


BIAO = ("底座", "大臂", "小臂", "腕俯仰", "腕部旋转", "夹爪")


def main():
    global DUAN
    if len(sys.argv) > 1 and sys.argv[1].strip():
        DUAN = sys.argv[1].strip()
    else:
        try:
            from serial.tools import list_ports
            kous = list(list_ports.comports())
            print("本机串口：")
            for p in kous:
                print("   %-8s %s" % (p.device, p.description or ""))
        except Exception:
            pass
        while not DUAN:
            DUAN = input("请输入串口号（例如 COM3）: ").strip()
    print("⚠ 注意：打开串口可能经 DTR/RTS 复位主控，上电后会执行保存的开机动作组。")
    print("   请确认机械臂空载、周围无障碍，并准备好随时断开舵机电源。")
    input("请先断开舵机电源，保持主控通电。确认后按回车打开串口（Ctrl+C 取消）…")
    try:
        ser = serial.Serial(DUAN, 115200, timeout=0.2)
    except Exception as e:
        print("打不开 %s：%s" % (DUAN, e))
        print("→ 先把上位机/Zide 的串口断开或关掉。")
        return 1
    try:
        print("=" * 66)
        print(" 修总线舵机 ID（000~005）     串口 %s" % DUAN)
        print("=" * 66)
        print("打开串口，等 6 秒让单片机启动完…")
        du_shou(ser, an=0.3, zui=5.0)
        time.sleep(6.0)
        ser.reset_input_buffer()
        if fa(ser, "$CAP!") != NENG_LI_HUI_FU:
            print("未确认新版固件，已取消。请先核对或升级固件。")
            return 1

        for i, nm in enumerate(BIAO):
            print("第 %d/%d 步，%s 的目标 ID 为 %03d。" % (i + 1, len(BIAO), nm, i))
            input("断开舵机电源，单独接好并固定【%s】，恢复供电后按回车查询：" % nm)
            if not gai_yi_zhi(ser, i):
                print("已停止。请断开舵机电源核对接线，必要时使用厂商工具逐只核验。")
                return 1

        print("六只舵机均已单独读到目标 ID。试动会真实驱动舵机。")
        ans = input("断开舵机电源后接回全部舵机，确认空载、周围无障碍。恢复供电后输入 y 试动，其它输入退出：").strip().lower()
        if ans != "y":
            print("已跳过试动，未发送运动指令。")
            return 0
        if not all(du_id(ser, i) for i in range(len(BIAO))):
            print("未能在整条总线上确认全部 ID，已取消试动。")
            return 1
        print("请观察是否每次只动一节。")
        for i, nm in enumerate(BIAO):
            print("   #%03dP1620T800!  → %s 应该动一下" % (i, nm))
            dong(ser, i, 1620, 800)
            time.sleep(1.0)
            dong(ser, i, 1500, 800)
            time.sleep(1.0)
        print()
        print("=" * 66)
        print("如果上面 6 次分别只动了一节 —— ID 修好了，问题解决。")
        print("若有多节同时动或不动，请断电后检查接线与 ID。")
        print("=" * 66)
        return 0
    except (KeyboardInterrupt, EOFError):
        print("\n已中断。")
        return 1
    finally:
        ser.close()


if __name__ == "__main__":
    sys.exit(main())
