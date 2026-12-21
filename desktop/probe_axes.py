# -*- coding: utf-8 -*-
"""
逐轴试探 —— 一节一节动，每节动之前先提示，你按回车它才动，你边看边记。

用法：
    python probe_axes.py COM3

注意：打开串口时部分驱动会拉 DTR/RTS 复位主控，上电后会执行保存的开机动作组。
运行前请确认机械臂空载、周围无障碍、舵机电源可随时断开。

前提：上位机要先把串口"断开"（或关掉），否则口被占用打不开。

它做什么：
    1) 先全体回中位（6 个轴都到 1500us，机械臂站直）
    2) 从轴0到轴5，每节：
         - 屏上打一行大字提示"现在动哪一节"
         - 等你按回车
         - 慢速往正方向走 40°，停 2.5 秒
         - 慢速回中位
    3) 结束后打一张表，你照着告诉我"哪几节真的动了"

安全：全程只有 ±40°，慢速（1.2 秒），每节走完自动回中位。
      手放在电源开关上，随时可以断电。
"""
import sys
import time
import serial

DUAN = None
ZHOU = [(0, "底座旋转"), (1, "大臂"), (2, "小臂"), (3, "腕俯仰"),
        (4, "腕部旋转"), (5, "夹爪")]
BU = 300          # ±300us ≈ ±40°（270° 舵机）
T_MS = 1200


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
    return buf.decode("utf-8", "replace").replace("\r", " ").strip()


def fa(ser, id_, pwm, t):
    ser.write(("#%03dP%04dT%04d!" % (id_, pwm, t)).encode("ascii"))
    ser.flush()
    return du_shou(ser)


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
    input("确认后按回车打开串口（Ctrl+C 取消）…")
    try:
        ser = serial.Serial(DUAN, 115200, timeout=0.2)
    except Exception as e:
        print("打不开 %s：%s" % (DUAN, e))
        print("→ 先把上位机的【断开】点掉，或关掉上位机/Zide。")
        return 1
    try:
        print("打开 %s，等 6 秒让单片机启动完…" % DUAN)
        du_shou(ser, an=0.3, zui=5.0)
        time.sleep(6.0)
        ser.reset_input_buffer()
        print("固件自报：%s" % du_shou(ser, an=0.6, zui=3.0))
        ans = input("\n接下来会发 $DJR! 让 6 个轴回中位；输入 y 并回车才发送（其它=取消）: ").strip().lower()
        if ans != "y":
            print("已取消：没有发送回中位或试探指令。")
            return 0
        print("先把 6 个轴都放回中位…")
        for i, _ in ZHOU:
            fa(ser, i, 1500, 1500)
            time.sleep(0.1)
        time.sleep(2.0)
        print("好，开始逐节试探。手放在电源开关上。\n")

        jie_guo = []
        for i, nm in ZHOU:
            input(">>> 下一个：【轴%d %s】—— 盯着这一节，按回车让它动 40° …" % (i, nm))
            hui = fa(ser, i, 1500 + BU, T_MS)
            time.sleep(2.6)
            fa(ser, i, 1500, T_MS)
            time.sleep(1.8)
            print("    已回中位。  回显=%s" % hui)
            a = input("    这一节动了吗？(y=动了 / n=没动 / 回车=不确定) : ").strip().lower()
            jie_guo.append((i, nm, a))
            print()

        print("=" * 56)
        print("结果：")
        for i, nm, a in jie_guo:
            print("   轴%d %-8s %s" % (i, nm, {"y": "动了 ✓", "n": "没动 ✗"}.get(a, "不确定 ?")))
        print("=" * 56)
        print("把这张表发我，我据此判断是供电、接线还是板子的问题。")
        return 0
    finally:
        ser.close()


if __name__ == "__main__":
    sys.exit(main())
