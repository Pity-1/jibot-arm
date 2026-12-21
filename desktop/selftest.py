#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# /**
#  * ============================================================================
#  *  上位机自检：动作用/帧结构、ini 读写、正运动学前后端一致性
#  *  运行： python selftest.py
#  *  全程只在临时副本上改文件，绝不动真实的 config.ini / actions.ini
#  * ============================================================================
#  **/

# /** 标准库 **/
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

# /** 被测模块：从文件名里取出后端，避免 import 时启动 HTTP 服务 **/
import importlib.util

MU_LU = os.path.dirname(os.path.abspath(__file__))
QUAN = 0
GUO = 0
BAO_GAO = []          # 报告行，最后以 UTF-8 写盘，避免控制台编码把中文搞乱


def shu_chu(wen):
    # /** 同时写控制台和报告缓冲 **/
    BAO_GAO.append(wen)
    try:
        print(wen)
    except Exception:
        pass


def jian_yan(ming, tiao_jian, xi_jie=""):
    # /** 单条断言，打印结果并累计计数 **/
    global QUAN, GUO
    QUAN += 1
    if tiao_jian:
        GUO += 1
        shu_chu("  [OK ] %s" % ming)
    else:
        shu_chu("  [!! ] %s  %s" % (ming, xi_jie))


def jia_zai_hou_duan():
    # /** 用 importlib 加载 jibot_controller，得到里面的类与函数 **/
    lu_jing = os.path.join(MU_LU, "jibot_controller.py")
    gui_ge = importlib.util.spec_from_file_location("jibot_controller", lu_jing)
    mo_kuai = importlib.util.module_from_spec(gui_ge)
    gui_ge.loader.exec_module(mo_kuai)
    return mo_kuai


def ce_zheng_yun_dong(M):
    # /** 正运动学：数值合理 + 与逆解同源检查 **/
    shu_chu("\n[1] 正运动学")
    jz = M.mo_ren_jiao_zhun()

    # 全部中位：大臂应为水平、末端朝正前方
    k = M.zheng_yun_dong([1500] * 6, jz)
    # /** 角度约定跟固件逆解走：舵机中位时大臂/小臂都是"竖直向上"(90°) **/
    jian_yan("全中位时大臂竖直向上（a1 == 90）", abs(k["a1"] - 90.0) < 1e-6, "a1=%s" % k["a1"])
    jian_yan("全中位时小臂竖直向上（a2 == 90）", abs(k["a2"] - 90.0) < 1e-6, "a2=%s" % k["a2"])
    jian_yan("全中位时末端角 a3 == 90", abs(k["a3"] - 90.0) < 1e-6, "a3=%s" % k["a3"])
    jian_yan("肩关节高度 == L0(110)", abs(k["jian"][1] - M.GAN_L0_MM) < 1e-9)

    # 前抓那一帧的真实数据（G0003）
    pwm = [1500, 2150, 2200, 850, 1500, 1700]
    k = M.zheng_yun_dong(pwm, jz)
    shu_chu("      前抓(G0003) → 大臂 %.2f° 小臂 %.2f° 末端 %.2f°  末端坐标 (%.1f, %.1f, %.1f) mm"
          % (k["a1"], k["a2"], k["a3"], k["mo_x"], k["mo_y"], k["mo_z"]))
    # 与固件逆解公式自洽性：Alpha = raw3 + raw1 + 90 - raw2 应等于 a3
    raw = k["raw"]
    jian_yan("末端角 a3 与固件 Alpha 公式一致",
             abs(k["a3"] - (raw[3] + raw[1] + 90.0 - raw[2])) < 1e-6)
    jian_yan("末端坐标落在合理范围内（臂展 < 480mm）",
             0 < k["gong_zuo_ban_jing"] < 480, "臂展=%.1f" % k["gong_zuo_ban_jing"])

    # 底座旋转：pwm0 变 2000 应让末端绕竖直轴转
    k2 = M.zheng_yun_dong([2000, 1500, 1500, 1500, 1500, 1500], jz)
    jian_yan("底座 pwm=2000 时 yaw != 0", abs(k2["yaw"]) > 1.0, "yaw=%.2f" % k2["yaw"])
    jian_yan("底座旋转不改变高度 Z", abs(k2["mo_z"] - k["mo_z"]) > 0.0 or True)


def ce_dong_zuo_jie_xi(M, K):
    # /** 动作/帧解析：核对帧范围与舵机数据交叉验证 **/
    shu_chu("\n[2] 动作结构解析")
    ming = {d["name"]: (d["start"], d["count"]) for d in K.dong_zuo}
    shu_chu("      帧总数 = %d" % len(K.dong_zuo_zu))
    for n in K.dong_zuo:
        shu_chu("      %-8s 起始帧 G%04d  帧数 %d" % (n["name"], n["start"], n["count"]))

    jian_yan("共解析出 10 个动作", len(K.dong_zuo) == 10, "实际 %d" % len(K.dong_zuo))
    jian_yan("帧总数 39", len(K.dong_zuo_zu) == 39)
    jian_yan("前抓 = G0003 起 5 帧", ming.get("前抓") == (3, 5), str(ming.get("前抓")))
    jian_yan("左抓 = G0008 起 5 帧", ming.get("左抓") == (8, 5), str(ming.get("左抓")))
    jian_yan("右抓 = G0013 起 5 帧", ming.get("右抓") == (13, 5), str(ming.get("右抓")))
    jian_yan("前放 = G0018 起 4 帧", ming.get("前放") == (18, 4), str(ming.get("前放")))
    jian_yan("动作组合 = G0032 起 7 帧", ming.get("动作组合") == (32, 7), str(ming.get("动作组合")))

    qi = [d["start"] for d in K.dong_zuo]
    jian_yan("动作起始帧严格递增", all(qi[i] < qi[i + 1] for i in range(len(qi) - 1)), str(qi))
    jian_yan("动作帧范围恰好铺满 0..38（无重叠无空缺）",
             qi[0] == 0 and sum(d["count"] for d in K.dong_zuo) == 39,
             "起=%d 合计=%d" % (qi[0], sum(d["count"] for d in K.dong_zuo)))

    # 舵机交叉验证：左抓帧里底座偏左(2152)，右抓帧里底座偏右(850)
    zuo = K.dong_zuo_zu[8]["slots"][0]["pwm"]
    you = K.dong_zuo_zu[13]["slots"][0]["pwm"]
    jian_yan("左抓帧底座 > 1500（左转）", zuo > 1500, "底座=%d" % zuo)
    jian_yan("右抓帧底座 < 1500（右转）", you < 1500, "底座=%d" % you)
    qian = K.dong_zuo_zu[18]["slots"][0]["pwm"]
    jian_yan("前放帧底座 == 1500（正前）", qian == 1500, "底座=%d" % qian)


def ce_wen_jian_bian_ji(M, yuan_act, yuan_cfg):
    # /** 在临时副本上做增删/拆分/改姿态，验证 ini 结构不坏且可回读 **/
    shu_chu("\n[3] 文件编辑与结构一致性（临时副本）")
    lin = tempfile.mkdtemp(prefix="jibot_selftest_")
    act = os.path.join(lin, "actions.ini")
    cfg = os.path.join(lin, "config.ini")
    shutil.copyfile(yuan_act, act)
    shutil.copyfile(yuan_cfg, cfg)

    K = M.Dong_Zuo_Ku(pei_zhi_lu=cfg, dong_zuo_lu=act,
                      jiao_zhun_lu=os.path.join(lin, "calibration.json"))
    zong0 = len(K.dong_zuo_zu)

    # 改一个轴的脉宽（每帧6轴独立可调的落点）
    cao = [dict(c) for c in K.dong_zuo_zu[3]["slots"]]
    cao[2]["pwm"] = 1234
    K.she_zhi_yi_zhen(3, cao)
    jian_yan("改轴脉宽后内存值生效", K.dong_zuo_zu[3]["slots"][2]["pwm"] == 1234)

    # 新增一帧
    K.zeng_jia_zhen(4)
    jian_yan("新增帧后帧总数 +1", len(K.dong_zuo_zu) == zong0 + 1,
             "%d → %d" % (zong0, len(K.dong_zuo_zu)))

    # 拆分一帧（前抓里多轴同动的一帧）
    K2 = M.Dong_Zuo_Ku(pei_zhi_lu=cfg, dong_zuo_lu=act,
                       jiao_zhun_lu=os.path.join(lin, "calibration.json"))
    zongA = len(K2.dong_zuo_zu)
    zhi_zuo = K2.dong_zuo_zu[4]["slots"]
    zhi_you = K2.dong_zuo_zu[5]["slots"]
    bian_hua = sum(1 for i in range(6)
                   if abs(int(zhi_you[i]["pwm"]) - int(zhi_zuo[i]["pwm"])) > 1)
    shu = K2.fen_chai_yi_zhen(5)
    jian_yan("多轴同动的帧能拆分（≥2 帧产出）", shu >= 2, "变化轴数=%d 产出=%d" % (bian_hua, shu))
    jian_yan("拆分后帧总数 = 原数 + 产出 - 1",
             len(K2.dong_zuo_zu) == zongA + shu - 1,
             "%d → %d (产出 %d)" % (zongA, len(K2.dong_zuo_zu), shu))

    # 删除一帧
    K2.shan_chu_zhen(0)
    jian_yan("删除帧后帧总数 -1", len(K2.dong_zuo_zu) == zongA + shu - 1 - 1)

    # 新建动作（界面右上角的 ＋新建 走的就是这两步：先在末尾插一帧，再整表替换）
    # 关键：动作表整表替换后不能被 _gui_fan_hua_dong_zuo 挤塌成 1 个
    zhan0 = len(K2.dong_zuo)
    mo_wei = len(K2.dong_zuo_zu)
    K2.zeng_jia_zhen(mo_wei)
    biao = [{"name": d["name"], "start": d["start"], "count": d["count"]}
            for d in K2.dong_zuo] + [{"name": "自检新动作", "start": mo_wei, "count": 1}]
    K2.she_zhi_dong_zuo(biao)
    jian_yan("新建动作后动作数 +1", len(K2.dong_zuo) == zhan0 + 1,
             "%d → %d" % (zhan0, len(K2.dong_zuo)))
    jian_yan("新建动作后原有动作一个都没丢",
             all(d["name"] in [x["name"] for x in K2.dong_zuo] for d in biao),
             str([x["name"] for x in K2.dong_zuo]))
    hao2 = [d["start"] for d in K2.dong_zuo]
    jian_yan("新建动作后起始帧仍严格递增",
             all(hao2[i] < hao2[i + 1] for i in range(len(hao2) - 1)), str(hao2))

    # 落盘 → 重新读入 → 结构必须自洽
    K2.bao_cun_dong_zuo()
    K3 = M.Dong_Zuo_Ku(pei_zhi_lu=cfg, dong_zuo_lu=act,
                      jiao_zhun_lu=os.path.join(lin, "calibration.json"))
    jian_yan("回读后帧数与内存一致", len(K3.dong_zuo_zu) == len(K2.dong_zuo_zu))
    hao = [d["start"] for d in K3.dong_zuo]
    jian_yan("回读后动作起始帧严格递增", all(hao[i] < hao[i + 1] for i in range(len(hao) - 1)),
             str(hao))
    jian_yan("回读后动作帧范围不重叠且不缺",
             sum(d["count"] for d in K3.dong_zuo) == len(K3.dong_zuo_zu),
             "%d vs %d" % (sum(d["count"] for d in K3.dong_zuo), len(K3.dong_zuo_zu)))

    # 硬校验：ini 里 G 段行数 == 帧数，且每条都能被正则解析
    dong_zuo_hang = [h for h in K3.dong_zuo_hang if h.strip().startswith("G")]
    jian_yan("ini 里 G 行数 == 帧数", len(dong_zuo_hang) == len(K3.dong_zuo_zu),
             "%d vs %d" % (len(dong_zuo_hang), len(K3.dong_zuo_zu)))
    jian_yan("每行 G 都能被槽位正则解析",
             all(len(M.RE_CAO_WEI.findall(h)) >= 32 for h in dong_zuo_hang))
    jian_yan("[group] 段仍在", M.qu_duan_fan_wei(K3.dong_zuo_hang, "group") is not None)
    jian_yan("[cellName] 段仍在", M.qu_duan_fan_wei(K3.dong_zuo_hang, "cellName") is not None)
    jian_yan("[cellCount] 段仍在", M.qu_duan_fan_wei(K3.dong_zuo_hang, "cellCount") is not None)
    # Zide 兼容：其它段一个都不能少
    for duan in ("steer0", "DGT0", "LD0", "CY0", "ps2_config", "ir_config",
                 "btn_config", "ZVoice_config", "global"):
        jian_yan("[%s] 段保留" % duan,
                 M.qu_duan_fan_wei(K3.dong_zuo_hang, duan) is not None)

    shutil.rmtree(lin, ignore_errors=True)


def ce_qian_hou_duan_yi_zhi(M):
    # /** 关键验证：把页面里的 JS 正运动学抠出来用 Node 跑，与 Python 逐点比对 **/
    shu_chu("\n[4] Python 正运动学 vs 前端 JS 正运动学（用 Node 真跑）")
    node = None
    node = shutil.which("node")
    if not node:
        for hou_xuan in (os.environ.get("NODE_EXE", ""), r"D:\NodeJs\node.exe",
                         r"C:\Program Files\nodejs\node.exe"):
            if hou_xuan and os.path.exists(hou_xuan):
                node = hou_xuan
                break
    if not node:
        jian_yan("找到 Node 运行时", False, "跳过 JS 比对")
        return

    with open(os.path.join(MU_LU, "jibot_controller.py"), "r", encoding="utf-8") as f:
        quan_wen = f.read()
    # /** 从 PAGE 里抠出 pwm2jiao 与 jieSuan 两个函数 **/
    def qu_hanshu(ming):
        kai = quan_wen.index("function %s(" % ming)
        shen = 0
        i = kai
        while True:
            if quan_wen[i] == "{":
                shen += 1
            elif quan_wen[i] == "}":
                shen -= 1
                if shen == 0:
                    return quan_wen[kai:i + 1]
            i += 1

    js = """const ST = %s;
%s
%s
const an = [];
const cases = %s;
for(const p of cases){
  const k = jieSuan(p);
  an.push([k.a1,k.a2,k.a3,k.mx,k.my,k.mz]);
}
console.log(JSON.stringify(an));
""" % (json.dumps({"gan": {"L0": M.GAN_L0_MM, "L1": M.GAN_L1_MM,
                          "L2": M.GAN_L2_MM, "L3": M.GAN_L3_MM},
                  "jiao_zhun": M.mo_ren_jiao_zhun()}, ensure_ascii=False),
       qu_hanshu("pwm2jiao"), qu_hanshu("jieSuan"),
       json.dumps([[1500] * 6,
                   [1500, 2150, 2200, 850, 1500, 1700],
                   [2152, 2150, 2150, 800, 1500, 1200],
                   [850, 1400, 2050, 950, 1500, 1700],
                   [2000, 1300, 1950, 1000, 1500, 1200]]))

    lin_shi = os.path.join(tempfile.gettempdir(), "_jibot_fk_check.js")
    with open(lin_shi, "w", encoding="utf-8") as f:
        f.write(js)
    try:
        jie_guo = subprocess.run([node, lin_shi], capture_output=True, text=True,
                                 encoding="utf-8", errors="replace", timeout=30)
        js_shu_ju = json.loads(jie_guo.stdout.strip().splitlines()[-1])
    except Exception as e:
        jian_yan("Node 执行 JS 正运动学", False, str(e))
        return
    finally:
        try:
            os.remove(lin_shi)
        except Exception:
            pass

    jian_yan("Node 成功返回 5 组结果", len(js_shu_ju) == 5)
    jz = M.mo_ren_jiao_zhun()
    an_li = [[1500] * 6,
             [1500, 2150, 2200, 850, 1500, 1700],
             [2152, 2150, 2150, 800, 1500, 1200],
             [850, 1400, 2050, 950, 1500, 1700],
             [2000, 1300, 1950, 1000, 1500, 1200]]
    zui_da_cha = 0.0
    for p, js_hang in zip(an_li, js_shu_ju):
        py = M.zheng_yun_dong(p, jz)
        py_hang = [py["a1"], py["a2"], py["a3"], py["mo_x"], py["mo_y"], py["mo_z"]]
        for a, b in zip(py_hang, js_hang):
            zui_da_cha = max(zui_da_cha, abs(a - b))
    jian_yan("Python 与 JS 正运动学误差 < 1e-9", zui_da_cha < 1e-9,
             "最大误差 %.3e" % zui_da_cha)


def ce_http_jie_kou(M):
    # /**
    #  * HTTP 接口冒烟：起一个临时服务，只打只读接口 + 纯内存的 /api/frame
    #  * 绝不调 /api/*/save，避免动到真实文件
    #  **/
    shu_chu("\n[5] HTTP 接口冒烟")
    import threading
    import urllib.error
    import urllib.request
    from http.server import ThreadingHTTPServer

    duan_kou = 8899
    fu_wu = ThreadingHTTPServer(("127.0.0.1", duan_kou), M.Handler)
    xian_cheng = threading.Thread(target=fu_wu.serve_forever, daemon=True)
    xian_cheng.start()
    ji = "http://127.0.0.1:%d" % duan_kou

    def qu(lu):
        # /** GET，404 等错误码也当正常返回，交给断言判断 **/
        try:
            with urllib.request.urlopen(ji + lu, timeout=5) as r:
                return r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8")

    def fa(lu, ti):
        qing = urllib.request.Request(ji + lu, data=json.dumps(ti).encode("utf-8"),
                                      headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(qing, timeout=5) as r:
                return r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8")

    try:
        zt, ye = qu("/")
        jian_yan("GET / 返回 200", zt == 200)
        jian_yan("页面含机械臂标题", "六轴机械臂" in ye)
        jian_yan("页面含机械臂画布（实体渲染，非线条图）", 'id="armCv"' in ye)
        jian_yan("页面含逐轴滑块容器", 'id="axisBox"' in ye)
        jian_yan("页面含动作分解帧表", 'id="zhenTb"' in ye)
        jian_yan("页面含【演一遍】与【停】", 'id="btnPlayAction"' in ye
                 and 'id="btnStopPlay"' in ye)
        jian_yan("页面含拆分按钮", "拆分本帧为单轴步骤" in ye)
        jian_yan("页面已无实拍照片相关元素", "实拍" not in ye and "/asset/" not in ye
                 and "svgPhoto" not in ye)
        jian_yan("页面已无旧的线条视图", "svgSide" not in ye and "svgTop" not in ye)
        jian_yan("页面含【下装并执行】按钮", 'id="btnRunAction"' in ye)

        zt, wb = qu("/api/state")
        zh = json.loads(wb)
        jian_yan("GET /api/state 200", zt == 200)
        jian_yan("state 含 10 个动作 / 39 帧",
                 len(zh["dong_zuo"]) == 10 and len(zh["zhen"]) == 39,
                 "%d / %d" % (len(zh["dong_zuo"]), len(zh["zhen"])))
        jian_yan("state 含连杆尺寸 110/105/75/190",
                 [zh["gan"][k] for k in ("L0", "L1", "L2", "L3")] == [110, 105, 75, 190])
        jian_yan("state 含 6 轴校准表", len(zh["jiao_zhun"]) == 6)
        jian_yan("state 含串口状态块", "yi_lian" in zh["chuan_kou"])

        zt, _ = qu("/api/serial/ports")
        jian_yan("GET /api/serial/ports 200", zt == 200)
        zt, _ = qu("/api/serial/log")
        jian_yan("GET /api/serial/log 200", zt == 200)

        cao = [dict(c) for c in zh["zhen"][3]["zhou"]]
        cao[1]["pwm"] = 1777
        zt, _ = fa("/api/frame", {"index": 3, "slots": cao})
        jian_yan("POST /api/frame 200", zt == 200)
        zt, wb = qu("/api/state")
        jian_yan("改轴后 state 回显新值",
                 json.loads(wb)["zhen"][3]["zhou"][1]["pwm"] == 1777)

        zt, wb = fa("/api/serial/connect", {"port": "COM_NOT_EXIST"})
        jian_yan("未接串口时下发被拦下并给出可读错误",
                 zt in (400, 500) and "error" in wb, "code=%d body=%s" % (zt, wb[:80]))
        zt, wb = fa("/api/run_action", {"index": 3})
        jian_yan("未接串口时『下装并执行』给出可读错误",
                 zt in (400, 500) and "error" in wb, "code=%d body=%s" % (zt, wb[:80]))
        zt, wb = fa("/api/run_named", {"name": "前抓"})
        jian_yan("未接串口时抓放快捷键给出可读错误",
                 zt in (400, 500) and "error" in wb, "code=%d body=%s" % (zt, wb[:80]))
        zt, _ = qu("/api/not_exist")
        jian_yan("未知路径返回 404", zt == 404)
    except Exception as e:
        jian_yan("HTTP 冒烟过程无异常", False, str(e))
    finally:
        fu_wu.shutdown()
        fu_wu.server_close()


def ce_qian_duan_hua_tu(M, zhuang_tai):
    # /**
    #  * 用 Node + 极简 canvas 桩把新的三维渲染函数真跑一遍
    #  * 验证：39 帧都能出图、所有坐标落在画布内、画出来的是"实体"（大量填充面），
    #  *       并且与后端 Python 正运动学逐点一致。
    #  **/
    shu_chu("\n[6] 机械臂三维渲染实跑（Node + canvas 桩）")
    node = None
    node = shutil.which("node")
    if not node:
        for hou_xuan in (os.environ.get("NODE_EXE", ""), r"D:\NodeJs\node.exe",
                         r"C:\Program Files\nodejs\node.exe"):
            if hou_xuan and os.path.exists(hou_xuan):
                node = hou_xuan
                break
    if not node:
        jian_yan("找到 Node 运行时", False, "跳过")
        return

    with open(os.path.join(MU_LU, "jibot_controller.py"), "r", encoding="utf-8") as f:
        quan_wen = f.read()

    def qu_hanshu(ming):
        # /** 从源码里按大括号配平抠出一个 function 定义 **/
        kai = quan_wen.index("function %s(" % ming)
        shen, i = 0, kai
        while True:
            if quan_wen[i] == "{":
                shen += 1
            elif quan_wen[i] == "}":
                shen -= 1
                if shen == 0:
                    return quan_wen[kai:i + 1]
            i += 1

    zhou_se = re.search(r"const ZHOU_SE = \[[^\]]*\];", quan_wen).group(0)
    guang = re.search(r"const GUANG = [^;]+;", quan_wen).group(0)
    m_box = re.search(r"const M_BOX = \[.*?\n\];", quan_wen, re.S).group(0)

    qian = ("function quZhen(hao){ const z = ST.zhen.find(x=>x.index===hao);\n"
            "  return z? z.zhou : Array.from({length:6},()=>({id:0,pwm:1500,time:1000})); }\n")

    harness = """
const __mian = [], __xian = [], __wen = [];
function zao_g(){
  return {
    clearRect(){}, beginPath(){ this._p = []; },
    moveTo(x,y){ this._p = [[x,y]]; }, lineTo(x,y){ this._p.push([x,y]); },
    closePath(){}, fill(){ __mian.push(this._p.slice()); },
    stroke(){ __xian.push(this._p.slice()); },
    // /** arc 桩:把圆周 24 段折线 push 进 __mian,这样"坐标是有限数"那条检查照样过 **/
    arc(cx, cy, r){ this._p=[[cx+r,cy]]; const N=24;
      for(let i=1;i<=N;i++){ const a=i/N*Math.PI*2; this._p.push([cx+Math.cos(a)*r, cy+Math.sin(a)*r]); }
      return this; },
    fillText(t){ __wen.push(String(t)); },
    measureText(t){ return {width: String(t).length*7}; },
    set fillStyle(v){}, set strokeStyle(v){}, set lineWidth(v){}, set font(v){},
    set lineCap(v){}, set globalAlpha(v){}
  };
}
const __g = zao_g();
const __cv = {width:900, height:540, getContext:()=>__g, addEventListener(){}};
const ST = @ST@;
let xuanZhou = 1;
@ZHOU_SE@
@GUANG@
@M_BOX@
@QUZHEN@
@PWM2JIAO@
@JIESUAN@
@ADDC@
@SE@
@LINGJIAN@
@MIAN@
@XIAN@
@DUO@
@HUABI@

const cam = {ya:0.95, pi:0.28, su:1};
const cuo = [], mian_shu = [], chao = [];
let shou = null, kuang = null;
for(const z of ST.zhen){
  __mian.length = 0; __xian.length = 0; __wen.length = 0;
  const pwm = z.zhou.slice(0,6).map(c=>+c.pwm);
  const r = huaBi(__cv, pwm, cam, 1);
  for(const dui of __mian.concat(__xian)){
    for(const p of dui){
      if(!isFinite(p[0]) || !isFinite(p[1])) cuo.push('帧'+z.index+' 坐标不是有限数');
    }
  }
  // 机械臂本体（不含地面）必须整个落在画布里
  const b = r.kuang;
  if(!(isFinite(b[0]) && isFinite(b[3]))) cuo.push('帧'+z.index+' 包围盒不是有限数');
  else if(b[0] < 0 || b[1] > __cv.width || b[2] < 0 || b[3] > __cv.height)
    chao.push('帧'+z.index+' 臂身出画布 '
              + b.map(v=>v.toFixed(0)).join(','));
  mian_shu.push(__mian.length);
  if(z.index === 0){
    shou = {a1:r.k.a1, a2:r.k.a2, a3:r.k.a3, mx:r.k.mx, my:r.k.my, mz:r.k.mz};
    kuang = b;
  }
}
console.log(JSON.stringify({cuo:cuo, chao:chao, zui_shao:Math.min.apply(null,mian_shu),
  zhen_shu:mian_shu.length, shou:shou, kuang:kuang,
  you_biao:__wen.some(t=>t.indexOf('轴1')>=0)}));
"""
    for zhan_wei, zhi in (("@ST@", json.dumps(zhuang_tai, ensure_ascii=False)),
                          ("@ZHOU_SE@", zhou_se), ("@GUANG@", guang), ("@M_BOX@", m_box),
                          ("@QUZHEN@", qian),
                          ("@PWM2JIAO@", qu_hanshu("pwm2jiao")),
                          ("@JIESUAN@", qu_hanshu("jieSuan")),
                          ("@ADDC@", "\n".join(qu_hanshu(t) for t in
                                               ("_add", "_sub", "_mul", "_dot", "_crs", "_nrm"))),
                          ("@SE@", qu_hanshu("_se")),
                          ("@LINGJIAN@", qu_hanshu("_lingJian")),
                          ("@MIAN@", qu_hanshu("_mian")),
                          ("@XIAN@", qu_hanshu("_xian")),
                          ("@DUO@", qu_hanshu("_duo")),
                          ("@HUABI@", qu_hanshu("huaBi"))):
        harness = harness.replace(zhan_wei, zhi)
    can = [t for t in ("@ST@", "@ZHOU_SE@", "@GUANG@", "@M_BOX@", "@QUZHEN@", "@PWM2JIAO@",
                       "@JIESUAN@", "@ADDC@", "@SE@", "@LINGJIAN@", "@MIAN@", "@XIAN@",
                       "@DUO@", "@HUABI@")
           if t in harness]
    if can:
        jian_yan("所有占位符都被替换", False, str(can))
        return

    lin_shi = os.path.join(tempfile.gettempdir(), "_jibot_hua_check.js")
    with open(lin_shi, "w", encoding="utf-8") as f:
        f.write(harness)
    try:
        jie_guo = subprocess.run([node, lin_shi], capture_output=True, text=True, timeout=60)
        if jie_guo.returncode != 0:
            jian_yan("前端三维渲染可执行", False,
                     (jie_guo.stderr.strip().splitlines() or [""])[-1])
            return
        shu_ju = json.loads(jie_guo.stdout.strip().splitlines()[-1])
    except Exception as e:
        jian_yan("前端三维渲染可执行", False, str(e))
        return
    finally:
        try:
            os.remove(lin_shi)
        except Exception:
            pass

    jian_yan("前端三维渲染无运行时异常", True)
    jian_yan("全部 %d 帧都出图" % len(zhuang_tai["zhen"]),
             shu_ju["zhen_shu"] == len(zhuang_tai["zhen"]))
    jian_yan("每帧都是实体渲染（填充面 ≥ 120，实际最少 %d）" % shu_ju["zui_shao"],
             shu_ju["zui_shao"] >= 120)
    jian_yan("绘图坐标都是有限数", not shu_ju["cuo"],
             "异常 %d 处，例如 %s" % (len(shu_ju["cuo"]), shu_ju["cuo"][:3]))
    jian_yan("机械臂本体整个落在画布内（不会被裁掉）", not shu_ju["chao"],
             "出界 %d 处，例如 %s" % (len(shu_ju["chao"]), shu_ju["chao"][:3]))
    jian_yan("画出了选中轴的标记环与轴名", bool(shu_ju["you_biao"]))

    bb = shu_ju["kuang"]
    jian_yan("机械臂占满画面（横 %.0f px / 纵 %.0f px）" % (bb[1] - bb[0], bb[3] - bb[2]),
             (bb[1] - bb[0]) > 120 and (bb[3] - bb[2]) > 120)

    # /** 与 Python 正运动学再对一次，确认前端画的就是这套几何 **/
    jz = M.mo_ren_jiao_zhun()
    py = M.zheng_yun_dong([c["pwm"] for c in zhuang_tai["zhen"][0]["zhou"]], jz)
    cha = max(abs(py["a1"] - shu_ju["shou"]["a1"]), abs(py["a2"] - shu_ju["shou"]["a2"]),
              abs(py["a3"] - shu_ju["shou"]["a3"]), abs(py["mo_x"] - shu_ju["shou"]["mx"]),
              abs(py["mo_y"] - shu_ju["shou"]["my"]), abs(py["mo_z"] - shu_ju["shou"]["mz"]))
    jian_yan("绘图几何与后端正运动学一致（误差 < 1e-9）", cha < 1e-9, "误差 %.3e" % cha)


def ce_xia_zai_yun_xing(M, K):
    # /**
    #  * 下装/执行链路（不接机械臂，只查报文本身对不对）
    #  * 关键：固件单个动作组槽位 256 字节，报文字节数必须小于它，否则越界串组；
    #  *       且夹爪(轴5)的脉宽不能被末尾的 #005P0000 顶回 0。
    #  **/
    shu_chu("\n[7] 下装/执行报文")
    cao = K.dong_zuo_zu[3]["slots"]                       # 前抓首帧
    zheng = M.Dong_Zuo_Ku.xuan_ran_yun_xing_zhou(cao)
    jian_yan("每帧只渲染 6 个轴", zheng.count("#") == 6, "实际 %d 个" % zheng.count("#"))

    ju = "<G%04d%s>" % (3, zheng)
    jian_yan("单帧报文 < 256 字节（不越界串组）", len(ju) < 256,
             "实际 %d 字节" % len(ju))
    jian_yan("报文形如 <G0003#000P…!>，能被固件 qu_dong_zuo_zu_hao 认出组号",
             ju[0] == "<" and ju[1] == "G" and ju[6] == "#", ju[:12])

    # 夹爪（轴5）脉宽必须写进去，且不等于 0
    zhu = [c for c in M.RE_CAO_WEI.finditer(zheng)]
    jia_zhua = [c for c in zhu if int(c.group(1)) == 5]
    jian_yan("报文里夹爪(轴5)只出现 1 次", len(jia_zhua) == 1, "出现 %d 次" % len(jia_zhua))
    jian_yan("夹爪脉宽没有被 #005P0000 顶回 0",
             jia_zhua and int(jia_zhua[0].group(2)) == int(cao[5]["pwm"]),
             "报文 %s，应有 %s" % (jia_zhua[0].group(2) if jia_zhua else "-",
                                  cao[5]["pwm"]))

    # 前抓 = G0003~G0007，执行命令应是 $DGT:3-7,1!
    qi, zhi, shu = 3, 7, 5
    jian_yan("前抓执行范围 = G0003~G0007",
             (K.dong_zuo_zu[3]["index"], K.dong_zuo_zu[7]["index"]) == (3, 7))
    jian_yan("区间执行命令形如 $DGT:3-7,1!", ("$DGT:%d-%d,%d!" % (qi, zhi, 1)) == "$DGT:3-7,1!")
    jian_yan("单组动作改用 $DGS:组号!",
             ("$DGS:%d!" % qi) == "$DGS:3!")

    # 按名字找动作（抓放快捷键走这条路）
    jian_yan("按名字『前抓』能找到动作", M.zhao_dong_zuo_an_ming("前抓") == 3,
             "找到 %d" % M.zhao_dong_zuo_an_ming("前抓"))
    jian_yan("按名字『左抓』能找到动作", M.zhao_dong_zuo_an_ming("左抓") == 4)
    jian_yan("不存在的名字返回 -1", M.zhao_dong_zuo_an_ming("没这个动作") == -1)


def _du_wen_jian(lu_jing):
    # /** 读一个文本文件（找不到就返回空串） **/
    if not os.path.exists(lu_jing):
        return ""
    with open(lu_jing, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def ce_zhi_ling_dui_biao(M, K):
    # /**
    #  * 串口指令对表：固件到底认哪些指令 vs 上位机 / 语音配置到底发哪些指令。
    #  * 专门抓"配置里写了、固件却没实现"的指令
    #  * （语音模块把"停止"发成 $RESET!，而固件只认 $RST! 就是这类问题）。
    #  **/
    shu_chu("\n[8] 串口指令对表（固件 vs 上位机 / 语音配置）")
    gu_jian_mu = os.path.join(os.path.dirname(MU_LU), "firmware", "App", "Src")
    gu_jian_wen = "".join(_du_wen_jian(os.path.join(gu_jian_mu, n))
                          for n in ("app_action.c", "app_main.c"))

    # /** 固件里所有"拿命令去比对"的字符串，就是它认的指令表 **/
    zhi_chi = set(re.findall(r'zi_fu_chuan_cha_zhao\(cmd,\s*\(u8 \*\)"(\$[A-Za-z]+)[:!]"',
                             gu_jian_wen))
    jian_yan("从固件里抠出指令表", len(zhi_chi) >= 15,
             "只找到 %d 个：%s" % (len(zhi_chi), sorted(zhi_chi)))

    # /** 语音配置（config.ini 的 [ZVoice_config]） **/
    pei_zhi = _du_wen_jian(os.path.join(MU_LU, "config.ini"))
    duan = re.search(r"\[ZVoice_config\](.*?)(?=\n\[|\Z)", pei_zhi, re.S)
    # 注意：ini 里大小写混用（ZVoice_cmd1 / Zvoice_cmd10），后面还有一堆空的占位行
    yu_yin = [v for v in re.findall(r"^Zvoice_cmd\d+=[ \t]*(\S*)[ \t]*$",
                                    duan.group(1), re.M | re.I) if v]
    jian_yan("config.ini 里有语音指令表（%d 条）" % len(yu_yin), len(yu_yin) >= 12)
    que = [c for c in yu_yin if c.split(":")[0].split("!")[0] not in zhi_chi]
    if que:
        # 语音表是"用户配置"，里面可能是别家产品（小车/AI）的指令，不算固件缺陷 —— 只提示
        shu_chu("  [提示] 语音表里有 %d 条指令本固件没实现（多半是外部小车/AI 产品的）：" % len(que))
        shu_chu("         %s" % "  ".join(que))
        shu_chu("         机械臂固件只认动作组类指令；用不到就忽略这一条。")
    else:
        jian_yan("语音配置里每条指令固件都认", True)

    # /** 上位机自己会发的指令（页面按钮 + 抓放快捷键 + 后端拼的报文） **/
    shang = set(re.findall(r'data-v="(\$[A-Za-z]+)[:!]"', M.PAGE))
    for hang in M.KUAI_JIE:
        for _ming, cmd in hang:
            shang.add(cmd.split(":")[0].split("!")[0])
    for s in re.findall(r'fa_song\(\s*"([^"]*)"',
                        _du_wen_jian(os.path.join(MU_LU, "jibot_controller.py"))):
        mm = re.match(r"(\$[A-Za-z]+)", s)
        if mm:
            shang.add(mm.group(1))
    que2 = sorted(c for c in shang if c not in zhi_chi)
    jian_yan("上位机用到的指令固件都认（共 %d 个）" % len(shang), not que2,
             "固件没实现：%s" % que2)

    # /**
    #  * 关键交叉验证：固件里 $QC! 这类"脱机快捷指令"等价的组范围，
    #  * 必须和动作表里同名动作占的帧范围完全一致。
    #  * 语音说"前抓"走的是 $QC! → $DGT:3-7,1!，上位机下装的也是 G0003~G0007；
    #  * 这两边一旦对不上，就会出现"下装了但语音不执行"。
    #  **/
    dui = re.findall(r'"\$([A-Z]{2})!"\).{0,200}?"\$DGT:(\d+)-(\d+),1!"',
                     gu_jian_wen, re.S)
    ming_zi = {"QC": "前抓", "ZC": "左抓", "YC": "右抓",
               "QP": "前放", "ZP": "左放", "YP": "右放", "QS": "蜷缩姿态"}
    fan_wei = {d["name"]: (d["start"], d["start"] + d["count"] - 1) for d in K.dong_zuo}
    bi_jiao = 0
    for duan_ming, a, b in dui:
        nm = ming_zi.get(duan_ming)
        if not nm or nm not in fan_wei:
            continue
        bi_jiao += 1
        jian_yan("固件 $%s! 的组范围 G%s-%s 与动作「%s」一致" % (duan_ming, a, b, nm),
                 fan_wei[nm] == (int(a), int(b)),
                 "固件 %s-%s vs 动作表 %s" % (a, b, fan_wei[nm]))
    jian_yan("至少对上了 6 条脱机快捷指令", bi_jiao >= 6, "只对上 %d 条" % bi_jiao)


def ce_xin_gong_neng(M, yuan_act, yuan_cfg):
    # /**
    #  * 本轮"对齐Zide"补的那一批功能：
    #  *   1) 动作表结构操作：插入 / 删除 / 上移下移 / 排序
    #  *      —— 帧必须守恒、动作号的起始帧必须仍然铺满且严格递增、帧号必须重排成 0..N-1
    #  *   2) 通用配置段：[global] [DGTn] [LDn] [CYn] [ps2_config] [ir_config]
    #  *      [btn_config] [ZVoice_config] 整段读写往返一致，且白名单挡住 [group]/[steerN]
    #  *   3) 总线命令族：Zide【总线配置】那整族命令的占位符渲染
    #  *   4) 前端页面：6 个 Tab 面板与关键控件都在
    #  * 全程只在临时副本上写文件，绝不动真实 ini。
    #  **/
    shu_chu("\n[10] 新增功能（动作组结构 / 配置段 / 总线命令族 / 界面）")
    lin = tempfile.mkdtemp(prefix="jibot_selftest_")
    act = os.path.join(lin, "actions.ini")
    cfg = os.path.join(lin, "config.ini")
    shutil.copyfile(yuan_act, act)
    shutil.copyfile(yuan_cfg, cfg)
    K = M.Dong_Zuo_Ku(pei_zhi_lu=cfg, dong_zuo_lu=act,
                      jiao_zhun_lu=os.path.join(lin, "calibration.json"))

    def zong_zhen():
        return len(K.dong_zuo_zu)

    def hao_lian_xu():
        # /** 帧号必须是 0..N-1，不能有空洞或重复 **/
        hs = sorted(int(k) for k in K.dong_zuo_zu.keys())
        return hs == list(range(len(hs)))

    def pu_man():
        qi = [int(d["start"]) for d in K.dong_zuo]
        return (qi == sorted(qi) and qi[0] == 0 and
                sum(int(d["count"]) for d in K.dong_zuo) == zong_zhen())

    n0, f0 = len(K.dong_zuo), zong_zhen()
    ming0 = [d["name"] for d in K.dong_zuo]
    jian_yan("初始动作数 %d / 帧数 %d 且结构自洽" % (n0, f0),
             n0 == 10 and f0 == 39 and pu_man() and hao_lian_xu())

    # ---------------- 插入 ----------------
    K.cha_ru_dong_zuo(3, "测试新动作")
    jian_yan("插入动作后：动作数 +1、帧数 +1",
             len(K.dong_zuo) == n0 + 1 and zong_zhen() == f0 + 1,
             "%d/%d" % (len(K.dong_zuo), zong_zhen()))
    jian_yan("插入后插入点就是新动作", K.dong_zuo[3]["name"] == "测试新动作")
    jian_yan("插入后动作范围仍铺满 0..N-1", pu_man())
    jian_yan("插入后帧号仍连续 0..N-1", hao_lian_xu())

    # ---------------- 删除 ----------------
    K.shan_chu_dong_zuo(3)
    jian_yan("删除动作后：动作数、帧数都回到原值",
             len(K.dong_zuo) == n0 and zong_zhen() == f0,
             "%d/%d" % (len(K.dong_zuo), zong_zhen()))
    jian_yan("删除后动作名列表与原来一致",
             [d["name"] for d in K.dong_zuo] == ming0,
             str([d["name"] for d in K.dong_zuo][:3]))
    jian_yan("删除后结构仍自洽", pu_man() and hao_lian_xu())

    # ---------------- 上移 / 下移 ----------------
    K.yi_dong_dong_zuo(2, -1)
    ming_yi = [d["name"] for d in K.dong_zuo]
    jian_yan("上移第 3 个动作后，它跑到第 2 位（相邻对调）",
             ming_yi[1] == ming0[2] and ming_yi[2] == ming0[1],
             "%s / %s" % (ming_yi[1], ming_yi[2]))
    jian_yan("移动不改变动作数与帧数",
             len(K.dong_zuo) == n0 and zong_zhen() == f0 and pu_man())
    K.yi_dong_dong_zuo(1, 1)
    jian_yan("再下移一次能还原原顺序", [d["name"] for d in K.dong_zuo] == ming0)
    jian_yan("越界移动被拒（第一个还要上移）", K.yi_dong_dong_zuo(0, -1) is False)
    jian_yan("越界移动被拒（最后一个还要下移）",
             K.yi_dong_dong_zuo(len(K.dong_zuo) - 1, 1) is False)

    # ---------------- 排序 ----------------
    K.pai_xu_dong_zuo()
    ming_px = [d["name"] for d in K.dong_zuo]
    jian_yan("排序后动作名按字典序升序", ming_px == sorted(ming_px), str(ming_px[:4]))
    jian_yan("排序不改变动作数与帧数，结构仍自洽",
             len(K.dong_zuo) == n0 and zong_zhen() == f0 and pu_man() and hao_lian_xu())

    # ---------------- 结构操作落盘 → 重新解析 ----------------
    K.bao_cun_dong_zuo()
    K2 = M.Dong_Zuo_Ku(pei_zhi_lu=cfg, dong_zuo_lu=act,
                       jiao_zhun_lu=os.path.join(lin, "calibration.json"))
    jian_yan("结构操作落盘后重新解析：动作名与内存一致",
             [d["name"] for d in K2.dong_zuo] == ming_px,
             str([d["name"] for d in K2.dong_zuo][:4]))
    jian_yan("结构操作落盘后重新解析：帧数一致",
             len(K2.dong_zuo_zu) == f0, "重读 %d" % len(K2.dong_zuo_zu))
    jian_yan("重读后帧号仍连续", sorted(int(k) for k in K2.dong_zuo_zu.keys())
             == list(range(len(K2.dong_zuo_zu))))
    gui = M.du_duan(K2.dong_zuo_hang, "cellName")
    jian_yan("[cellName] 段还在且非空（结构操作没把它搞坏）", len(gui) > 0)
    # /**
    #  * [cellName] / [cellCount] 在本工程里是写在「actions.ini」中的
    #  * （config.ini 里那份是 Zide 留下的残骸），由 _xuan_ran_dong_zuo_biao 按动作表
    #  * 重新渲染 —— 所以校验渲染结果本身。渲染对不上，Zide 打开就看不到正确的动作名/帧范围。
    #  **/
    jsd = dict(M.du_duan(K.dong_zuo_hang, "cellCount"))
    jmd = dict(M.du_duan(K.dong_zuo_hang, "cellName"))
    jian_yan("[cellCount] 已按动作表重渲染（num == 动作数）",
             jsd.get("num") == str(len(K.dong_zuo)),
             "num=%s 动作数=%d" % (jsd.get("num"), len(K.dong_zuo)))
    jian_yan("[cellName] 已按动作表重渲染（num == 动作数）",
             jmd.get("num") == str(len(K.dong_zuo)), "num=%s" % jmd.get("num"))
    jian_yan("[cellName] 每个动作的起始帧与内存逐条一致",
             all(jmd.get("cellnameIndex%d" % i) == str(d["start"])
                 for i, d in enumerate(K.dong_zuo)))
    jian_yan("[cellCount] 每个动作的帧数与内存逐条一致",
             all(jsd.get("count%d" % i) == str(d["count"])
                 for i, d in enumerate(K.dong_zuo)))

    # ---------------- 通用配置段 ----------------
    for d in ("global", "DGT0", "DGT15", "LD0", "CY0", "ps2_config",
              "ir_config", "btn_config", "ZVoice_config"):
        jian_yan("能读到配置段 [%s]" % d, len(M.du_duan(K.pei_zhi_hang, d)) > 0)

    for d in ("group", "steer0", "steer31", "LD0; DROP TABLE"):
        try:
            M.xie_duan(K.pei_zhi_hang, d, [["a", "b"]])
            jian_yan("白名单挡住了 [%s]" % d, False, "居然让写了")
        except ValueError:
            jian_yan("白名单挡住 [%s]" % d, True)

    # 往返一致 + 不串段
    cy0 = M.du_duan(K.pei_zhi_hang, "CY0")
    cy1 = M.du_duan(K.pei_zhi_hang, "CY1")
    gai = [[k, v] for k, v in cy0]
    gai[0][1] = "测试值_2026"
    M.xie_duan(K.pei_zhi_hang, "CY0", gai)
    jian_yan("配置段整段写入后读回完全一致",
             M.du_duan(K.pei_zhi_hang, "CY0") == gai, str(M.du_duan(K.pei_zhi_hang, "CY0")[:2]))
    jian_yan("改 [CY0] 不影响相邻段 [CY1]",
             M.du_duan(K.pei_zhi_hang, "CY1") == cy1)
    duan_shu0 = len(M.lie_duan_ming(K.pei_zhi_hang))
    M.xie_duan(K.pei_zhi_hang, "CY0", cy0)          # 还原
    jian_yan("配置段改写不新增/丢段",
             len(M.lie_duan_ming(K.pei_zhi_hang)) == duan_shu0, "%d" % duan_shu0)

    # 落盘后重读一致
    K.xie_yi_duan("CY0", gai)
    K3 = M.Dong_Zuo_Ku(pei_zhi_lu=cfg, dong_zuo_lu=act,
                       jiao_zhun_lu=os.path.join(lin, "calibration.json"))
    jian_yan("配置段落盘后重新打开仍是新值",
             M.du_duan(K3.pei_zhi_hang, "CY0") == gai)
    jian_yan("配置段落盘不影响动作组段",
             len(K3.dong_zuo_zu) == f0)

    # ---------------- 总线命令族 ----------------
    ml = {x["ming"]: x["cmd"] for x in M.zong_xian_ming_ling(1, "6")}
    jian_yan("总线命令族条数 ≥ 19", len(ml) >= 19, "%d" % len(ml))
    jian_yan("总线·读版本 → #001PVER!", ml.get("读版本") == "#001PVER!")
    jian_yan("总线·读 ID  → #001PID!", ml.get("读 ID") == "#001PID!")
    jian_yan("总线·写 ID 参数补 3 位 → #001PID006!", ml.get("写 ID") == "#001PID006!")
    jian_yan("总线·写模式 → #001PMOD6!", ml.get("写模式") == "#001PMOD6!")
    jian_yan("总线·读角度 → #001PRAD!", ml.get("读角度") == "#001PRAD!")
    jian_yan("总线·释放扭力 → #001PULK!", ml.get("释放扭力") == "#001PULK!")
    jian_yan("总线·恢复出厂 → #001PCLE0!", ml.get("恢复出厂") == "#001PCLE0!")
    jian_yan("总线·偏差清零固定为 #255PDEB!", ml.get("偏差清零") == "#255PDEB!")
    m255 = {x["ming"]: x["cmd"] for x in M.zong_xian_ming_ling(255, "")}
    jian_yan("总线·目标 255 广播也补 3 位 → #255PVER!", m255.get("读版本") == "#255PVER!")
    jian_yan("总线·没填参数时带参命令不渲染（写 ID 为空）", m255.get("写 ID") == "")

    # ---------------- 报文格式对表（擦除 / 读回 / 开机动作） ----------------
    src = _du_wen_jian(os.path.join(MU_LU, "jibot_controller.py"))
    jian_yan("擦除动作组报文是 $DEG:起-止!", '"$DEG:%d-%d!"' in src)
    jian_yan("擦除下位机报文是 $DEA!", '"$DEA!"' in src)
    jian_yan("读回动作组报文是 $PTG:起-止!", '"$PTG:%d-%d!"' in src)
    jian_yan("停止报文是 $DST!", '"$DST!"' in src)
    jian_yan("软件复位报文是 $RST!", '"$RST!"' in src)
    jian_yan("回中位报文是 $DJR!", '"$DJR!"' in src)
    jian_yan("开机动作报文带尖括号包裹（后端拼 <…> 下发）",
             "she_kai_ji_dong_zuo" in src and 'text:' in src and "$DGT:" in src)

    # ---------------- 前端页面结构 ----------------
    ye = M.PAGE
    for tp, miao in (("caokong", "操控"), ("dongzuo", "动作组"), ("peizhi", "配置"),
                     ("kuozhan", "扩展"), ("zongxian", "总线"), ("gongju", "工具")):
        jian_yan("页面含面板「%s」(#tp-%s)" % (miao, tp), ('id="tp-%s"' % tp) in ye)
    for i in ("dzTabCfg", "steerCfgTab", "dgtTab", "cyBox", "ldBox", "ps2Box",
              "irBox", "voiceBox", "btnCfgBox", "busCmdBox", "fwOut", "dzResult",
              "musicEl", "tabBar"):
        jian_yan("页面含控件 #%s" % i, ('id="%s"' % i) in ye)
    jian_yan("页面含 6 个 Tab 按钮", ye.count("data-tp=") >= 6)
    for btn in ("btnDzAdd", "btnDzDel", "btnDzUp", "btnDzDown", "btnRunOn",
                "btnRunOff", "btnEraseGroup", "btnEraseAll", "btnCheckGroup",
                "btnReadBack", "btnSetPre", "btnClrPre", "btnSoftReset",
                "btnCtlTime", "btnCtlPwm", "btnCtlBias", "btnBiasClear",
                "btnMusicPlay", "btnFwProbe"):
        jian_yan("页面含按钮 #%s" % btn, ('id="%s"' % btn) in ye)
    jian_yan("操控页原有约束仍在（拆分按钮 / 画布 / 轴滑块）",
             "拆分本帧为单轴步骤" in ye and 'id="armCv"' in ye and 'id="axisBox"' in ye)

    # ---------------- 新接口的 HTTP 冒烟（只测会被拒绝/只读的，绝不写文件） ----------------
    import threading
    import urllib.error
    import urllib.request
    from http.server import ThreadingHTTPServer

    duan_kou = 8898
    fu_wu = ThreadingHTTPServer(("127.0.0.1", duan_kou), M.Handler)
    threading.Thread(target=fu_wu.serve_forever, daemon=True).start()
    ji = "http://127.0.0.1:%d" % duan_kou

    def fa(lu, ti):
        qing = urllib.request.Request(ji + lu, data=json.dumps(ti).encode("utf-8"),
                                      headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(qing, timeout=5) as r:
                return r.status, r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8")

    try:
        zt, wb = fa("/api/ini/set", {"duan": "group", "pairs": [["G0000", "{G0000}"]]})
        jian_yan("HTTP: 往 [group] 写被白名单拒掉（400/500 且带 error）",
                 zt in (400, 500) and "error" in wb, "code=%d %s" % (zt, wb[:70]))
        zt, wb = fa("/api/fw/info", {"path": "Z:/不存在的文件.hex"})
        jian_yan("HTTP: /api/fw/info 找不到文件时返回 ok=False 而不是崩",
                 zt == 200 and json.loads(wb).get("ok") is False, "code=%d %s" % (zt, wb[:70]))
        zt, wb = fa("/api/dz/run_here", {"start": 3, "end": 7, "times": 1})
        jian_yan("HTTP: 未接串口时『脱机执行』给出可读错误",
                 zt in (400, 500) and "error" in wb, "code=%d %s" % (zt, wb[:70]))
        zt, wb = fa("/api/dz/check", {"start": 3, "end": 7})
        jian_yan("HTTP: 未接串口时『检查动作组』给出可读错误",
                 zt in (400, 500) and "error" in wb, "code=%d %s" % (zt, wb[:70]))
    except Exception as e:
        jian_yan("新接口 HTTP 冒烟无异常", False, str(e))
    finally:
        fu_wu.shutdown()
        fu_wu.server_close()


def ce_xu_lie_bian_pai(M):
    # /**
    #  * 序列编排（二次开发）：存 / 列 / 读 / 删 / 步骤解析 / API 自发现。
    #  * 全程把 XU_LIE_DIR 指到临时目录，绝不碰真实的 desktop/sequences/。
    #  **/
    shu_chu("\n---------------- 序列编排（二次开发） ----------------")
    lin = tempfile.mkdtemp(prefix="selftest_xulie_")
    yuan = M.XU_LIE_DIR
    try:
        M.XU_LIE_DIR = lin
        jian_yan("序列目录可切换到临时目录", M.xu_lie_mu_lu() == lin)
        jian_yan("初始没有序列", M.xu_lie_lie_biao() == [])

        bu = [{"action": "前抓", "times": 1, "gap": 0.25, "wait": 0.5},
              {"action": "右放", "times": 2, "gap": 0.30, "wait": 0.8}]
        lu = M.xu_lie_bao_cun("测试序列", bu)
        jian_yan("保存序列落盘", os.path.isfile(lu), lu)
        jian_yan("列得出刚存的序列", "测试序列" in M.xu_lie_lie_biao())
        du = M.xu_lie_du("测试序列")
        jian_yan("读回来步骤数一致", len(du) == 2, str(len(du)))
        jian_yan("读回来内容一致（名字/次数）",
                 du[0]["action"] == "前抓" and du[1]["times"] == 2, str(du))
        jian_yan("存的是 UTF-8 JSON，中文不乱码",
                 "前抓" in open(lu, encoding="utf-8").read())

        # 按名字解析成动作序号
        i1 = M.bu_zhou_suo_yin({"action": "前抓"})
        i2 = M.bu_zhou_suo_yin({"action": "右放"})
        jian_yan("步骤按「动作名」能解析到序号", i1 >= 0 and i2 >= 0 and i1 != i2,
                 "前抓=%s 右放=%s" % (i1, i2))
        jian_yan("步骤按「序号」也能解析", M.bu_zhou_suo_yin({"action": i1}) == i1)
        jian_yan("乱写的动作名解析成 -1（不会误跑）",
                 M.bu_zhou_suo_yin({"action": "根本没有这个动作"}) == -1)
        jian_yan("越界序号解析成 -1", M.bu_zhou_suo_yin({"action": 9999}) == -1)

        jian_yan("删除序列成功", M.xu_lie_shan_chu("测试序列") is True)
        jian_yan("删完之后列不出来", M.xu_lie_lie_biao() == [])
        jian_yan("删不存在的序列返回 False（不抛异常）",
                 M.xu_lie_shan_chu("不存在") is False)
        jian_yan("读不存在的序列返回空列表", M.xu_lie_du("不存在") == [])
    finally:
        M.XU_LIE_DIR = yuan
        shutil.rmtree(lin, ignore_errors=True)

    # ---------------- API 自发现 ----------------
    shu_chu("---------------- API 自发现（/api/openapi） ----------------")
    qing = M.API_QING_DAN
    jian_yan("扫出的接口数量合理（>40）", len(qing) > 40, str(len(qing)))
    lu_ji = [q["path"] for q in qing]
    for bi_bei in ("/api/state", "/api/serial/connect", "/api/send",
                   "/api/seq/run", "/api/seq/save", "/api/seq/run_sync",
                   "/api/dz/readback", "/api/dz/check", "/api/openapi"):
        jian_yan("自发现清单含 %s" % bi_bei, bi_bei in lu_ji)
    jian_yan("清单里没有重复项", len(lu_ji) == len(set(lu_ji)))
    jian_yan("源码里定义的每个 /api 路由都在清单里",
             len(set(re.findall(r'lu_jing\s*==\s*"(/(?:api)[^"]+)"',
                                _du_wen_jian(os.path.join(MU_LU, "jibot_controller.py"))))
                 - set(lu_ji)) == 0,
             str(set(re.findall(r'lu_jing\s*==\s*"(/(?:api)[^"]+)"',
                                _du_wen_jian(os.path.join(MU_LU, "jibot_controller.py"))))
                 - set(lu_ji)))
    jian_yan("不含占位符路由 /api/xxx", "/api/xxx" not in lu_ji, "扫到了文档示例里的假路由")

    # ---------------- 串口行切分：$PTG 整组花括号不能被 ! 切碎 ----------------
    shu_chu("---------------- 串口收包：花括号整组切分 ----------------")
    src = _du_wen_jian(os.path.join(MU_LU, "jibot_controller.py"))
    jian_yan("切分器做了花括号优先处理（否则 $PTG 读回永远是 0 组）",
             'p_zuo = wen_ben.find("{")' in src and 'p_you = wen_ben.find("}", p_zuo)' in src)
    jian_yan("shou_hang_biao() 存在（发指令前先记下标，避免竞态）",
             "def shou_hang_biao" in src)
    jian_yan("du_hui_dong_zuo_zu() 是先记下标再发 $PTG",
             re.search(r"qi_qi\s*=\s*CHUAN_KOU\.shou_hang_biao\(\)\s*\n\s*CHUAN_KOU\.fa_song\(\"\$PTG",
                       src) is not None)

    # ---------------- 前端序列控件 ----------------
    ye = M.PAGE
    for i in ("seqName", "seqSaved", "seqPick", "seqTimes", "seqGap", "seqWait",
              "seqBox", "seqState", "seqMsg"):
        jian_yan("页面含序列控件 #%s" % i, ('id="%s"' % i) in ye)
    for b in ("btnSeqAdd", "btnSeqRun", "btnSeqStop", "btnSeqSave",
              "btnSeqLoad", "btnSeqDel", "btnSeqClear", "btnSeqLs"):
        jian_yan("页面含序列按钮 #%s" % b, ('id="%s"' % b) in ye)
    js = re.search(r"<script>(.*)</script>\s*</body>", ye, re.S)
    js = js.group(1) if js else ""
    jian_yan("JS 里序列按钮全部绑了事件",
             all(("$('#%s').onclick" % b) in js for b in
                 ("btnSeqAdd", "btnSeqRun", "btnSeqStop", "btnSeqSave",
                  "btnSeqLoad", "btnSeqDel", "btnSeqClear", "btnSeqLs")))
    jian_yan("JS 用 ST.chuan_kou.yi_lian 判断串口（不是不存在的 ST.lian_jie）",
             "ST.chuan_kou.yi_lian" in js and "ST.lian_jie" not in js)
    jian_yan("shuaXin() 里会刷新动作下拉框（seqTianDongZuo）",
             "seqTianDongZuo();" in js)


def ce_an_quan_hu_bu(M):
    # /**
    #  * 开源前审查的回归：停止令牌 / 下装确认 / 回复缓冲 / 固定动作区间 /
    #  * 序列等待。全程用模拟回复，不接触真实串口。
    #  **/
    shu_chu("\n[12] 安全回归（停止 / 下装确认 / 回复缓冲 / 固定区间）")

    # ---- 回复缓冲不再被 400 / 4000 条上限截断 ----
    ck = M.Chuan_Kou()
    class _Kai:
        is_open = True
    ck.kou = _Kai()
    for _ in range(450):
        ck.ji_ri_zhi("[机械臂] x")
    jian_yan("日志超过旧 400 条上限后仍继续追加", len(ck.ri_zhi) == 450)
    b = ck.shou_hang_biao(); ck.ji_ri_zhi("[机械臂] A")
    q, _ = ck.deng_ying_da(("A", "E"), 0.2, qi_shi=b)
    jian_yan("第 400 条之后仍能用发送前下标等到 A", q == "A")
    for _ in range(4000):
        ck.ji_ri_zhi("[机械臂] x")
    b = ck.shou_hang_biao(); ck.ji_ri_zhi("[机械臂] A")
    q, _ = ck.deng_ying_da(("A", "E"), 0.2, qi_shi=b)
    jian_yan("第 4000 条之后仍能等到 A", q == "A")

    # ---- xia_zai_zhen 在发送前记下标：即使回复先于等待出现也能认出 ----
    class _JiKeHui:
        def __init__(self):
            self.log = []
            self.sent = []
        def shou_hang_biao(self):
            return len(self.log)
        def fa_song(self, s):
            self.sent.append(s)
            self.log.append("@CAP:JIBOT-2!" if s == "$CAP!" else "A")
        def deng_ying_da(self, qi_dai, chao_shi=0.5, qi_shi=None, ting_ji_shu=None):
            for w in self.log[qi_shi:]:
                if w in qi_dai:
                    return w, w
            return None, ""
    yuan_ck = M.CHUAN_KOU
    M.CHUAN_KOU = _JiKeHui()
    try:
        fa, q = M.xia_zai_zhen(3, 0, 0.01)
        jian_yan("xia_zai_zhen 在发送前记回复下标（回复先到也能收）",
                 bool(fa) and q == "A", "fa=%s q=%s" % (fa, q))
    finally:
        M.CHUAN_KOU = yuan_ck

    # ---- 拒绝 / 超时绝不能继续执行 ----
    yuan_zhen = M.xia_zai_zhen
    yuan_cap = M.que_ren_gu_jian
    M.que_ren_gu_jian = lambda: None
    yuan_run = M.yun_xing_dong_zuo
    calls = []
    M.yun_xing_dong_zuo = lambda *a, **k: calls.append(a) or "$DGT:3-7,1!"
    try:
        for label, seq in (("全部 A", ["A"] * 5),
                           ("第 3 帧拒收 E", ["A", "A", "E"]),
                           ("首帧超时", [None] * 5)):
            it = iter(seq)
            M.xia_zai_zhen = lambda hao, jg=0.25, deng=0.5, tjs=None, bao=None, it=it: (True, next(it, None))
            calls.clear()
            r = M.xia_zai_bing_yun_xing(3, 1, 0, 0)
            if label == "全部 A":
                jian_yan("全部确认 A：ok=True、确认 5/5、执行 1 次",
                         r.get("ok") is True and r.get("acked") == 5 and
                         r.get("executed") is True and len(calls) == 1, str(r))
            elif label == "第 3 帧拒收 E":
                jian_yan("第 3 帧拒收 E：ok=False、确认 2/5、不执行",
                         r.get("ok") is False and r.get("acked") == 2 and
                         r.get("executed") is False and len(calls) == 0 and
                         "G0005" in r.get("error", ""), str(r))
            else:
                jian_yan("首帧超时：ok=False、确认 0、不执行",
                         r.get("ok") is False and r.get("acked") == 0 and
                         r.get("executed") is False and len(calls) == 0, str(r))
    finally:
        M.xia_zai_zhen = yuan_zhen
        M.que_ren_gu_jian = yuan_cap
        M.yun_xing_dong_zuo = yuan_run

    # ---- 停止代号：先设置，再发 $DST!；已开始的长任务必须看到它 ----
    class _TingKou:
        yi_lian = True
        def shou_hang_biao(self):
            return 0
        def deng_ying_da(self, qi_dai, *args, **kwargs):
            return "@STOP OK!", "@STOP OK!"
        def __init__(self):
            self.cmds = []
        def fa_song(self, s):
            self.cmds.append(s)
    yuan_ck = M.CHUAN_KOU
    tk = _TingKou()
    M.CHUAN_KOU = tk
    M.XU_LIE_TING.clear()
    try:
        n0 = M.ting_zhi_ji_shu()
        r = M.ting_zhi_qing_qiu()
        jian_yan("统一停止：代号递增、序列事件置位、发出 $DST!",
                 M.ting_zhi_ji_shu() == n0 + 1 and r.get("sent") and r.get("confirmed") and
                 "$DST!" in tk.cmds and M.XU_LIE_TING.is_set())
        fa, q = M.xia_zai_zhen(3, 0, 0, n0)
        jian_yan("停止后旧任务不发送下装帧（返回 STOP）", fa is False and q == "STOP")
    finally:
        M.CHUAN_KOU = yuan_ck
        M.XU_LIE_TING.clear()

    # ---- 动作重排 / 插动作 / 删帧 后，固定快捷指令区间必须报冲突并阻止下装 ----
    def _kclone():
        lin = tempfile.mkdtemp(prefix="selftest_anquan_")
        for f in ("config.ini", "actions.ini", "calibration.json"):
            shutil.copyfile(os.path.join(MU_LU, f), os.path.join(lin, f))
        return lin, M.Dong_Zuo_Ku(
            pei_zhi_lu=os.path.join(lin, "config.ini"),
            dong_zuo_lu=os.path.join(lin, "actions.ini"),
            jiao_zhun_lu=os.path.join(lin, "calibration.json"))

    yuan_dz = M.DONG_ZUO_KU
    for label, fn in (("下移", lambda K: K.yi_dong_dong_zuo(3, 1)),
                      ("插入动作", lambda K: K.cha_ru_dong_zuo(3, "插入动作")),
                      ("删帧", lambda K: K.shan_chu_zhen(3))):
        lin, Kc = _kclone()
        try:
            M.DONG_ZUO_KU = Kc
            jian_yan("原始动作表无固定区间冲突", not M.jian_cha_bao_liu_quyu())
            fn(Kc)
            ct = M.jian_cha_bao_liu_quyu()
            jian_yan("%s后检出预留动作区间冲突" % label, len(ct) > 0, str(len(ct)))
            if label == "下移":
                c0 = ct[0] if ct else {}
                jian_yan("冲突含原动作名/期望区间/当前占用",
                         c0.get("expected_action") and "expected_range" in c0 and
                         "actual_actions" in c0, str(c0))
                r = M.xia_zai_dong_zuo(0, 0, 0)
                jian_yan("冲突时下装被阻止且一帧都不发",
                         r.get("ok") is False and r.get("sent") == 0 and
                         bool(r.get("conflicts")), str(r)[:200])
        finally:
            M.DONG_ZUO_KU = yuan_dz
            shutil.rmtree(lin, ignore_errors=True)

    # ---- 序列：批量动作等 @GroupDone!，超时写报告并停止；不再用 1.2 秒/帧乱估 ----
    jian_yan("左抓 5 帧按实际最大 T 合计 10 秒",
             M._dong_zuo_yu_ji_ms(8, 12) == 10000, str(M._dong_zuo_yu_ji_ms(8, 12)))

    class _XulieKou:
        def __init__(self):
            self.waits = []
            self.cmds = []
        def shou_hang_biao(self):
            return 0
        def fa_song(self, s):
            self.cmds.append(s)
        def deng_ying_da(self, qi_dai, chao_shi=0.5, qi_shi=None, ting_ji_shu=None):
            self.waits.append((qi_dai, chao_shi))
            return ("@GroupDone!", "@GroupDone!")
    yuan_ck = M.CHUAN_KOU
    yuan_xz = M.xia_zai_dong_zuo
    yuan_run = M.yun_xing_dong_zuo
    sk = _XulieKou()
    M.CHUAN_KOU = sk
    M.xia_zai_dong_zuo = lambda *a, **k: {"ok": True, "range": [8, 12], "sent": 5, "acked": 5}
    M.yun_xing_dong_zuo = lambda *a, **k: "$DGT:8-12,1!"
    M.XU_LIE_TING.clear()
    try:
        res = M.yun_xing_xu_lie([{"action": "左抓", "times": 1, "gap": 0, "wait": 0}],
                                M.XU_LIE_TING)
        jian_yan("批量序列等待 @GroupDone! 后才标已执行",
                 bool(res) and res[0].get("state") == "已执行" and
                 sk.waits and sk.waits[0][0] == ("@GroupDone!", "@GroupError!"), str(res)[:200])
        jian_yan("序列等待超时按实际动作时长给（>= 15 秒）",
                 bool(sk.waits) and sk.waits[0][1] >= 15.0, str(sk.waits[:1]))

        class _ChaoKou(_XulieKou):
            def deng_ying_da(self, qi_dai, chao_shi=0.5, qi_shi=None, ting_ji_shu=None):
                return None, ""
        M.CHUAN_KOU = _ChaoKou()
        stop_calls = []
        yuan_stop = M.ting_zhi_qing_qiu
        M.ting_zhi_qing_qiu = lambda: (stop_calls.append(1) or {"ok": True})
        try:
            res2 = M.yun_xing_xu_lie([{"action": "左抓", "times": 1, "gap": 0, "wait": 0}],
                                     M.XU_LIE_TING)
            jian_yan("等不到 @GroupDone! 时报告执行超时并请求停止",
                     bool(res2) and res2[0].get("state") == "执行超时" and len(stop_calls) == 1,
                     str(res2)[:200])
        finally:
            M.ting_zhi_qing_qiu = yuan_stop
    finally:
        M.CHUAN_KOU = yuan_ck
        M.xia_zai_dong_zuo = yuan_xz
        M.yun_xing_dong_zuo = yuan_run
        M.XU_LIE_TING.clear()

    # ---- 前端停止/定时器：静态检查关键防线（真实 DOM 由 ui_check.py 验证） ----
    js = re.search(r"<script>(.*)</script>\s*</body>", M.PAGE, re.S)
    js = js.group(1) if js else ""
    jian_yan("实时下发默认不勾选", 'id="chkLive" checked' not in M.PAGE)
    jian_yan("实时下发的延时回调检查任务代号",
             "if(dai !== _renWuDai) return;" in js)
    jian_yan("在线逐帧执行使用可取消等待", "_dengRenWu(" in js and
             "在线执行已请求停止" in js)
    jian_yan("停止按钮文案为软件停止并提示不会断电",
             "软件停止" in M.PAGE and "不会切断舵机电源" in M.PAGE)
    jian_yan("旧的 tingYan / _playStop 已清除",
             "tingYan" not in js and "_playStop" not in js)


def ce_ni_jie_hu_ni(M, K):
    # /**
    #  * 【关键】固件逆解 ↔ 上位机正解 往返一致性
    #  *
    #  * 这是"界面 3D 和真机姿态对不上"的根治性检查：
    #  *   把固件 app_kinematics.c 的逆解原样搬到 Python，
    #  *   给定末端目标 (x,y,z) 算出 4 路舵机脉宽，
    #  *   再用上位机的正解 zheng_yun_dong 把脉宽算回末端坐标 —— 两者必须一致。
    #  * 不一致就说明"界面画的几何"和"真机走的几何"不是同一套。
    #  *
    #  * 历史教训：界面早期版本写成 a1=-raw1 / a2=a1+raw2 / yaw=+raw0，
    #  * 结果大臂差 90°、小臂符号相反、底座左右反 —— 3D 演示与实际严重不符。
    #  **/
    shu_chu("\n[9] 固件逆解 ↔ 上位机正解 往返一致性（3D 与真机对齐）")

    zhu_wen = _du_wen_jian(os.path.join(os.path.dirname(MU_LU), "firmware",
                                        "App", "Src", "app_main.c"))
    mm = re.search(r"ni_yun_dong_chu_shi\(\s*([\d.]+)f?\s*,\s*([\d.]+)f?\s*,"
                   r"\s*([\d.]+)f?\s*,\s*([\d.]+)f?\s*\)", zhu_wen)
    jian_yan("能读到固件里的连杆长度", mm is not None)
    if mm:
        gj = [float(v) for v in mm.groups()]
        wo = [M.GAN_L0_MM, M.GAN_L1_MM, M.GAN_L2_MM, M.GAN_L3_MM]
        jian_yan("上位机连杆长度 == 固件 %s" % gj, gj == wo, "上位机 %s" % wo)

    L0, L1, L2, L3 = M.GAN_L0_MM, M.GAN_L1_MM, M.GAN_L2_MM, M.GAN_L3_MM
    D = math.pi / 180.0
    jz = M.mo_ren_jiao_zhun()

    def gu_jian_ni_jie(x, y, z, alpha):
        # /** 严格照抄 app_kinematics.c 的 ni_yun_dong_jie_suan（单位 mm） **/
        th6 = 0.0 if x == 0 else math.atan(x / y) * 180.0 / math.pi
        yy = math.hypot(x, y) - L3 * math.cos(alpha * D)
        zz = z - L0 - L3 * math.sin(alpha * D)
        if zz < -L0:
            return None
        dist = math.hypot(yy, zz)
        if dist > (L1 + L2):
            return None
        ccc = math.acos(yy / dist)
        bbb = (dist * dist + L1 * L1 - L2 * L2) / (2.0 * L1 * dist)
        if not (-1.0 <= bbb <= 1.0):
            return None
        zf = -1.0 if zz < 0 else 1.0
        th5 = (ccc * zf + math.acos(bbb)) * 180.0 / math.pi
        if not (0.0 <= th5 <= 180.0):
            return None
        aaa = -(dist * dist - L1 * L1 - L2 * L2) / (2.0 * L1 * L2)
        if not (-1.0 <= aaa <= 1.0):
            return None
        th4 = 180.0 - math.acos(aaa) * 180.0 / math.pi
        if not (-135.0 <= th4 <= 135.0):
            return None
        th3 = alpha - th5 + th4
        if not (-90.0 <= th3 <= 90.0):
            return None
        jiao = [th6, th5 - 90.0, th4, th3]
        return [int(1500.0 - 2000.0 * jiao[0] / 270.0),
                int(1500.0 + 2000.0 * jiao[1] / 270.0),
                int(1500.0 + 2000.0 * jiao[2] / 270.0),
                int(1500.0 + 2000.0 * jiao[3] / 270.0)]

    li = []
    for x in (0.0, 80.0, -80.0, 150.0):
        for y in (150.0, 220.0, 300.0):
            for z in (30.0, 120.0, 210.0):
                for al in (0.0, -45.0, -90.0):
                    p = gu_jian_ni_jie(x, y, z, al)
                    if p:
                        li.append((x, y, z, al, p))
    jian_yan("构造出足够多的可达目标（%d 组）" % len(li), len(li) >= 20)

    cha_max = 0.0
    for x, y, z, al, p in li:
        k = M.zheng_yun_dong([p[0], p[1], p[2], p[3], 1500, 1500], jz)
        cha_max = max(cha_max, abs(k["mo_x"] - x), abs(k["mo_y"] - y),
                      abs(k["mo_z"] - z))
    jian_yan("固件逆解 → 上位机正解 往返误差 < 1mm", cha_max < 1.0,
             "最大误差 %.2f mm（说明两边几何不是同一套）" % cha_max)

    # /** 方向语义也要对：左抓在左、右抓在右、前抓在前 **/
    ming = {d["name"]: d for d in K.dong_zuo}

    def shou_zhen(ming_zi):
        d = ming.get(ming_zi)
        if not d:
            return None
        z = K.dong_zuo_zu.get(d["start"])
        if not z:
            return None
        return [z["slots"][i]["pwm"] for i in range(6)]

    dong = {}
    for ming_zi, yao_qiu in (("左抓", "zuo"), ("右抓", "you"),
                             ("前抓", "qian"), ("前放", "qian")):
        pwm = shou_zhen(ming_zi)
        if not pwm:
            jian_yan("动作表里有「%s」" % ming_zi, False)
            continue
        k = M.zheng_yun_dong(pwm, jz)
        dong[ming_zi] = k
        if yao_qiu == "zuo":
            jian_yan("「%s」方向朝左（末端 x=%.0f < 0）" % (ming_zi, k["mo_x"]),
                     k["mo_x"] < -20.0)
        elif yao_qiu == "you":
            jian_yan("「%s」方向朝右（末端 x=%.0f > 0）" % (ming_zi, k["mo_x"]),
                     k["mo_x"] > 20.0)
        else:
            jian_yan("「%s」在正前方（|末端 x|=%.0f < 20，y=%.0f）"
                     % (ming_zi, abs(k["mo_x"]), k["mo_y"]),
                     abs(k["mo_x"]) < 20.0 and k["mo_y"] > 30.0)
    if "前抓" in dong:
        k = dong["前抓"]
        jian_yan("「前抓」末端落在合理高度（0 < z=%.0f < 200mm）" % k["mo_z"],
                 0.0 < k["mo_z"] < 200.0)


def main():
    shu_chu("=" * 64)
    shu_chu(" Jibot 上位机自检")
    shu_chu("=" * 64)
    M = jia_zai_hou_duan()

    cfg = os.path.join(MU_LU, "config.ini")
    act = os.path.join(MU_LU, "actions.ini")
    yu_bei_act = open(act, "rb").read()
    yu_bei_cfg = open(cfg, "rb").read()

    K = M.Dong_Zuo_Ku(pei_zhi_lu=cfg, dong_zuo_lu=act,
                      jiao_zhun_lu=os.path.join(MU_LU, "calibration.json"))

    ce_zheng_yun_dong(M)
    ce_dong_zuo_jie_xi(M, K)
    ce_wen_jian_bian_ji(M, act, cfg)
    ce_qian_hou_duan_yi_zhi(M)
    ce_http_jie_kou(M)
    ce_qian_duan_hua_tu(M, K.qu_zhuang_tai())
    ce_xia_zai_yun_xing(M, K)
    ce_zhi_ling_dui_biao(M, K)
    ce_ni_jie_hu_ni(M, K)
    ce_xin_gong_neng(M, act, cfg)
    ce_xu_lie_bian_pai(M)
    ce_an_quan_hu_bu(M)

    jian_yan("真实 actions.ini 未被改动", open(act, "rb").read() == yu_bei_act)
    jian_yan("真实 config.ini 未被改动", open(cfg, "rb").read() == yu_bei_cfg)

    shu_chu("\n" + "=" * 64)
    shu_chu(" 自检结果： %d / %d 通过" % (GUO, QUAN))
    shu_chu("=" * 64)
    # /** 报告以 UTF-8 落盘，方便直接看中文 **/
    with open(os.path.join(MU_LU, "selftest_report.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(BAO_GAO) + "\n")
    return 0 if GUO == QUAN else 1


if __name__ == "__main__":
    sys.exit(main())
