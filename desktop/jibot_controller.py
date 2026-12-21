#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# /**
#  * ============================================================================
#  *  Jibot 六轴机械臂 · 上位机 v7（Python + 网页界面）
#  * ----------------------------------------------------------------------------
#  *  v6 改动（2026-09-29，只动界面与 3D，不动任何功能/接口/报文）：
#  *    1) **整体换成赛博朋克暗色皮肤**：深空底 + 霓虹青/品红、切角玻璃面板、
#  *       扫描线、霓虹滑块与 HUD 读数。所有元素 id / 交互 / 报文一律照旧。
#  *    2) **操控页改座舱布局**：左边 3D 视口、右边六轴滑块**同屏**，
#  *       调轴时 3D 一直看得见（窄屏时视口吸顶，滚到滑块图也不走）。
#  *    3) **3D 更贴近真机**：实体金属材质（三点光 + 高光 + 青色轮廓光），
#  *       补齐俯仰关节的叉架、立柱/大臂/小臂的线束、铜柱、卡箍、指面橡胶垫、
#  *       全息地台 + 末端到地面的垂线和准星。
#  * ----------------------------------------------------------------------------
#  *  本版相对 v4 的改动（都是"现场调试好不好用"这一条线上的）：
#  *    1) **机械臂不再是线条图**：删掉原来的 SVG 侧视/俯视 + 3D 线框，
#  *       换成一个纯手写的三维实体渲染（`huaBi`）：方管六面体做杆件、
#  *       圆盘圆柱做舵机、末端是**平行两指夹爪**；所有面按深度排序铺色，
#  *       左边上前方一个固定光源，黑色铝件也能看出棱和面。
#  *       自动取景按机械臂真实包围盒缩放居中，任何姿态都不会出画布。
#  *    2) **选中哪个轴，图上就圈哪个轴**：对应关节套一个同色圆环（白描边）
#  *       + 一个写有"轴N 名字 PWM值"的标签，该轴所在的零件同时带一点同色调。
#  *    3) **动作分解成帧表**：选中"前抓"后，中间直接列出 帧1→帧5，
#  *       每行是 夹爪/腕转/腕俯/小臂/大臂/底座 六个脉宽，外加"本帧变化"
#  *       （相对上一帧哪几个轴动了多少）和"时间"（这一帧用多少 ms）。
#  *       新增【演一遍】：按每帧自己的时间从头逐帧走一遍，帧表高亮当前行，
#  *       勾了"播放时同步下发"且已连串口就边演边发给真机。
#  *    4) **现场调试手感**：【实时下发】默认关闭（勾选后拖动才发 `#00xPyyyyTzzzz!`，
#  *       110ms 防抖）；↑↓ 微调选中轴 ±10us（Shift 为 ±50us），←→ 换轴。
#  *    5) **版面收敛**：连接/动作/抓放放左栏，机械臂+帧表+六轴占中栏，
#  *       右栏只留"报文与指令"常驻，动作组同步/舵机偏差/校准/K210 全部折叠。
#  *       报文区在没连串口时也会把你点的下发记成"本机"一行，方便先对报文再接机器。
#  *    6) 保留：动作库、帧序列逐轴编辑、帧拆分、动作组下装/读回、
#  *       舵机偏差、ini 与 Zide 完全互通、下装只写前 6 个轴（97 字节，不串组）。
#  *
#  *  六个可动点（与固件舵机号对应）：
#  *    舵机5 夹爪开合 · 舵机4 腕部旋转 · 舵机3 腕部俯仰 ·
#  *    舵机2 小臂俯仰 · 舵机1 大臂俯仰 · 舵机0 底座旋转
#  *
#  *  读写文件（与 Zide 完全兼容，可互相打开）：
#  *    config.ini            舵机偏差、显示布局、动作名
#  *    actions.ini           每个动作组（帧）的姿态
#  *    calibration.json      每个轴的中位/量程/方向
#  *
#  *  依赖：pyserial（可选，没装就只能编辑 ini、不能连机械臂）
#  *    pip install pyserial
#  *
#  *  运行：python jibot_controller.py
#  *        浏览器打开 http://127.0.0.1:8848
#  * ============================================================================
#  **/

# /** 标准库 **/
import json
import math
import os
import re
import sys
import threading
import time
import webbrowser
from collections import deque
from functools import wraps
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

# /** 可选依赖：pyserial **/
try:
    import serial
    from serial.tools import list_ports
    YOU_PY_SERIAL = True
except Exception:
    YOU_PY_SERIAL = False

# /**
#  * 路径与端口常量
#  * 全部放在脚本所在目录，拷到哪都能跑
#  **/
JIAO_BEN_MU_LU   = os.path.dirname(os.path.abspath(__file__))
PEI_ZHI_INI      = os.path.join(JIAO_BEN_MU_LU, "config.ini")

DONG_ZUO_INI     = os.path.join(JIAO_BEN_MU_LU, "actions.ini")


def _sheng_cheng_api_qing_dan():
    # /**
    #  * 从本文件源码里抠出每个路由行（形如「路经变量 等于 "/api/某某"」），
    #  * 再往上找它所属的分组标题（# ---- 串口 ----）或块注释当说明。
    #  * 这样 /api/openapi 永远和代码同步 —— 以后加接口不用再手工补文档。
    #  *
    #  * 注意：这段注释自己也会被扫到，所以刻意不写出那个完整的判定式。
    #  **/
    qing = []
    try:
        with open(os.path.abspath(__file__), "r", encoding="utf-8") as f:
            hang = f.read().split("\n")
    except Exception:
        return qing

    def _shi_lu_you(xing):
        # /** 是不是一条路由判定行 **/
        return bool(re.search(r'lu_jing\s*==\s*"(/[^"]+)"', xing))

    for i, h in enumerate(hang):
        m = re.search(r'lu_jing\s*==\s*"(/[^"]+)"', h)
        if not m:
            continue
        lu = m.group(1)
        if not lu.startswith("/api"):
            continue
        if lu != lu.strip() or "某某" in lu:
            continue                      # /** 文档里的占位示例，不是真路由 **/
        if lu in [q["path"] for q in qing]:
            continue

        # ---- 说明：只认【紧邻 3 行内】的注释，远的不要（会张冠李戴到上一条路由）----
        zhu_shi = ""
        for j in range(i - 1, max(-1, i - 4), -1):
            x = hang[j].strip()
            if not x or _shi_lu_you(x):
                continue
            if x.startswith("#") and not x.startswith("# ----"):
                # /** 分组标题（# ---- xxx ----）不当事条路由的说明，由 fen_zu 单独记 **/
                nei = x.lstrip("#").strip().lstrip("/*").strip().lstrip("*").strip()
                nei = nei.replace("**/", "").strip().rstrip("*/").strip()
                if nei:
                    zhu_shi = nei
            break

        # ---- 分组：往上多找几行，直到撞见 `# ---- 分组名 ----` ----
        fen_zu = ""
        for j in range(i - 1, max(-1, i - 60), -1):
            x = hang[j].strip()
            if x.startswith("# ----"):
                fen_zu = x.lstrip("#").strip().strip("-").strip()
                break

        qing.append({"path": lu, "doc": (zhu_shi or fen_zu), "group": fen_zu})
    return qing


API_QING_DAN = _sheng_cheng_api_qing_dan()
JIAO_ZHUN_JSON   = os.path.join(JIAO_BEN_MU_LU, "calibration.json")
HTTP_DUAN_KOU    = 8848

# /** 动作组 ini 的正则： G0018={G0018#000P1500T1000!...} **/
RE_CAO_WEI = re.compile(r"#(\d{3})P(\d{4})T(\d{4})!")
RE_DONG_ZUO = re.compile(r"^G(\d+)=(.*)$")

# /** 舵机槽位数（Zide 约定 32）与机械臂轴数 **/
CAO_WEI_NUM = 32
ZHOU_NUM    = 6

# /** 舵机脉宽基准：1500us 中位，500~2500 有效，2500 行程对应 270° **/
PWM_ZHONG_WEI = 1500
PWM_ZUI_XIAO  = 500
PWM_ZUI_DA    = 2500
MEI_DU_US     = 2000.0 / 270.0

# /** 六个轴的显示名（顺序与固件舵机 0~5 一致） **/
ZHOU_MING = ["底座旋转", "大臂俯仰", "小臂俯仰", "手腕俯仰", "腕部旋转", "夹爪开合"]

# /**
#  * 六轴方向标签：轴号 -> [左端, 右端]
#  * 顺序与 App 一致；若某轴实物方向相反，在校准里把该轴"反向"打勾，标签会自动对调
#  **/
ZHOU_FANG_XIANG = {
    5: ["张开", "闭合"],
    4: ["左转", "右转"],
    3: ["向前", "向后"],
    2: ["向前", "向后"],
    1: ["向前", "向后"],
    0: ["左转", "右转"],
}
# /** App 里滑块的显示顺序：夹爪在最上、底座在最下 **/
ZHOU_XIAN_SHI_XU = [5, 4, 3, 2, 1, 0]

# /** 六个抓放快捷键（与固件 $QC!/$ZC!... 一致） **/
KUAI_JIE = [
    [["左抓", "$ZC!"], ["前抓", "$QC!"], ["右抓", "$YC!"]],
    [["左放", "$ZP!"], ["前放", "$QP!"], ["右放", "$YP!"]],
]

# /**
#  * 总线舵机命令族（Zide 的【总线配置】区，逐条来自 QT 源码 zxButtonClicked()）
#  *   fmt 里的 {id} 是目标舵机号（3 位补零），{a} 是可选参数；can="" 表示不需要参数
#  **/
ZONG_XIAN_MING_LING = [
    ["读版本",     "#{id}PVER!",       ""],
    ["读 ID",      "#{id}PID!",        ""],
    ["写 ID",      "#{id}PID{a:03d}!", "新ID"],
    ["读模式",     "#{id}PMOD!",       ""],
    ["写模式",     "#{id}PMOD{a}!",    "模式"],
    ["读角度",     "#{id}PRAD!",       ""],
    ["设最小Pmin", "#{id}PSMI!",       ""],
    ["设最大Pmax", "#{id}PSMX!",       ""],
    ["设中点",     "#{id}PCSD!",       ""],
    ["位置复位",   "#{id}P1500T0000!", ""],
    ["释放扭力",   "#{id}PULK!",       ""],
    ["恢复扭力",   "#{id}PULR!",       ""],
    ["位置校准",   "#{id}PSCK!",       ""],
    ["恢复出厂",   "#{id}PCLE0!",      ""],
    ["开机复力",   "#{id}PCSM!",       ""],
    ["开机释力",   "#{id}PCSR!",       ""],
    ["AT 测试",    "#{id}PAT!",        ""],
    ["停住单轴",   "#{id}PDST!",       ""],
    ["偏差清零",   "#255PDEB!",        ""],
]


def zong_xian_ming_ling(ji_id, a=""):
    # /**
    #  * 按舵机号把总线命令族渲染成可直接下发的文本列表。
    #  *   占位符 {id}     → 目标舵机号，补 3 位（255 = 广播）
    #  *         {a}      → 原样填入参数
    #  *         {a:03d}  → 参数补 3 位（写 ID 用）
    #  *   带参数的命令在 a 为空时返回空字符串（= 前端不显示这个按钮）。
    #  **/
    chu = []
    for ming, fmt, can in ZONG_XIAN_MING_LING:
        cmd = fmt.replace("{id}", "%03d" % int(ji_id))
        if "{a" in cmd:
            if str(a) == "":
                cmd = ""
            else:
                try:
                    cmd = cmd.replace("{a:03d}", "%03d" % int(a)).replace("{a}", str(a))
                except (ValueError, TypeError):
                    cmd = ""
        chu.append({"ming": ming, "cmd": cmd, "can": can})
    return chu

# /**
#  * 连杆尺寸（mm），与固件 app_kinematics_init(110,105,75,190) 完全一致
#  *   L0 底座立柱高、L1 大臂、L2 小臂、L3 腕到夹爪尖的延长杆
#  **/
GAN_L0_MM = 110.0
GAN_L1_MM = 105.0
GAN_L2_MM = 75.0
GAN_L3_MM = 190.0


# ===========================================================================
# /** INI 行编辑工具
#  *  不用 configparser：它会小写化 key（[group] 里是 GROUP），
#  *  还会把 key=value 改成 key = value，Zide 不一定认。逐行改最稳。
#  **/
# ===========================================================================

def du_ini_hang(lu_jing):
    # /** 读文件为行列表；不存在返回空表 **/
    if not os.path.exists(lu_jing):
        return []
    with open(lu_jing, "r", encoding="utf-8", errors="surrogateescape") as f:
        return f.read().splitlines()


def xie_ini_hang(lu_jing, hangs):
    # /** 先写临时文件再替换，避免写一半断电把原文件毁掉 **/
    lin_shi = lu_jing + ".tmp"
    with open(lin_shi, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
        f.write("\r\n".join(hangs))
        f.write("\r\n")
    if os.path.exists(lu_jing):
        os.replace(lin_shi, lu_jing)
    else:
        os.rename(lin_shi, lu_jing)


def qu_duan_fan_wei(hangs, duan_ming):
    # /** 返回段落的 [起, 止) 行号；段落以 [name] 开始，到下一个 [xxx] 前结束 **/
    biao_ti = "[" + duan_ming + "]"
    qi = None
    for i, hang in enumerate(hangs):
        if hang.strip() == biao_ti:
            qi = i + 1
            break
    if qi is None:
        return None
    zhi = len(hangs)
    for j in range(qi, len(hangs)):
        s = hangs[j].strip()
        if s.startswith("[") and s.endswith("]"):
            zhi = j
            break
    return (qi, zhi)


def ini_qu_zhi(hangs, duan_ming, jian_ming, mo_ren=""):
    # /** 读某个段里某个键的值（去除首尾空白） **/
    fan_wei = qu_duan_fan_wei(hangs, duan_ming)
    if not fan_wei:
        return mo_ren
    for i in range(fan_wei[0], fan_wei[1]):
        if "=" in hangs[i]:
            jian, _, zhi = hangs[i].partition("=")
            if jian.strip() == jian_ming:
                return zhi.strip()
    return mo_ren


def ini_she_zhi(hangs, duan_ming, jian_ming, zhi):
    # /** 写某个段里某个键；键不存在则插到段落末尾，段落不存在则新建 **/
    fan_wei = qu_duan_fan_wei(hangs, duan_ming)
    if not fan_wei:
        if hangs and hangs[-1].strip() != "":
            hangs.append("")
        hangs.append("[" + duan_ming + "]")
        hangs.append("%s=%s" % (jian_ming, zhi))
        return
    for i in range(fan_wei[0], fan_wei[1]):
        if "=" in hangs[i]:
            jian, _, _jiu = hangs[i].partition("=")
            if jian.strip() == jian_ming:
                hangs[i] = "%s=%s" % (jian_ming, zhi)
                return
    hangs.insert(fan_wei[1], "%s=%s" % (jian_ming, zhi))


def she_zhi_duan_dui(hangs, duan_ming, jian_zhi_dui):
    # /** 整段替换：把段落内容换成 jian_zhi_dui 里的键值对，顺序即写入顺序 **/
    fan_wei = qu_duan_fan_wei(hangs, duan_ming)
    zheng_wen = ["%s=%s" % (k, v) for k, v in jian_zhi_dui]
    if not fan_wei:
        if hangs and hangs[-1].strip() != "":
            hangs.append("")
        hangs.append("[" + duan_ming + "]")
        hangs.extend(zheng_wen)
        return
    hangs[fan_wei[0]:fan_wei[1]] = zheng_wen


# ===========================================================================
# /** 通用段表机制
#  *  Zide 的 config.ini 除 [group]（动作组数据）和 [steerN]（舵机标定）之外，
#  *  还有一大票结构完全一样的"配置表"段：
#  *     [global]        全局：zide_version / timeDownload / bg_index
#  *     [DGT0..15]      动作组槽位：dgtName / dgtStart / dgtEnd / dgtTime
#  *     [LD0..63]       联动：ldName / ldCmd
#  *     [CY0..15]       常用指令：cyName / cyCmd
#  *     [ps2_config]    手柄：ps2RedPressName{n} / ps2RedPressCmd{n} / …（n=1..16，四组）
#  *     [ir_config]     红外：irName{页}-{键} / irCmd{页}-{键}（页 1..3，键 1..21）
#  *     [btn_config]    按键：btn_func{n}/btn_cmd{n}(n=1..3) + ioKey_output{n}(n=1..24)
#  *                             + ioKey_input_rise{n}/ioKey_inputfall{n}/ioKey_input_time{n}
#  *     [ZVoice_config] 语音：ZVoice_Name / Zvoice_bid / ZVoice_Music / Zvoice_tip{n} …
#  *  这些段统一按"段 → [(键, 值)]"整段读/写，一套机制全覆盖，前端照 Zide 的分组渲染。
#  **/
# ===========================================================================

def du_duan(hangs, duan_ming):
    # /** 读整段，返回 [(键, 值)]，顺序即文件里的顺序 **/
    fan_wei = qu_duan_fan_wei(hangs, duan_ming)
    if not fan_wei:
        return []
    chu = []
    for i in range(fan_wei[0], fan_wei[1]):
        if "=" in hangs[i]:
            jian, _, zhi = hangs[i].partition("=")
            chu.append([jian, zhi])
    return chu


def lie_duan_ming(hangs):
    # /** 列出文件里所有段名，按出现顺序 **/
    chu = []
    for hang in hangs:
        s = hang.strip()
        if s.startswith("[") and s.endswith("]"):
            chu.append(s[1:-1])
    return chu


def ke_ya_duan(duan_ming):
    # /**
    #  * 可写的配置段白名单。
    #  * [group] 和 [steerN] 有专门的解析/渲染逻辑，不走这里，避免两套写法打架。
    #  **/
    if duan_ming in ("global", "ps2_config", "ir_config", "btn_config", "ZVoice_config"):
        return True
    if re.match(r"^(DGT|LD|CY)\d+$", duan_ming):
        return True
    return False


def xie_duan(hangs, duan_ming, jian_zhi_dui):
    # /** 整段替换；先做白名单校验，防止前端乱传段名把 ini 写坏 **/
    if not ke_ya_duan(duan_ming):
        raise ValueError("不允许写这个段：%s" % duan_ming)
    she_zhi_duan_dui(hangs, duan_ming, [(str(k), str(v)) for k, v in jian_zhi_dui])



# ===========================================================================
# /** 逆/正运动学：脉宽 ↔ 关节角 ↔ 末端坐标
#  *  公式取自固件 app_kinematics.c 的逆解，反推出正解，保证图形与实物同源：
#  *    raw1 = (pwm1-1500)*270/2000          → 大臂相对竖直的偏角
#  *    大臂与水平夹角 a1 = -raw1
#  *    小臂与水平夹角 a2 = a1 + raw2
#  *    末端杆与水平夹角 a3 = raw3 + 90 - a2
#  *  其中 rawN 为对应舵机脉宽换算出的角度
#  **/
# ===========================================================================

def mai_chong_zhuan_jiao(pwm, zhong_wei, liang_cheng, fang_xiang):
    # /** 脉宽 → 角度（度）：(脉宽-中位)/2000*行程*方向 **/
    return (float(pwm) - float(zhong_wei)) * float(liang_cheng) / 2000.0 * float(fang_xiang)


def zheng_yun_dong(zhou_pwm, jiao_zhun):
    # /**
    #  * 正运动学：6 个轴的脉宽 → 各关节平面坐标（侧视：水平距离 + 离地高度，单位 mm）
    #  * 返回 dict：关节角、肩/肘/腕/夹爪尖坐标、底座 yaw、爪开合
    #  *
    #  * ★ 这里的角度约定**必须和固件 app_kinematics.c 的逆解严格互逆**，
    #  *   否则界面上的 3D 姿态就会和真机对不上（曾经就是这样：大臂差 90°、
    #  *   小臂符号相反、底座左右反）。固件逆解里的四条换算是：
    #  *     jiao[1] = 大臂仰角 - 90    →  大臂仰角 = raw1 + 90
    #  *     jiao[2] = 肘部弯曲角(0=伸直) →  小臂仰角 = 大臂仰角 - raw2
    #  *     jiao[3] = 工具角 Alpha     →  工具角   = 小臂仰角 + raw3
    #  *     pwm0 = 1500 - 0.135*jiao0  →  底座方向角 theta6 = -raw0（右转为正）
    #  **/
    raw = [0.0] * ZHOU_NUM
    for i in range(ZHOU_NUM):
        k = jiao_zhun[i]
        raw[i] = mai_chong_zhuan_jiao(zhou_pwm[i], k["mid"], k["span"], k["sgn"])

    a1 = raw[1] + 90.0              # 大臂仰角（90 = 竖直向上）
    a2 = a1 - raw[2]                # 小臂仰角
    a3 = a2 + raw[3]                # 末端杆（工具）仰角 = 固件的 Alpha

    jian = [0.0, GAN_L0_MM]         # 肩关节
    zhou = [jian[0] + GAN_L1_MM * math.cos(math.radians(a1)),
            jian[1] + GAN_L1_MM * math.sin(math.radians(a1))]
    wan = [zhou[0] + GAN_L2_MM * math.cos(math.radians(a2)),
           zhou[1] + GAN_L2_MM * math.sin(math.radians(a2))]
    jian_tou = [wan[0] + GAN_L3_MM * math.cos(math.radians(a3)),
                wan[1] + GAN_L3_MM * math.sin(math.radians(a3))]

    # /** 底座 theta6：绕竖直轴旋转，转成三维末端坐标（mm）
    #     与 $KMS:x,y,z 同一套：x = 左右（右为正），y = 前后（前为正） **/
    yaw = math.radians(-raw[0])
    yuan_x = jian_tou[0] * math.sin(yaw)
    yuan_y = jian_tou[0] * math.cos(yaw)

    return {
        "raw": raw, "a1": a1, "a2": a2, "a3": a3, "yaw": -raw[0],
        "jian": jian, "zhou": zhou, "wan": wan, "jian_tou": jian_tou,
        "mo_x": yuan_x, "mo_y": yuan_y, "mo_z": jian_tou[1],
        "gong_zuo_ban_jing": math.hypot(yuan_x, yuan_y),
        "zhua": raw[5],
    }


def mo_ren_jiao_zhun():
    # /**
    #  * 默认校准表：中位 1500us、行程 270°、方向全取 +1
    #  * 若实物某轴方向相反，在界面【校准】里把该轴方向取反即可
    #  **/
    return [{"mid": PWM_ZHONG_WEI, "span": 270.0, "sgn": 1.0} for _ in range(ZHOU_NUM)]


# ===========================================================================
# /** 动作库：动作(动作名) → 帧序列 → 每帧 6 轴姿态
#  **/
# ===========================================================================

class Dong_Zuo_Ku(object):
    def __init__(self, pei_zhi_lu=PEI_ZHI_INI, dong_zuo_lu=DONG_ZUO_INI,
                 jiao_zhun_lu=JIAO_ZHUN_JSON):
        # /** 文件路径 + 线程锁 + 脏标志 **/
        self.pei_zhi_lu = pei_zhi_lu
        self.dong_zuo_lu = dong_zuo_lu
        self.jiao_zhun_lu = jiao_zhun_lu
        self.suo = threading.RLock()
        self.zang_pei_zhi = False
        self.zang_dong_zuo = False
        self.zai_ru()

    # ---------------- 载入 ----------------
    def zai_ru(self):
        # /** 一次性把配置文件读进内存并解析 **/
        with self.suo:
            self.pei_zhi_hang = du_ini_hang(self.pei_zhi_lu)
            self.dong_zuo_hang = du_ini_hang(self.dong_zuo_lu)
            self._jie_xi_duo_ji()
            self._jie_xi_dong_zuo_zu()
            self._jie_xi_dong_zuo()
            self._jie_xi_jiao_zhun()
            self.zang_pei_zhi = False
            self.zang_dong_zuo = False

    def _jie_xi_duo_ji(self):
        # /**
        #  * 解析 config.ini 的 [steer0..31]。
        #  * 字段与 Zide 完全对应：title/id/x/y/bias/pmin/pmax/labLeft/labRight/enable
        #  *   id      —— 真实舵机号（总线设备是 ID，PWM 舵机是接口序号）
        #  *   x / y   —— 该关节在机械臂示意图上的像素坐标（Zide 的拖拽布局用它）
        #  *   labLeft / labRight —— 滑块两端的文字
        #  **/
        self.duo_ji = []
        for i in range(CAO_WEI_NUM):
            duan = "steer%d" % i
            if qu_duan_fan_wei(self.pei_zhi_hang, duan) is None:
                continue
            self.duo_ji.append({
                "id": i,
                "dj_id": int(ini_qu_zhi(self.pei_zhi_hang, duan, "id", str(i)) or i),
                "title": ini_qu_zhi(self.pei_zhi_hang, duan, "title", "S%d" % i),
                "x": int(ini_qu_zhi(self.pei_zhi_hang, duan, "x", "0") or 0),
                "y": int(ini_qu_zhi(self.pei_zhi_hang, duan, "y", "0") or 0),
                "bias": int(ini_qu_zhi(self.pei_zhi_hang, duan, "bias", "0") or 0),
                "pmin": int(ini_qu_zhi(self.pei_zhi_hang, duan, "pmin", "500") or 500),
                "pmax": int(ini_qu_zhi(self.pei_zhi_hang, duan, "pmax", "2500") or 2500),
                "labLeft": ini_qu_zhi(self.pei_zhi_hang, duan, "labLeft", "小"),
                "labRight": ini_qu_zhi(self.pei_zhi_hang, duan, "labRight", "大"),
                "enable": ini_qu_zhi(self.pei_zhi_hang, duan, "enable", "true").lower() == "true",
            })

    def _jie_xi_dong_zuo_zu(self):
        # /**
        #  * 解析 [group] 里的每一帧： G0018={G0018#000P1500T1000!...}
        #  * 只保留真正的舵机槽位（id/pwm/time），补齐到 32 槽方便界面按列编辑
        #  **/
        self.dong_zuo_zu = {}
        for hang_hao, hang in enumerate(self.dong_zuo_hang):
            pi = RE_DONG_ZUO.match(hang.strip())
            if not pi:
                continue
            xu_hao = int(pi.group(1))
            yuan_wen = pi.group(2).strip()
            cao_wei = []
            for c in RE_CAO_WEI.finditer(yuan_wen):
                cao_wei.append({"id": int(c.group(1)),
                                "pwm": int(c.group(2)),
                                "time": int(c.group(3))})
            while len(cao_wei) < CAO_WEI_NUM:
                cao_wei.append({"id": len(cao_wei), "pwm": 0, "time": 1000})
            self.dong_zuo_zu[xu_hao] = {
                "index": xu_hao,
                "slots": cao_wei[:CAO_WEI_NUM],
                "hang_hao": hang_hao,
                "yuan_wen": yuan_wen,
                "bei_gai": False,
            }

    def _jie_xi_dong_zuo(self):
        # /**
        #  * 解析 [cellName]：cellnameN=名字, cellnameIndexN=起始帧号
        #  * 帧数不外读 cellCount，直接由"下一个动作的起始帧 - 本动作起始帧"推出，
        #  * 最后一个动作取到最大帧号为止。这样 [cellName] 单点即自洽，
        #  * [cellCount] 只作为写回的镜像。
        #  **/
        tiao_mu = []
        shu = int(ini_qu_zhi(self.dong_zuo_hang, "cellName", "num", "0") or 0)
        for i in range(shu):
            ming = ini_qu_zhi(self.dong_zuo_hang, "cellName", "cellname%d" % i, "")
            qi = int(ini_qu_zhi(self.dong_zuo_hang, "cellName", "cellnameIndex%d" % i, "0") or 0)
            tiao_mu.append({"name": ming, "start": qi})
        tiao_mu.sort(key=lambda x: x["start"])

        # /** 帧总数：取最大帧号 +1，保证末尾动作能取到最后一帧 **/
        zui_da = -1
        for k in self.dong_zuo_zu:
            if k > zui_da:
                zui_da = k
        zong_shu = zui_da + 1

        self.dong_zuo = []
        for i, t in enumerate(tiao_mu):
            qi = t["start"]
            zhi = tiao_mu[i + 1]["start"] if i + 1 < len(tiao_mu) else zong_shu
            ge_shu = max(1, zhi - qi)
            self.dong_zuo.append({"name": t["name"] or ("动作%d" % i),
                                  "start": qi, "count": ge_shu})

    def _jie_xi_jiao_zhun(self):
        # /** 读可视化校准；文件不存在或损坏就退回默认值 **/
        self.jiao_zhun = mo_ren_jiao_zhun()
        if not os.path.exists(self.jiao_zhun_lu):
            return
        try:
            with open(self.jiao_zhun_lu, "r", encoding="utf-8") as f:
                shu_ju = json.load(f)
            for i in range(ZHOU_NUM):
                if i < len(shu_ju):
                    self.jiao_zhun[i] = {
                        "mid": float(shu_ju[i].get("mid", PWM_ZHONG_WEI)),
                        "span": float(shu_ju[i].get("span", 270.0)),
                        "sgn": float(shu_ju[i].get("sgn", 1.0)),
                    }
        except Exception:
            pass

    # ---------------- 结构工具 ----------------
    def _zu_hao_lie_biao(self):
        # /** 当前所有帧号，升序 **/
        return sorted(self.dong_zuo_zu.keys())

    def _qu_zhen_lie_biao(self):
        # /** 按帧号升序取出帧对象列表（引用，改它等于改库） **/
        return [self.dong_zuo_zu[h] for h in self._zu_hao_lie_biao()]

    def _she_zhen_lie_biao(self, lie):
        # /**
        #  * 用列表整体替换帧序列，并重排成 0..N-1 连续帧号
        #  * 增删帧统一走这里，避免逐号挪动时错位
        #  **/
        self.dong_zuo_zu = {}
        for i, z in enumerate(lie):
            z["index"] = i
            z["bei_gai"] = True
            self.dong_zuo_zu[i] = z

    def _gui_fan_hua_dong_zuo(self):
        # /**
        #  * 按 start 重排动作、重算每个动作的帧数
        #  * 帧数不外存，恒由"下一个动作的起始帧 - 本动作起始帧"推出，
        #  * 最后一个动作取到末尾，保证 [cellName]/[cellCount] 永远自洽。
        #  * 删帧可能让两个动作撞到同一起始帧，此时前一个动作已无帧可用，
        #  * 直接丢弃它（保留 start 更大的那个），否则 ini 会出现重叠区间。
        #  **/
        zong = len(self.dong_zuo_zu)
        dong = []
        for d in sorted(self.dong_zuo, key=lambda x: int(x["start"])):
            qi = int(d["start"])
            if qi < 0 or qi >= zong:
                continue                                   # 起始帧越界，丢弃
            if dong and qi <= int(dong[-1]["start"]):
                continue                                   # 与上一个撞车，丢弃
            dong.append({"name": str(d["name"]), "start": qi, "count": 1})
        if not dong:                                       # 全被丢光就兜一个
            dong = [{"name": "动作0", "start": 0, "count": zong}]
        dong[0]["start"] = 0
        for i, d in enumerate(dong):
            zhi = int(dong[i + 1]["start"]) if i + 1 < len(dong) else zong
            d["count"] = max(1, zhi - int(d["start"]))
        self.dong_zuo = dong

    def _xuan_ran_dong_zuo_zu(self):
        # /** 把内存里的帧序列渲染回 [group] 段，整段替换，保证行号连续 **/
        if qu_duan_fan_wei(self.dong_zuo_hang, "group") is None:
            self.dong_zuo_hang.append("[group]")
        hang_lie = [self._xuan_ran_yi_zhen(hao, self.dong_zuo_zu[hao]["slots"])
                    for hao in self._zu_hao_lie_biao()]
        fan_wei = qu_duan_fan_wei(self.dong_zuo_hang, "group")
        self.dong_zuo_hang[fan_wei[0]:fan_wei[1]] = hang_lie

    def _xuan_ran_dong_zuo_biao(self):
        # /** 把动作表写回 [cellName] 和 [cellCount]，两个段保持一致 **/
        jian_dui_ming, jian_dui_shu = [], []
        for i, d in enumerate(self.dong_zuo):
            jian_dui_ming.append(("cellname%d" % i, d["name"]))
            jian_dui_ming.append(("cellnameIndex%d" % i, int(d["start"])))
            jian_dui_shu.append(("row%d" % i, int(d["start"])))
            jian_dui_shu.append(("count%d" % i, int(d["count"])))
            jian_dui_shu.append(("zhedie%d" % i, 0))
        jian_dui_ming.append(("num", len(self.dong_zuo)))
        jian_dui_shu.append(("num", len(self.dong_zuo)))
        she_zhi_duan_dui(self.dong_zuo_hang, "cellName", jian_dui_ming)
        she_zhi_duan_dui(self.dong_zuo_hang, "cellCount", jian_dui_shu)

    @staticmethod
    def _xuan_ran_yi_zhen(xu_hao, cao_wei):
        # /** 单帧渲染： G0018={G0018#000P1500T1000!...} **/
        zheng_wen = "".join("#%03dP%04dT%04d!" % (
            int(c["id"]) % 1000,
            max(0, min(9999, int(c["pwm"]))),
            max(0, min(9999, int(c["time"])))) for c in cao_wei)
        return "G%04d={G%04d%s}" % (xu_hao, xu_hao, zheng_wen)

    # ---------------- 修改 ----------------
    def she_zhi_duo_ji_pian_cha(self, ji_id, zi_duan, zhi):
        # /** 改 config.ini 里某个舵机的字段（与 Zide 的 [steerN] 一一对应） **/
        with self.suo:
            duan = "steer%d" % ji_id
            if zi_duan in ("title", "labLeft", "labRight"):
                ini_she_zhi(self.pei_zhi_hang, duan, zi_duan, str(zhi))
            elif zi_duan in ("bias", "pmin", "pmax", "id", "x", "y"):
                ini_she_zhi(self.pei_zhi_hang, duan, zi_duan, str(int(zhi)))
            elif zi_duan == "enable":
                ini_she_zhi(self.pei_zhi_hang, duan, "enable", "true" if zhi else "false")
            else:
                return False
            self._jie_xi_duo_ji()
            self.zang_pei_zhi = True
            return True

    # ---------------- 通用配置段（DGT / LD / CY / PS2 / 红外 / IO / 语音 / global） ----------------
    def du_quan_bu_duan(self):
        # /** 把全部可编辑配置段一次性打包给前端（总量很小，省得来回请求） **/
        with self.suo:
            chu = {}
            for d in lie_duan_ming(self.pei_zhi_hang):
                if ke_ya_duan(d):
                    chu[d] = du_duan(self.pei_zhi_hang, d)
            return chu

    def xie_yi_duan(self, duan_ming, jian_zhi_dui):
        # /** 整段覆盖写 + 立刻落盘（Zide 也是边改边存） **/
        with self.suo:
            xie_duan(self.pei_zhi_hang, duan_ming, jian_zhi_dui)
            xie_ini_hang(self.pei_zhi_lu, self.pei_zhi_hang)
            self.zang_pei_zhi = False
            return True

    def she_zhi_yi_zhen(self, xu_hao, cao_wei):
        # /** 覆盖式写入一帧的 32 个槽位 **/
        with self.suo:
            if xu_hao not in self.dong_zuo_zu:
                self.dong_zuo_zu[xu_hao] = {"index": xu_hao, "slots": [], "hang_hao": -1,
                                            "yuan_wen": "", "bei_gai": True}
            z = self.dong_zuo_zu[xu_hao]
            z["slots"] = [dict(c) for c in cao_wei[:CAO_WEI_NUM]]
            while len(z["slots"]) < CAO_WEI_NUM:
                z["slots"].append({"id": len(z["slots"]), "pwm": 0, "time": 1000})
            z["bei_gai"] = True
            self._xuan_ran_dong_zuo_zu()
            self.zang_dong_zuo = True
            return True

    def zeng_jia_zhen(self, wei_zhi, yuan_ben=None):
        # /**
        #  * 在 wei_zhi 处插入一帧（wei_zhi 是插入后该帧所处的位置 0..N）
        #  * 传 yuan_ben 则复制那一帧的 32 槽，否则用中位
        #  **/
        with self.suo:
            lie = self._qu_zhen_lie_biao()
            if yuan_ben is not None and yuan_ben in self.dong_zuo_zu:
                xin_cao = [dict(c) for c in self.dong_zuo_zu[yuan_ben]["slots"]]
            else:
                xin_cao = [{"id": i, "pwm": PWM_ZHONG_WEI if i < ZHOU_NUM else 0,
                            "time": 1000} for i in range(CAO_WEI_NUM)]
            wei_zhi = max(0, min(len(lie), int(wei_zhi)))
            lie.insert(wei_zhi, {"index": wei_zhi, "slots": xin_cao, "hang_hao": -1,
                                 "yuan_wen": "", "bei_gai": True})
            self._she_zhen_lie_biao(lie)
            for d in self.dong_zuo:
                if int(d["start"]) >= wei_zhi:
                    d["start"] = int(d["start"]) + 1
            self._gui_fan_hua_dong_zuo()
            self._xuan_ran_dong_zuo_zu()
            self._xuan_ran_dong_zuo_biao()
            self.zang_dong_zuo = True
            return wei_zhi

    def shan_chu_zhen(self, xu_hao):
        # /** 删除一帧；至少保留一帧，否则 ini 里的动作范围会空 **/
        with self.suo:
            lie = self._qu_zhen_lie_biao()
            if len(lie) <= 1 or xu_hao < 0 or xu_hao >= len(lie):
                return False
            lie.pop(int(xu_hao))
            self._she_zhen_lie_biao(lie)
            for d in self.dong_zuo:
                if int(d["start"]) > int(xu_hao):
                    d["start"] = int(d["start"]) - 1
            self._gui_fan_hua_dong_zuo()
            self._xuan_ran_dong_zuo_zu()
            self._xuan_ran_dong_zuo_biao()
            self.zang_dong_zuo = True
            return True

    def fen_chai_yi_zhen(self, xu_hao):
        # /**
        #  * 把一帧拆成"逐轴到位"的若干帧
        #  * 判据：与前一帧相比，若同时有 ≥2 个轴变化，就按变化量从大到小逐个生成中间帧，
        #  *       每个中间帧只让一个轴动，其余轴保持上一帧的值 —— 这样就能逐轴微调。
        #  * 原帧保留在最后，爪开合、腕旋转这些数值不会被改写。
        #  **/
        with self.suo:
            lie = self._qu_zhen_lie_biao()
            if xu_hao <= 0 or xu_hao >= len(lie):
                return 0
            qian = lie[xu_hao - 1]["slots"]
            hou = lie[xu_hao]["slots"]

            bian_hua = []
            for i in range(ZHOU_NUM):
                cha = int(hou[i]["pwm"]) - int(qian[i]["pwm"])
                if abs(cha) > 1:
                    bian_hua.append((i, cha))
            if len(bian_hua) < 2:
                return 0

            bian_hua.sort(key=lambda x: -abs(x[1]))       # 先动变化大的轴
            jie_guo = []
            mu_qian = [dict(c) for c in qian]
            for (zhou, _cha) in bian_hua[:-1]:            # 前 n-1 个轴各生成一个心跳帧
                xin = [dict(c) for c in mu_qian]
                xin[zhou]["pwm"] = int(hou[zhou]["pwm"])
                xin[zhou]["time"] = int(hou[zhou]["time"])
                jie_guo.append({"index": 0, "slots": xin, "hang_hao": -1,
                                "yuan_wen": "", "bei_gai": True})
                mu_qian = xin
            jie_guo.append(lie[xu_hao])                   # 最后一帧用原帧收尾

            xin_lie = lie[:xu_hao] + jie_guo + lie[xu_hao + 1:]
            tian_jia = len(jie_guo) - 1
            self._she_zhen_lie_biao(xin_lie)
            for d in self.dong_zuo:
                if int(d["start"]) > int(xu_hao):
                    d["start"] = int(d["start"]) + tian_jia
            self._gui_fan_hua_dong_zuo()
            self._xuan_ran_dong_zuo_zu()
            self._xuan_ran_dong_zuo_biao()
            self.zang_dong_zuo = True
            return len(jie_guo)

    def she_zhi_dong_zuo(self, lie_biao):
        # /** 整表替换动作列表（改名、调起始帧、增删动作），帧数随后统一重算 **/
        with self.suo:
            if not lie_biao:
                return False
            self.dong_zuo = [{"name": str(x.get("name", "动作")),
                              "start": int(x.get("start", 0)),
                              "count": max(1, int(x.get("count", 1)))} for x in lie_biao]
            self._gui_fan_hua_dong_zuo()
            self._xuan_ran_dong_zuo_biao()
            self.zang_dong_zuo = True
            return True

    # ---------------- 动作表结构操作（增 / 插 / 删 / 移 / 排序） ----------------
    # /**
    #  * 统一走"拆开 → 调整 → 合并"三步：
    #  *   拆：[动作] + [帧] 变成 [(名称, [帧…]), …]，每段自带自己的帧内容
    #  *   合并：把各段帧按新顺序展平，帧号重排成 0..N-1，再按各段长度重算 start/count
    #  * 这样增删动作、移动动作都不会让 [cellName]/[cellCount] 和 [group] 对不上。
    #  **/
    def _chai_dong_zuo_wei_zhen(self):
        with self.suo:
            chai = []
            for d in self.dong_zuo:
                qi = int(d["start"])
                shu = max(1, int(d["count"]))
                zhen = [self.dong_zuo_zu[qi + k] for k in range(shu)
                        if (qi + k) in self.dong_zuo_zu]
                if not zhen and qi in self.dong_zuo_zu:
                    zhen = [self.dong_zuo_zu[qi]]
                chai.append([str(d["name"]), zhen])
            return chai

    def _he_bing_dong_zuo_wei_zhen(self, chai):
        with self.suo:
            lie, dong = [], []
            for ming, zhen in chai:
                dong.append({"name": ming, "start": len(lie), "count": max(1, len(zhen))})
                lie.extend(zhen)
            if not lie:
                return False
            self._she_zhen_lie_biao(lie)
            self.dong_zuo = dong
            self._gui_fan_hua_dong_zuo()
            self._xuan_ran_dong_zuo_zu()
            self._xuan_ran_dong_zuo_biao()
            self.zang_dong_zuo = True
            return True

    def cha_ru_dong_zuo(self, wei_zhi, ming="新动作"):
        # /** 在 wei_zhi 处插入一个动作，自带一帧中位姿态 **/
        chai = self._chai_dong_zuo_wei_zhen()
        wei_zhi = max(0, min(len(chai), int(wei_zhi)))
        xin = {"index": 0, "hang_hao": -1, "yuan_wen": "", "bei_gai": True,
               "slots": [{"id": i, "pwm": PWM_ZHONG_WEI if i < ZHOU_NUM else 0,
                          "time": 1000} for i in range(CAO_WEI_NUM)]}
        chai.insert(wei_zhi, [str(ming), [xin]])
        return self._he_bing_dong_zuo_wei_zhen(chai)

    def shan_chu_dong_zuo(self, wei_zhi):
        # /** 删除一个动作（连同它名下的帧）；至少留一个动作 **/
        chai = self._chai_dong_zuo_wei_zhen()
        if len(chai) <= 1 or not (0 <= int(wei_zhi) < len(chai)):
            return False
        chai.pop(int(wei_zhi))
        return self._he_bing_dong_zuo_wei_zhen(chai)

    def yi_dong_dong_zuo(self, wei_zhi, fang_xiang):
        # /** 相邻上/下移：把两个动作的"名称 + 帧内容"整体对调 **/
        chai = self._chai_dong_zuo_wei_zhen()
        i = int(wei_zhi)
        j = i + (1 if int(fang_xiang) > 0 else -1)
        if not (0 <= i < len(chai)) or not (0 <= j < len(chai)):
            return False
        chai[i], chai[j] = chai[j], chai[i]
        return self._he_bing_dong_zuo_wei_zhen(chai)

    def pai_xu_dong_zuo(self):
        # /** 按名称升序排序（对应Zide 的 sort_ascend） **/
        chai = self._chai_dong_zuo_wei_zhen()
        chai.sort(key=lambda x: x[0])
        return self._he_bing_dong_zuo_wei_zhen(chai)

    def chong_ming_ming_dong_zuo(self, wei_zhi, ming):
        # /** 只改名，不动帧 **/
        with self.suo:
            if not (0 <= int(wei_zhi) < len(self.dong_zuo)):
                return False
            self.dong_zuo[int(wei_zhi)]["name"] = str(ming)
            self._xuan_ran_dong_zuo_biao()
            self.zang_dong_zuo = True
            return True

    def she_zhi_jiao_zhun(self, biao):
        # /** 保存可视化校准表 **/        with self.suo:
            for i in range(ZHOU_NUM):
                if i < len(biao):
                    self.jiao_zhun[i] = {
                        "mid": float(biao[i].get("mid", PWM_ZHONG_WEI)),
                        "span": float(biao[i].get("span", 270.0)),
                        "sgn": float(biao[i].get("sgn", 1.0)),
                    }
            with open(self.jiao_zhun_lu, "w", encoding="utf-8") as f:
                json.dump(self.jiao_zhun, f, ensure_ascii=False, indent=2)
            return True

    @staticmethod
    def xuan_ran_yun_xing_zhou(cao_wei):
        # /**
        #  * 只渲染前 6 个轴（真正参与动作的舵机 0~5），且**强制按槽位下标当舵机号**。
        #  * 固件每个动作组槽位只有 256 字节，32 槽整帧约 487 字节会越界覆盖相邻组；
        #  * 6 槽约 97 字节，既塞得进槽位，也避免 ini 末尾的 #005P0000 把夹爪顶回 0。
        #  **/
        return "".join("#%03dP%04dT%04d!" % (
            i % 1000,
            max(0, min(9999, int(cao_wei[i]["pwm"]))),
            max(0, min(9999, int(cao_wei[i]["time"]))))
            for i in range(ZHOU_NUM))

    # ---------------- 保存 ----------------
    def bao_cun_pei_zhi(self):
        # /** 落盘 config.ini **/
        with self.suo:
            xie_ini_hang(self.pei_zhi_lu, self.pei_zhi_hang)
            self.zang_pei_zhi = False
            return self.pei_zhi_lu

    def bao_cun_dong_zuo(self):
        # /** 先把内存结构渲染回 ini 文本，再落盘 **/
        with self.suo:
            self._xuan_ran_dong_zuo_zu()
            self._xuan_ran_dong_zuo_biao()
            xie_ini_hang(self.dong_zuo_lu, self.dong_zuo_hang)
            self.zang_dong_zuo = False
            return self.dong_zuo_lu

    # ---------------- 工程文件：打开 / 追加 / 另存（对齐 zide 的"打开工程/追加工程"）----------------
    def da_kai_gong_cheng(self, lu_jing):
        # /**
        #  * 从任意"config.ini 类"文件载入：**配置段 + 动作组一起读**。
        #  * zide 的工程文件就是一个 ini 装全部（[steerN] + [group] + …），
        #  * 我们两边也都写得出来，所以随便拿哪一份都能开。
        #  **/
        with self.suo:
            lu_jing = os.path.abspath(str(lu_jing).strip().strip('"'))
            if not os.path.exists(lu_jing):
                raise ValueError("找不到文件：%s" % lu_jing)
            pei = du_ini_hang(lu_jing)
            if (qu_duan_fan_wei(pei, "steer0") is None
                    and qu_duan_fan_wei(pei, "group") is None):
                raise ValueError("这个文件里既没有 [steer0] 也没有 [group]，不像工程文件")
            self.pei_zhi_hang = pei
            self.dong_zuo_hang = du_ini_hang(lu_jing)
            # 工程存哪就写回哪 —— 之后保存直接覆盖这一个文件
            self.pei_zhi_lu = lu_jing
            self.dong_zuo_lu = lu_jing
            self._jie_xi_duo_ji()
            self._jie_xi_dong_zuo_zu()
            self._jie_xi_dong_zuo()
            self.zang_pei_zhi = False
            self.zang_dong_zuo = False
            return {"lu_jing": lu_jing, "dong_zuo": len(self.dong_zuo),
                    "zhen": len(self.dong_zuo_zu), "duo_ji": len(self.duo_ji)}

    def zhui_jia_gong_cheng(self, lu_jing):
        # /** 追加工程：把对方文件里的动作组接到当前动作表后面（名字重复就加后缀）**/
        with self.suo:
            lu_jing = os.path.abspath(str(lu_jing).strip().strip('"'))
            if not os.path.exists(lu_jing):
                raise ValueError("找不到文件：%s" % lu_jing)
            tmp = Dong_Zuo_Ku(pei_zhi_lu=lu_jing, dong_zuo_lu=lu_jing,
                              jiao_zhun_lu=self.jiao_zhun_lu)
            chai = self._chai_dong_zuo_wei_zhen()
            yi_you = set(n for n, _z in chai)
            jia = 0
            for d in tmp.dong_zuo:
                qi = int(d["start"])
                shu = max(1, int(d["count"]))
                zhen = [tmp.dong_zuo_zu[qi + k] for k in range(shu)
                        if (qi + k) in tmp.dong_zuo_zu]
                if not zhen:
                    continue
                nm = str(d["name"])
                if nm in yi_you:
                    nm = nm + "(2)"
                    while nm in yi_you:
                        nm = nm + "'"
                yi_you.add(nm)
                chai.append([nm, zhen])
                jia += 1
            ok = self._he_bing_dong_zuo_wei_zhen(chai)
            return {"ok": ok, "jia_le": jia, "zong": len(self.dong_zuo)}

    def gong_cheng_bao_cun(self, lu_jing=None):
        # /**
        #  * 保存工程。带路径 = 另存为。
        #  * 注意：如果配置和动作组指向**同一个文件**（打开工程后就是这样），
        #  * 必须把两边的段落**合并后一次写**，否则后写的会把先写的冲掉。
        #  **/
        with self.suo:
            lu = os.path.abspath(str(lu_jing).strip().strip('"')) if lu_jing else self.pei_zhi_lu
            if os.path.abspath(self.pei_zhi_lu) == os.path.abspath(self.dong_zuo_lu):
                he = list(self.pei_zhi_hang)
                for d in ("group", "cellName", "cellCount"):
                    fb = qu_duan_fan_wei(self.dong_zuo_hang, d)
                    if fb is None:
                        continue
                    xin = list(self.dong_zuo_hang[fb[0]:fb[1]])
                    fa = qu_duan_fan_wei(he, d)
                    if fa is None:
                        if he and he[-1].strip() != "":
                            he.append("")
                        he.append("[%s]" % d)
                        he.extend(xin)
                    else:
                        he[fa[0]:fa[1]] = xin
                xie_ini_hang(lu, he)
                self.pei_zhi_hang = list(he)
                self.dong_zuo_hang = list(he)
            else:
                xie_ini_hang(self.pei_zhi_lu, self.pei_zhi_hang)
                xie_ini_hang(self.dong_zuo_lu, self.dong_zuo_hang)
            self.pei_zhi_lu = lu
            self.dong_zuo_lu = lu
            self.zang_pei_zhi = False
            self.zang_dong_zuo = False
            return lu

    def qu_zhuang_tai(self):
        # /** 打包给前端的全部状态 **/
        with self.suo:
            zhen = []
            for hao in self._zu_hao_lie_biao():
                z = self.dong_zuo_zu[hao]
                zhen.append({"index": hao,
                             "zhou": [dict(z["slots"][i]) for i in range(ZHOU_NUM)]})
            return {
                "pei_zhi_lu": self.pei_zhi_lu,
                "dong_zuo_lu": self.dong_zuo_lu,
                "duo_ji": self.duo_ji,
                "dong_zuo": self.dong_zuo,
                "zhen": zhen,
                "zhou_num": ZHOU_NUM,
                "cao_wei_num": CAO_WEI_NUM,
                "zhou_ming": ZHOU_MING,
                "zhou_fang_xiang": {str(k): v for k, v in ZHOU_FANG_XIANG.items()},
                "zhou_xian_shi_xu": ZHOU_XIAN_SHI_XU,
                "kuai_jie": KUAI_JIE,
                "jiao_zhun": self.jiao_zhun,
                "ini": self.du_quan_bu_duan(),
                "duan_ming": lie_duan_ming(self.pei_zhi_hang),
                "gong_cheng": {"pei_zhi": self.pei_zhi_lu, "dong_zuo": self.dong_zuo_lu,
                               "tong_yi_ge": os.path.abspath(self.pei_zhi_lu)
                                             == os.path.abspath(self.dong_zuo_lu)},
                "zong_xian_ming_ling": ZONG_XIAN_MING_LING,
                "gan": {"L0": GAN_L0_MM, "L1": GAN_L1_MM, "L2": GAN_L2_MM, "L3": GAN_L3_MM},
                "pwm_zhong": PWM_ZHONG_WEI,
                "pwm_min": PWM_ZUI_XIAO,
                "pwm_max": PWM_ZUI_DA,
                "zang_pei_zhi": self.zang_pei_zhi,
                "zang_dong_zuo": self.zang_dong_zuo,
            }


# ===========================================================================
# /** 串口链路：连接、收发、日志环形缓冲
#  **/
# ===========================================================================

# 同一串口一次只运行一个事务。重复点击直接拒绝，不排队等待以后再动。
CHUAN_KOU_REN_WU_SUO = threading.RLock()
REN_WU = threading.local()


def chuan_kou_ren_wu(han_shu):
    @wraps(han_shu)
    def bao_zhuang(*args, **kwargs):
        if not CHUAN_KOU_REN_WU_SUO.acquire(blocking=False):
            raise RuntimeError("串口任务进行中，请等待完成或先停止")
        wai_ceng = not hasattr(REN_WU, "dai")
        try:
            if wai_ceng:
                with TING_ZHI_SUO:
                    if TING_ZHI_ZHUANG_TAI.get("deng_dai"):
                        raise RuntimeError("正在等待软件停止确认，请稍后再试")
                    REN_WU.dai = TING_ZHI_ZHUANG_TAI["ji_shu"]
            return han_shu(*args, **kwargs)
        finally:
            if wai_ceng and hasattr(REN_WU, "dai"):
                del REN_WU.dai
            CHUAN_KOU_REN_WU_SUO.release()
    return bao_zhuang


class Chuan_Kou(object):
    def __init__(self):
        # /** 串口句柄 + 锁 + 日志 + 接收线程 **/
        self.kou = None
        self.suo = threading.RLock()
        self.ri_zhi_suo = threading.RLock()
        self.ri_zhi = deque(maxlen=1000)
        self.shou_hang = deque(maxlen=4096)
        self.ri_zhi_hao = self.shou_hang_hao = 0
        self.shou_zi_shu = 0
        self.shou_huan_cun = b""
        self._ting = False
        self._xian_cheng = None
        self.duan_kou = ""
        self.bo_te_lu = 115200

    def lie_biao_duan_kou(self):
        # /** 枚举本机串口 **/
        if not YOU_PY_SERIAL:
            return []
        return [{"device": p.device, "desc": p.description or ""}
                for p in list_ports.comports()]

    @chuan_kou_ren_wu
    def lian_jie(self, duan_kou, bo_te_lu=115200):
        # /** 打开串口并启动接收线程 **/
        if not YOU_PY_SERIAL:
            raise RuntimeError("未安装 pyserial，请先执行：pip install pyserial")
        self.duan_kai()
        self.kou = serial.Serial(port=duan_kou, baudrate=int(bo_te_lu), bytesize=8,
                                 parity="N", stopbits=1, timeout=0.05)
        self.duan_kou, self.bo_te_lu = duan_kou, int(bo_te_lu)
        self._ting = False
        self._xian_cheng = threading.Thread(target=self._du_shu_xian_cheng, daemon=True)
        self._xian_cheng.start()
        self.ji_ri_zhi("[PC] 已连接 %s @ %d" % (duan_kou, int(bo_te_lu)))
        return True

    @chuan_kou_ren_wu
    def duan_kai(self):
        # /** 停线程、关串口 **/
        self._ting = True
        if self._xian_cheng and self._xian_cheng.is_alive():
            self._xian_cheng.join(timeout=0.5)
        self._xian_cheng = None
        if self.kou:
            try:
                self.kou.close()
            except Exception:
                pass
        self.kou = None
        self.shou_huan_cun = b""

    @property
    def yi_lian(self):
        # /** 是否处于已连接状态 **/
        return self.kou is not None and getattr(self.kou, "is_open", False)

    def ji_ri_zhi(self, wen_ben):
        # /** 记一条带时间戳的日志；固件回复另存一份纯正文，供读回解析 **/
        with self.ri_zhi_suo:
            self.ri_zhi_hao += 1
            self.ri_zhi.append("%s %s" % (time.strftime("%H:%M:%S"), wen_ben))
            if wen_ben.startswith("[机械臂]"):
                self.shou_hang_hao += 1
                self.shou_hang.append(wen_ben[len("[机械臂]"):].strip())

    def qu_ri_zhi(self, qi=0):
        with self.ri_zhi_suo:
            hao = self.ri_zhi_hao
            n = hao - qi if 0 <= qi <= hao else hao
            return {"log": list(self.ri_zhi)[-n:] if n else [], "next": hao}

    def shou_hang_biao(self):
        # 发送之前记绝对序号，避免快速回包或队列滚动时漏掉应答。
        with self.ri_zhi_suo:
            return self.shou_hang_hao

    def xin_hang(self, qi):
        with self.ri_zhi_suo:
            n = self.shou_hang_hao - qi
            if n < 0 or n > len(self.shou_hang):
                raise RuntimeError("串口回复记录已过期，请重新核对")
            return list(self.shou_hang)[-n:] if n else []

    def shou_ji_hang(self, chao_shi=1.5, jing_mo=0.25, qi_qi=None, ting_ji_shu=None, bao_liu_kong=False):
        # /**
        #  * 从 qi_qi（不给就取当前）开始收集固件回复行（正文）。
        #  * 连续 jing_mo 秒没有新行就认为收完，或熬到 chao_shi 硬超时。
        #  * 用途：$PTG:起-止! 读回动作组时，固件是逐行把每组原文打回来的。
        #  **/
        if not self.yi_lian:
            return []
        qi0 = self.shou_hang_biao() if qi_qi is None else max(0, int(qi_qi))
        qi = qi0
        t_mo = time.time() + max(0.1, float(chao_shi))
        t_jing = time.time()
        while time.time() < t_mo:
            if ting_ji_shu is not None and ting_zhi_ji_shu() != ting_ji_shu:
                break
            time.sleep(0.05)
            dang_qian = self.shou_hang_biao()
            if dang_qian > qi:
                qi = dang_qian
                t_jing = time.time()
            elif (qi > qi0) and (time.time() - t_jing > jing_mo):
                break
        return [h for h in self.xin_hang(qi0) if h or bao_liu_kong]

    def _du_shu_xian_cheng(self):
        # /**
        #  * 后台线程：按行/按帧界符切分，方便阅读。
        #  * 额外的"静默冲刷"：固件存动作组成功只回一个 'A'、被拒只回一个 'E'，
        #  * 都不带 \n / ! / } 结束符。不收这个尾，日志里就永远看不到应答，
        #  * 用户点【下装】后界面上什么都看不到，只能得出"没反应"的结论。
        #  * 所以超过 150ms 收不到后续字节，就把残留当作一条完整回复记下来。
        #  **/
        s_shang_ci = time.time()
        while not self._ting and self.kou:
            try:
                shu_ju = self.kou.read(256)
            except Exception as e:
                self.ji_ri_zhi("[PC] 读串口异常：%s" % e)
                break
            if shu_ju:
                s_shang_ci = time.time()
                self.shou_zi_shu += len(shu_ju)
                self.shou_huan_cun += shu_ju
                wen_ben = self.shou_huan_cun.decode("utf-8", errors="replace")
                while True:
                    qie = -1
                    for ch in ("\n", "!", "}"):
                        p = wen_ben.find(ch)
                        if p >= 0 and (qie < 0 or p < qie):
                            qie = p
                    # /** 花括号优先：$PTG 读回的是 {G0003#000P1500T1000!#001P…!}
                    #     里面"每个轴"都以 ! 收尾。若照旧见 ! 就切，一组会被切成 6 段，
                    #     每段都没有右花括号 → 解析正则永远匹配不上 → "读回 0 组"。
                    #     所以只要左花括号比任何切点都靠前，就整段读到右花括号再切。**/
                    p_zuo = wen_ben.find("{")
                    if p_zuo >= 0 and (qie < 0 or p_zuo < qie):
                        p_you = wen_ben.find("}", p_zuo)
                        if p_you < 0:
                            break       # 右半截还没到齐，等下一轮数据
                        qie = p_you
                    if qie < 0:
                        break
                    yi_hang = wen_ben[:qie + 1]
                    wen_ben = wen_ben[qie + 1:]
                    if yi_hang.strip():
                        self.ji_ri_zhi("[机械臂] " + yi_hang.strip())
                    elif yi_hang == "\r\n":
                        # PTG 每槽以 CRLF 收尾（动作已按 } 切出），空槽也必须有一个行尾。
                        with self.ri_zhi_suo:
                            self.shou_hang_hao += 1
                            self.shou_hang.append("")
                self.shou_huan_cun = wen_ben.encode("utf-8")
                if len(self.shou_huan_cun) > 2048:
                    self.shou_huan_cun = b""
            elif self.shou_huan_cun and (time.time() - s_shang_ci) > 0.15:
                can = self.shou_huan_cun.decode("utf-8", errors="replace").strip()
                self.shou_huan_cun = b""
                if can:
                    self.ji_ri_zhi("[机械臂] " + can)

    def deng_ying_da(self, qi_dai, chao_shi=0.5, qi_shi=None, ting_ji_shu=None):
        # /**
        #  * 等固件回一条指定应答（如存组的 'A' / 'E'）。
        #  * 返回 ('A', 原文) 或 (None, '')。串口没连时直接返回未收到。
        #  * 用途：把"下装了到底有没有生效"从黑盒变成界面上能看到的结论。
        #  **/
        if not self.yi_lian:
            return None, ""
        qi_dai = tuple(qi_dai)
        if qi_shi is None:
            qi_shi = self.shou_hang_biao()
        jie = time.time() + max(0.05, float(chao_shi))
        while time.time() < jie:
            time.sleep(0.02)
            if ting_ji_shu is not None and ting_zhi_ji_shu() != ting_ji_shu:
                break
            for wen in self.xin_hang(qi_shi):
                if wen in qi_dai:
                    return wen, wen
                qi_shi += 1
        return None, ""

    def fa_song(self, wen_ben):
        # /** 下发一条指令（str 或 bytes） **/
        if not self.yi_lian:
            raise RuntimeError("串口未连接")
        shu_ju = wen_ben.encode("utf-8") if isinstance(wen_ben, str) else wen_ben
        with self.suo:
            # 在实际写入的同一把锁内做最后检查。停止不占用事务锁。
            if (hasattr(REN_WU, "dai") and REN_WU.dai != ting_zhi_ji_shu()
                    and wen_ben != "$DST!"):
                raise RuntimeError("串口任务已停止，取消后续发送")
            self.kou.write(shu_ju)
            self.kou.flush()
        self.ji_ri_zhi("[PC→] " + (wen_ben if isinstance(wen_ben, str) else repr(wen_ben)))


CHUAN_KOU = Chuan_Kou()
DONG_ZUO_KU = Dong_Zuo_Ku()


# ===========================================================================
# /** 下装 / 执行：把动作写进机械臂 Flash，再按组范围跑一遍
#  **/
# ===========================================================================

# ===========================================================================
# 固件固定快捷指令占用的组区间（改动动作顺序/帧数后，下装前必须校验）
# ===========================================================================
GU_DING_DONG_ZUO = [
    {"name": "蜷缩姿态", "start": 1,  "end": 1,  "cmd": "$QS!"},
    {"name": "前抓",     "start": 3,  "end": 7,  "cmd": "$QC!"},
    {"name": "左抓",     "start": 8,  "end": 12, "cmd": "$ZC!"},
    {"name": "右抓",     "start": 13, "end": 17, "cmd": "$YC!"},
    {"name": "前放",     "start": 18, "end": 21, "cmd": "$QP!"},
    {"name": "左放",     "start": 22, "end": 26, "cmd": "$ZP!"},
    {"name": "右放",     "start": 27, "end": 31, "cmd": "$YP!"},
]


def jian_cha_bao_liu_quyu(ku=None):
    # /** 固件的 $QC!/$ZC!/... 和设备端视觉流程固定使用这些组号。
    #     重新排序/插入/删除帧后，同名动作不在原区间就返回冲突清单，阻止下装。 **/
    ku = DONG_ZUO_KU if ku is None else ku
    with ku.suo:
        dong = [(str(d["name"]).strip(), int(d["start"]),
                 int(d["start"]) + max(1, int(d["count"])) - 1)
                for d in ku.dong_zuo]
    chong = []
    for g in GU_DING_DONG_ZUO:
        a, b = g["start"], g["end"]
        tong = next((x for x in dong if x[0] == g["name"]), None)
        actual = [tong[1], tong[2]] if tong else None
        if (actual == [a, b] and sum(x[0] == g["name"] for x in dong) == 1
                and sum(x[1] <= b and x[2] >= a for x in dong) == 1):
            continue
        zhan = [{"name": x[0], "range": [x[1], x[2]]}
                for x in dong if x[1] <= b and x[2] >= a]
        chong.append({"expected_action": g["name"], "shortcut": g["cmd"],
                      "expected_range": [a, b], "actual_range": actual,
                      "actual_actions": zhan})
    return chong


def bao_liu_chong_tu_wen_an(chong):
    hang = []
    for c in chong[:8]:
        xian = " / ".join("%s G%04d~G%04d" % (x["name"], x["range"][0], x["range"][1])
                          for x in c["actual_actions"]) or "空"
        hang.append("%s 应为 G%04d~G%04d（%s），现在该区间是：%s" %
                    (c["expected_action"], c["expected_range"][0], c["expected_range"][1],
                     c["shortcut"], xian))
    if len(chong) > 8:
        hang.append("……另有 %d 条冲突" % (len(chong) - 8))
    return "预留动作的组号/帧数被改动，已阻止下装：" + "；".join(hang)


def _xia_zai_jie_guo(total, shu, que, qi=None, zhi=None,
                     failed=None, reason=None, stopped=False, conflicts=None):
    # /** 统一下装结果：ok 只在每一帧都回复 A 时为真。 **/
    ok = (que == total) and not stopped and failed is None and not conflicts
    r = {"ok": bool(ok), "sent": int(shu), "acked": int(que),
         "no_ack": int(shu - que), "expected": int(total),
         "stopped": bool(stopped)}
    if qi is not None and zhi is not None:
        r["range"] = [int(qi), int(zhi)]
    if not ok:
        if conflicts:
            r["conflicts"] = conflicts
            r["error"] = bao_liu_chong_tu_wen_an(conflicts)
        elif stopped:
            r["error"] = "已请求停止，下装中止（已确认 %d/%d 帧，未执行动作）" % (que, total)
        elif failed is not None:
            r["failed"] = {"group": int(failed), "reason": reason or "unknown"}
            if reason == "rejected":
                r["error"] = "G%04d 被固件拒收（E），已停止，未执行动作" % failed
            else:
                r["error"] = "G%04d 等待固件确认超时，已停止，未执行动作" % failed
        else:
            r["error"] = "下装未完成（已确认 %d/%d 帧）" % (que, total)
    return r


def que_ren_gu_jian():
    # 旧版模块名相同，且会把读回内容发到总线。先用无副作用的指令确认版本。
    biao = CHUAN_KOU.shou_hang_biao()
    CHUAN_KOU.fa_song("$CAP!")
    q, _ = CHUAN_KOU.deng_ying_da(("@CAP:JIBOT-2!",), 1.0, qi_shi=biao,
                                  ting_ji_shu=ting_zhi_ji_shu())
    if q != "@CAP:JIBOT-2!":
        raise RuntimeError("串口未确认 JIBOT-2 固件，操作已取消。请检查连接并升级配套固件")


def _jian_cha_liu_zhou(cao, ming):
    if len(cao) != ZHOU_NUM or any(int(c["id"]) != i or not 500 <= int(c["pwm"]) <= 2500
                                  or not 0 <= int(c["time"]) <= 9999 for i, c in enumerate(cao)):
        raise ValueError("%s 请检查轴号 000～005、脉宽 500～2500 和时间 0～9999" % ming)


def _dong_zuo_bao(hao):
    z = DONG_ZUO_KU.dong_zuo_zu.get(int(hao))
    if not z or not 0 <= int(hao) <= 2047:
        raise ValueError("缺少有效的 G%04d，未开始下装" % int(hao))
    cao = z["slots"][:ZHOU_NUM]
    _jian_cha_liu_zhou(cao, "G%04d" % int(hao))
    return "<G%04d%s>" % (int(hao), Dong_Zuo_Ku.xuan_ran_yun_xing_zhou(cao))


@chuan_kou_ren_wu
def xia_zai_zhen(hao, jian_ge=0.25, deng=1.5, ting_ji_shu=None, bao=None):
    # /**
    #  * 下装单帧：`<G0003#000P1500T1000!…#005P1700T1000!>`
    #  * 应答 'A' = 已写入 Flash，'E' = 固件拒收，None = 超时没回。
    #  * 先在发送前记下回复流下标，避免快速回复被漏掉（日志只用于显示，不能拿来定位回复）。
    #  * 返回 (是否发出, 应答)；暂停时返回 (False, "STOP")。
    #  **/
    if ting_ji_shu is not None and ting_zhi_ji_shu() != ting_ji_shu:
        return False, "STOP"
    if bao is None:
        with DONG_ZUO_KU.suo:
            ct = jian_cha_bao_liu_quyu()
            if ct:
                raise ValueError(bao_liu_chong_tu_wen_an(ct))
            bao = _dong_zuo_bao(hao)
        que_ren_gu_jian()
    biao = CHUAN_KOU.shou_hang_biao()
    CHUAN_KOU.fa_song(bao)
    q, _ = CHUAN_KOU.deng_ying_da(("A", "E"), deng, qi_shi=biao, ting_ji_shu=ting_ji_shu)
    if ting_ji_shu is not None and ting_zhi_ji_shu() != ting_ji_shu:
        return True, q
    if q == "A" and jian_ge > 0:
        _xu_lie_deng(ting_ji_shu if ting_ji_shu is not None else REN_WU.dai, None, jian_ge)
    return True, q


def _xia_zai_fan_wei(bao_lie, jian_ge=0.25, deng=1.5, ji_shu=None):
    # /** 逐帧发送并等待确认；任何一帧 E / 超时 / 停止都立即停手。 **/
    if ji_shu is None:
        ji_shu = ting_zhi_ji_shu()
    shu = que = 0
    failed = None
    reason = None
    stopped = False
    if not bao_lie:
        raise ValueError("下装列表为空")
    que_ren_gu_jian()
    for hao, bao in bao_lie:
        if ting_zhi_ji_shu() != ji_shu:
            stopped = True
            break
        fa, q = xia_zai_zhen(hao, jian_ge, deng, ji_shu, bao)
        if not fa:
            if q == "STOP":
                stopped = True
            else:
                failed, reason = int(hao), "timeout"
            break
        shu += 1
        if q == "A":
            que += 1
        if ting_zhi_ji_shu() != ji_shu:
            stopped = True
            break
        if q != "A":
            failed = int(hao)
            reason = "rejected" if q == "E" else "timeout"
            break
    return shu, que, failed, reason, stopped


def _dong_zuo_kuai_zhao(suo_hao):
    # 在库锁内一次生成不可变报文，等待串口期间允许继续编辑下一次动作。
    with DONG_ZUO_KU.suo:
        if not 0 <= int(suo_hao) < len(DONG_ZUO_KU.dong_zuo):
            raise ValueError("动作序号越界：%s" % suo_hao)
        d = DONG_ZUO_KU.dong_zuo[int(suo_hao)]
        qi = int(d["start"])
        zhi = qi + max(1, int(d["count"])) - 1
        ct = jian_cha_bao_liu_quyu()
        bao = () if ct else tuple((h, _dong_zuo_bao(h)) for h in range(qi, zhi + 1))
        return qi, zhi, ct, bao


@chuan_kou_ren_wu
def xia_zai_dong_zuo(suo_hao, jian_ge=0.25, deng=1.5, ting_ji_shu=None, kuai_zhao=None):
    dai = REN_WU.dai if ting_ji_shu is None else ting_ji_shu
    qi, zhi, ct, bao = kuai_zhao or _dong_zuo_kuai_zhao(suo_hao)
    total = zhi - qi + 1
    if ct:
        return _xia_zai_jie_guo(total, 0, 0, qi=qi, zhi=zhi, conflicts=ct)
    shu, que, failed, reason, stopped = _xia_zai_fan_wei(bao, jian_ge, deng, dai)
    return _xia_zai_jie_guo(total, shu, que, qi=qi, zhi=zhi,
                             failed=failed, reason=reason, stopped=stopped)


@chuan_kou_ren_wu
def xia_zai_zhen_lie_biao(zhen_hao, jian_ge=0.3, deng=1.5):
    with DONG_ZUO_KU.suo:
        if zhen_hao is None:
            zhen_hao = DONG_ZUO_KU._zu_hao_lie_biao()
        ct = jian_cha_bao_liu_quyu()
        if ct:
            return _xia_zai_jie_guo(len(zhen_hao), 0, 0, conflicts=ct)
        bao = tuple((int(h), _dong_zuo_bao(h)) for h in zhen_hao)
    shu, que, failed, reason, stopped = _xia_zai_fan_wei(bao, jian_ge, deng, REN_WU.dai)
    return _xia_zai_jie_guo(len(bao), shu, que,
                             failed=failed, reason=reason, stopped=stopped)


@chuan_kou_ren_wu
def yun_xing_dong_zuo(qi, zhi, ci_shu=1):
    # /**
    #  * 执行 Flash 里第 qi~zhi 组动作：
    #  *   区间 → `$DGT:起-止,次数!`；单组 → `$DGS:组号!`（固件对单组走 zhi_xing_yi_zu）
    #  **/
    qi, zhi = int(qi), int(zhi)
    ci_shu = max(1, int(ci_shu))
    if qi == zhi:
        if ci_shu > 1:
            raise ValueError("单组只执行一次，多次播放请用序列")
        CHUAN_KOU.fa_song("$DGS:%d!" % qi)
        return "$DGS:%d!" % qi
    CHUAN_KOU.fa_song("$DGT:%d-%d,%d!" % (qi, zhi, ci_shu))
    return "$DGT:%d-%d,%d!" % (qi, zhi, ci_shu)


@chuan_kou_ren_wu
def xia_zai_bing_yun_xing(suo_hao, ci_shu=1, jian_ge=0.25, deng=1.5, kuai_zhao=None):
    # /** 一步到位：全部帧都确认 A 之后才执行；任何一帧失败都不发执行指令。 **/
    ji_shu = REN_WU.dai
    kuai_zhao = kuai_zhao or _dong_zuo_kuai_zhao(suo_hao)
    if kuai_zhao[0] == kuai_zhao[1] and int(ci_shu) > 1:
        raise ValueError("单组只执行一次，多次播放请用序列")
    r = xia_zai_dong_zuo(suo_hao, jian_ge, deng, ji_shu, kuai_zhao)
    r["executed"] = False
    if not r["ok"]:
        return r
    if ting_zhi_ji_shu() != ji_shu:
        r.update({"ok": False, "stopped": True, "executed": False,
                  "error": "已请求停止，下装后未执行动作"})
        return r
    r["cmd"] = yun_xing_dong_zuo(r["range"][0], r["range"][1], ci_shu)
    r["executed"] = True
    return r


def zhao_dong_zuo_an_ming(ming):
    # /** 按动作名找序号；找不到返回 -1（抓放快捷键用） **/
    ming = str(ming).strip()
    with DONG_ZUO_KU.suo:
        for i, d in enumerate(DONG_ZUO_KU.dong_zuo):
            if str(d["name"]).strip() == ming:
                return i
    return -1


# ==========================================================================
# /** 序列编排（二次开发）
#  *  把多个动作排成一个可保存、可复用的脚本：
#  *      [{"action":"前抓","times":1,"gap":0.5,"wait":2.0}, ...]
#  *  action = 动作名 或 动作序号；times = 连跑几次；
#  *  gap    = 该动作内部帧间隔（下装间隔）；wait = 这一步跑完再等几秒。
#  *  存成 desktop/sequences/<名字>.json，外部程序（语音助手 / ESP8266 / 自写脚本）
#  *  直接 POST /api/seq/run 就能跑，不用开网页。
#  **/
# ==========================================================================
XU_LIE_DIR = os.path.join(JIAO_BEN_MU_LU, "sequences")


def xu_lie_mu_lu():
    # /** 序列目录（没有就建一个） **/
    if not os.path.isdir(XU_LIE_DIR):
        try:
            os.makedirs(XU_LIE_DIR)
        except Exception:
            pass
    return XU_LIE_DIR


def xu_lie_lie_biao():
    # /** 列出已保存的序列名 **/
    d = xu_lie_mu_lu()
    chu = []
    for f in sorted(os.listdir(d)):
        if f.lower().endswith(".json"):
            chu.append(f[:-5])
    return chu


def xu_lie_du(ming):
    # /** 读一个序列。返回步骤列表；没有返回 [] **/
    lu = os.path.join(xu_lie_mu_lu(), "%s.json" % ming)
    if not os.path.isfile(lu):
        return []
    try:
        with open(lu, "r", encoding="utf-8") as f:
            shu_ju = json.load(f)
        if isinstance(shu_ju, dict):
            return shu_ju.get("steps", [])
        if isinstance(shu_ju, list):
            return shu_ju
    except Exception:
        pass
    return []


def xu_lie_bao_cun(ming, bu_zhou):
    # /** 存一个序列（覆盖写） **/
    lu = os.path.join(xu_lie_mu_lu(), "%s.json" % ming)
    with open(lu, "w", encoding="utf-8") as f:
        json.dump({"name": ming, "steps": bu_zhou}, f, ensure_ascii=False, indent=2)
    return lu


def xu_lie_shan_chu(ming):
    # /** 删一个序列 **/
    lu = os.path.join(xu_lie_mu_lu(), "%s.json" % ming)
    if os.path.isfile(lu):
        os.remove(lu)
        return True
    return False


def bu_zhou_suo_yin(bu):
    # /** 一步 → 动作序号。支持写名字（"前抓"）也支持写序号（3） **/
    ming = bu.get("action", bu.get("name", ""))
    if isinstance(ming, int) or str(ming).strip().isdigit():
        i = int(ming)
        with DONG_ZUO_KU.suo:
            zong = len(DONG_ZUO_KU.dong_zuo)
        return i if 0 <= i < zong else -1
    return zhao_dong_zuo_an_ming(ming)


def _xu_lie_ting_le(ji_shu, ting=None):
    return (ting_zhi_ji_shu() != ji_shu) or bool(ting is not None and ting.is_set())


def _xu_lie_deng(ji_shu, ting, miao):
    # /** 可被停止请求打断的等待；返回 True = 已被停止。 **/
    jie = time.time() + max(0.0, float(miao))
    while time.time() < jie:
        if _xu_lie_ting_le(ji_shu, ting):
            return True
        time.sleep(min(0.05, max(0.0, jie - time.time())))
    return _xu_lie_ting_le(ji_shu, ting)


def _bao_shi_chang_ms(bao):
    # 保持和固件一致，短帧的本地 PWM 插补会增加 300 ms。
    shi = (int(c.group(3)) for c in RE_CAO_WEI.finditer(bao))
    return max(t + 300 if t < 500 else t for t in shi)


def _dong_zuo_yu_ji_ms(qi, zhi):
    with DONG_ZUO_KU.suo:
        return sum(_bao_shi_chang_ms(_dong_zuo_bao(h)) for h in range(qi, zhi + 1))


def _xu_lie_yu_jian(bu_zhou):
    # 所有步骤都解析成功后才开始，后续编辑不会换掉已计划的帧。
    ji_hua = []
    with DONG_ZUO_KU.suo:
        for i, bu in enumerate(bu_zhou):
            suo = bu_zhou_suo_yin(bu)
            if suo < 0:
                raise ValueError("第 %d 步找不到动作，未启动序列" % (i + 1))
            kuai_zhao = _dong_zuo_kuai_zhao(suo)
            if kuai_zhao[2]:
                raise ValueError(bao_liu_chong_tu_wen_an(kuai_zhao[2]))
            ci = int(bu.get("times", 1))
            jian_ge, deng = float(bu.get("gap", 0.25)), float(bu.get("wait", 0.5))
            if ci < 1 or not all(math.isfinite(t) and t >= 0 for t in (jian_ge, deng)):
                raise ValueError("第 %d 步次数或时间无效，未启动序列" % (i + 1))
            ji_hua.append((bu, suo, kuai_zhao, ci, jian_ge, deng))
    return ji_hua


@chuan_kou_ren_wu
def yun_xing_xu_lie(bu_zhou, ting=None, ji_hua=None):
    ji_shu = REN_WU.dai
    if ji_hua is None:
        ji_hua = _xu_lie_yu_jian(bu_zhou)
    ji_lu = []
    for xu, (bu, suo, kuai_zhao, ci, jian_ge, deng) in enumerate(ji_hua):
        step = {"i": xu, "action": bu.get("action"), "state": "已中止"}
        ji_lu.append(step)
        if _xu_lie_ting_le(ji_shu, ting):
            break
        r = xia_zai_dong_zuo(suo, jian_ge, 1.5, ji_shu, kuai_zhao)
        step.update(range=r.get("range"), sent=r.get("sent", 0), acked=r.get("acked", 0))
        if not r.get("ok"):
            step["error"] = r.get("error", "")
            if not r.get("stopped"):
                step["state"] = "下装失败"
                ting_zhi_qing_qiu()
            break
        qi, zhi = r["range"]
        miao = sum(_bao_shi_chang_ms(bao) for _, bao in kuai_zhao[3]) / 1000.0
        # 单组没有 GroupDone，每一遍都要单独下发并等待。
        for _ in range(ci if qi == zhi else 1):
            if _xu_lie_ting_le(ji_shu, ting):
                return ji_lu
            biao = CHUAN_KOU.shou_hang_biao()
            step["cmd"] = yun_xing_dong_zuo(qi, zhi, ci if qi != zhi else 1)
            if qi == zhi:
                if _xu_lie_deng(ji_shu, ting, miao + 0.2):
                    return ji_lu
                if "@GroupError!" not in CHUAN_KOU.xin_hang(biao):
                    continue
                q = "@GroupError!"
            else:
                q, _ = CHUAN_KOU.deng_ying_da(("@GroupDone!", "@GroupError!"),
                                               miao * ci * 1.5 + 3.0, qi_shi=biao,
                                               ting_ji_shu=ji_shu)
            if q != "@GroupDone!":
                if not _xu_lie_ting_le(ji_shu, ting):
                    ting_zhi_qing_qiu()
                    step["state"] = "执行失败" if q else "执行超时"
                    step["error"] = "固件报告动作组错误" if q else "等待 @GroupDone! 超时，已请求停止"
                return ji_lu
        if _xu_lie_deng(ji_shu, ting, deng):
            break
        step["state"] = "已执行"
    return ji_lu


XU_LIE_TING = threading.Event()
XU_LIE_XIAN_CHENG = {"t": None}
TING_ZHI_SUO = threading.Lock()
TING_ZHI_ZHUANG_TAI = {"ji_shu": 0}


def ting_zhi_ji_shu():
    # /** 单调递增的停止代号：每个长任务开始时记下，发现变化就立即停手。 **/
    with TING_ZHI_SUO:
        return TING_ZHI_ZHUANG_TAI["ji_shu"]


def ting_zhi_qing_qiu():
    # /** 统一软件停止：先让所有在跑的任务失效，再发 $DST!（串口没连也照样设置停止标志） **/
    with TING_ZHI_SUO:
        TING_ZHI_ZHUANG_TAI["ji_shu"] += 1
        TING_ZHI_ZHUANG_TAI["deng_dai"] = TING_ZHI_ZHUANG_TAI.get("deng_dai", 0) + 1
        XU_LIE_TING.set()
    try:
        return _fa_song_ting_zhi()
    finally:
        with TING_ZHI_SUO:
            TING_ZHI_ZHUANG_TAI["deng_dai"] -= 1


def _fa_song_ting_zhi():
    if not CHUAN_KOU.yi_lian:
        return {"ok": False, "sent": False, "requested": True, "cmd": "$DST!",
                "error": "串口未连接，已取消本机任务，但没有发出停止命令"}
    try:
        biao = CHUAN_KOU.shou_hang_biao()
        CHUAN_KOU.fa_song("$DST!")
    except Exception as e:
        return {"ok": False, "sent": False, "requested": True, "cmd": "$DST!",
                "error": "发送停止命令失败：%s" % e}
    q, _ = CHUAN_KOU.deng_ying_da(("@STOP OK!",), 0.8, qi_shi=biao)
    r = {"ok": bool(q), "sent": True, "requested": True, "cmd": "$DST!", "confirmed": bool(q)}
    if not q:
        r["error"] = "已发软件停止，未收到控制器确认。请立即检查并按需断开舵机电源"
    return r


@chuan_kou_ren_wu
def _qi_dong_xu_lie(bu_zhou, dai, jiu_xu=None):
    # 后台线程持有串口事务锁并完成预检后，才向页面报告启动成功。
    ji_hua = _xu_lie_yu_jian(bu_zhou)
    if not CHUAN_KOU.yi_lian:
        raise RuntimeError("串口未连接，未启动序列")
    with TING_ZHI_SUO:
        if dai != TING_ZHI_ZHUANG_TAI["ji_shu"]:
            raise RuntimeError("已请求停止，未启动序列")
        XU_LIE_TING.clear()
        if jiu_xu is not None:
            XU_LIE_XIAN_CHENG["t"] = threading.current_thread()
            jiu_xu.set()
    return yun_xing_xu_lie(bu_zhou, XU_LIE_TING, ji_hua)


def xu_lie_hou_tai(bu_zhou):
    dai = ting_zhi_ji_shu()
    jiu_xu = threading.Event()
    cuo = []

    def _pao():
        try:
            ji = _qi_dong_xu_lie(bu_zhou, dai, jiu_xu)
            CHUAN_KOU.ji_ri_zhi("[PC] 序列结束，共处理 %d 步" % len(ji))
            for x in ji:
                CHUAN_KOU.ji_ri_zhi("[PC]   %s" % x)
        except Exception as e:
            if not jiu_xu.is_set():
                cuo.append(e)
            else:
                CHUAN_KOU.ji_ri_zhi("[PC] 序列执行出错：%s" % e)
        finally:
            jiu_xu.set()

    threading.Thread(target=_pao, daemon=True).start()
    jiu_xu.wait()
    if cuo:
        raise cuo[0]
    return True


# ===========================================================================
# /** 动作组管理：擦除 / 检查 / 读回 / 复位 / 开机动作（对应Zide 的一整排按钮）
#  **/
# ===========================================================================

def ting_dong_zuo():
    # /** 统一软件停止：先让所有在跑的任务失效，再发 $DST! **/
    return ting_zhi_qing_qiu()


@chuan_kou_ren_wu
def fa_zhi_ling(cmd):
    if cmd.startswith(("$PTG:", "$DRS!", "<G", "<$", "$DEA!", "$DEG:")):
        que_ren_gu_jian()
    CHUAN_KOU.fa_song(cmd)


@chuan_kou_ren_wu
def jian_cha_gu_jian():
    que_ren_gu_jian()
    biao = CHUAN_KOU.shou_hang_biao()
    CHUAN_KOU.fa_song("$DRS!")
    hang = CHUAN_KOU.shou_ji_hang(1.5, qi_qi=biao)
    mo = next((h[7:].strip() for h in hang if h.startswith("module:")), "")
    if mo != "Jibot1-32(HAL)":
        raise RuntimeError("串口未收到配套固件的模块名，请检查连接")
    pi = next((h[5:].strip() for h in hang if h.startswith("bias:")), "")
    return {"ok": True, "ben_gong_cheng": True, "module": mo, "bias": pi,
            "hui_bao": ["@CAP:JIBOT-2!"] + hang[:14], "msg": "已确认 JIBOT-2 配套固件"}


@chuan_kou_ren_wu
def ruan_fu_wei():
    # /** $RST! 软件复位（单片机会重启，串口会短暂断开） **/
    CHUAN_KOU.fa_song("$RST!")


@chuan_kou_ren_wu
def hui_zhong_wei():
    # /** $DJR! 全体回中位（带偏差），并向总线广播 **/
    CHUAN_KOU.fa_song("$DJR!")


def _zu_fan_wei(qi, zhi):
    qi, zhi = sorted((int(qi), int(zhi)))
    if qi < 0 or zhi > 2047:
        raise ValueError("有效动作组为 G0000～G2047")
    return qi, zhi


@chuan_kou_ren_wu
def shan_chu_dong_zuo_zu(qi=None, zhi=None):
    if qi is None:
        cmd, yan = "$DEA!", "@DEA"
    else:
        qi, zhi = _zu_fan_wei(qi, zhi)
        cmd, yan = "$DEG:%d-%d!" % (qi, zhi), "@DEG:%d-%d" % (qi, zhi)
    que_ren_gu_jian()
    biao = CHUAN_KOU.shou_hang_biao()
    CHUAN_KOU.fa_song(cmd)
    q, _ = CHUAN_KOU.deng_ying_da((yan + " OK!", yan + " E!"),
                                  12 if qi is None else 2 + (zhi - qi + 1) * 0.6,
                                  qi_shi=biao, ting_ji_shu=REN_WU.dai)
    if not q:
        raise RuntimeError("串口未收到擦除结果，操作可能仍在进行，请查日志并读回确认")
    if q.endswith(" E!"):
        raise RuntimeError("固件报告擦除失败，请读回核对")
    return cmd


@chuan_kou_ren_wu
def she_kai_ji_dong_zuo(wen_ben):
    # /** <$DGT:3-7,1!> 设开机动作组；<$!> 清空开机动作。
    #     返回 (是否确认成功, 固件回复, 错误说明)；没等到回包不算成功。 **/
    que_ren_gu_jian()
    wen_ben = str(wen_ben)
    qing = wen_ben.startswith("<$!>") or "<$!" in wen_ben
    if qing:
        qi_dai = ("@CLEAR PRE_CMD E!", "@CLEAR PRE_CMD OK!")
    else:
        qi_dai = ("@SET PRE_CMD E!", "@SET PRE_CMD OK!")
    biao = CHUAN_KOU.shou_hang_biao()
    CHUAN_KOU.fa_song(wen_ben)
    q, wen = CHUAN_KOU.deng_ying_da(qi_dai, 1.5, qi_shi=biao)
    if q is None:
        return False, "", "等待固件确认超时"
    if q.endswith(" E!"):
        return False, wen, "固件拒绝或 Flash 保存校验失败"
    return True, wen, ""


@chuan_kou_ren_wu
def du_hui_dong_zuo_zu(qi, zhi, chao_shi=3.0):
    # /**
    #  * 读回下位机动作组： $PTG:起-止!
    #  * 固件把每组原文（{G0003#000P1500T1000!…}）逐行打回来，这里解析成 {组号: 原文}。
    #  * 有了它才能做"检查动作组"（和本地动作库比对），不用主机固件支持 $CGP。
    #  **/
    qi, zhi = _zu_fan_wei(qi, zhi)
    que_ren_gu_jian()
    # ★ 先记下标再发 —— 见 shou_hang_biao() 的说明
    qi_qi = CHUAN_KOU.shou_hang_biao()
    CHUAN_KOU.fa_song("$PTG:%d-%d!" % (qi, zhi))
    hang = CHUAN_KOU.shou_ji_hang(chao_shi=max(chao_shi, (zhi - qi + 1) * 0.035 + 1),
                                 qi_qi=qi_qi, ting_ji_shu=REN_WU.dai, bao_liu_kong=True)
    if ting_zhi_ji_shu() != REN_WU.dai:
        raise RuntimeError("已停止读回，已丢弃不完整结果")
    if "@PTG E!" in hang:
        raise RuntimeError("固件报告 Flash 读取失败，已丢弃不完整结果")
    chu = {}
    hao = qi
    for h in hang:
        if not h:
            hao += 1
            continue
        if hao > zhi or hao in chu or not re.fullmatch(r"\{G%04d#.+\}" % hao, h):
            raise RuntimeError("读回顺序或格式异常，已丢弃本次结果")
        chu[hao] = h
    if hao != zhi + 1:
        raise RuntimeError("读回不完整，收到 %d/%d 个槽位，请检查连接" % (hao-qi, zhi-qi+1))
    return chu


def bi_dui_dong_zuo_zu(qi, zhi):
    # /**
    #  * 检查动作组：把 Flash 里读回来的每组和本地动作库逐轴比对。
    #  * 返回差异清单，供前端直接列出"哪一组的哪个轴对不上"。
    #  **/
    qi, zhi = _zu_fan_wei(qi, zhi)
    xia = du_hui_dong_zuo_zu(qi, zhi)
    cha = []
    with DONG_ZUO_KU.suo:
        ben_di = dict(DONG_ZUO_KU.dong_zuo_zu)
    for hao in range(int(qi), int(zhi) + 1):
        wen = xia.get(hao)
        if wen is None:
            cha.append({"index": hao, "zhuang_tai": "下位机没有这一组（未下装或被擦除）"})
            continue
        if hao not in ben_di:
            cha.append({"index": hao, "zhuang_tai": "本地动作库里没有这一组"})
            continue
        xia_cao = [{"id": int(c.group(1)), "pwm": int(c.group(2)), "time": int(c.group(3))}
                   for c in RE_CAO_WEI.finditer(wen)]
        ben_cao = ben_di[hao]["slots"][:ZHOU_NUM]
        butong = []
        ids = [c["id"] for c in xia_cao]
        ben_ids = [int(c["id"]) for c in ben_cao]
        if ids != list(range(ZHOU_NUM)) or ids != ben_ids:
            cha.append({"index": hao, "zhuang_tai": "舵机编号异常，板上 %s，本地 %s" % (ids, ben_ids)})
            continue
        for a in xia_cao:
            i = a["id"]
            b = ben_cao[i]
            if a["pwm"] != int(b["pwm"]) or a["time"] != int(b["time"]):
                butong.append({"zhou": i, "xia": a["pwm"], "ben": int(b["pwm"]),
                               "xia_time": a["time"], "ben_time": int(b["time"])})
        if butong:
            cha.append({"index": hao, "zhuang_tai": "内容不一致", "butong": butong})
    return {"checked": max(0, int(zhi) - int(qi) + 1),
            "read": len(xia), "diff": cha, "raw": xia}


def chuan_kou_chong_lian():
    # /** ISP 探测后把日常串口按原参数重新打开 **/
    if YOU_PY_SERIAL and CHUAN_KOU.duan_kou:
        try:
            CHUAN_KOU.lian_jie(CHUAN_KOU.duan_kou, CHUAN_KOU.bo_te_lu)
        except Exception:
            pass


@chuan_kou_ren_wu
def isp_tan_ce():
    # /**
    #  * STM32 串口 ISP 同步探测（AN3155）—— 只读，不下发任何写/擦命令。
    #  *   1) 发 0x7F，正常应回 0x79（说明 BOOT0=1、芯片进了 Bootloader）
    #  *   2) 0x00 Get    → 取 Bootloader 版本
    #  *   3) 0x02 Get ID → 取芯片 PID
    #  * 探测要独占串口，所以先把日常连接让出来，完了再按原参数连回去。
    #  **/
    if not YOU_PY_SERIAL:
        return {"ok": False, "msg": "没装 pyserial"}
    duan = CHUAN_KOU.duan_kou
    if not duan:
        return {"ok": False, "msg": "请先在「操控」页连一次串口，好让这里知道用哪个口"}
    chi_you = CHUAN_KOU.yi_lian
    if chi_you:
        CHUAN_KOU.duan_kai()
    kou = None
    try:
        # /** ISP 固定 8 位 + 偶校验 + 1 停止位 **/
        kou = serial.Serial(port=duan, baudrate=115200, bytesize=8, parity="E",
                            stopbits=1, timeout=0.6)
        kou.reset_input_buffer()
        kou.reset_output_buffer()
        kou.write(b"\x7f")
        kou.flush()
        if kou.read(1) != b"\x79":
            return {"ok": False, "port": duan,
                    "msg": "没有收到 0x79 应答。请确认：① BOOT0 拨到 1  ② 按过复位 "
                           "③ 串口没被 FlyMcu 占用"}

        def fa_ming_ling(ling, shu_ju=b""):
            # /** 发一条 ISP 命令：命令 + 取反 + 数据；每步都要 ACK **/
            kou.write(bytes([ling, ling ^ 0xFF]) + shu_ju)
            kou.flush()
            return kou.read(1)

        ban_ben = None
        if fa_ming_ling(0x00) == b"\x79":
            n = kou.read(1)
            if n:
                ban_ben = kou.read(n[0] + 1)
                kou.read(1)

        pid = None
        if fa_ming_ling(0x02) == b"\x79":
            n = kou.read(1)
            if n:
                shu = kou.read(n[0] + 1)
                kou.read(1)
                if len(shu) >= 2:
                    pid = (shu[0] << 8) | shu[1]

        # /** STM32F103C8T6 的 PID 是 0x0410 **/
        ming = {0x0410: "STM32F10x 中容量 (F103C8/CB)", 0x0414: "STM32F10x 大容量"}.get(pid, "")
        return {"ok": True, "port": duan,
                "version": (("%02X" % ban_ben[0]) if ban_ben else "-"),
                "pid": ("0x%04X" % pid) if pid else "-",
                "chip": ming or "未知",
                "msg": "已进入 Bootloader"}
    except Exception as e:
        return {"ok": False, "port": duan, "msg": "探测失败：%s" % e}
    finally:
        if kou:
            try:
                kou.close()
            except Exception:
                pass
        if chi_you:
            chuan_kou_chong_lian()


def wen_jian_xin_xi(lu_jing):
    # /** 看固件文件在不在、多大、是 hex 还是 bin **/
    lu_jing = str(lu_jing or "").strip().strip('"')
    if not lu_jing:
        return {"ok": False, "msg": "还没填固件文件路径"}
    if not os.path.exists(lu_jing):
        return {"ok": False, "msg": "找不到文件：%s" % lu_jing}
    da = os.path.getsize(lu_jing)
    with open(lu_jing, "rb") as f:
        tou = f.read(2)
    lei = "Intel HEX 文本" if tou[:1] == b":" else "二进制 bin"
    return {"ok": True, "path": lu_jing, "size": da, "type": lei,
            "msg": "%s · %s · %d 字节" % (os.path.basename(lu_jing), lei, da)}


# ===========================================================================
# /** HTTP 接口
#  **/
# ===========================================================================

class Handler(BaseHTTPRequestHandler):
    server_version = "JibotUpper/5.0"

    def log_message(self, fmt, *args):
        # /** 静音，避免控制台被请求刷屏 **/
        pass

    def _fa(self, zhuang_tai, zheng_wen, lei_xing="application/json; charset=utf-8"):
        # /** 统一回包：dict/list 自动转 JSON，bytes 原样发 **/
        if isinstance(zheng_wen, (dict, list)):
            zheng_wen = json.dumps(zheng_wen, ensure_ascii=False).encode("utf-8")
        elif isinstance(zheng_wen, str):
            zheng_wen = zheng_wen.encode("utf-8")
        self.send_response(zhuang_tai)
        self.send_header("Content-Type", lei_xing)
        self.send_header("Content-Length", str(len(zheng_wen)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(zheng_wen)

    def _qing_qiu_ti(self):
        # /** 读 POST 的 JSON 体，解析失败按空字典处理 **/
        chang = int(self.headers.get("Content-Length") or 0)
        if not chang:
            return {}
        try:
            return json.loads(self.rfile.read(chang).decode("utf-8"))
        except Exception:
            return {}

    def _zhuang_tai(self):
        # /** 打包给前端/外部程序的全部状态（GET 与 POST /api/state 共用）**/
        zhuang_tai = DONG_ZUO_KU.qu_zhuang_tai()
        zhuang_tai["chuan_kou"] = {
            "you_py_serial": YOU_PY_SERIAL,
            "yi_lian": CHUAN_KOU.yi_lian,
            "duan_kou": CHUAN_KOU.duan_kou,
            "bo_te_lu": CHUAN_KOU.bo_te_lu,
            "shou_zi_shu": CHUAN_KOU.shou_zi_shu,
        }
        return zhuang_tai

    def do_GET(self):
        # /** GET 路由 **/
        lu_jing = urlparse(self.path).path
        try:
            if lu_jing in ("/", "/index.html"):
                return self._fa(200, PAGE, "text/html; charset=utf-8")
            if lu_jing == "/api/state":
                return self._fa(200, self._zhuang_tai())
            if lu_jing == "/api/serial/ports":
                return self._fa(200, {"you_py_serial": YOU_PY_SERIAL,
                                      "ports": CHUAN_KOU.lie_biao_duan_kou()})
            if lu_jing == "/api/serial/log":
                return self._fa(200, CHUAN_KOU.qu_ri_zhi())
            return self._fa(404, {"error": "not found"})
        except Exception as e:
            return self._fa(500, {"error": str(e)})

    def do_POST(self):
        # /** POST 路由 **/
        lu_jing = urlparse(self.path).path
        shu_ju = self._qing_qiu_ti()
        try:
            # ---- 只读三件套（与 GET 同内容，让外部程序可以一律走 POST）----
            if lu_jing == "/api/state":
                return self._fa(200, self._zhuang_tai())
            if lu_jing == "/api/serial/ports":
                return self._fa(200, {"you_py_serial": YOU_PY_SERIAL,
                                      "ports": CHUAN_KOU.lie_biao_duan_kou()})
            if lu_jing == "/api/serial/log":
                return self._fa(200, CHUAN_KOU.qu_ri_zhi(int(shu_ju.get("since", 0))))

            # ---- 文件编辑 ----
            if lu_jing == "/api/steer":
                DONG_ZUO_KU.she_zhi_duo_ji_pian_cha(int(shu_ju["id"]), shu_ju["field"],
                                                    shu_ju["value"])
                return self._fa(200, {"ok": True})
            if lu_jing == "/api/config/save":
                return self._fa(200, {"ok": True, "path": DONG_ZUO_KU.bao_cun_pei_zhi()})
            if lu_jing == "/api/actions/save":
                return self._fa(200, {"ok": True, "path": DONG_ZUO_KU.bao_cun_dong_zuo()})

            # ---- 帧编辑 ----
            if lu_jing == "/api/frame":
                DONG_ZUO_KU.she_zhi_yi_zhen(int(shu_ju["index"]), shu_ju["slots"])
                return self._fa(200, {"ok": True})
            if lu_jing == "/api/frame/add":
                xin = DONG_ZUO_KU.zeng_jia_zhen(int(shu_ju["at"]),
                                                shu_ju.get("copy_from"))
                return self._fa(200, {"ok": True, "index": xin})
            if lu_jing == "/api/frame/del":
                return self._fa(200, {"ok": DONG_ZUO_KU.shan_chu_zhen(int(shu_ju["index"]))})
            if lu_jing == "/api/frame/split":
                shu = DONG_ZUO_KU.fen_chai_yi_zhen(int(shu_ju["index"]))
                return self._fa(200, {"ok": True, "made": shu})
            if lu_jing == "/api/actions":
                DONG_ZUO_KU.she_zhi_dong_zuo(shu_ju["dong_zuo"])
                return self._fa(200, {"ok": True})
            if lu_jing == "/api/calib":
                DONG_ZUO_KU.she_zhi_jiao_zhun(shu_ju["jiao_zhun"])
                return self._fa(200, {"ok": True})

            # ---- 串口 ----
            if lu_jing == "/api/serial/connect":
                CHUAN_KOU.lian_jie(shu_ju.get("port"), shu_ju.get("baud", 115200))
                return self._fa(200, {"ok": True})
            if lu_jing == "/api/serial/disconnect":
                CHUAN_KOU.duan_kai()
                return self._fa(200, {"ok": True})
            if lu_jing == "/api/send":
                cmd = str(shu_ju.get("text", "")).strip()
                if cmd in ("$DST!", "$RESET!", "$VSTOP!"):
                    return self._fa(200, ting_dong_zuo())
                fa_zhi_ling(cmd)
                return self._fa(200, {"ok": True})

            # ---- 实时下发 ----
            if lu_jing == "/api/servo":
                ji = int(shu_ju["id"]); pwm = int(shu_ju["pwm"]); t = int(shu_ju["time"])
                if not (0 <= ji < ZHOU_NUM and 500 <= pwm <= 2500 and 0 <= t <= 9999):
                    raise ValueError("单轴下发参数超出六轴控制范围")
                fa_zhi_ling("#%03dP%04dT%04d!" % (ji, pwm, t))
                return self._fa(200, {"ok": True})
            if lu_jing == "/api/play":
                # /** 只下发前 6 个轴，避免 32 槽越界与末尾 #005P0000 顶回夹爪 **/
                cao = (shu_ju.get("slots") or [])[:ZHOU_NUM]
                _jian_cha_liu_zhou(cao, "在线执行")
                fa_zhi_ling("{" + Dong_Zuo_Ku.xuan_ran_yun_xing_zhou(cao) + "}")
                return self._fa(200, {"ok": True})
            if lu_jing == "/api/play_stop":
                return self._fa(200, ting_dong_zuo())
            if lu_jing == "/api/home":
                hui_zhong_wei()
                return self._fa(200, {"ok": True})

            # ---- 下装 / 执行（把动作写进机械臂 Flash 再跑）----
            if lu_jing == "/api/run_action":
                jian_ge = float(shu_ju.get("gap", 0.25))
                ci_shu = int(shu_ju.get("times", 1))
                return self._fa(200, xia_zai_bing_yun_xing(int(shu_ju["index"]),
                                                           ci_shu, jian_ge))
            if lu_jing == "/api/run_named":
                ming = str(shu_ju.get("name", ""))
                jian_ge = float(shu_ju.get("gap", 0.25))
                with DONG_ZUO_KU.suo:
                    suo = zhao_dong_zuo_an_ming(ming)
                    kuai_zhao = _dong_zuo_kuai_zhao(suo) if suo >= 0 else None
                if suo < 0:
                    return self._fa(200, {"ok": False,
                                          "not_found": True,
                                          "error": "动作库里没有叫「%s」的动作" % ming})
                return self._fa(200, xia_zai_bing_yun_xing(suo, 1, jian_ge, kuai_zhao=kuai_zhao))

            # ---- 批量下载 / 读回 ----
            if lu_jing == "/api/download":
                zhen_hao = shu_ju.get("frames")
                jian_ge = float(shu_ju.get("gap", 0.3))
                deng = float(shu_ju.get("wait", 1.5))
                return self._fa(200, xia_zai_zhen_lie_biao(zhen_hao, jian_ge, deng))
            if lu_jing == "/api/upload":
                # /**「上传」= 从下位机读回动作组（对齐Zide 的命名）。
                #     原来只发不收，界面上看不到东西。改成真读回并把组号/原文返回。**/
                qi = int(shu_ju.get("start", 0)); zhi = int(shu_ju.get("end", 64))
                qi, zhi = _zu_fan_wei(qi, zhi)
                zu = du_hui_dong_zuo_zu(qi, zhi, chao_shi=6.0)
                return self._fa(200, {"ok": True, "count": len(zu), "groups": zu,
                                      "cmd": "$PTG:%d-%d!" % (qi, zhi)})

            # ---- 动作组管理（对齐Zide 那一排按钮）----
            if lu_jing == "/api/dz/stop":
                return self._fa(200, ting_dong_zuo())
            if lu_jing == "/api/dz/reset":
                ruan_fu_wei()
                return self._fa(200, {"ok": True, "cmd": "$RST!",
                                      "note": "单片机已软件复位，串口会短暂断开，稍等重连"})
            if lu_jing == "/api/dz/erase":
                qi = int(shu_ju.get("start", 0)); zhi = int(shu_ju.get("end", 0))
                return self._fa(200, {"ok": True, "cmd": shan_chu_dong_zuo_zu(qi, zhi)})
            if lu_jing == "/api/dz/erase_all":
                return self._fa(200, {"ok": True, "cmd": shan_chu_dong_zuo_zu()})
            if lu_jing == "/api/dz/readback":
                qi = int(shu_ju.get("start", 0)); zhi = int(shu_ju.get("end", 32))
                return self._fa(200, {"ok": True, "groups": du_hui_dong_zuo_zu(qi, zhi)})
            if lu_jing == "/api/dz/check":
                qi = int(shu_ju.get("start", 0)); zhi = int(shu_ju.get("end", 32))
                r = bi_dui_dong_zuo_zu(qi, zhi)
                r["ok"] = True
                return self._fa(200, r)
            if lu_jing == "/api/dz/pre_cmd":
                wen_ben = str(shu_ju.get("text", ""))
                ok, hui_bao, cuo = she_kai_ji_dong_zuo(wen_ben)
                r = {"ok": ok, "cmd": wen_ben, "reply": hui_bao}
                if not ok:
                    r["error"] = cuo or "固件未确认"
                return self._fa(200, r)
            if lu_jing == "/api/dz/download_here":
                # /** 只把某个动作的帧写进 Flash，不执行 **/
                suo = int(shu_ju.get("index", 0))
                jian_ge = float(shu_ju.get("gap", 0.25))
                return self._fa(200, xia_zai_dong_zuo(suo, jian_ge))
            if lu_jing == "/api/dz/run_here":
                # /** 只发执行指令，不下装（Flash 里必须已有内容） **/
                qi = int(shu_ju["start"]); zhi = int(shu_ju.get("end", qi))
                ci = int(shu_ju.get("times", 1))
                cmd = yun_xing_dong_zuo(qi, zhi, ci)
                return self._fa(200, {"ok": True, "cmd": cmd})

            # ---- 序列编排（二次开发：把动作排成脚本，可存可复用）----
            if lu_jing == "/api/seq/ls":
                return self._fa(200, {"ok": True, "names": xu_lie_lie_biao(),
                                      "dir": XU_LIE_DIR})
            if lu_jing == "/api/seq/load":
                ming = str(shu_ju.get("name", ""))
                return self._fa(200, {"ok": True, "name": ming,
                                      "steps": xu_lie_du(ming)})
            if lu_jing == "/api/seq/save":
                ming = str(shu_ju.get("name", "")).strip()
                if not ming:
                    return self._fa(200, {"ok": False, "error": "序列名不能为空"})
                return self._fa(200, {"ok": True, "name": ming,
                                      "path": xu_lie_bao_cun(ming, shu_ju.get("steps", []))})
            if lu_jing == "/api/seq/del":
                return self._fa(200, {"ok": xu_lie_shan_chu(str(shu_ju.get("name", "")))})
            if lu_jing == "/api/seq/run":
                # /** steps 可以直接传，也可以只传 name 去读已存的 **/
                bu = shu_ju.get("steps")
                if bu is None:
                    bu = xu_lie_du(str(shu_ju.get("name", "")))
                if not bu:
                    return self._fa(200, {"ok": False, "error": "序列是空的"})
                xu_lie_hou_tai(bu)
                return self._fa(200, {"ok": True, "steps": len(bu), "state": "后台开始执行"})
            if lu_jing == "/api/seq/run_sync":
                # /** 同步执行，跑完才返回（外部脚本用，能拿到每一步的结果）**/
                bu = shu_ju.get("steps")
                if bu is None:
                    bu = xu_lie_du(str(shu_ju.get("name", "")))
                if not bu:
                    return self._fa(200, {"ok": False, "error": "序列是空的"})
                ji = _qi_dong_xu_lie(bu, ting_zhi_ji_shu())
                return self._fa(200, {"ok": bool(ji) and all(x["state"] == "已执行" for x in ji), "log": ji})
            if lu_jing == "/api/seq/stop":
                return self._fa(200, ting_dong_zuo())
            if lu_jing == "/api/seq/state":
                t = XU_LIE_XIAN_CHENG.get("t")
                return self._fa(200, {"ok": True,
                                      "running": bool(t and t.is_alive()),
                                      "asked_stop": XU_LIE_TING.is_set()})

            # ---- API 自发现（给外部程序 / 语音助手 / ESP8266 用）----
            if lu_jing == "/api/openapi":
                return self._fa(200, {"ok": True, "version": "1.0",
                                      "docs": "/api/openapi 返回这份清单；"
                                              "全部接口都是 POST JSON，返回 JSON",
                                      "endpoints": API_QING_DAN})

            # ---- 动作表结构（增 / 插 / 删 / 移 / 排序 / 改名）----
            if lu_jing == "/api/dz/insert":
                DONG_ZUO_KU.cha_ru_dong_zuo(int(shu_ju.get("at", 10 ** 6)),
                                            str(shu_ju.get("name", "新动作")))
                return self._fa(200, {"ok": True})
            if lu_jing == "/api/dz/delete":
                return self._fa(200, {"ok": DONG_ZUO_KU.shan_chu_dong_zuo(int(shu_ju.get("index", 0)))})
            if lu_jing == "/api/dz/move":
                return self._fa(200, {"ok": DONG_ZUO_KU.yi_dong_dong_zuo(
                    int(shu_ju["index"]), int(shu_ju.get("dir", 1)))})
            if lu_jing == "/api/dz/sort":
                return self._fa(200, {"ok": DONG_ZUO_KU.pai_xu_dong_zuo()})
            if lu_jing == "/api/dz/rename":
                return self._fa(200, {"ok": DONG_ZUO_KU.chong_ming_ming_dong_zuo(
                    int(shu_ju["index"]), shu_ju.get("name", ""))})

            # ---- 工程文件（打开 / 追加 / 另存 / 浏览目录）----
            if lu_jing == "/api/project/list":
                d = str(shu_ju.get("dir", "")).strip().strip('"') or os.path.dirname(
                    os.path.abspath(DONG_ZUO_KU.pei_zhi_lu))
                chu = []
                if os.path.isdir(d):
                    for f in sorted(os.listdir(d)):
                        if f.lower().endswith(".ini"):
                            p = os.path.join(d, f)
                            try:
                                da = os.path.getsize(p)
                            except Exception:
                                da = 0
                            chu.append({"name": f, "path": p, "size": da})
                return self._fa(200, {"dir": d, "files": chu})
            if lu_jing == "/api/project/open":
                r = DONG_ZUO_KU.da_kai_gong_cheng(shu_ju.get("path", ""))
                r["ok"] = True
                return self._fa(200, r)
            if lu_jing == "/api/project/append":
                r = DONG_ZUO_KU.zhui_jia_gong_cheng(shu_ju.get("path", ""))
                return self._fa(200, r)
            if lu_jing == "/api/project/save_as":
                lu = DONG_ZUO_KU.gong_cheng_bao_cun(shu_ju.get("path", ""))
                return self._fa(200, {"ok": True, "path": lu})

            # ---- 板上固件自检（判断跑的是不是本工程固件）----
            if lu_jing == "/api/board/check":
                return self._fa(200, jian_cha_gu_jian())

            # ---- 配置段（DGT / LD / CY / PS2 / 红外 / IO / 语音 / global）----
            if lu_jing == "/api/ini/set":
                duan = str(shu_ju.get("duan", ""))
                DONG_ZUO_KU.xie_yi_duan(duan, shu_ju.get("pairs") or [])
                return self._fa(200, {"ok": True, "duan": duan})

            # ---- 固件：ISP 探测 / 文件校验 ----
            if lu_jing == "/api/fw/probe":
                return self._fa(200, isp_tan_ce())
            if lu_jing == "/api/fw/info":
                return self._fa(200, wen_jian_xin_xi(shu_ju.get("path", "")))

            # ---- 视觉 ----
            if lu_jing == "/api/vision":
                cmd = shu_ju.get("cmd", "$VSTA!")
                if cmd == "$VSTOP!":
                    return self._fa(200, ting_dong_zuo())
                fa_zhi_ling(cmd)
                return self._fa(200, {"ok": True})

            return self._fa(404, {"error": "not found"})
        except Exception as e:
            if "串口" in str(e) or "pyserial" in str(e):
                return self._fa(400, {"error": str(e), "serial": True})
            return self._fa(500, {"error": str(e)})


# ===========================================================================
# /** 前端页面：聚焦单个动作的操控台（矢量 2D / 3D 两个视图）
#  **/
# ===========================================================================
PAGE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>Jibot 六轴机械臂 · 上位机</title>
<style>
:root{
  color-scheme:dark;
  --bg:#04070f;
  --panel:#0a182c;
  --line:rgba(74,132,196,.34);
  --line2:rgba(74,132,196,.16);
  --text:#d3e6ff;
  --sub:#7d97bd;
  --pri:#22d3ee;
  --pri2:#7c4dff;
  --pri-l:rgba(34,211,238,.12);
  --ok:#25e0a0;
  --warn:#ffb020;
  --err:#ff3d5f;
  --cyan:#22d3ee;
  --grad:linear-gradient(135deg,#22d3ee 0%,#3b82f6 55%,#a855f7 100%);
  --grad-neon:linear-gradient(135deg,#22d3ee 0%,#3b82f6 50%,#7c4dff 100%);
  --grad-soft:linear-gradient(135deg,rgba(34,211,238,.18),rgba(124,77,255,.16));
  --mono:ui-monospace,Consolas,"Cascadia Mono",monospace;
}
*{box-sizing:border-box}
body{margin:0;font:14px/1.5 "Segoe UI","Microsoft YaHei",-apple-system,sans-serif;
     color:var(--text);
     background-color:var(--bg);
     background-image:
       radial-gradient(1200px 620px at 86% -14%, rgba(124,77,255,.22), transparent 62%),
       radial-gradient(900px 520px at -8% 6%, rgba(34,211,238,.16), transparent 58%),
       radial-gradient(900px 700px at 50% 118%, rgba(255,45,149,.10), transparent 62%),
       linear-gradient(rgba(34,211,238,.05) 1px, transparent 1px),
       linear-gradient(90deg, rgba(34,211,238,.05) 1px, transparent 1px);
     background-size:auto,auto,auto,34px 34px,34px 34px;
     background-attachment:fixed}
body::after{content:"";position:fixed;left:0;right:0;top:0;bottom:0;z-index:4;
     pointer-events:none;opacity:.5;
     background:repeating-linear-gradient(0deg,rgba(0,0,0,.20) 0 1px,rgba(0,0,0,0) 1px 3px)}

/* ==== 顶部：赛博控制台 ==== */
header{
  background:linear-gradient(135deg,rgba(4,8,18,.95),rgba(10,21,42,.93));
  -webkit-backdrop-filter:blur(16px) saturate(1.4);
  backdrop-filter:blur(16px) saturate(1.4);
  border-bottom:1px solid rgba(34,211,238,.30);
  padding:10px 20px;display:flex;align-items:center;gap:12px;
  position:sticky;top:0;z-index:9;
  box-shadow:0 10px 34px rgba(0,0,0,.66)}
header::after{content:"";position:absolute;left:0;right:0;bottom:-1px;height:2px;
  background:linear-gradient(90deg,transparent,#22d3ee,#3b82f6,#ff2d95,#22d3ee,transparent);
  background-size:200% 100%;animation:scan 7s linear infinite;
  filter:drop-shadow(0 0 7px rgba(34,211,238,.9))}
@keyframes scan{0%{background-position:0% 0}100%{background-position:200% 0}}
header h1{font-size:15px;margin:0;font-weight:700;letter-spacing:2.4px;
  background:var(--grad-neon);-webkit-background-clip:text;background-clip:text;
  -webkit-text-fill-color:transparent;color:transparent;
  filter:drop-shadow(0 0 12px rgba(34,211,238,.55))}
header h1::before{content:"";display:inline-block;width:9px;height:9px;margin-right:11px;
  background:var(--grad-neon);
  clip-path:polygon(50% 0,100% 25%,100% 75%,50% 100%,0 75%,0 25%);
  box-shadow:0 0 16px rgba(34,211,238,.95);animation:blink 3s ease-in-out infinite}
@keyframes blink{0%,100%{opacity:1}50%{opacity:.35}}
header .tag{font-size:12px;color:var(--sub)}
header button{background:rgba(120,180,255,.07);border-color:rgba(120,180,255,.28);color:#cfe4ff}
header button:hover{background:rgba(34,211,238,.16);border-color:rgba(34,211,238,.7);color:#fff;
  box-shadow:0 0 16px rgba(34,211,238,.45)}
header button.pri{background:var(--grad-neon);border-color:transparent;color:#031119;
  box-shadow:0 0 18px rgba(34,211,238,.5)}
header button.pri:hover{filter:brightness(1.12);box-shadow:0 0 26px rgba(34,211,238,.75)}
header button.ghost{background:transparent}
.sp{flex:1}

/* ==== 基础按钮 ==== */
button{cursor:pointer;border:1px solid var(--line);color:var(--text);
       background:linear-gradient(180deg,rgba(20,38,66,.92),rgba(10,21,40,.92));
       border-radius:3px;padding:5px 11px;font-size:13px;transition:all .16s ease;
       letter-spacing:.3px}
button:hover{background:linear-gradient(180deg,rgba(30,58,96,.95),rgba(13,28,54,.95));
       border-color:rgba(34,211,238,.65);color:#eaf6ff;transform:translateY(-1px);
       box-shadow:0 0 16px rgba(34,211,238,.30)}
button:active{transform:translateY(0)}
button.pri{background:var(--grad-neon);border-color:transparent;color:#031119;font-weight:700;
       box-shadow:0 0 16px rgba(34,211,238,.45),0 4px 16px rgba(59,130,246,.25);
       text-shadow:none}
button.pri:hover{filter:brightness(1.10);box-shadow:0 0 26px rgba(34,211,238,.65);color:#031119}
button.ghost{background:transparent}
button.danger{color:#ff8fa3;border-color:rgba(255,61,95,.45)}
button.danger:hover{background:rgba(255,61,95,.14);border-color:rgba(255,61,95,.8);color:#ffd7de;
       box-shadow:0 0 16px rgba(255,61,95,.35)}
button.on{background:var(--grad-neon);border-color:transparent;color:#031119;font-weight:700;
       box-shadow:0 0 14px rgba(34,211,238,.6)}
button:disabled{opacity:.4;cursor:not-allowed;transform:none}

.wrap{display:grid;grid-template-columns:236px minmax(600px,1fr) 330px;gap:12px;
      padding:12px;align-items:start}
@media(max-width:1500px){.wrap{grid-template-columns:226px minmax(520px,1fr) 316px}}
@media(max-width:1180px){.wrap{grid-template-columns:1fr}}

/* ==== 卡片：暗色玻璃 + 霓虹描边 + 四角括号 ==== */
.card{position:relative;border-radius:3px;
  background:linear-gradient(180deg,rgba(11,21,40,.88),rgba(6,12,25,.86));
  border:1px solid var(--line);
  box-shadow:0 0 0 1px rgba(0,0,0,.45),0 12px 30px rgba(0,0,0,.42),
             inset 0 1px 0 rgba(120,190,255,.07);
  transition:border-color .2s ease,box-shadow .2s ease}
.card::before,.card::after{content:"";position:absolute;width:14px;height:14px;
  border:2px solid rgba(34,211,238,.55);pointer-events:none;
  filter:drop-shadow(0 0 5px rgba(34,211,238,.55))}
.card::before{left:-1px;top:-1px;border-right:0;border-bottom:0}
.card::after{right:-1px;bottom:-1px;border-left:0;border-top:0}
.card:hover{border-color:rgba(34,211,238,.5);
  box-shadow:0 0 22px rgba(34,211,238,.14),0 12px 30px rgba(0,0,0,.5)}
.mt12{margin-top:12px}
.card>h2{position:relative;font-size:12.5px;margin:0;padding:9px 12px 9px 21px;
         border-bottom:1px solid var(--line2);color:#9fd8f5;font-weight:600;
         letter-spacing:1.1px;
         display:flex;align-items:center;gap:8px;flex-wrap:wrap;
         background:linear-gradient(90deg,rgba(34,211,238,.08),rgba(34,211,238,0) 72%)}
.card>h2::before{content:"";position:absolute;left:11px;top:50%;transform:translateY(-50%);
         width:3px;height:13px;background:var(--grad-neon);
         box-shadow:0 0 10px rgba(34,211,238,.9)}
.card>h2 b{color:#7ff0ff;font-size:14px;font-weight:700;
         text-shadow:0 0 12px rgba(34,211,238,.6)}
.bd{padding:10px 12px}
.bd.tight{padding:6px}
.focus{border-color:rgba(34,211,238,.45);
  box-shadow:0 0 30px rgba(34,211,238,.16),0 14px 40px rgba(0,0,0,.55),
             inset 0 0 40px rgba(34,211,238,.05)}
.focus>h2{background:linear-gradient(90deg,rgba(34,211,238,.16),rgba(124,77,255,.08) 62%,transparent);
  color:#bfeeff}

.dzitem{padding:6px 9px;border-radius:2px;cursor:pointer;display:flex;gap:8px;
        align-items:center;border:1px solid transparent;transition:all .14s ease}
.dzitem:hover{background:rgba(34,211,238,.08);border-color:rgba(34,211,238,.32)}
.dzitem.on{background:linear-gradient(90deg,rgba(34,211,238,.20),rgba(34,211,238,.03));
        border-color:rgba(34,211,238,.5);
        box-shadow:inset 3px 0 0 var(--cyan),0 0 14px rgba(34,211,238,.20)}
.dzitem .nm{flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--text)}
.dzitem .idx{font-size:11px;color:var(--sub);font-variant-numeric:tabular-nums;
        font-family:var(--mono)}

/* ==== 舞台：暗色全息舱 + HUD 角标 ==== */
.stage{position:relative;padding:8px;line-height:0}
.stage::before,.stage::after{content:"";position:absolute;width:16px;height:16px;
  border:2px solid rgba(34,211,238,.6);pointer-events:none;z-index:1;
  filter:drop-shadow(0 0 5px rgba(34,211,238,.7))}
.stage::before{left:7px;top:7px;border-right:0;border-bottom:0}
.stage::after{right:7px;bottom:7px;border-left:0;border-top:0}
#armCv{width:100%;display:block;aspect-ratio:5/3;height:auto;border-radius:2px;touch-action:none;cursor:grab;
  border:1px solid rgba(34,211,238,.30);
  background-color:#03060d;
  background-image:
    radial-gradient(62% 62% at 50% 48%, rgba(34,211,238,.12), transparent 72%),
    linear-gradient(rgba(34,211,238,.08) 1px, transparent 1px),
    linear-gradient(90deg, rgba(34,211,238,.08) 1px, transparent 1px);
  background-size:auto,30px 30px,30px 30px;
  box-shadow:inset 0 0 70px rgba(0,12,26,.95),0 0 24px rgba(34,211,238,.12)}
.vset{position:absolute;left:18px;top:16px;display:flex;gap:6px;z-index:2}
.vset button{padding:3px 11px;font-size:11.5px;background:rgba(5,12,24,.82);color:#9fd8f5;
       border-color:rgba(34,211,238,.32);letter-spacing:.6px;
       -webkit-backdrop-filter:blur(6px);backdrop-filter:blur(6px)}
.vset button.on{background:var(--grad-neon);border-color:transparent;color:#031119;font-weight:700;
       box-shadow:0 0 14px rgba(34,211,238,.6)}
.stage .zhujie{position:absolute;right:18px;top:16px;font-size:11px;color:#89a9cf;
               text-align:right;pointer-events:none;line-height:1.8;z-index:2;
               text-shadow:0 0 10px rgba(0,0,0,.95)}

/* ==== 读数：暗色 HUD 卡 ==== */
.kv{display:grid;grid-template-columns:repeat(auto-fit,minmax(96px,1fr));gap:6px;
    padding:0;font-size:12px;font-variant-numeric:tabular-nums}
.kv div{background:linear-gradient(180deg,rgba(16,32,56,.9),rgba(7,15,30,.9));
  border:1px solid rgba(74,132,196,.28);border-radius:2px;padding:5px 8px;
  position:relative;overflow:hidden}
.kv div::after{content:"";position:absolute;left:0;right:0;top:0;height:1px;
  background:linear-gradient(90deg,transparent,rgba(34,211,238,.85),transparent)}
.kv div span{color:#7ff0ff;font-weight:700;font-family:var(--mono);
  text-shadow:0 0 12px rgba(34,211,238,.65)}
.kv b{display:block;color:var(--sub);font-weight:500;font-size:10.5px;letter-spacing:.4px}

/* ==== 帧表 ==== */
.tbwrap{max-height:236px;overflow:auto;border-top:1px solid var(--line);
        border-bottom:1px solid var(--line);background:rgba(4,10,20,.6)}
table.zhen{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
table.zhen th{position:sticky;top:0;z-index:1;background:#0a1730;color:#7fc4e8;
  font-weight:600;font-size:11.5px;padding:5px 8px;text-align:right;letter-spacing:.5px;
  border-bottom:1px solid rgba(34,211,238,.28);white-space:nowrap}
table.zhen th:first-child,table.zhen td:first-child,
table.zhen th:nth-child(8),table.zhen td:nth-child(8){text-align:left}
table.zhen td{padding:4px 8px;font-size:12.5px;text-align:right;color:#bcd6f2;
  border-bottom:1px solid rgba(74,132,196,.14);white-space:nowrap;
  font-family:var(--mono)}
table.zhen tr{cursor:pointer;transition:background .12s ease}
table.zhen tr:hover{background:rgba(34,211,238,.07)}
table.zhen tr.on{background:linear-gradient(90deg,rgba(34,211,238,.22),rgba(34,211,238,.03))}
table.zhen tr.on td{color:#8ff5ff;font-weight:600;text-shadow:0 0 10px rgba(34,211,238,.5)}
table.zhen td.fh small{color:var(--sub);font-size:10.5px;margin-left:5px;font-weight:400}
table.zhen td.bh{color:var(--sub);font-size:11.5px}
table.zhen tr.on td.bh{color:#8ff5ff}

/* ==== 6 条轴滑块 ==== */
.axis{display:grid;grid-template-columns:96px minmax(56px,1fr) 66px;gap:8px;align-items:center;
      padding:6px 8px;transition:background .14s ease;border-left:2px solid transparent}
.axis:not(:last-child){border-bottom:1px solid rgba(74,132,196,.14)}
.axis.on{background:linear-gradient(90deg,rgba(34,211,238,.13),transparent 70%);
      border-left-color:var(--cyan);box-shadow:inset 0 0 20px rgba(34,211,238,.06)}
.axis .anm{display:flex;align-items:center;gap:7px;font-size:12px;cursor:pointer;
      color:var(--text);letter-spacing:.3px}
.axis .anm small{color:var(--sub);font-size:10px;font-family:var(--mono)}
.axis .dot{width:9px;height:9px;border-radius:50%;flex:none;
      box-shadow:0 0 10px currentColor,0 0 0 2px rgba(0,0,0,.4)}
.axis .dir{display:grid;grid-template-columns:30px 1fr 30px;gap:6px;align-items:center}
.axis .dir span{font-size:11px;color:var(--sub);text-align:center}
.axis .dir span.on{color:#7ff0ff;font-weight:700;text-shadow:0 0 10px rgba(34,211,238,.7)}
.axis input[type=range]{-webkit-appearance:none;appearance:none;width:100%;height:20px;
      background:transparent;cursor:pointer}
.axis input[type=range]::-webkit-slider-runnable-track{height:6px;border-radius:0;
      background:linear-gradient(90deg,rgba(34,211,238,.22),rgba(34,211,238,.85));
      border:1px solid rgba(34,211,238,.38);box-shadow:inset 0 0 10px rgba(0,0,0,.6)}
.axis input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:12px;height:20px;
      margin-top:-8px;border:1px solid #eafcff;
      background:linear-gradient(180deg,#eafcff,#22d3ee);
      clip-path:polygon(50% 0,100% 25%,100% 75%,50% 100%,0 75%,0 25%);
      box-shadow:0 0 12px rgba(34,211,238,.95)}
.axis input[type=range]::-moz-range-track{height:6px;border-radius:0;
      background:linear-gradient(90deg,rgba(34,211,238,.22),rgba(34,211,238,.85))}
.axis input[type=range]::-moz-range-thumb{width:11px;height:18px;border-radius:0;
      border:1px solid #eafcff;background:#22d3ee;box-shadow:0 0 12px rgba(34,211,238,.95)}
.axis input[type=number]{width:100%;border:1px solid rgba(74,132,196,.34);border-radius:2px;
                         padding:3px 5px;font:inherit;font-family:var(--mono);
                         background:rgba(4,10,20,.9);color:#8ff5ff;
                         font-variant-numeric:tabular-nums}
.axis input[type=number]:focus{outline:none;border-color:var(--cyan);
                         box-shadow:0 0 0 2px rgba(34,211,238,.2),0 0 14px rgba(34,211,238,.35)}
.axis .jd{font-size:10.5px;color:var(--sub);font-variant-numeric:tabular-nums;
          grid-column:1/4;text-align:right;margin-top:-1px;font-family:var(--mono)}

/* ==== 抓放快捷键 ==== */
.quick{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;padding:10px 12px}
.quick button{position:relative;padding:9px 0;font-size:13px;border-radius:2px;overflow:hidden;
              background:linear-gradient(180deg,rgba(34,211,238,.16),rgba(34,211,238,.03));
              border-color:rgba(34,211,238,.45);color:#9fe9ff;font-weight:600;letter-spacing:1.4px}
.quick button::after{content:"";position:absolute;right:-1px;top:-1px;
              border-top:9px solid rgba(34,211,238,.6);border-left:9px solid transparent}
.quick button:hover{color:#eafcff;border-color:rgba(34,211,238,.9);
              box-shadow:0 0 18px rgba(34,211,238,.45);transform:translateY(-1px)}
.quick button:active{transform:translateY(1px)}

.rowbtn{display:flex;gap:6px;flex-wrap:wrap;align-items:center;padding:9px 12px;
        border-top:1px solid rgba(74,132,196,.18)}
.chk{display:inline-flex;align-items:center;gap:4px;font-size:12.5px;color:var(--sub);cursor:pointer}
.chk input{accent-color:var(--cyan)}
#log{height:200px;overflow:auto;border-radius:2px;
     background:linear-gradient(180deg,rgba(2,8,16,.95),rgba(4,12,24,.95));
     color:#8fe3ff;font:12px/1.55 var(--mono);padding:10px;white-space:pre-wrap;
     border:1px solid rgba(34,211,238,.25);box-shadow:inset 0 0 30px rgba(0,0,0,.8)}
.field{display:flex;align-items:center;gap:8px;margin-bottom:8px}
.field label{width:56px;color:var(--sub);font-size:12.5px;flex:none}
.field select,.field input{flex:1;min-width:0;padding:5px 7px;
                           border:1px solid rgba(74,132,196,.34);
                           border-radius:2px;font:inherit;background:rgba(4,10,20,.9);
                           color:var(--text);transition:all .14s ease}
.field select:focus,.field input:focus{outline:none;border-color:var(--cyan);
  box-shadow:0 0 0 2px rgba(34,211,238,.18),0 0 14px rgba(34,211,238,.30)}
.hint{font-size:11.5px;color:var(--sub);margin:6px 0 0;line-height:1.65}
.tag{font-size:11.5px;color:var(--sub);letter-spacing:.6px;font-family:var(--mono)}
.badge{display:inline-flex;align-items:center;padding:2px 9px;border-radius:2px;font-size:11.5px;
       background:rgba(120,180,255,.10);color:var(--sub);font-weight:600;letter-spacing:.6px}
.badge::before{content:"";width:7px;height:7px;border-radius:50%;margin-right:6px;background:currentColor}
.badge.on{background:rgba(37,224,160,.14);color:#3cf0b0;box-shadow:0 0 14px rgba(37,224,160,.35)}
.badge.on::before{background:#25e0a0;animation:pulse 2s infinite}
.badge.off{background:rgba(255,61,95,.14);color:#ff7d95;box-shadow:0 0 12px rgba(255,61,95,.30)}
.badge.off::before{background:#ff3d5f}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(37,224,160,.55)}
  70%{box-shadow:0 0 0 7px rgba(37,224,160,0)}
  100%{box-shadow:0 0 0 0 rgba(37,224,160,0)}}
.chips{display:flex;gap:6px;flex-wrap:wrap}
.chips button{padding:4px 8px;font-size:12px}
.chips button.cur{background:var(--grad-neon);border-color:transparent;color:#031119;font-weight:700;
  box-shadow:0 0 12px rgba(34,211,238,.5)}
.cb{display:grid;grid-template-columns:14px 70px 1fr 60px;gap:6px;align-items:center;
    font-size:12px;padding:3px 0}
table.tb{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
table.tb th,table.tb td{padding:4px 6px;border-bottom:1px solid rgba(74,132,196,.16);
                        text-align:left;font-size:12.5px}
table.tb th{color:var(--sub);font-weight:600}
table.tb td input{width:100%;border:1px solid transparent;border-radius:2px;padding:3px 5px;
                  font:inherit;background:transparent;color:var(--text)}
table.tb td input:hover{border-color:var(--line)}
table.tb td input:focus{outline:none;border-color:var(--cyan);background:rgba(4,10,20,.9);
                  box-shadow:0 0 0 2px rgba(34,211,238,.16)}
details.card>summary{font-size:12.5px;margin:0;padding:9px 12px;color:#9fd8f5;
  font-weight:600;cursor:pointer;list-style:none;display:flex;align-items:center;
  gap:8px;letter-spacing:1.1px}
details.card>summary::-webkit-details-marker{display:none}
details.card>summary::before{content:"▸";font-size:11px;color:var(--cyan);
  text-shadow:0 0 10px rgba(34,211,238,.8)}
details.card[open]>summary::before{content:"▾"}
details.card[open]>summary{border-bottom:1px solid var(--line2);color:#bfeeff}

/* ==== 顶部 Tab（header 内）==== */
.tabbar{display:flex;gap:4px;margin-left:16px}
.tabbar button{border:1px solid transparent;background:transparent;color:#7d9dc4;
  padding:6px 14px;border-radius:2px;font-size:13px;transition:all .18s ease;letter-spacing:1px}
.tabbar button:hover{background:rgba(34,211,238,.12);color:#bfeeff}
.tabbar button.on{background:linear-gradient(180deg,rgba(34,211,238,.22),rgba(34,211,238,.04));
  color:#c9f7ff;border-color:rgba(34,211,238,.55);font-weight:700;
  box-shadow:0 0 18px rgba(34,211,238,.35),inset 0 0 14px rgba(34,211,238,.12);
  text-shadow:0 0 10px rgba(34,211,238,.8)}
.tabpane{display:none}
.tabpane.on{display:block}
.pane{max-width:1540px;margin:0 auto;padding:12px;display:grid;gap:12px;
      align-items:start}
.pane.two{grid-template-columns:minmax(420px,1fr) minmax(420px,1fr)}
@media(max-width:1180px){.pane.two{grid-template-columns:1fr}}
.grid2{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px}
.sect{display:grid;gap:6px}
.sect .r{display:grid;grid-template-columns:104px 1fr;gap:8px;align-items:center}
.sect .r label{font-size:12.5px;color:var(--sub)}
.sect input,.sect select{width:100%;padding:4px 6px;border:1px solid rgba(74,132,196,.34);
  border-radius:2px;font:inherit;background:rgba(4,10,20,.9);color:var(--text)}
.mono{font-family:var(--mono);font-size:11.5px;color:#8fb8dc;word-break:break-all}
.warnbox{background:rgba(255,176,32,.10);border:1px solid rgba(255,176,32,.45);color:#ffd489;
  border-radius:2px;padding:8px 10px;font-size:12.5px;line-height:1.65;
  box-shadow:inset 3px 0 0 rgba(255,176,32,.7)}
.okbox{background:rgba(37,224,160,.10);border:1px solid rgba(37,224,160,.42);color:#8ff0cc;
  border-radius:2px;padding:8px 10px;font-size:12.5px;line-height:1.65;
  box-shadow:inset 3px 0 0 rgba(37,224,160,.7)}
table.cfg{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
table.cfg th{position:sticky;top:0;background:#0a1730;color:#7fc4e8;font-size:11.5px;
  font-weight:600;padding:4px 6px;text-align:left;border-bottom:1px solid rgba(34,211,238,.28);
  white-space:nowrap;letter-spacing:.5px}
table.cfg td{padding:2px 6px;border-bottom:1px solid rgba(74,132,196,.14);
  font-size:12.5px;color:#bcd6f2}
table.cfg td input,table.cfg td select{width:100%;border:1px solid transparent;
  border-radius:2px;padding:3px 5px;font:inherit;background:transparent;color:var(--text)}
table.cfg td input:hover{border-color:var(--line)}
table.cfg td input:focus{outline:none;border-color:var(--cyan);background:rgba(4,10,20,.9)}
.scroll{max-height:460px;overflow:auto;border:1px solid var(--line);border-radius:2px}

/* ==== 表单控件兜底（深色底，避免白块）==== */
select{background-color:rgba(4,10,20,.9);color:var(--text)}
select option{background:#0a1730;color:var(--text)}
input::placeholder{color:#5d7799}

/* ==== 操控页 · 座舱布局：3D 视口与六轴滑块同屏 ==== */
.cockpit{display:grid;grid-template-columns:minmax(0,1.7fr) minmax(290px,1fr);
         gap:12px;padding:10px 12px 0;align-items:start}
.cockpit .viewer{display:grid;gap:8px;align-content:start;min-width:0}
.cockpit .ctrl{display:flex;flex-direction:column;min-width:0;
         border-left:1px solid var(--line2);padding-left:12px}
.ctrlHead{display:flex;align-items:center;gap:8px;font-size:12px;color:#9fd8f5;
         letter-spacing:1.2px;padding:0 0 6px;margin-bottom:2px;
         border-bottom:1px solid var(--line2)}
/* 中等宽度：还是左右同屏，只是把轴行压紧一点 */
@media(max-width:1500px) and (min-width:1181px){
  .cockpit{grid-template-columns:minmax(0,1.4fr) minmax(250px,1fr);gap:10px}
  .axis{grid-template-columns:78px minmax(40px,1fr) 58px;gap:6px;padding:5px 6px}
  .axis .dir{grid-template-columns:22px 1fr 22px;gap:4px}
  .axis .anm{font-size:11.5px}
  .axis .anm small{font-size:9.5px}
}
/* 窄屏（单栏）：3D 视口吸顶，滚到轴滑块时图还在 */
@media(max-width:1180px){
  .cockpit{display:block}
  .cockpit .viewer{position:sticky;top:52px;z-index:3;padding-bottom:8px;
         background:linear-gradient(180deg,rgba(6,12,25,.99),rgba(6,12,25,.94));
         box-shadow:0 14px 26px rgba(0,0,0,.6)}
  .cockpit .viewer .stage{max-width:600px;margin:0 auto}
  .cockpit .ctrl{border-left:0;padding-left:0;border-top:1px solid var(--line2);padding-top:10px}
}
/* 更窄时顶栏会折成两行，吸顶位置跟着下移，免得视口被顶栏压住 */
@media(max-width:1080px){.cockpit .viewer{top:80px}}

/* ==== 滚动条 ==== */
::-webkit-scrollbar{width:9px;height:9px}
::-webkit-scrollbar-thumb{background:linear-gradient(180deg,#1d4d6e,#123350);
  border-radius:0;border:2px solid transparent;background-clip:content-box}
::-webkit-scrollbar-thumb:hover{background:linear-gradient(180deg,#28c8e8,#1d7fa8);
  background-clip:content-box}
::-webkit-scrollbar-track{background:rgba(4,10,20,.7)}

</style>
</head>
<body>
<header>
  <h1>Jibot 六轴机械臂 · 上位机</h1>
  <nav class="tabbar" id="tabBar">
    <button data-tp="caokong" class="on">操控</button>
    <button data-tp="dongzuo">动作组</button>
    <button data-tp="peizhi">配置</button>
    <button data-tp="kuozhan">扩展</button>
    <button data-tp="zongxian">总线</button>
    <button data-tp="gongju">工具</button>
  </nav>
  <span class="sp"></span>
  <span id="connbadge" class="badge off">未连接</span>
  <button id="btnSave" class="pri">保存到文件</button>
  <button id="btnReload" class="ghost">重新载入</button>
</header>

<div class="tabpane on" id="tp-caokong">
<div class="wrap">
  <!-- ============ 左：连接 + 动作 + 抓放 ============ -->
  <div>
    <div class="card">
      <h2>连接机械臂</h2>
      <div class="bd">
        <div class="field"><label>串口</label><select id="port"></select></div>
        <button id="btnRefresh" class="ghost" style="width:100%;margin-bottom:8px">刷新串口列表</button>
        <div class="field"><label>波特率</label>
          <select id="baud"><option>115200</option><option>128000</option>
            <option>256000</option></select></div>
        <div style="display:flex;gap:8px">
          <button class="pri" id="btnConnect" style="flex:1">连接</button>
          <button id="btnDisconnect" style="flex:1">断开</button></div>
      </div>
    </div>

    <div class="card mt12">
      <h2>动作<span class="sp"></span>
        <button class="ghost" id="btnAddDz" style="padding:2px 7px">＋新建</button></h2>
      <div class="bd tight" id="dzList"></div>
    </div>

    <div class="card mt12">
      <h2>抓放快捷键</h2>
      <div class="quick" id="quickBox"></div>
      <div class="bd" style="padding-top:0">
        <p class="hint">点一下 = 把同名动作<b>下装进机械臂并立即执行</b>。</p>
      </div>
    </div>
  </div>

  <!-- ============ 中：机械臂舞台 + 帧表 + 六轴 ============ -->
  <div class="card focus">
    <h2>当前动作：<b id="dzTitle">-</b><span class="tag" id="dzMeta"></span>
      <span class="sp"></span>
      <label class="chk"><input type="checkbox" id="chkSync"> 播放时同步下发</label>
      <button class="pri" id="btnPlayAction">▶ 演一遍</button>
<button class="danger" id="btnStopPlay" title="软件停止：发 $DST!，不会切断舵机电源；紧急情况请直接断电">■ 停</button>
      <button class="pri" id="btnRunAction">下装并执行</button>
    </h2>

    <!-- 座舱：左边 3D 视口，右边六轴滑块 —— 调轴时 3D 一直在视野里 -->
    <div class="cockpit">
      <div class="viewer">
        <div class="stage">
          <canvas id="armCv" width="900" height="540"></canvas>
          <div class="vset">
            <button data-v3="3d" class="on">立体</button>
            <button data-v3="side">侧视</button>
            <button data-v3="front">前视</button>
            <button data-v3="top">俯视</button>
          </div>
          <div class="zhujie" id="viewHint">拖动 = 转视角　滚轮 = 缩放<br>↑↓ = 微调选中轴　←→ = 换轴</div>
        </div>

        <div class="kv">
          <div><b>末端 X 左右 mm</b><span id="kvX">-</span></div>
          <div><b>末端 Y 前后 mm</b><span id="kvY">-</span></div>
          <div><b>末端 Z 高度 mm</b><span id="kvZ">-</span></div>
          <div><b>底座朝向°</b><span id="kvA0">-</span></div>
          <div><b>大臂仰角°</b><span id="kvA1">-</span></div>
          <div><b>小臂仰角°</b><span id="kvA2">-</span></div>
          <div><b>末端仰角°</b><span id="kvA3">-</span></div>
          <div><b>夹爪开度</b><span id="kvGrip">-</span></div>
        </div>
      </div>

      <div class="ctrl">
        <div class="ctrlHead">六轴脉宽调节<span class="sp"></span>
          <span class="tag" id="axisHint">拖动滑块 / ↑↓ 微调</span></div>
        <div class="bd tight" id="axisBox"></div>

        <div class="rowbtn" style="border-top:0">
          <button class="pri" id="btnPlay">只下发本帧</button>
          <button id="btnPlayAxis">只下发选中轴</button>
<label class="chk"><input type="checkbox" id="chkLive"> 实时下发</label>
          <button id="btnMid" class="ghost">本帧各轴回中位</button>
          <button id="btnSplit">拆分本帧为单轴步骤</button>
          <span class="sp"></span>
          <button id="btnHome">全体回中位</button>
<button id="btnStop" class="danger" title="软件停止：发 $DST!，不会切断舵机电源；紧急情况请直接断电">软件停止</button>
        </div>
      </div>
    </div>

    <p class="hint" style="padding:0 12px 6px;margin:0">
      角度约定与固件逆解一致（和 <code>$KMS:x,y,z</code> 同一套）：
      <b>大臂/小臂/末端 90° = 竖直向上</b>；<b>底座朝向右转为正</b>；
      末端 <b>X = 左右（右为正）、Y = 前后（前为正）、Z = 离地高度</b>。
      所有舵机 1500us 就是"整条臂竖直朝上"。
    </p>

    <div class="tbwrap">
      <table class="zhen">
        <thead><tr><th>帧 / 组号</th><th>夹爪 轴5</th><th>腕转 轴4</th><th>腕俯 轴3</th>
          <th>小臂 轴2</th><th>大臂 轴1</th><th>底座 轴0</th>
          <th>本帧变化</th><th>时间</th></tr></thead>
        <tbody id="zhenTb"></tbody>
      </table>
    </div>

    <div class="rowbtn">
      <button id="btnAddFrame">＋新帧</button>
      <button id="btnDupFrame">复制帧</button>
      <button id="btnDelFrame" class="danger">删除帧</button>
    </div>
  </div>

  <!-- ============ 右：报文 + 折叠的高级设置 ============ -->
  <div>
    <div class="card">
      <h2>报文与指令<span class="sp"></span>
        <span class="tag" id="msgHint">未连接时只在本机记帐</span></h2>
      <div class="bd">
        <div class="field"><label>发送</label>
          <input id="cmd" placeholder="如 $DGT:3-7,1! 或 #005P1700T500!"></div>
        <div style="display:flex;gap:8px;margin-bottom:8px">
          <button class="pri" id="btnSend" style="flex:1">发送</button>
          <button id="btnClear">清空</button></div>
        <div id="log"></div>
      </div>
    </div>

    <details class="card mt12">
      <summary>动作组同步（下装 / 读回）</summary>
      <div class="bd">
        <div class="field"><label>帧间隔</label>
          <input id="gap" type="number" value="0.25" step="0.05" min="0.05">
          <span class="hint" style="margin:0">秒</span></div>
        <div style="display:flex;gap:8px">
          <button class="pri" id="btnDownloadDz" style="flex:1">下装本动作（不执行）</button>
          <button id="btnDownload" style="flex:1">全部下装（不执行）</button>
          <button id="btnUpload">读回 $PTG</button></div>
        <p class="hint">这两个按钮<b>只把帧写进机械臂 Flash（掉电不丢），机械臂不会动</b>。
          要让它跑起来：点上面的【下装并执行】，或先下装再到【抓放快捷键】/ 语音说"前抓"。
          每帧只写 6 个轴（97 字节，塞进 256 字节槽位，不会串组）。
          下装完成后会回显固件应答 A（已写入）/ E（被拒收）/ 无应答（链路不通）。</p>
      </div>
    </details>

    <details class="card mt12">
      <summary>舵机偏差（config.ini）</summary>
      <div class="bd tight">
        <table class="tb" id="steerTable">
          <thead><tr><th style="width:34px">#</th><th>名称</th>
                     <th style="width:64px">偏差</th><th style="width:30px">启</th></tr></thead>
          <tbody></tbody>
        </table>
        <p class="hint" style="padding:0 2px">默认只列机械臂用到的 6 路（0~5）。</p>
      </div>
    </details>

    <details class="card mt12">
      <summary>可视化校准（对准实物）</summary>
      <div class="bd">
        <div class="cb" style="font-weight:600;color:var(--sub)">
          <span></span><span>轴</span><span>中位 / 行程</span><span>反向</span></div>
        <div id="calibBox"></div>
        <div style="margin-top:8px"><button class="pri" id="btnCalibSave">保存校准</button>
          <button class="ghost" id="btnCalibReset">恢复默认</button></div>
      </div>
    </details>

    <details class="card mt12">
      <summary>K210 视觉</summary>
      <div class="bd">
        <div class="chips">
          <button data-v="$VDS!">超声波测距</button>
          <button data-v="$VDM!">K210 单目测距</button>
          <button data-v="$AUTO!">自动夹取 开/关</button>
          <button data-v="$VSTOP!">关闭自动</button>
          <button data-v="$GRAB!">触发一次</button>
          <button data-v="$VSTA!">查询状态</button>
        </div>
      </div>
    </details>
  </div>
</div>
</div>

<!-- ==================== 动作组 ==================== -->
<div class="tabpane" id="tp-dongzuo">
  <div class="pane two">
    <div class="card">
      <h2>动作列表<span class="sp"></span><span class="tag" id="dzCount">-</span></h2>
      <div class="scroll" style="max-height:540px">
        <table class="cfg" id="dzTabCfg">
          <thead><tr><th style="width:26px">#</th><th>动作名</th>
            <th style="width:60px">起始帧</th><th style="width:44px">帧数</th>
            <th style="width:126px">操作</th></tr></thead>
          <tbody></tbody>
        </table>
      </div>
      <div class="rowbtn">
        <button class="pri" id="btnDzAdd">＋ 新建</button>
        <button id="btnDzIns">插入</button>
        <button class="danger" id="btnDzDel">删除</button>
        <button class="danger" id="btnDzClear">清空</button>
        <span class="sp"></span>
        <button id="btnDzUp">↑ 上移</button>
        <button id="btnDzDown">↓ 下移</button>
      </div>
      <div class="bd" style="padding-top:0">
        <p class="hint">点某一行 = 切到该动作（操控页跟着换）。起止帧随增删帧自动重排，
          始终和 [cellName]/[cellCount] 保持一致。</p>
      </div>
    </div>

    <div class="card">
      <h2>执行 / 下装 / 擦除 / 开机动作</h2>
      <div class="bd">
        <div class="field"><label>起始组</label><input id="qGroup" type="number" value="3" min="0">
          <label style="width:52px">终止组</label><input id="zGroup" type="number" value="7" min="0"></div>
        <div class="field"><label>执行次数</label><input id="cTimes" type="number" value="1" min="0">
          <label style="width:52px">帧间隔</label><input id="gap2" type="number" value="0.3" step="0.05" min="0.05"></div>

        <div style="font-size:12.5px;color:var(--sub);margin:6px 0">执行</div>
        <div class="chips" style="margin-bottom:10px">
          <button class="pri" id="btnRunOff">脱机执行 $DGT</button>
          <button id="btnRunOn">在线执行（逐帧发）</button>
          <button id="btnRunOne">执行单组 $DGS</button>
<button class="danger" id="btnStopAll" title="软件停止：发 $DST!，不会切断舵机电源；紧急情况请直接断电">软件停止 $DST</button>
        </div>

        <div style="font-size:12.5px;color:var(--sub);margin:6px 0">下装 / 读回</div>
        <div class="chips" style="margin-bottom:10px">
          <button class="pri" id="btnDlHere">只下装所选动作</button>
          <button id="btnDlAll">全部下装</button>
          <button id="btnReadBack">读取下位机 $PTG</button>
        </div>

        <div style="font-size:12.5px;color:var(--sub);margin:6px 0">擦除 / 检查</div>
        <div class="chips" style="margin-bottom:10px">
          <button class="danger" id="btnEraseGroup">擦除动作组 $DEG</button>
<button class="danger" id="btnEraseAll" title="只擦 G0000~G0255（前 64KB，共 256 组）；不会清除开机设置">擦除前 256 组 $DEA</button>
          <button id="btnCheckGroup">检查动作组（读回比对）</button>
        </div>

        <div style="font-size:12.5px;color:var(--sub);margin:6px 0">开机动作 / 复位</div>
        <div class="chips" style="margin-bottom:8px">
          <button id="btnSetPre">设为开机动作</button>
          <button id="btnClrPre">清空开机动作</button>
          <button class="danger" id="btnSoftReset">软件复位 $RST</button>
        </div>

        <div class="warnbox" style="margin-bottom:8px">
          <b>注意：</b>「擦除动作组 / 擦除下位机」会真删机械臂 Flash 里的动作组，不可撤销；
          「软件复位」会让单片机重启、串口短时断开，属正常现象。
        </div>
        <div id="dzResult"></div>
      </div>
    </div>
  </div>
</div>

<!-- ==================== 配置 ==================== -->
<div class="tabpane" id="tp-peizhi">
  <div class="pane">
    <div class="card">
      <h2>舵机表 · config.ini [steer0..31]<span class="sp"></span>
        <span class="tag">改哪一格存哪一格</span></h2>
      <div class="scroll" style="max-height:340px">
        <table class="cfg" id="steerCfgTab">
          <thead><tr><th style="width:26px">#</th><th style="width:40px">ID</th>
            <th>名称</th><th style="width:50px">X</th><th style="width:50px">Y</th>
            <th style="width:52px">偏差</th><th style="width:52px">Pmin</th>
            <th style="width:52px">Pmax</th><th style="width:52px">左端</th>
            <th style="width:52px">右端</th><th style="width:32px">启</th>
            <th style="width:104px">总线</th></tr></thead>
          <tbody></tbody>
        </table>
      </div>
      <div class="bd" style="padding-top:4px">
        <p class="hint">X / Y 是该关节在 Zide 示意图上的像素坐标；Pmin/Pmax 决定滑块量程
          （点「Pmin」「Pmax」会把当前值写给机械臂）。总线列可对单轴发一整族配置命令。</p>
      </div>
    </div>

    <div class="pane two" style="padding:0">
      <div class="card">
        <h2>总控</h2>
        <div class="bd sect">
          <div class="r"><label>时间总控</label>
            <span style="display:flex;gap:6px"><input id="ctlTime" type="number" value="1000" min="0">
              <button id="btnCtlTime">应用到全部轴</button></span></div>
          <div class="r"><label>PWM 总控</label>
            <span style="display:flex;gap:6px"><input id="ctlPwm" type="number" value="1500" min="0" max="2500">
              <button id="btnCtlPwm">应用到全部轴</button>
              <button id="btnCtlPwmSend">并下发本帧</button></span></div>
          <div class="r"><label>偏差总控</label>
            <span style="display:flex;gap:6px"><input id="ctlBias" type="number" value="0">
              <button id="btnCtlBias">应用到全部轴</button></span></div>
          <div class="r"><label>清偏差</label>
            <span style="display:flex;gap:6px"><button class="danger" id="btnBiasClear">下发 #255PDEB!（清下位机偏差）</button></span></div>
          <p class="hint" style="margin:2px 0 0">总控只改本地数据；要让机械臂认，需再点「下装」或「实时下发」。</p>
        </div>
      </div>
      <div class="card">
        <h2>全局 · [global]</h2>
        <div class="bd sect" id="globalBox"></div>
        <h2 style="border-top:1px solid var(--line)">动作组槽位 · [DGT0..15]</h2>
        <div class="scroll" style="max-height:280px">
          <table class="cfg" id="dgtTab">
            <thead><tr><th style="width:44px">槽</th><th>名称</th>
              <th style="width:60px">起始组</th><th style="width:60px">终止组</th>
              <th style="width:60px">时间</th><th style="width:96px">操作</th></tr></thead>
            <tbody></tbody>
          </table>
        </div>
        <div class="rowbtn"><button class="pri" id="btnDgtSave">保存槽位</button></div>
      </div>
    </div>
  </div>
</div>

<!-- ==================== 扩展 ==================== -->
<div class="tabpane" id="tp-kuozhan">
  <div class="pane">
    <div class="warnbox">
      这些段和Zide 的 config.ini 完全同构，改完立刻落盘、Zide 打开也能看到。
      「发」按钮是把该行的命令<b>真发到机械臂</b>；语音段对应下位机 [ZVoice_config]，
      名称/拼音/命令改完需重新给语音模块配置才生效。
    </div>
    <div class="grid2">
      <div class="card"><h2>常用指令 · [CY0..15]</h2>
        <div class="scroll" id="cyBox" style="max-height:340px"></div>
        <div class="rowbtn"><button class="pri" id="btnCySave">保存常用指令</button></div></div>

      <div class="card"><h2>联动配置 · [LD0..63]</h2>
        <div class="scroll" id="ldBox" style="max-height:340px"></div>
        <div class="rowbtn"><button class="pri" id="btnLdSave">保存联动</button></div></div>

      <div class="card"><h2>按键 · [btn_config]</h2>
        <div class="scroll" id="btnCfgBox" style="max-height:340px"></div>
        <div class="rowbtn"><button class="pri" id="btnBtnCfgSave">保存按键配置</button></div></div>

      <div class="card"><h2>语音 · [ZVoice_config]</h2>
        <div class="scroll" id="voiceBox" style="max-height:340px"></div>
        <div class="rowbtn"><button class="pri" id="btnVoiceSave">保存语音配置</button></div></div>

      <div class="card"><h2>PS2 手柄 · [ps2_config]</h2>
        <div class="scroll" id="ps2Box" style="max-height:340px"></div>
        <div class="rowbtn"><button class="pri" id="btnPs2Save">保存手柄配置</button></div></div>

      <div class="card"><h2>红外 · [ir_config]（3 页 × 21 键）</h2>
        <div class="scroll" id="irBox" style="max-height:340px"></div>
        <div class="rowbtn"><button class="pri" id="btnIrSave">保存红外配置</button></div></div>
    </div>
  </div>
</div>

<!-- ==================== 总线 ==================== -->
<div class="tabpane" id="tp-zongxian">
  <div class="pane two">
    <div class="card">
      <h2>总线命令族<span class="sp"></span><span class="tag">Zide【总线配置】同款</span></h2>
      <div class="bd">
        <div class="field"><label>目标舵机</label>
          <input id="busId" type="number" value="0" min="0" max="255">
          <label style="width:52px">参数</label><input id="busA" placeholder="写 ID / 模式用"></div>
        <div class="chips" id="busCmdBox" style="margin-top:6px"></div>
        <p class="hint">「写 ID」参数填新 ID（会补成 3 位），「写模式」填模式号。255 = 广播。</p>
      </div>
    </div>
    <div class="card">
      <h2>总线交互<span class="sp"></span>
        <span class="tag" id="busHint">结果看这里，也同步进报文区</span></h2>
      <div class="bd">
        <div class="field"><label>自定义</label>
          <input id="busRaw" placeholder="如 #001PVER! 或 $DRS!">
          <button class="pri" id="btnBusRaw">发</button></div>
        <div id="busOut" class="mono" style="min-height:200px;max-height:380px;overflow:auto;
             background:rgba(6,12,26,.6);border:1px solid var(--line);border-radius:8px;padding:8px">
          尚未发送命令。
        </div>
      </div>
    </div>
  </div>
</div>

<!-- ==================== 工具 ==================== -->
<div class="tabpane" id="tp-gongju">
  <div class="pane">
    <div class="card">
      <h2>工程文件<span class="sp"></span><span class="tag" id="gcNow">-</span></h2>
      <div class="bd">
        <div class="field"><label>目录</label>
<input id="gcDir" placeholder="例：Zide 工程目录">
          <button id="btnGcList">列出 ini</button></div>
        <div class="field"><label>选文件</label>
          <select id="gcFile" style="flex:1"><option>（先点「列出 ini」）</option></select></div>
        <div class="field"><label>完整路径</label>
          <input id="gcPath" placeholder="也可以直接把路径粘到这里"></div>
        <div class="chips" style="margin-top:4px">
          <button class="pri" id="btnGcOpen">打开工程（配置 + 动作组一起读）</button>
          <button id="btnGcAppend">追加工程（动作组接在后面）</button>
          <button id="btnGcSaveAs">另存为工程</button>
        </div>
        <p class="hint">zide 的工程文件就是<b>一个 ini 装全部</b>（<span class="mono">[steerN]</span> +
          <span class="mono">[group]</span> + …），我们导出和它同构，所以<b>随便拿哪一份都能打开</b>。
          打开之后【保存到文件】会**直接写回这个文件**，不再写原来的 config.ini。</p>
        <div id="gcMsg"></div>
      </div>
    </div>

    <div class="card">
      <h2>序列编排<span class="sp"></span><span class="tag">二次开发 · 动作脚本</span></h2>
      <div class="bd">
        <p class="hint">把动作排成一个脚本，<b>存下来可反复用</b>，也能让外部程序
          （语音助手 / ESP8266 / 你自己的脚本）直接
          <span class="mono">POST /api/seq/run</span> 触发，不开网页也行。</p>
        <div class="field"><label>序列名</label>
          <input id="seqName" placeholder="例：front-to-right" style="flex:1">
          <select id="seqSaved" style="flex:1"><option>（已保存的序列）</option></select>
          <button id="btnSeqLs">刷新</button></div>
        <div class="field"><label>加入一步</label>
          <select id="seqPick" style="flex:1"></select>
          <label style="width:44px">次数</label><input id="seqTimes" type="number" value="1" min="1" max="99" style="width:62px">
          <label style="width:44px">间隔</label><input id="seqGap" type="number" value="0.25" step="0.05" min="0.05" max="2" style="width:70px">
          <label style="width:44px">等</label><input id="seqWait" type="number" value="0.5" step="0.1" min="0" max="60" style="width:70px">
          <button class="pri" id="btnSeqAdd">＋ 加入序列</button></div>
        <div class="scroll" id="seqBox" style="max-height:280px"></div>
        <div class="chips" style="margin-top:6px">
          <button class="pri" id="btnSeqRun">▶ 执行序列</button>
<button class="danger" id="btnSeqStop" title="软件停止：发 $DST!，不会切断舵机电源；紧急情况请直接断电">■ 停止序列</button>
          <button id="btnSeqSave">保存序列</button>
          <button id="btnSeqLoad">载入</button>
          <button id="btnSeqDel">删除</button>
          <button id="btnSeqClear">清空</button>
          <span class="tag" id="seqState">空闲</span>
        </div>
        <div id="seqMsg"></div>
      </div>
    </div>

    <div class="card">
      <h2>板上固件自检<span class="sp"></span><span class="tag">先确认板子在跑什么</span></h2>
      <div class="bd">
        <div class="chips">
          <button class="pri" id="btnBoardCheck">一键检测板上固件</button>
          <span class="hint" style="margin:0">只读查询 $CAP! 和 $DRS!，不切换测距模式</span>
        </div>
        <div id="bdResult"></div>
      </div>
    </div>
  </div>

  <div class="pane two">
    <div class="card">
      <h2>音乐同步动作组</h2>
      <div class="bd">
        <div class="field"><label>音频文件</label>
          <input id="musicPath" placeholder="选一个本地 mp3/wav（仅本机播放）">
          <button id="btnMusicPick">选择</button></div>
        <div class="field"><label>播放</label>
          <span style="display:flex;gap:6px">
            <button class="pri" id="btnMusicPlay">▶ 播放并脱机执行</button>
            <button class="danger" id="btnMusicStop">■ 停止</button></span></div>
        <audio id="musicEl" style="width:100%;margin-top:6px" controls></audio>
        <p class="hint">播放的同时按上面设定的「起始组 / 终止组 / 次数」执行动作组；
          停止时会发 <span class="mono">$DST!</span> 让机械臂停住。</p>
      </div>
    </div>
    <div class="card">
      <h2>固件升级<span class="sp"></span><span class="tag">串口 ISP · 需 BOOT0=1</span></h2>
      <div class="bd">
        <div class="warnbox" style="margin-bottom:8px">
          Zide 的在线升级走的是 HID Bootloader，<b>本工程这套板子是串口 ISP（AN3155）</b>：
          把 BOOT0 拨到 1 → 复位 → 点下面的按钮 → 烧完把 BOOT0 拨回 0 → 再复位。
          想稳妥也可以继续用 FlyMcu：手动选择串口和 hex 文件（本机设置不入仓库）。
        </div>
        <div class="field"><label>固件 hex</label>
          <input id="fwPath" placeholder="firmware/MDK-ARM/JibotHAL/JibotHAL.hex">
          <button id="btnFwPick">选择</button></div>
        <div class="chips">
          <button id="btnFwProbe">探测芯片（发 0x7F）</button>
          <button class="danger" id="btnFwFlash">开始烧录</button>
        </div>
        <div id="fwOut" class="mono" style="margin-top:8px;max-height:200px;overflow:auto"></div>
      </div>
    </div>
  </div>
</div>

<script>
const $ = s => document.querySelector(s);
let ST = null;            // 后端状态
let dzIdx = 0;            // 当前动作序号
let zhenIdx = 0;          // 当前帧号
let xuanZhou = 1;         // 当前选中的轴
let cam = {ya:1.28, pi:0.20, su:1.0};   // 视角：默认取"侧上方 3/4"，不然会被大底板挡住
let FANWEI = {};          // 每个轴在本动作里的取值范围
const ZHOU_SE = ['#38bdf8','#ff4d6d','#2ee6a8','#ffc247','#a78bfa','#22d3ee'];

// /** 取当前动作的帧号列表 **/
function dangQianZhen(){
  const d = ST.dong_zuo[dzIdx];
  if(!d) return [];
  const out = [];
  for(let i=0;i<d.count;i++) out.push(d.start+i);
  return out;
}
// /** 取某帧的 32 个槽位（前 6 个是六个轴） **/
function quZhen(hao){
  const z = ST.zhen.find(x=>x.index===hao);
  if(z) return z.zhou;
  return Array.from({length:6},(_,i)=>({id:i,pwm:1500,time:1000}));
}
// /** 脉宽 → 角度 **/
function pwm2jiao(pwm, i){
  const k = ST.jiao_zhun[i];
  return (pwm - k.mid) * k.span / 2000.0 * k.sgn;
}
// /**
//  * 正运动学：与后端 zheng_yun_dong 同一套公式
//  * 返回六个关节角 + 侧视平面坐标（mm）
//  **/
function jieSuan(pwm){
  const r = [0,1,2,3,4,5].map(i=>pwm2jiao(pwm[i], i));
  // ★ 必须与固件 app_kinematics.c 的逆解互逆（和后端 zheng_yun_dong 同一套）：
  //   大臂仰角 = raw1+90、小臂仰角 = 大臂仰角-raw2、工具角 = 小臂仰角+raw3、
  //   底座方向角 = -raw0（右转为正）
  const a1 = r[1] + 90;
  const a2 = a1 - r[2];
  const a3 = a2 + r[3];
  const D = Math.PI/180;
  const L0=ST.gan.L0, L1=ST.gan.L1, L2=ST.gan.L2, L3=ST.gan.L3;
  const jian = [0, L0];
  const zhou = [jian[0]+L1*Math.cos(a1*D), jian[1]+L1*Math.sin(a1*D)];
  const wan  = [zhou[0]+L2*Math.cos(a2*D), zhou[1]+L2*Math.sin(a2*D)];
  const jt   = [wan[0]+L3*Math.cos(a3*D), wan[1]+L3*Math.sin(a3*D)];
  const yaw = -r[0]*D;
  const mx = jt[0]*Math.sin(yaw), my = jt[0]*Math.cos(yaw);
  return {r:r, a1:a1, a2:a2, a3:a3, jian:jian, zhou:zhou, wan:wan, jt:jt,
          mx:mx, my:my, mz:jt[1], yaw:-r[0], zhua:r[5]};
}

// ===========================================================================
// /** 三维渲染：纯手写，无任何图形库
//  *  一台六轴臂的全部零件：底板/铜柱/八角转盘、立柱、大臂小臂方管（带锥度）、
//  *  三个俯仰关节的舵机 + 夹住它的叉架、腕部旋转舵机、延长杆、平行两指夹爪，
//  *  外加跟着走的黑色线束与五金小件；所有面按深度从远到近排序后逐个平光着色，
//  *  掠射的面描青色发光边（暗底上也能看出棱和面），地台是接触阴影 + 全息网格。
//  **/
// ===========================================================================
function _add(a,b){return [a[0]+b[0],a[1]+b[1],a[2]+b[2]];}
function _sub(a,b){return [a[0]-b[0],a[1]-b[1],a[2]-b[2]];}
function _mul(a,k){return [a[0]*k,a[1]*k,a[2]*k];}
function _dot(a,b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
function _crs(a,b){return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];}
function _nrm(a){const n=Math.sqrt(_dot(a,a))||1;return [a[0]/n,a[1]/n,a[2]/n];}

const GUANG = _nrm([0.40,0.76,0.50]);           // 主光方向（左上前方）
const M_BOX = [                                  // 六面体的 6 个面（顶点序号 + 面向量符号）
  [[4,5,7,6],[ 1,0,0]], [[0,2,3,1],[-1,0,0]],
  [[2,6,7,3],[ 0,1,0]], [[0,1,5,4],[0,-1,0]],
  [[1,5,7,3],[ 0,0,1]], [[0,2,6,4],[0,0,-1]]
];

// /**
//  * 材质 + 光照：实体金属渲染（不依赖图形库，逐面平光着色）
//  *   · 三点光：主光（左上前·暖白） / 补光（右后下·冷蓝） / 菲涅尔轮廓光（青）
//  *   · 每个面算 环境 + 漫反射 + Blinn-Phong 高光 + 边缘光：掠射的面泛青，
//  *     所以黑色铝件在暗底上也能看出棱和面（赛博朋克那股"边缘发光"）
//  *   · cai：'gan' 黑色阳极氧化铝 / 'si' 机加工银（舵机）/ 'zhua' 不锈钢（夹爪五金）
//  *          'tong' 铜柱 / 'xian' 黑色线束（哑光）
//  *   · ran：选中某个轴时，该轴零件掺一点轴色
//  *   · vd ：视线方向（不传就用默认值 —— 自检脚本按默认值跑）
//  **/
function _se(nm, cai, ran, vd){
  const N = _nrm(nm);
  const V = _nrm(vd || [0.55, 0.42, 0.72]);
  const LK = _nrm([0.40, 0.76, 0.50]);         // 主光：左上前
  const LF = _nrm([-0.62, 0.16, -0.76]);       // 补光：右后下（冷蓝）
  const dK = Math.max(0, _dot(N, LK));
  const dF = Math.max(0, _dot(N, LF));
  const fr = Math.pow(1 - Math.max(0, _dot(N, V)), 2.4);
  const H  = _nrm(_add(LK, V));
  let br = 80, bg = 92, bb = 110, met = 0;     // 默认：黑色阳极氧化铝
  if(cai === 'si'){        br = 158; bg = 172; bb = 190; met = 1; }
  else if(cai === 'zhua'){ br = 132; bg = 146; bb = 164; met = 1; }
  else if(cai === 'tong'){ br = 186; bg = 124; bb = 78;  met = 1; }
  else if(cai === 'xian'){ br = 44;  bg = 50;  bb = 62; }
  const sp = Math.pow(Math.max(0, _dot(N, H)), 10 + 26*met) * (0.30 + 0.70*met);
  // 环境光里留一点"夜视底噪"，任何朝向的面都不会黑到看不见
  let r  = br*(0.30 + 0.74*dK) + br*0.20*dF + 26*dF + 6;
  let gg = bg*(0.30 + 0.74*dK) + bg*0.20*dF + 38*dF + 12;
  let b  = bb*(0.30 + 0.74*dK) + bb*0.20*dF + 66*dF + 18;
  r += 235*sp; gg += 245*sp; b += 255*sp;
  r += 26*fr;  gg += 120*fr; b += 156*fr;      // 菲涅尔：掠射面泛青
  if(ran){
    const rr = parseInt(ran.substr(1,2),16), g2 = parseInt(ran.substr(3,2),16),
          b2 = parseInt(ran.substr(5,2),16);
    r = r*0.74 + rr*0.28; gg = gg*0.74 + g2*0.28; b = b*0.74 + b2*0.28;
  }
  const q = v => Math.max(0, Math.min(255, Math.round(v)));
  return 'rgb('+q(r)+','+q(gg)+','+q(b)+')';
}

// /** 由六轴脉宽算出整台机械臂的所有零件（三维） **/
function _lingJian(pwm){
  const k = jieSuan(pwm);
  const D = Math.PI/180, yaw = k.yaw*D;
  const d = [Math.sin(yaw),0,Math.cos(yaw)];        // 半径方向（正前方）
  const n = [Math.cos(yaw),0,-Math.sin(yaw)];       // 水平侧向 = 各俯仰关节轴
  const Y = [0,1,0];
  const a1=k.a1*D, a2=k.a2*D, a3=k.a3*D;
  const p1=_nrm([-Math.sin(a1)*d[0], Math.cos(a1), -Math.sin(a1)*d[2]]);
  const p2=_nrm([-Math.sin(a2)*d[0], Math.cos(a2), -Math.sin(a2)*d[2]]);
  const p3=_nrm([-Math.sin(a3)*d[0], Math.cos(a3), -Math.sin(a3)*d[2]]);
  const u3=_nrm([Math.cos(a3)*d[0], Math.sin(a3), Math.cos(a3)*d[2]]);
  const P=(r,h)=>[r*d[0],h,r*d[2]];
  const J=P(0,k.jian[1]), E=P(k.zhou[0],k.zhou[1]),
        W=P(k.wan[0],k.wan[1]), T=P(k.jt[0],k.jt[1]);
  const L0=k.jian[1];
  const kai=Math.max(-1,Math.min(1,(pwm[5]-1500)/400));
  const zhang=21+kai*11;                            // 两指中心到工具轴的距离

  const L=[];
  const box=(c,ex,ey,ez,hx,hy,hz,cai,axis,ta)=>
    L.push({t:'b',c:c,ex:ex,ey:ey,ez:ez,hx:hx,hy:hy,hz:hz,cai:cai,axis:axis,ta:ta});
  const cyl=(c,ax,r,len,cai,axis)=>
    L.push({t:'c',c:c,ax:ax,r:r,len:len,cai:cai,axis:axis});
  // /** 工业感细节:M2 内六角螺栓头 —— 用 6 段圆柱近似(再叠一颗 0.92 倍的圆柱当"凹坑"),
  //  *   银白对比黑色舵机盘,看着就是四颗真螺丝。位置 = 中心 + 径向偏移**/
  const luoSi=(c, ax, offR, h, cai, axis)=>{
    const ref = Math.abs(ax[1])>0.9 ? [1,0,0] : [0,1,0];
    const b1=_nrm(_crs(ax,ref)), b2=_nrm(_crs(ax,b1));
    const off=_add(_mul(b1,offR[0]), _mul(b2,offR[1]));
    cyl(_add(c, off), ax, 2.2, h, cai, axis);
    cyl(_add(c, _add(off, _mul(ax, h*0.5))), ax, 1.4, 0.6, 'gan', axis);
  };
  // /** 工业感细节:沿圆周一圈刻度槽(默认 12 等分),给大轴承/转盘加刻度感 **/
  const keDu=(c, ax, r, n, h, cai, axis, off)=>{
    const ref = Math.abs(ax[1])>0.9 ? [1,0,0] : [0,1,0];
    const b1=_nrm(_crs(ax,ref)), b2=_nrm(_crs(ax,b1));
    for(let i=0;i<n;i++){
      const a = i/n * Math.PI*2;
      const o = _add(_mul(b1, Math.cos(a)*r), _mul(b2, Math.sin(a)*r));
      const pos = _add(c, _add(o, _mul(ax, off||0)));
      // 刻度槽:扁平小盒子,法线朝轴,看着像冲压出的凹槽
      const bz = _add(_mul(b1, Math.cos(a)*1.6), _mul(b2, Math.sin(a)*1.6));
      const ez = _nrm(_add(bz, _mul(ax, 0.6)));
      L.push({t:'b', c:pos, ex:b1, ey:_nrm(_crs(ez,b1)), ez:ez,
              hx:0.8, hy:h/2, hz:1.6, cai:cai, axis:axis});
    }
  };
  // /** 工业感细节:杆件/立柱两端加 M3 沉头 —— 用更扁的小盒子表示"法兰面"**/
  const chenTou=(c, ax, len, w, h, cai, axis)=>{
    const ref = Math.abs(ax[1])>0.9 ? [1,0,0] : [0,1,0];
    const b1=_nrm(_crs(ax,ref)), b2=_nrm(_crs(ax,b1));
    const off = _mul(ax, len/2);
    const p1 = _add(c, off);
    cyl(p1, ax, w*0.85, h, cai, axis);
  };
  const mid=(a,b)=>_mul(_add(a,b),0.5);
  const dir=(a,b)=>_nrm(_sub(b,a));
  const rc=(a,b)=>Math.sqrt(_dot(_sub(b,a),_sub(b,a)));
  const at=(a,b,t)=>_add(a,_mul(_sub(b,a),t));      // 直线上按比例取点
  const WR=_add(W,_mul(u3,26));                     // 腕部旋转舵机中心
  // /** 关节叉架：真机每个俯仰关节都是"舵机夹在两片铝板中间"，
  //  *   两片板法线 = 关节轴 n，把 Ø51 舵机盘夹住，比光秃秃一个圆柱像真机。**/
  const chaJia=(P0,hx,hy,off,th,cai,axis)=>{
    for(const sg of [-1,1]){
      box(_add(P0,_mul(n,sg*off)), d,Y,n, hx,hy,th, cai, axis);
    }
  };
  // /** 线束：沿 a→b 贴侧面走的一根黑色波纹管（哑光，真机上就跟着这么一根）**/
  const xian=(a,b,off,axis)=>{
    const ez=dir(a,b), ey=_nrm(_crs(ez,n));
    box(_add(mid(a,b), _mul(n,off)), n, ey, ez, 2.6, 3.0, rc(a,b)*0.44, 'xian', axis);
  };

  // ★ 尺寸全部按整机 STEP 图纸量出来的真机数据（mm）：
  //    底座转盘 Ø111、大轴承 Ø95、四根 M4×40 铜柱、底座舵机 27×54×40；
  //    杆件宽 56 / 44.5、厚 20~22；俯仰关节是 Ø51×20 的舵机 + Ø20 舵盘；
  //    夹爪五指长 58。（真机那块 260×350 的"大底板"是 Jibot 车体底盘，不算臂本体，这里不画。）
  // ── 底座：橡胶垫 + 安装板 + 四根铜柱 + 八角转盘（两片铝盘夹一个大轴承）+ 底座旋转舵机 ──
  cyl([0,2,0], Y, 60, 4, 'xian', 0);                     // 底部橡胶垫（防滑减震）
  box([0,4,0],  n,Y,d, 50,4,50,  'gan', 0);              // 安装板 100×100×8
  for(const sx of [-1,1]) for(const sz of [-1,1]){
    cyl(_add([0,25,0], _add(_mul(n,sx*35), _mul(d,sz*35))), Y, 3.4, 34, 'tong', 0);
  }
  box([0,22,0], n,Y,d, 13.5,20,27, 'si', 0);             // 底座旋转舵机 27×40×54
  // 底座舵机的 4 颗固定螺丝(沉头)+ 顶部输出轴心
  for(const sx of [-1,1]) for(const sz of [-1,1]){
    luoSi([0,22,0], Y, [sx*10, sz*18], 3.2, 'si', 0);
  }
  cyl([0,44,0], Y, 55.5, 6, 'gan', 0);                   // 转盘下片 Ø111×6
  cyl([0,50,0], Y, 47.5, 6, 'zhua', 0);                  // 大轴承 Ø95×6
  // 大轴承外圈 12 刻度槽 —— 工业感细节,1.5mm 高的小凸筋围着圆周一圈
  keDu([0,50,0], Y, 46, 12, 1.2, 'gan', 0, 3);
  cyl([0,56,0], Y, 55.5, 6, 'gan', 0);                   // 转盘上片 Ø111×6
  // 转盘上片 12 刻度槽 —— 比轴承的略大,作为"旋转刻度"参考
  keDu([0,56,0], Y, 53, 12, 1.0, 'zhua', 0, 3.4);
  // 螺栓头这类小零件最出实物感：转盘 4 颗 + 底板四角 4 颗
  for(const sx of [-1,1]) for(const sz of [-1,1]){
    cyl([sx*34,60.5,sz*34], Y, 2.6, 3, 'zhua', 0);
    cyl([sx*42,9.5,sz*42],  Y, 3.0, 3, 'zhua', 0);
  }
  // ── 立柱 + 肩部两片叉架 + 两侧加强筋 ──
  box([0,84,0], n,Y,d, 26,26,20, 'gan', 0);
  // 加强筋:沿立柱侧面贴 2 条窄竖筋(贴 +n 和 -n 方向),看着像机加工的金属件
  for(const sx of [-1,1]){
    box([0,84,0], n,Y,d, 2,26,3, 'si', 0);
    box(_add(P(0,L0-10), _mul(n,sx*14)), n,Y,d, 4,9,21, 'gan', 1);
  }
  // 立柱背面的线束 + 出线口（真机上这根线一路跟着大臂走）
  box(_add([0,84,0], _mul(n,27)), n,d,Y, 2.6,3.0,25, 'xian', 0);
  box(_add([0,62,0], _mul(n,27)), n,Y,d, 4.5,4.5,5, 'zhua', 0);
  // ── 肩关节：舵机盘 + 两侧舵盘 + 4 颗内六角螺栓 ──
  cyl(J, n, 25.5, 21, 'si', 1);
  chaJia(J, 15, 16, 14.5, 2.6, 'gan', 1);                // 肩部叉架（夹住舵机）
  for(const sx of [-1,1]){
    cyl(_add(J,_mul(n,sx*15)), n, 10, 4.5, 'si', 1);
  }
  // 肩舵机 4 颗内六角(对称分布在舵机盘边缘)
  for(const sx of [-1,1]) for(const sy of [-1,1]){
    luoSi(J, n, [sx*20, sy*15], 3.0, 'si', 1);
  }
  // ── 大臂：方管（56 宽 × 22 厚）+ 两端加厚端头 ──
  box(mid(J,E), n,p1,dir(J,E), 11,28,rc(J,E)/2, 'gan', 1, 0.90);
  box(at(J,E,0.12), n,p1,dir(J,E), 12,23,9, 'si', 1);
  box(at(J,E,0.88), n,p1,dir(J,E), 12,23,9, 'si', 1);
  xian(J, E, 13.5, 1);                                   // 大臂侧面的线束
  // ── 肘关节 + 小臂（44.5 宽 × 22 厚）──
  cyl(E, n, 25.5, 21, 'si', 2);
  chaJia(E, 13, 14, 14.5, 2.6, 'gan', 2);                // 肘部叉架
  for(const sx of [-1,1]){
    cyl(_add(E,_mul(n,sx*15)), n, 10, 4.5, 'si', 2);
  }
  // 肘舵机 4 颗内六角
  for(const sx of [-1,1]) for(const sy of [-1,1]){
    luoSi(E, n, [sx*20, sy*15], 3.0, 'si', 2);
  }
  box(mid(E,W), n,p2,dir(E,W), 11,22,rc(E,W)/2, 'gan', 2, 0.88);
  box(at(E,W,0.18), n,p2,dir(E,W), 12,19,7, 'si', 2);
  box(at(E,W,0.84), n,p2,dir(E,W), 12,19,7, 'si', 2);
  xian(E, W, 13.5, 2);                                   // 小臂侧面的线束
  // ── 腕俯仰关节 + 腕部叉架（凸U支架 74×56）──
  cyl(W, n, 25.5, 21, 'si', 3);
  chaJia(W, 12, 13, 14.5, 2.6, 'gan', 3);                // 腕部叉架
  // 腕舵机 4 颗内六角
  for(const sx of [-1,1]) for(const sy of [-1,1]){
    luoSi(W, n, [sx*20, sy*15], 3.0, 'si', 3);
  }
  box(at(W,T,0.34), u3,p3,n, 20.5,26,24, 'gan', 3);
  // 腕部叉架两侧各加一颗小螺丝(贴近舵机)
  for(const sx of [-1,1]){
    cyl(_add(W,_mul(p3,sx*16)), u3, 1.8, 4, 'zhua', 3);
  }
  // ── 腕部旋转舵机（沿臂轴，Ø40×40）+ 两侧端盖 ──
  cyl(WR, u3, 20, 40, 'si', 4);
  // 腕部旋转舵机 4 颗内六角(对称分布在舵机圆周)
  for(let i=0;i<4;i++){
    const a = i/4*Math.PI*2 + Math.PI/4;
    const ref2 = Math.abs(u3[1])>0.9 ? [1,0,0] : [0,1,0];
    const b1=_nrm(_crs(u3,ref2)), b2=_nrm(_crs(u3,b1));
    const o = _add(_mul(b1, Math.cos(a)*15), _mul(b2, Math.sin(a)*15));
    cyl(_add(WR, o), u3, 1.8, 2.5, 'si', 4);
  }
  for(const sg of [1,-1]){
    cyl(_add(WR,_mul(u3,sg*20)), u3, 12, 3.5, 'si', 4);
  }
  // ── 延长杆（腕 → 夹爪）──
  box(mid(_add(W,_mul(u3,52)), _add(T,_mul(u3,-78))), n,p3,u3, 10,11,36, 'gan', 4);
  cyl(_add(W,_mul(u3,50)), u3, 12, 5, 'zhua', 4);        // 延长杆根部卡箍
  // ── 平行两指夹爪：舵机 + 基座 + 两指（58 长）+ 指端垫块 ──
  box(_add(T,_mul(u3,-90)), n,p3,u3, 18,20,21, 'si', 5);
  // 夹爪舵机 4 颗内六角
  for(const sx of [-1,1]) for(const sy of [-1,1]){
    luoSi(_add(T,_mul(u3,-90)), n, [sx*12, sy*15], 2.8, 'si', 5);
  }
  box(_add(T,_mul(u3,-64)), n,p3,u3, 16,26,8,  'gan', 5);
  for(const sg of [1,-1]){
    const q=_add(_add(T,_mul(u3,-33)), _mul(p3,sg*zhang));
    box(q, n,p3,u3, 13,6,29, 'zhua', 5);                       // 指杆
    box(_add(q,_mul(p3,-sg*4.4)), n,p3,u3, 11.5,1.6,24, 'xian', 5);   // 指面橡胶垫
    box(_add(_add(T,_mul(u3,-5)), _mul(p3,sg*zhang)),          // 指端垫块
        n,p3,u3, 13.6,7.4,6, 'gan', 5);
    // 指端垫块侧面加 2 颗小螺丝(贴上面)
    for(const ss of [-1,1]){
      cyl(_add(_add(T,_mul(u3,-5)), _add(_mul(p3,sg*zhang), _mul(n, ss*8))),
          u3, 1.4, 2.5, 'zhua', 5);
    }
  }
  // 每个轴一个"标记环"，用来在图上指出选中轴在哪
  const biao = [
    {p:[0,32,0], ax:Y, r:62},
    {p:J, ax:n, r:32},
    {p:E, ax:n, r:32},
    {p:W, ax:n, r:30},
    {p:_add(W,_mul(u3,26)), ax:u3, r:26},
    {p:_add(T,_mul(u3,-46)), ax:u3, r:28}
  ];
  // 把末端执行器中心也返回,方便 huaBi 在末端处画状态灯 / HUD 引线
  return {k:k, L:L, biao:biao, jiaZhua:T};
}

// /** 一个零件 → 一组三角形/多边形面（每个面带世界法向、材料、深度） **/
function _mian(part, S){
  const out=[];
  if(part.t === 'b'){
    // 圆角矩形棱柱：截面（ex×ey 圆角矩形）沿 ez 扫 —— 去掉方管棱角，接近真实铝型材
    const r = Math.max(0.8, Math.min(5, Math.min(part.hx, part.hy) * 0.30));
    const w = part.hx - r, h = part.hy - r, N = 6;
    const con = [];
    for(let k=0;k<4;k++){
      const cx = (k===0||k===3)? w : -w;
      const cy = (k===0||k===1)? h : -h;
      const a0 = k*Math.PI/2, a1 = (k+1)*Math.PI/2;
      for(let i=0;i<=N;i++){
        const a = a0 + (a1-a0)*i/N;
        con.push(_add(_mul(part.ex, cx + r*Math.cos(a)),
                      _mul(part.ey, cy + r*Math.sin(a))));
      }
    }
    const m = con.length - 1;          // 4*N 段
    // 远端可选收缩（part.ta）——方管做一点锥度，比等截面方管像真实铝件
    const kB = (part.ta === undefined) ? 1 : part.ta;
    const A=[], B=[];
    for(let i=0;i<m;i++){
      A.push(S(_add(_add(part.c, con[i]), _mul(part.ez, -part.hz))));
      B.push(S(_add(_add(part.c, _mul(con[i], kB)), _mul(part.ez, part.hz))));
    }
    let zA=0, zB=0;
    for(let i=0;i<m;i++){ zA+=A[i][2]; zB+=B[i][2]; }
    out.push({pts:A, nrm:_mul(part.ez,-1), cai:part.cai, axis:part.axis, z:zA/m});
    out.push({pts:B, nrm:part.ez, cai:part.cai, axis:part.axis, z:zB/m});
    for(let i=0;i<m;i++){
      const j=(i+1)%m;
      const nm=_nrm(_mul(_add(con[i],con[j]),0.5));
      out.push({pts:[A[i],A[j],B[j],B[i]], nrm:nm, cai:part.cai, axis:part.axis,
                z:(A[i][2]+A[j][2]+B[j][2]+B[i][2])/4});
    }
    return out;
  }
  const ax=part.ax;
  const ref = Math.abs(ax[1])>0.9 ? [1,0,0] : [0,1,0];
  const b1=_nrm(_crs(ax,ref)), b2=_nrm(_crs(ax,b1));
  const h=part.len/2, N=36, A=[], B=[], RAD=[];
  for(let i=0;i<N;i++){
    const a=i/N*Math.PI*2;
    const rd=_add(_mul(b1,Math.cos(a)*part.r), _mul(b2,Math.sin(a)*part.r));
    RAD.push(_nrm(rd));
    A.push(S(_add(_add(part.c,_mul(ax,-h)), rd)));
    B.push(S(_add(_add(part.c,_mul(ax, h)), rd)));
  }
  let zA=0, zB=0;
  for(let i=0;i<N;i++){ zA+=A[i][2]; zB+=B[i][2]; }
  out.push({pts:A.slice(), nrm:_mul(ax,-1), cai:part.cai, axis:part.axis, z:zA/N});
  out.push({pts:B.slice(), nrm:ax, cai:part.cai, axis:part.axis, z:zB/N});
  for(let i=0;i<N;i++){
    const j=(i+1)%N;
    out.push({pts:[A[i],A[j],B[j],B[i]], nrm:RAD[i], cai:part.cai, axis:part.axis,
              z:(A[i][2]+A[j][2]+B[j][2]+B[i][2])/4});
  }
  // 舵机盘上加一个凸起的轴心，看着更像真舵机
  if(part.cai === 'si'){
    const hu=[], hc=_add(part.c, _mul(ax, h+0.8));
    for(let i=0;i<N;i++){
      const a=i/N*Math.PI*2;
      hu.push(S(_add(hc, _add(_mul(b1,Math.cos(a)*part.r*0.52),
                              _mul(b2,Math.sin(a)*part.r*0.52)))));
    }
    out.push({pts:hu, nrm:ax, cai:'si', axis:part.axis, z:zB/N+0.001});
    // 盘心再叠一颗小螺丝头（8 角小面片），近看才有"真舵机"的感觉
    const sc=[], sc2=_add(part.c, _mul(ax, h+1.6));
    for(let i=0;i<8;i++){
      const a=i/8*Math.PI*2;
      sc.push(S(_add(sc2, _add(_mul(b1,Math.cos(a)*part.r*0.20),
                               _mul(b2,Math.sin(a)*part.r*0.20)))));
    }
    out.push({pts:sc, nrm:ax, cai:'zhua', axis:part.axis, z:zB/N+0.002});
  }
  return out;
}

function _xian(g,a,b){ g.beginPath(); g.moveTo(a[0],a[1]); g.lineTo(b[0],b[1]); g.stroke(); }
function _duo(g, pts, fill, stroke, lw){
  g.beginPath(); g.moveTo(pts[0][0], pts[0][1]);
  for(let i=1;i<pts.length;i++) g.lineTo(pts[i][0], pts[i][1]);
  g.closePath();
  if(fill){ g.fillStyle=fill; g.fill(); }
  if(stroke){ g.strokeStyle=stroke; g.lineWidth=lw||1; g.stroke(); }
}

// /** 主入口：把整台机械臂画到画布上，返回本帧的正解结果 **/
function huaBi(cv, pwm, cam, xuanZhou){
  const g = cv.getContext('2d');
  const W = cv.width, H = cv.height;
  g.clearRect(0,0,W,H);

  const G = _lingJian(pwm), L = G.L, k = G.k, pad = 26;
  const pi = Math.max(-1.45, Math.min(1.45, cam.pi));
  const e = _nrm([Math.cos(pi)*Math.sin(cam.ya), Math.sin(pi), Math.cos(pi)*Math.cos(cam.ya)]);
  const rr = _crs(e,[0,1,0]);
  const r = (_dot(rr,rr) < 1e-8) ? [1,0,0] : _nrm(rr);
  const u = _nrm(_crs(r,e));
  const gz = _mul(e,-1);
  const mu = [0,120,60], ju = 1600;
  function S0(p){
    const dd=_sub(p,mu), z=_dot(dd,gz), f=ju/(ju+z);
    return [_dot(dd,r)*f, -_dot(dd,u)*f, z];
  }
  // 自动取景：整条臂（含舵机盘外缘、标记环）都塞进画布，且尽量占满
  const _wai = () => {                     // 枚举所有零件的外缘关键点
    const pts=[];
    for(const pt of L){
      if(pt.t==='b'){
        for(const sx of [-1,1]) for(const sy of [-1,1]) for(const sz of [-1,1]){
          pts.push(_add(pt.c, _add(_add(_mul(pt.ex,sx*pt.hx), _mul(pt.ey,sy*pt.hy)),
                                   _mul(pt.ez,sz*pt.hz))));
        }
      }else{
        // 圆柱要连盘面外缘一起算，否则舵机会顶出画布
        const ref = Math.abs(pt.ax[1])>0.9 ? [1,0,0] : [0,1,0];
        const b1=_nrm(_crs(pt.ax,ref)), b2=_nrm(_crs(pt.ax,b1));
        for(const s of [-1,1]) for(const s1 of [-1,1]) for(const s2 of [-1,1]){
          pts.push(_add(_add(_add(pt.c,_mul(pt.ax,s*pt.len/2)),
                            _mul(b1,s1*pt.r)), _mul(b2,s2*pt.r)));
        }
      }
    }
    for(const b of G.biao){
      const ref = Math.abs(b.ax[1])>0.9 ? [1,0,0] : [0,1,0];
      const b1=_nrm(_crs(b.ax,ref)), b2=_nrm(_crs(b.ax,b1));
      for(const s1 of [-1,1]) for(const s2 of [-1,1]){
        pts.push(_add(b.p, _add(_mul(b1,s1*(b.r+8)), _mul(b2,s2*(b.r+8)))));
      }
    }
    return pts;
  };
  const waiPts = _wai();
  let mnx=1e18,mxx=-1e18,mny=1e18,mxy=-1e18;
  for(const p of waiPts){
    const q=S0(p);
    if(q[0]<mnx)mnx=q[0]; if(q[0]>mxx)mxx=q[0];
    if(q[1]<mny)mny=q[1]; if(q[1]>mxy)mxy=q[1];
  }
  const kk = Math.min((W-2*pad)/Math.max(1e-6,mxx-mnx),
                      (H-2*pad)/Math.max(1e-6,mxy-mny)) * 0.95 * cam.su;
  const ox = W/2 - kk*(mnx+mxx)/2, oy = H/2 - kk*(mny+mxy)/2;
  const S = p => { const q=S0(p); return [ox+q[0]*kk, oy+q[1]*kk, q[2]]; };

  // ── 全息地台：暗玻璃底盘 + 青霓虹网格 + 同心能量环 + 落脚光晕 ──
  const yw = k.yaw*Math.PI/180;
  const fd = [Math.sin(yw),0,Math.cos(yw)], fn = [Math.cos(yw),0,-Math.sin(yw)];
  const FL = 190;
  _duo(g, [[-FL,0,-FL],[FL,0,-FL],[FL,0,FL],[-FL,0,FL]].map(S), 'rgba(10,26,48,.60)', null, 0);
  _duo(g, [[-150,0,-150],[150,0,-150],[150,0,150],[-150,0,150]].map(S), 'rgba(17,45,78,.62)', null, 0);
  g.lineWidth=1;
  // 霓虹网格（越靠外越淡）
  for(let i=-3;i<=3;i++){
    g.strokeStyle='rgba(34,211,238,' + (0.26 - Math.abs(i)*0.045).toFixed(3) + ')';
    _xian(g, S([i*60,0,-FL]), S([i*60,0,FL]));
    _xian(g, S([-FL,0,i*60]), S([FL,0,i*60]));
  }
  // 同心能量环（全息投影台那道圆环刻度）
  for(const rr of [62,92,124,158]){
    const huan=[];
    for(let i=0;i<52;i++){
      const a=i/52*Math.PI*2;
      huan.push(_add(_mul(fd,Math.cos(a)*rr), _mul(fn,Math.sin(a)*rr)));
    }
    g.strokeStyle = 'rgba(34,211,238,' + (0.30 - rr*0.0014).toFixed(3) + ')';
    g.lineWidth = (rr === 92) ? 1.6 : 1;
    g.beginPath();
    huan.forEach((p,i)=>{ const q=S([p[0],0.6,p[2]]);
                          i? g.lineTo(q[0],q[1]) : g.moveTo(q[0],q[1]); });
    g.closePath(); g.stroke();
  }
  // 外圈 24 条方位刻度短筋
  for(let i=0;i<24;i++){
    const a=i/24*Math.PI*2;
    const p0=_add(_mul(fd,Math.cos(a)*146), _mul(fn,Math.sin(a)*146));
    const p1=_add(_mul(fd,Math.cos(a)*158), _mul(fn,Math.sin(a)*158));
    g.strokeStyle='rgba(34,211,238,.28)';
    _xian(g, S([p0[0],0.6,p0[2]]), S([p1[0],0.6,p1[2]]));
  }
  // 底座正下方的落脚光晕（径向由内到外四层，代替做不了的渐变）
  for(let R=4;R>=1;R--){
    const sh=[];
    for(let i=0;i<40;i++){
      const a=i/40*Math.PI*2;
      const rr=26+R*16;
      const p=_add(_mul(fd,Math.cos(a)*rr), _mul(fn,Math.sin(a)*rr));
      sh.push(S([p[0],0.9,p[2]]));
    }
    _duo(g, sh, 'rgba(34,211,238,'+(0.020+R*0.016).toFixed(3)+')', null, 0);
  }
  // 真实接触阴影：所有零件外缘点沿主光反方向投到地面，凸包铺两层（宽软影 + 贴地深影），
  // 阴影形状跟着臂姿态实时变，不再是一块固定椭圆
  const bao2d = (pts) => {
    const p = pts.slice().sort((a,b)=> a[0]-b[0] || a[1]-b[1]);
    const cf = (o,a,b) => (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0]);
    const lo=[], up=[];
    for(const q of p){
      while(lo.length>=2 && cf(lo[lo.length-2],lo[lo.length-1],q) <= 0) lo.pop();
      lo.push(q);
    }
    for(let i=p.length-1;i>=0;i--){
      const q=p[i];
      while(up.length>=2 && cf(up[up.length-2],up[up.length-1],q) <= 0) up.pop();
      up.push(q);
    }
    lo.pop(); up.pop();
    return lo.concat(up);
  };
  const yin = (kb, kj) => {
    const dd=[];
    for(const p of waiPts){
      const hh=Math.max(0,p[1]);
      const sx=Math.max(-182,Math.min(182,p[0]-hh*kb));
      const sz=Math.max(-182,Math.min(182,p[2]-hh*kj));
      dd.push([sx,sz]);
    }
    return bao2d(dd).map(q=>S([q[0],0.7,q[1]]));
  };
  _duo(g, yin(0.42,0.52), 'rgba(15,23,42,.10)', null, 0);
  _duo(g, yin(0.24,0.30), 'rgba(15,23,42,.08)', null, 0);

  // 本体：所有面按深度从远到近铺
  const mian=[];
  for(const pt of L){ const fs=_mian(pt,S); for(const f of fs) mian.push(f); }
  mian.sort((a,b)=>b.z-a.z);
  const ran = (xuanZhou>=0) ? ZHOU_SE[xuanZhou] : null;
  // 实体表面：逐面平光着色；越掠射的面描的青色边越亮 —— 黑铝件也看得出棱和面
  for(const f of mian){
    const gr = 1 - Math.max(0, _dot(f.nrm, e));              // 掠射程度
    _duo(g, f.pts, _se(f.nrm, f.cai, f.axis===xuanZhou ? ran : null, e),
         'rgba(34,211,238,' + (0.07 + 0.42*gr*gr).toFixed(3) + ')', 1);
  }

  // 选中轴的标记环 + 名字
  const bz = G.biao[xuanZhou] || G.biao[1];
  const ref2 = Math.abs(bz.ax[1])>0.9 ? [1,0,0] : [0,1,0];
  const c1=_nrm(_crs(bz.ax,ref2)), c2=_nrm(_crs(bz.ax,c1));
  // ── 科技感柔光晕:3 圈由内到外越来越淡的环,关节处"亮起来" ──
  for(let R=3;R>=1;R--){
    const huanR=[];
    for(let i=0;i<36;i++){
      const a=i/36*Math.PI*2;
      huanR.push(S(_add(bz.p, _add(_mul(c1,Math.cos(a)*(bz.r+R*5)),
                                    _mul(c2,Math.sin(a)*(bz.r+R*5))))));
    }
    g.beginPath();
    huanR.forEach((p,i)=> i? g.lineTo(p[0],p[1]) : g.moveTo(p[0],p[1]));
    g.closePath();
    g.strokeStyle='rgba(14,165,233,'+(0.10*R).toFixed(3)+')';
    g.lineWidth=R*2.5; g.stroke();
  }
  const huan=[];
  for(let i=0;i<30;i++){
    const a=i/30*Math.PI*2;
    huan.push(S(_add(bz.p, _add(_mul(c1,Math.cos(a)*bz.r), _mul(c2,Math.sin(a)*bz.r)))));
  }
  g.beginPath();
  huan.forEach((p,i)=> i? g.lineTo(p[0],p[1]) : g.moveTo(p[0],p[1]));
  g.closePath();
  g.strokeStyle='rgba(2,8,16,.88)'; g.lineWidth=5; g.stroke();
  g.strokeStyle=ran||'#22d3ee'; g.lineWidth=2.4; g.stroke();

  const lp = S(bz.p);
  const txt = '轴'+xuanZhou+' '+ST.zhou_ming[xuanZhou]+'  PWM '+pwm[xuanZhou];
  g.font='12px ui-monospace,Consolas,monospace';
  const tw = (g.measureText ? g.measureText(txt).width : txt.length*7);
  let lx=lp[0]+16, ly=lp[1]-14;
  lx=Math.max(8, Math.min(W-tw-20, lx));
  ly=Math.max(24, Math.min(H-12, ly));
  _duo(g, [[lx-6,ly-14],[lx+tw+6,ly-14],[lx+tw+6,ly+6],[lx-6,ly+6]],
       'rgba(4,12,24,.92)', ran||'#22d3ee', 1.2);
  g.fillStyle = ran || '#7ff0ff';
  g.fillText(txt, lx, ly);

  // ── 科技感:末端执行器(夹爪处)一颗发光状态灯 ──
  const T = G.jiaZhua;
  const led = S(_add(T,_mul(G.biao[5].ax,-50)));
  // 外圈柔光(4 圈圆环叠出来模拟径向渐变)
  for(let R=4;R>=1;R--){
    g.beginPath();
    g.arc(led[0], led[1], R*1.8, 0, Math.PI*2);
    g.fillStyle='rgba(14,165,233,'+(0.06+(4-R)*0.04).toFixed(3)+')';
    g.fill();
  }
  g.beginPath(); g.arc(led[0], led[1], 2.6, 0, Math.PI*2);
  g.fillStyle='#7dd3fc'; g.fill();

  // ── 全息读数：末端到地台的垂线（虚线）+ 地面准星，一眼看出末端悬在哪、多高 ──
  const tp = S(T), g0 = [T[0], 0.8, T[2]], gpRaw = S(g0);
  const gp = [gpRaw[0], Math.min(gpRaw[1], H - 6)];
  g.lineWidth = 1;
  for(let i=0;i<18;i+=2){
    const t0=i/18, t1=(i+1)/18;
    g.strokeStyle = 'rgba(34,211,238,' + (0.46 - 0.26*t0).toFixed(3) + ')';
    _xian(g, [tp[0]+(gp[0]-tp[0])*t0, tp[1]+(gp[1]-tp[1])*t0],
             [tp[0]+(gp[0]-tp[0])*t1, tp[1]+(gp[1]-tp[1])*t1]);
  }
  if(gpRaw[1] < H - 4){
    g.strokeStyle='rgba(34,211,238,.80)'; g.lineWidth=1.4;
    _xian(g, S(_add(g0,_mul(fd,-13))), S(_add(g0,_mul(fd,13))));
    _xian(g, S(_add(g0,_mul(fn,-13))), S(_add(g0,_mul(fn,13))));
    for(let R=3;R>=1;R--){
      const h2=[];
      for(let i=0;i<20;i++){
        const a=i/20*Math.PI*2;
        const p=_add(g0, _add(_mul(fd,Math.cos(a)*R*4.6), _mul(fn,Math.sin(a)*R*4.6)));
        h2.push(S(p));
      }
      g.beginPath();
      h2.forEach((p,i)=> i? g.lineTo(p[0],p[1]) : g.moveTo(p[0],p[1]));
      g.closePath();
      g.strokeStyle='rgba(34,211,238,'+(0.12*R).toFixed(3)+')'; g.lineWidth=1.4; g.stroke();
    }
  }

  // ── 科技感:HUD 坐标轴(画面右下角,X 红 / Y 绿 / Z 蓝)──
  const hudCx = W - 56, hudCy = H - 56, hudS = 22;
  g.lineCap = 'round';
  g.strokeStyle = '#ef4444'; g.lineWidth = 2;
  g.beginPath(); g.moveTo(hudCx, hudCy); g.lineTo(hudCx+hudS, hudCy); g.stroke();
  g.strokeStyle = '#22c55e'; g.lineWidth = 2;
  g.beginPath(); g.moveTo(hudCx, hudCy); g.lineTo(hudCx, hudCy-hudS); g.stroke();
  g.strokeStyle = '#3b82f6'; g.lineWidth = 2;
  g.beginPath(); g.moveTo(hudCx, hudCy);
  g.lineTo(hudCx-hudS*0.72, hudCy+hudS*0.72); g.stroke();
  // HUD 中心黑底 + 蓝边 + 中心点
  g.fillStyle = 'rgba(15,23,42,.78)';
  g.beginPath(); g.arc(hudCx, hudCy, 11, 0, Math.PI*2); g.fill();
  g.strokeStyle='rgba(96,165,250,.6)'; g.lineWidth=1;
  g.beginPath(); g.arc(hudCx, hudCy, 11, 0, Math.PI*2); g.stroke();
  g.fillStyle = '#1e293b';
  g.beginPath(); g.arc(hudCx, hudCy, 2.5, 0, Math.PI*2); g.fill();
  g.font = 'bold 11px ui-monospace,Consolas,monospace';
  g.fillStyle = '#ef4444'; g.fillText('X', hudCx+hudS+5, hudCy+4);
  g.fillStyle = '#22c55e'; g.fillText('Y', hudCx-4, hudCy-hudS-3);
  g.fillStyle = '#3b82f6'; g.fillText('Z', hudCx-hudS*0.72-13, hudCy+hudS*0.72+12);

  // 机械臂在画布上的实际占位（测试和自动取景都看这个，地面不计入）
  const kuang=[1e18,-1e18,1e18,-1e18];
  for(const p of waiPts){
    const q=S(p);
    if(q[0]<kuang[0])kuang[0]=q[0];
    if(q[0]>kuang[1])kuang[1]=q[0];
    if(q[1]<kuang[2])kuang[2]=q[1];
    if(q[1]>kuang[3])kuang[3]=q[1];
  }
  return {k:k, mian:mian.length, kuang:kuang};
}

// ===== 视角 =====
const SHI_JIAO = {'3d':[0.95,0.28], 'side':[1.5708,0.06], 'front':[0,0.10], 'top':[0,1.32]};
document.querySelectorAll('[data-v3]').forEach(b=>{
  b.onclick = ()=>{
    const a = SHI_JIAO[b.dataset.v3];
    cam.ya=a[0]; cam.pi=a[1]; cam.su=1;
    document.querySelectorAll('[data-v3]').forEach(x=>{ x.className = (x===b)?'on':''; });
    huaTu();
  };
});
  ['#armCv'].forEach(sel=>{
    const cv = $(sel); if(!cv) return;
    let d=false, lx=0, ly=0;
    cv.addEventListener('pointerdown', e=>{ d=true; lx=e.clientX; ly=e.clientY;
      cv.setPointerCapture(e.pointerId); });
    cv.addEventListener('pointerup', ()=>{ d=false; });
    cv.addEventListener('pointermove', e=>{
      if(!d) return;
      cam.ya = cam.ya - (e.clientX-lx)*0.008;
      cam.pi = Math.max(-1.45, Math.min(1.45, cam.pi + (e.clientY-ly)*0.008));
      lx=e.clientX; ly=e.clientY; huaTu();
    });
    cv.addEventListener('wheel', e=>{
      e.preventDefault();
      cam.su = Math.max(0.5, Math.min(2.4, cam.su * (e.deltaY>0?0.94:1.06)));
      huaTu();
    }, {passive:false});
  });

// ===== 画一遍（图 + 读数）=====
function huaTu(){
  const pwm = quZhen(zhenIdx).slice(0,6).map(z=>+z.pwm);
  const k = huaBi($('#armCv'), pwm, cam, xuanZhou).k;
  $('#kvX').textContent = k.mx.toFixed(1);
  $('#kvY').textContent = k.my.toFixed(1);
  $('#kvZ').textContent = k.mz.toFixed(1);
  $('#kvA0').textContent = k.yaw.toFixed(1);
  $('#kvA1').textContent = k.a1.toFixed(1);
  $('#kvA2').textContent = k.a2.toFixed(1);
  $('#kvA3').textContent = k.a3.toFixed(1);
  $('#kvGrip').textContent = ((pwm[5]-500)/2000*100).toFixed(0)+'%';
}
// /** 滑块两端的方向标签哪个"亮"，看当前值偏向哪边 **/
function huaDianLiang(){
  for(const i of ST.zhou_xian_shi_xu){
    const row = $('#axisBox').querySelector('.axis[data-zhou="'+i+'"]');
    if(!row) continue;
    const r = row.querySelector('input[type=range]');
    if(!r) continue;
    const v = +r.value, mid = (+r.min + +r.max)/2;
    const a = row.querySelector('.dl'), b = row.querySelector('.dr');
    if(a) a.className = 'dl' + (v < mid ? ' on' : '');
    if(b) b.className = 'dr' + (v > mid ? ' on' : '');
  }
}
// /** 单条轴下面那行小字：角度 + 当前脉宽 + 本动作范围 **/
function zhouWen(i, pwm){
  const fw = FANWEI[i] || [1500,1500];
  return pwm2jiao(pwm,i).toFixed(1)+'°　PWM '+pwm+'　·　本动作 '+fw[0]+'~'+fw[1];
}

// ===== 与后端说话 =====
async function api(lu, ti){
  const o = ti ? {method:'POST', headers:{'Content-Type':'application/json'},
                  body:JSON.stringify(ti)} : {};
  const r = await fetch(lu, o);
  const j = await r.json().catch(()=>({}));
  if(!r.ok) throw new Error(j.error || ('HTTP '+r.status));
  return j;
}
function toast(msg){
  const d=document.createElement('div');
  d.className='tip';
  d.textContent=msg;
  d.style.cssText='position:fixed;right:16px;bottom:16px;color:#c9f7ff;'+
    'background:linear-gradient(135deg,rgba(8,22,40,.97),rgba(4,10,22,.97));'+
    'border:1px solid rgba(34,211,238,.55);box-shadow:0 0 18px rgba(34,211,238,.35);'+
    'padding:8px 14px;border-radius:3px;font-size:13px;z-index:99;letter-spacing:.3px';
  document.body.appendChild(d); setTimeout(()=>d.remove(),2400);
}
function riZhi(s, cls){
  const el=$('#log'); const t=document.createElement('div');
  if(cls) t.className=cls; t.textContent=s; el.appendChild(t);
  if(el.childElementCount>1000) el.firstElementChild.remove();
  el.scrollTop=el.scrollHeight;
}
// /** 没连串口时也把"本来会发出去的报文"记下来，现场调试好核对 **/
function jiBenDi(txt){
  if(ST && ST.chuan_kou && ST.chuan_kou.yi_lian) return;
  riZhi('[本机] '+txt+'　（串口未连接，未真正发出）');
}

// ===== 刷新 =====
async function shuaXin(){
  ST = await api('/api/state');
  if(ST.dong_zuo.length && dzIdx >= ST.dong_zuo.length) dzIdx = 0;
  const zl = dangQianZhen();
  if(zl.length && zl.indexOf(zhenIdx) < 0) zhenIdx = zl[0];
  huaDongZuo(); huaPianCha(); huaZhenBiao(); huaZhou(); huaJiaoZhun(); huaKuaiJie();
  huaTu();
  $('#connbadge').textContent = ST.chuan_kou.yi_lian ?
      ('已连接 '+ST.chuan_kou.duan_kou) : '未连接';
  $('#connbadge').className = 'badge ' + (ST.chuan_kou.yi_lian?'on':'off');
  if($('#msgHint')) $('#msgHint').textContent = ST.chuan_kou.yi_lian ?
      '已连接，下面就是真实收发' : '未连接时只在本机记帐';
  huaDangQianPane();
  seqTianDongZuo();
}
function huaDongZuo(){
  const box=$('#dzList'); box.innerHTML='';
  ST.dong_zuo.forEach((d,i)=>{
    const e=document.createElement('div');
    e.className='dzitem'+(i===dzIdx?' on':'');
    e.innerHTML=`<span class="nm">${d.name||'未命名'}</span>
                 <span class="idx">G${String(d.start).padStart(4,'0')}·${d.count}帧</span>`;
    e.onclick=()=>{ dzIdx=i; const zl=dangQianZhen(); zhenIdx=zl[0]||0;
                    huaDongZuo(); huaZhenBiao(); huaZhou(); huaTu(); };
    box.appendChild(e);
  });
  if(!ST.dong_zuo.length) box.innerHTML='<p class="hint">点右上角 ＋新建。</p>';
  const d = ST.dong_zuo[dzIdx];
  $('#dzTitle').textContent = d ? d.name : '-';
  if($('#dzMeta')) $('#dzMeta').textContent = d ?
      ('G'+String(d.start).padStart(4,'0')+' ~ G'+String(d.start+d.count-1).padStart(4,'0')
       +' · '+d.count+' 帧') : '';
}
function huaPianCha(){
  const tb=$('#steerTable tbody'); tb.innerHTML='';
  ST.duo_ji.filter(s => s.id < ST.zhou_num).forEach(s=>{
    const tr=document.createElement('tr');
    tr.innerHTML=`<td>${s.id}</td>
      <td><input value="${s.title}" data-f="title" data-id="${s.id}"></td>
      <td><input type="number" value="${s.bias}" data-f="bias" data-id="${s.id}"></td>
      <td style="text-align:center"><input type="checkbox" ${s.enable?'checked':''}
          data-f="enable" data-id="${s.id}"></td>`;
    tb.appendChild(tr);
  });
}
// /** 当前动作的帧表：一帧一行，六个轴的脉宽 + 本帧变化 + 时间 **/
function huaZhenBiao(){
  const tb=$('#zhenTb'); tb.innerHTML='';
  const zl = dangQianZhen();
  zl.forEach((hao,i)=>{
    const z = quZhen(hao);
    const pwm = z.slice(0,6).map(c=>+c.pwm);
    const q = i>0 ? quZhen(zl[i-1]).slice(0,6).map(c=>+c.pwm) : null;
    const bian = [];
    if(q){
      for(let a=0;a<6;a++){
        const dv = pwm[a]-q[a];
        if(dv) bian.push('轴'+a+(dv>0?'+':'')+dv);
      }
    }
    const bt = (i===0) ? '起始帧' : (bian.length ? bian.join(' ') : '无变化');
    const t = Math.max.apply(null, z.slice(0,6).map(c=>+c.time||0));
    const tr=document.createElement('tr');
    if(hao===zhenIdx) tr.className='on';
    tr.dataset.zhen = hao;
    tr.innerHTML = '<td class="fh">帧'+(i+1)
        +'<small>G'+String(hao).padStart(4,'0')+'</small></td>'
      + ST.zhou_xian_shi_xu.map(a=>'<td>'+pwm[a]+'</td>').join('')
      + '<td class="bh">'+bt+'</td><td>'+t+' ms</td>';
    tr.onclick = ()=>{ zhenIdx=hao; huaZhenBiao(); huaZhou(); huaTu(); };
    tb.appendChild(tr);
  });
  if(!zl.length) tb.innerHTML='<tr><td colspan="9" class="bh">该动作没有帧。</td></tr>';
}
// /** 6 条方向滑块：顺序 夹爪 → 腕转 → 腕俯 → 小臂 → 大臂 → 底座 **/
function huaZhou(){
  const box=$('#axisBox'); box.innerHTML='';
  const zhou = quZhen(zhenIdx);
  const zl = dangQianZhen();
  FANWEI = {};
  for(const i of ST.zhou_xian_shi_xu){
    let lo=Infinity, hi=-Infinity;
    for(const hao of zl){
      const z = quZhen(hao)[i]; const v = z ? +z.pwm : 1500;
      lo = Math.min(lo, v); hi = Math.max(hi, v);
    }
    FANWEI[i] = (lo===Infinity) ? [1500,1500] : [lo,hi];
  }
  for(const i of ST.zhou_xian_shi_xu){
    const c = zhou[i] || {pwm:1500,time:1000};
    const d = ST.duo_ji[i] || {pmin:500,pmax:2500};
    let dir = (ST.zhou_fang_xiang[String(i)] || ['小','大']).slice();
    if((ST.jiao_zhun[i]||{}).sgn < 0) dir = [dir[1], dir[0]];
    const row=document.createElement('div');
    row.className='axis'+(i===xuanZhou?' on':'');
    row.dataset.zhou=i;
    row.innerHTML=`
      <div class="anm"><span class="dot" style="background:${ZHOU_SE[i]}"></span>
        <span>${ST.zhou_ming[i]}<br><small>轴 ${i}</small></span></div>
      <div class="dir">
        <span class="dl">${dir[0]}</span>
        <input type="range" min="${d.pmin}" max="${d.pmax}" value="${c.pwm}" data-zhou="${i}">
        <span class="dr">${dir[1]}</span>
      </div>
      <input type="number" min="0" max="2500" value="${c.pwm}" data-zhou="${i}" data-num="1">
      <span class="jd" id="jt${i}">${zhouWen(i, +c.pwm)}</span>`;
    row.querySelector('.anm').onclick = ()=>{ xuanZhou=i; huaZhou(); huaTu(); };
    box.appendChild(row);
  }
  huaDianLiang();
}
// /** 6 个抓放快捷键：点一下 = 找到同名动作 → 下装并执行 **/
function huaKuaiJie(){
  const box=$('#quickBox'); box.innerHTML='';
  (ST.kuai_jie||[]).forEach(hang=>hang.forEach(([ming,cmd])=>{
    const b=document.createElement('button');
    b.textContent=ming;
    b.onclick=async ()=>{
      const dai = _renWuKaiShi();
      try{
        const gap = +($('#gap') ? $('#gap').value : 0.25);
        const r = await api('/api/run_named', {name:ming, gap:gap});
        if(dai !== _renWuDai) return;
        if(r && r.ok) toast(ming+'：'+xiaZaiWenAn(r)+'，已下发执行');
        else toast(ming+'：未执行，'+((r&&r.error)||xiaZaiWenAn(r)));
      }catch(e){ toast(e.message); }
    };
    box.appendChild(b);
  }));
}
function huaJiaoZhun(){
  const box=$('#calibBox'); box.innerHTML='';
  for(let i=0;i<ST.zhou_num;i++){
    const k = ST.jiao_zhun[i];
    const row=document.createElement('div');
    row.className='cb';
    row.innerHTML=`<span class="dot" style="background:${ZHOU_SE[i]};display:inline-block;
        width:10px;height:10px;border-radius:50%"></span>
      <span>轴 ${i}</span>
      <span><input type="number" value="${k.mid}" step="1" data-c="mid" data-i="${i}"
            style="width:58px"> / <input type="number" value="${k.span}" step="1"
            data-c="span" data-i="${i}" style="width:52px"></span>
      <span style="text-align:center"><input type="checkbox" data-c="sgn" data-i="${i}"
            ${k.sgn<0?'checked':''}></span>`;
    box.appendChild(row);
  }
}

// ===== 交互：滑块 / 数字框 =====
function quZhenFen(i){
  return +($('#axisBox').querySelector('input[type=number][data-zhou="'+i+'"]').value);
}
// /** 实时下发单轴（带防抖），勾了"实时下发"才发 **/
let _shiChuan = {};
function shiChuan(i, pwm, t){
  if($('#chkLive') && !$('#chkLive').checked) return;
  clearTimeout(_shiChuan[i]);
  const dai = _renWuDai;
  _shiChuan[i] = setTimeout(()=>{
    if(!$('#chkLive').checked) return;
    if(dai !== _renWuDai) return;     // 已经点过停止：这个迟到的实时下发作废
    const tx = '#%03dP%04dT%04d!'.replace('%03d', String(i).padStart(3,'0'))
      .replace('%04d', String(pwm).padStart(4,'0'))
      .replace('%04d', String(t||300).padStart(4,'0'));
    jiBenDi(tx);
    api('/api/servo', {id:i, pwm:+pwm, time:+(t||300)}).catch(()=>{});
  }, 110);
}
$('#chkLive').onchange = ()=>{ if(!$('#chkLive').checked) _quXiaoShiChuan(); };
function dongZhou(i, v){
  const row = $('#axisBox').querySelector('.axis[data-zhou="'+i+'"]');
  if(!row) return;
  const rg = row.querySelector('input[type=range]');
  const nm = row.querySelector('input[data-num]');
  if(rg) rg.value = v;
  if(nm) nm.value = v;
  const jt = $('#jt'+i);
  if(jt) jt.textContent = zhouWen(i, v);
  xuanZhou = i;
  huaDianLiang(); huaTu();
  shiChuan(i, v, (quZhen(zhenIdx)[i]||{time:300}).time);
}
document.addEventListener('input', async e=>{
  const t=e.target;
  if(t.dataset && t.dataset.id!==undefined && t.dataset.f && t.closest('#steerTable')){
    const v = t.type==='checkbox' ? t.checked : (t.dataset.f==='title'? t.value : +t.value);
    await api('/api/steer', {id:+t.dataset.id, field:t.dataset.f, value:v});
    return;
  }
  if(t.dataset && t.dataset.zhou!==undefined && t.closest('#axisBox')){
    dongZhou(+t.dataset.zhou, +t.value);
    return;
  }
});
document.addEventListener('change', async e=>{
  const t=e.target;
  if(t.dataset && t.dataset.zhou!==undefined && t.closest('#axisBox')){ await cunZhen(); return; }
  if(t.dataset && t.dataset.c && t.closest('#calibBox')){
    const i=+t.dataset.i, c=t.dataset.c, row=t.closest('.cb');
    const mid = +row.querySelector('[data-c=mid]').value;
    const span= +row.querySelector('[data-c=span]').value;
    const sgn = row.querySelector('[data-c=sgn]').checked ? -1 : 1;
    ST.jiao_zhun[i] = {mid:mid, span:span, sgn:sgn};
    await api('/api/calib', {jiao_zhun:ST.jiao_zhun});
    huaZhou(); huaTu(); toast('校准已生效');
    return;
  }
});
// /** 把当前帧的 6 轴写回内存/文件 **/
async function cunZhen(){
  const z = quZhen(zhenIdx);
  const out = z.map((c,i)=>({...c}));
  for(let i=0;i<6;i++) out[i].pwm = quZhenFen(i);
  try{ await api('/api/frame', {index:zhenIdx, slots:out});
       const zz = ST.zhen.find(x=>x.index===zhenIdx);
       if(zz) zz.zhou = out; huaZhenBiao(); huaTu(); }
  catch(e){ toast(e.message); }
}
// ===== 键盘：↑↓ 微调选中轴、←→ 换轴（现场调试最顺手）=====
document.addEventListener('keydown', e=>{
  const tg = e.target.tagName;
  if(tg==='INPUT' || tg==='SELECT' || tg==='TEXTAREA') return;
  if(!ST) return;
  const xu = ST.zhou_xian_shi_xu;
  let k = xu.indexOf(xuanZhou);
  if(e.key==='ArrowLeft'){  xuanZhou = xu[(k+1)%xu.length]; huaZhou(); huaTu(); e.preventDefault(); return; }
  if(e.key==='ArrowRight'){ xuanZhou = xu[(k+xu.length-1)%xu.length]; huaZhou(); huaTu(); e.preventDefault(); return; }
  if(e.key==='ArrowUp' || e.key==='ArrowDown'){
    const d = e.shiftKey ? 50 : 10;
    const c = quZhen(zhenIdx)[xuanZhou] || {pwm:1500,time:300};
    const dj = (ST.duo_ji[xuanZhou]||{pmin:500,pmax:2500});
    let v = +c.pwm + (e.key==='ArrowUp' ? d : -d);
    v = Math.max(dj.pmin, Math.min(dj.pmax, v));
    dongZhou(xuanZhou, v);
    e.preventDefault();
  }
});

// ===== 统一软件停止：本地任务代号 + 服务端停止代号 + 清掉还没触发的定时器 =====
let _renWuDai = 0;
function _renWuKaiShi(){ _quXiaoShiChuan(); return ++_renWuDai; }
function _quXiaoShiChuan(){
  for(const k in _shiChuan){ if(_shiChuan[k]){ clearTimeout(_shiChuan[k]); _shiChuan[k]=0; } }
}
async function _dengRenWu(ms, dai){
  const jie = Date.now() + Math.max(0, ms);
  while(Date.now() < jie){
    if(dai !== _renWuDai) return false;
    await new Promise(r=>setTimeout(r, Math.min(50, Math.max(0, jie-Date.now()))));
  }
  return dai === _renWuDai;
}
function zhenShiChang(cao){
  return Math.max(...cao.map(c=>{
    const t = Number(c.time ?? 500);
    return t < 500 ? t + 300 : t;
  }));
}
async function tingZhiYunDong(){
  _renWuDai++;
  _quXiaoShiChuan();
  try{
    const r = await api('/api/play_stop', {});
    if(r && r.confirmed) return {ok:true, msg:'控制器已确认软件停止，舵机仍有电'};
    return {ok:false, msg:(r&&r.error)||'未确认软件停止，必要时立即断开舵机电源'};
  }catch(e){ return {ok:false, msg:'软件停止发送失败：'+e.message}; }
}

// ===== "一键从头演一遍" =====
let _playBusy = false;
async function yanYiBian(){
  if(_playBusy) return;
  const zl = dangQianZhen();
  if(!zl.length){ toast('这个动作没有帧'); return; }
  _playBusy = true;
  const dai = _renWuKaiShi();
  const btn = $('#btnPlayAction');
  btn.textContent = '■ 演一遍中…'; btn.className = 'pri on';
  let tongBu = $('#chkSync').checked && ST.chuan_kou.yi_lian;
  try{
    for(let n=0; n<zl.length; n++){
      if(dai !== _renWuDai) break;
      const hao = zl[n];
      zhenIdx = hao;
      huaZhenBiao(); huaZhou(); huaTu();
      const zhou = quZhen(hao).slice(0,6);
      tongBu = tongBu && $('#chkSync').checked;
      if(tongBu){
        try{ await api('/api/play', {slots:zhou}); }catch(e){ toast(e.message); break; }
      }else if(!ST.chuan_kou.yi_lian){
        jiBenDi('{'+zhou.map(c=>'#'+String(c.id).padStart(3,'0')+'P'
          +String(+c.pwm).padStart(4,'0')+'T'+String(+c.time).padStart(4,'0')+'!').join('')+'}');
      }
      if(dai !== _renWuDai) break;
      if(!await _dengRenWu(zhenShiChang(zhou), dai)) break;
    }
  }finally{
    _playBusy = false;
    btn.textContent = '▶ 演一遍'; btn.className = 'pri';
  }
}
$('#btnPlayAction').onclick = yanYiBian;
$('#btnStopPlay').onclick = async ()=>{ const r = await tingZhiYunDong(); toast(r.msg); };

// ===== 下装并执行：把当前动作的所有帧写进机械臂 Flash，再立刻跑一遍 =====
$('#btnRunAction').onclick = async ()=>{
  const d = ST.dong_zuo[dzIdx];
  if(!d){ toast('没有选中的动作'); return; }
  _renWuKaiShi();
  const btn = $('#btnRunAction');
  const jiu = btn.textContent;
  btn.disabled = true; btn.textContent = '下装中…';
  try{
    const gap = +($('#gap') ? $('#gap').value : 0.25);
    const r = await api('/api/run_action', {index:dzIdx, times:1, gap:gap});
    if(r && r.ok){
      const q = String(r.range[0]).padStart(4,'0');
      const z = String(r.range[1]).padStart(4,'0');
      toast('「'+d.name+'」G'+q+'~G'+z+'：'+xiaZaiWenAn(r)+'，已下发执行指令');
    }else{
      toast('「'+d.name+'」未执行：'+xiaZaiWenAn(r));
    }
  }catch(e){ toast('下装失败：'+e.message); }
  finally{ btn.disabled = false; btn.textContent = jiu; }
};

// ===== 帧操作 =====
$('#btnAddFrame').onclick = async ()=>{
  const zl = dangQianZhen();
  const at = zl.length ? (zl.indexOf(zhenIdx) + 1) : 0;
  const r = await api('/api/frame/add', {at: ST.dong_zuo[dzIdx].start + at});
  await shuaXin(); zhenIdx = r.index; huaZhenBiao(); huaZhou(); huaTu();
};
$('#btnDupFrame').onclick = async ()=>{
  const r = await api('/api/frame/add', {at: zhenIdx+1, copy_from: zhenIdx});
  await shuaXin(); zhenIdx = r.index; huaZhenBiao(); huaZhou(); huaTu(); toast('已复制帧');
};
$('#btnDelFrame').onclick = async ()=>{
  if(!confirm('删除帧 G'+String(zhenIdx).padStart(4,'0')+' ？')) return;
  const r = await api('/api/frame/del', {index:zhenIdx});
  if(!r.ok){ toast('至少要留一帧'); return; }
  await shuaXin(); toast('已删除');
};
$('#btnSplit').onclick = async ()=>{
  const r = await api('/api/frame/split', {index:zhenIdx});
  if(!r.made){ toast('本帧与上一帧相比只有 1 个轴变化，无需拆分'); return; }
  await shuaXin(); toast('已拆成 '+r.made+' 个单轴帧');
};
$('#btnMid').onclick = async ()=>{
  const out = quZhen(zhenIdx).map(z=>({...z}));
  for(let i=0;i<6;i++) out[i].pwm = 1500;
  await api('/api/frame', {index:zhenIdx, slots:out});
  const z=ST.zhen.find(x=>x.index===zhenIdx); if(z) z.zhou=out;
  huaZhenBiao(); huaZhou(); huaTu();
};
$('#btnPlay').onclick = async ()=>{
  _renWuKaiShi();
  const zhou = quZhen(zhenIdx).slice(0,6);
  try{
    if(!(ST.chuan_kou && ST.chuan_kou.yi_lian)){
      jiBenDi('{'+zhou.map(c=>'#'+String(c.id).padStart(3,'0')+'P'
        +String(+c.pwm).padStart(4,'0')+'T'+String(+c.time).padStart(4,'0')+'!').join('')+'}');
    }
    await api('/api/play', {slots:zhou});
    toast('已下发本帧（只前 6 轴）');
  }catch(e){ toast(e.message); }
};
$('#btnPlayAxis').onclick = async ()=>{
  _renWuKaiShi();
  const c = quZhen(zhenIdx)[xuanZhou] || {pwm:1500,time:500};
  try{ await api('/api/servo', {id:xuanZhou, pwm:+c.pwm, time:+(c.time||500)});
       toast('已单独下发 轴'+xuanZhou+'（PWM '+c.pwm+'）'); }
  catch(e){ toast(e.message); }
};
$('#btnHome').onclick = ()=>{ _renWuKaiShi(); return api('/api/home',{})
  .then(()=>toast('已发全体回中位')).catch(e=>toast(e.message)); };
$('#btnStop').onclick = async ()=>{ const r = await tingZhiYunDong(); toast(r.msg); };

// ===== 保存 / 载入 =====
$('#btnSave').onclick = async ()=>{
  try{
    await cunZhen();
    const r1 = await api('/api/config/save', {});
    const r2 = await api('/api/actions/save', {});
    toast('已保存：'+r1.path.split(/[\\/]/).pop()+' / '+r2.path.split(/[\\/]/).pop());
    await shuaXin();
  }catch(e){ toast('保存失败：'+e.message); }
};
$('#btnReload').onclick = async ()=>{ await shuaXin(); toast('已重新载入文件'); };
$('#btnCalibSave').onclick = ()=>api('/api/calib',{jiao_zhun:ST.jiao_zhun})
  .then(()=>toast('校准已保存')).catch(e=>toast(e.message));
$('#btnCalibReset').onclick = async ()=>{
  ST.jiao_zhun = [0,1,2,3,4,5].map(()=>({mid:1500, span:270, sgn:1}));
  await api('/api/calib',{jiao_zhun:ST.jiao_zhun});
  huaJiaoZhun(); huaZhou(); huaTu(); toast('已恢复默认');
};
$('#btnAddDz').onclick = async ()=>{
  const ming = prompt('新动作名（例：夹取姿态）');
  if(!ming) return;
  try{
    // 新动作接在最后一帧之后：先插一帧中位，再把动作表整体递上去
    const dz = ST.dong_zuo.map(d=>({name:d.name, start:d.start, count:d.count}));
    const at = ST.zhen.length;
    dz.push({name:ming, start:at, count:1});
    await api('/api/frame/add', {at:at});
    await api('/api/actions', {dong_zuo:dz});
    await shuaXin(); dzIdx = ST.dong_zuo.length-1;
    huaDongZuo(); huaZhenBiao(); huaZhou(); huaTu();
    toast('已新建动作「'+ming+'」（记得点右上角保存到文件）');
  }catch(e){ toast(e.message); }
};

// ===== 串口 =====
async function jiaZaiDuanKou(){
  const r = await api('/api/serial/ports');
  const sel = $('#port'); sel.innerHTML='';
  if(!r.you_py_serial){ sel.innerHTML='<option>（未安装 pyserial）</option>'; return; }
  r.ports.forEach(p=>{
    const o=document.createElement('option');
    o.value=p.device; o.textContent = p.device + (p.desc? ' · '+p.desc : '');
    sel.appendChild(o);
  });
  if(!r.ports.length) sel.innerHTML='<option>（没找到串口）</option>';
}
$('#btnRefresh').onclick = jiaZaiDuanKou;
$('#btnConnect').onclick = async ()=>{
  if(!confirm('打开串口可能复位主控，并执行保存的开机动作。请先隔离舵机动力，确认周围安全后再连接。')) return;
  _renWuKaiShi(); $('#chkLive').checked=false; $('#chkSync').checked=false;
  try{ await api('/api/serial/connect', {port:$('#port').value, baud:+$('#baud').value});
       await shuaXin(); toast('已连接'); }
  catch(e){ toast(e.message); }
};
$('#btnDisconnect').onclick = async ()=>{
  _renWuKaiShi();
  try{ await api('/api/serial/disconnect',{}); await shuaXin(); }
  catch(e){ toast(e.message); }
};
$('#btnSend').onclick = faZhiLing;
$('#cmd').addEventListener('keydown', e=>{ if(e.key==='Enter') faZhiLing(); });
async function faZhiLing(){
  const v=$('#cmd').value.trim(); if(!v) return;
  _renWuKaiShi();
  if(['$DST!','$RESET!','$VSTOP!'].includes(v)){
    const r = await tingZhiYunDong(); toast(r.msg); return;
  }
  try{ jiBenDi(v); await api('/api/send', {text:v}); $('#cmd').value=''; }
  catch(e){ toast(e.message); }
}
$('#btnClear').onclick = ()=>{ $('#log').innerHTML=''; };
$('#btnDownload').onclick = ()=>xiaZai(null, $('#btnDownload'));
$('#btnDownloadDz').onclick = ()=>xiaZai(dangQianZhen(), $('#btnDownloadDz'));
$('#btnUpload').onclick = async ()=>{
  try{
    const r = await api('/api/upload',{start:0,end:64});
    const g = r.groups || {};
    const ks = Object.keys(g).sort((a,b)=>a-b);
    if(!ks.length){ alert('已收到所有槽位的回复，G0000～G0064 都为空。'); return; }
    let s = '从下位机读回 '+ks.length+' 组：\n\n';
    for(const k of ks) s += 'G'+String(k).padStart(4,'0')+'  '+g[k]+'\n';
    alert(s);
  }catch(e){ alert('读回失败：'+e.message); }
};
// /** 下装结果统一文案：把"固件到底有没有应答"讲清楚。
//     以前只写"已下装 N 帧"，固件其实没收到也照样显示成功 —— 用户只能看到"实物没反应"。 **/
function xiaZaiWenAn(r){
  r = r || {};
  const zong = (r.expected !== undefined) ? r.expected : (r.sent || 0);
  let s = (r.ok ? '下装成功：固件确认 ' : '下装未完成：固件确认 ')
        + (r.acked || 0) + '/' + zong + ' 帧';
  if(r.sent !== undefined) s += '（已发 '+r.sent+'）';
  if(r.stopped) s += '，已请求停止';
  if(r.error) s += '；' + r.error;
  return s;
}
async function xiaZai(zl, btn){
  _renWuKaiShi();
  const jiu = btn ? btn.textContent : '';
  if(btn){ btn.disabled = true; btn.textContent = '下装中…'; }
  try{
    const r = await api('/api/download', {frames:zl,
      gap:+($('#gap')?$('#gap').value:0.3)});
    toast(xiaZaiWenAn(r));
  }catch(e){ toast(e.message); }
  finally{ if(btn){ btn.disabled = false; btn.textContent = jiu; } }
}
document.querySelectorAll('[data-v]').forEach(b=>{
  b.onclick = async ()=>{
    if(b.dataset.v==='$VSTOP!'){ const r=await tingZhiYunDong(); toast(r.msg); return; }
    _renWuKaiShi();
    try{ await api('/api/vision', {cmd:b.dataset.v}); }catch(e){ toast(e.message); }
  };
});

// ===========================================================================
// /** 顶部 Tab
//  **/
// ===========================================================================
function huaDangQianPane(){
  const b = document.querySelector('#tabBar button.on');
  const tp = b ? b.dataset.tp : 'caokong';
  if(tp==='dongzuo') huaDzTabCfg();
  else if(tp==='peizhi'){ huaSteerCfg(); huaGlobalDgt(); }
  else if(tp==='kuozhan') huaKuoZhan();
  else if(tp==='zongxian') huaBus();
  else if(tp==='gongju') huaGongJu();
}
document.querySelectorAll('#tabBar button').forEach(b=>{
  b.onclick = ()=>{
    document.querySelectorAll('#tabBar button').forEach(x=>x.className=(x===b)?'on':'');
    document.querySelectorAll('.tabpane').forEach(p=>p.className='tabpane');
    const p = document.getElementById('tp-'+b.dataset.tp);
    if(p) p.className='tabpane on';
    huaDangQianPane();
    if(b.dataset.tp==='caokong') huaTu();
  };
});

// ===========================================================================
// /** 通用配置段读写（[CYn] [LDn] [btn_config] [ZVoice_config] [ps2_config] [ir_config] [global] [DGTn]）
//  **/
// ===========================================================================
function duanGet(duan, jian){
  const m = ST.ini[duan] || [];
  for(const p of m) if(p[0]===jian) return p[1];
  return '';
}
function duanSet(duan, jian, val){
  const m = ST.ini[duan] || (ST.ini[duan] = []);
  for(const p of m) if(p[0]===jian){ p[1]=String(val); return; }
  m.push([jian, String(val)]);
}
let _duanDai = {};
function duanCunYanChi(duan){
  clearTimeout(_duanDai[duan]);
  _duanDai[duan] = setTimeout(async ()=>{
    try{ await api('/api/ini/set', {duan:duan, pairs: ST.ini[duan]||[]}); }
    catch(e){ toast('保存 '+duan+' 失败：'+e.message); }
  }, 500);
}
// /** 建一个两列表格：左列键名，右列输入框；输入框带 data-duan / data-jian **/
function taoHang(biao){
  return '<tr>' + biao.map(c=>'<td>'+(c.k||'')+'</td>').join('') + '</tr>';
}

// ===========================================================================
// /** 动作组页
//  **/
// ===========================================================================
function huaDzTabCfg(){
  if(!ST) return;
  const tb = document.querySelector('#dzTabCfg tbody');
  if(!tb) return;
  tb.innerHTML = '';
  ST.dong_zuo.forEach((d,i)=>{
    const q = String(d.start).padStart(4,'0');
    const z = String(d.start+d.count-1).padStart(4,'0');
    const tr = document.createElement('tr');
    tr.innerHTML =
      '<td>'+(i+1)+'</td>'+
      '<td><input value="'+(d.name||'').replace(/"/g,'&quot;')+'" data-dzn="'+i+'"></td>'+
      '<td class="mono">G'+q+'</td>'+
      '<td>'+d.count+'</td>'+
      '<td><button data-dza="jump" data-i="'+i+'" style="padding:2px 6px">定位</button> '+
      '<button data-dza="up" data-i="'+i+'" style="padding:2px 6px">↑</button> '+
      '<button data-dza="down" data-i="'+i+'" style="padding:2px 6px">↓</button></td>';
    tr.dataset.gz = 'G'+q+'~G'+z;
    tb.appendChild(tr);
  });
  const el = $('#dzCount');
  if(el) el.textContent = ST.dong_zuo.length+' 个动作 · 共 '+ST.zhen.length+' 帧';
}
document.addEventListener('input', e=>{
  const t = e.target;
  if(t.dataset && t.dataset.dzn!==undefined){ duanCunYanChi('__dzname__'); }
});
document.addEventListener('change', async e=>{
  const t = e.target;
  if(t.dataset && t.dataset.dzn!==undefined){
    try{ await api('/api/dz/rename', {index:+t.dataset.dzn, name:t.value});
         ST.dong_zuo[+t.dataset.dzn].name = t.value; huaDongZuo(); huaDzTabCfg(); }
    catch(err){ toast(err.message); }
  }
});
document.addEventListener('click', async e=>{
  const t = e.target;
  if(!t.dataset || t.dataset.dza===undefined) return;
  const i = +t.dataset.i, a = t.dataset.dza;
  try{
    if(a==='jump'){ dzIdx=i; const zl=dangQianZhen(); zhenIdx=zl[0]||0;
                    huaDongZuo(); huaZhenBiao(); huaZhou(); huaTu();
                    document.querySelector('#tabBar button[data-tp=caokong]').click();
                    return; }
    if(a==='up')   await api('/api/dz/move', {index:i, dir:-1});
    if(a==='down') await api('/api/dz/move', {index:i, dir:1});
    await shuaXin();
  }catch(err){ toast(err.message); }
});

// ===========================================================================
// /** 配置页：舵机表 + global + DGT 槽位
//  **/
// ===========================================================================
function huaSteerCfg(){
  if(!ST) return;
  const tb = document.querySelector('#steerCfgTab tbody');
  if(!tb) return;
  tb.innerHTML = '';
  ST.duo_ji.forEach(s=>{
    const tr = document.createElement('tr');
    const ip = (f,v,ty)=>'<input type="'+(ty||'text')+'" value="'+v+'" data-sid="'+s.id+'" data-sf="'+f+'">';
    tr.innerHTML =
      '<td>'+s.id+'</td>'+
      '<td>'+ip('id', s.dj_id, 'number')+'</td>'+
      '<td>'+ip('title', (s.title||'').replace(/"/g,'&quot;'))+'</td>'+
      '<td>'+ip('x', s.x, 'number')+'</td>'+
      '<td>'+ip('y', s.y, 'number')+'</td>'+
      '<td>'+ip('bias', s.bias, 'number')+'</td>'+
      '<td>'+ip('pmin', s.pmin, 'number')+'</td>'+
      '<td>'+ip('pmax', s.pmax, 'number')+'</td>'+
      '<td>'+ip('labLeft', (s.labLeft||'小').replace(/"/g,'&quot;'))+'</td>'+
      '<td>'+ip('labRight', (s.labRight||'大').replace(/"/g,'&quot;'))+'</td>'+
      '<td style="text-align:center"><input type="checkbox" '+(s.enable?'checked':'')+
        ' data-sid="'+s.id+'" data-sf="enable"></td>'+
      '<td><button data-sid="'+s.id+'" class="busjump" style="padding:2px 6px">总线</button></td>';
    tb.appendChild(tr);
  });
}
document.addEventListener('change', async e=>{
  const t = e.target;
  if(!t.dataset || t.dataset.sf===undefined) return;
  const v = t.type==='checkbox' ? t.checked : (t.dataset.sf==='title'||t.dataset.sf==='labLeft'
            || t.dataset.sf==='labRight' ? t.value : +t.value);
  try{
    await api('/api/steer', {id:+t.dataset.sid, field:t.dataset.sf, value:v});
    const s = ST.duo_ji.find(x=>x.id===+t.dataset.sid);
    if(s) s[t.dataset.sf] = v;
    huaZhou(); huaTu();
  }catch(err){ toast(err.message); }
});
document.addEventListener('click', e=>{
  const t = e.target;
  if(t.classList && t.classList.contains('busjump')){
    const el = $('#busId'); if(el) el.value = t.dataset.sid;
    document.querySelector('#tabBar button[data-tp=zongxian]').click();
  }
});

function huaGlobalDgt(){
  if(!ST) return;
  const gb = $('#globalBox');
  if(gb){
    const jian = [['zide_version','Zide 版本'],['timeDownload','下载超时(ms)'],['bg_index','背景索引']];
    gb.innerHTML = jian.map(([k,m])=>{
      const v = (duanGet('global', k)||'').replace(/"/g,'&quot;');
      return '<div class="r"><label>'+m+'</label>'+
             '<input value="'+v+'" data-duan="global" data-jian="'+k+'"></div>';
    }).join('');
  }
  const tb = document.querySelector('#dgtTab tbody');
  if(!tb) return;
  tb.innerHTML = '';
  for(let i=0;i<16;i++){
    const d = 'DGT'+i;
    if(!ST.ini[d] && !(ST.duan_ming||[]).includes(d)) continue;
    const tr = document.createElement('tr');
    const ip = (k)=>'<input value="'+(duanGet(d,k)||'').replace(/"/g,'&quot;')+
      '" data-duan="'+d+'" data-jian="'+k+'">';
    tr.innerHTML = '<td>'+i+'</td><td>'+ip('dgtName')+'</td><td>'+ip('dgtStart')+
      '</td><td>'+ip('dgtEnd')+'</td><td>'+ip('dgtTime')+'</td>'+
      '<td><button data-dgt="run" data-i="'+i+'" style="padding:2px 6px">执行</button> '+
      '<button data-dgt="pre" data-i="'+i+'" style="padding:2px 6px">开机</button></td>';
    tb.appendChild(tr);
  }
}
document.addEventListener('input', e=>{
  const t = e.target;
  if(!t.dataset || t.dataset.jian===undefined) return;
  duanSet(t.dataset.duan, t.dataset.jian, t.value);
  duanCunYanChi(t.dataset.duan);
});
document.addEventListener('click', async e=>{
  const t = e.target;
  if(!t.dataset || t.dataset.dgt===undefined) return;
  const d = 'DGT'+t.dataset.i;
  const qi = +(duanGet(d,'dgtStart')||0), zhi = +(duanGet(d,'dgtEnd')||qi);
  const shi = +(duanGet(d,'dgtTime')||0);
  try{
    if(t.dataset.dgt==='run'){
      await api('/api/dz/run_here', {start:qi, end:zhi, times:1});
      toast('已执行 '+d+'：G'+qi+'~G'+zhi);
    }else{
      const txt = '$DGT:'+qi+'-'+zhi+','+Math.max(1, Math.round(shi/1000))+'!';
      const r = await api('/api/dz/pre_cmd', {text:'<'+txt+'>'});
      if(r && r.ok) toast('已设为开机动作：'+txt);
      else toast('设置开机动作失败：'+((r&&r.error)||'固件未确认'));
    }
  }catch(err){ toast(err.message); }
});

// ===========================================================================
// /** 扩展页：[CYn] [LDn] [btn_config] [ZVoice_config] [ps2_config] [ir_config]
//  **/
// ===========================================================================
function _inp(duan, jian, v, ty){
  return '<input type="'+(ty||'text')+'" value="'+String(v==null?'':v).replace(/"/g,'&quot;')+
         '" data-duan="'+duan+'" data-jian="'+jian+'">';
}
function _faBtn(cmd){
  return '<button data-fa="'+String(cmd).replace(/"/g,'&quot;')+'" style="padding:2px 6px">发</button>';
}
function huaKuoZhan(){
  if(!ST) return;
  // ---- [CY0..15] 常用指令 ----
  let h = '<table class="cfg"><thead><tr><th style="width:34px">#</th><th>名称</th>'+
          '<th>命令</th><th style="width:40px"></th></tr></thead><tbody>';
  for(let i=0;i<16;i++){
    const d='CY'+i; if(!ST.ini[d]) continue;
    const c = duanGet(d,'cyCmd');
    h += '<tr><td>'+i+'</td><td>'+_inp(d,'cyName',duanGet(d,'cyName'))+'</td>'+
         '<td>'+_inp(d,'cyCmd',c)+'</td><td>'+_faBtn(c)+'</td></tr>';
  }
  h += '</tbody></table>';
  const cy = $('#cyBox'); if(cy) cy.innerHTML = h;

  // ---- [LD0..63] 联动 ----
  h = '<table class="cfg"><thead><tr><th style="width:34px">#</th><th>名称</th>'+
      '<th>命令</th><th style="width:40px"></th></tr></thead><tbody>';
  for(let i=0;i<64;i++){
    const d='LD'+i; if(!ST.ini[d]) continue;
    const c = duanGet(d,'ldCmd');
    h += '<tr><td>'+i+'</td><td>'+_inp(d,'ldName',duanGet(d,'ldName'))+'</td>'+
         '<td>'+_inp(d,'ldCmd',c)+'</td><td>'+_faBtn(c)+'</td></tr>';
  }
  h += '</tbody></table>';
  const ld = $('#ldBox'); if(ld) ld.innerHTML = h;

  // ---- [btn_config] 3 个按钮 + 24 路 IO ----
  h = '<table class="cfg"><tbody>';
  for(let i=1;i<=3;i++){
    h += '<tr><td style="width:64px">按钮'+i+'</td><td>'+
         _inp('btn_config','btn_func'+i,duanGet('btn_config','btn_func'+i))+'</td><td>'+
         _inp('btn_config','btn_cmd'+i,duanGet('btn_config','btn_cmd'+i))+'</td><td style="width:40px">'+
         _faBtn(duanGet('btn_config','btn_cmd'+i))+'</td></tr>';
  }
  for(let i=1;i<=24;i++){
    const out = (duanGet('btn_config','ioKey_output'+i)==='true') ? 'selected' : '';
    h += '<tr><td>IO'+i+'</td><td><select data-duan="btn_config" data-jian="ioKey_output'+i+
         '"><option value="false">输入</option><option value="true" '+out+'>输出</option></select></td>'+
         '<td>'+_inp('btn_config','ioKey_input_rise'+i,duanGet('btn_config','ioKey_input_rise'+i))+'</td>'+
         '<td>'+_inp('btn_config','ioKey_inputfall'+i,duanGet('btn_config','ioKey_inputfall'+i))+'</td></tr>';
  }
  h += '</tbody></table>';
  const bb = $('#btnCfgBox'); if(bb) bb.innerHTML = h;

  // ---- [ZVoice_config] 语音 ----
  h = '<table class="cfg"><tbody>'+
      '<tr><td style="width:64px">唤醒词</td><td colspan="3">'+
      _inp('ZVoice_config','ZVoice_Name',duanGet('ZVoice_config','ZVoice_Name'))+'</td></tr>'+
      '<tr><td>模块ID</td><td>'+_inp('ZVoice_config','Zvoice_bid',duanGet('ZVoice_config','Zvoice_bid'))+
      '</td><td style="width:64px">音乐号</td><td>'+
      _inp('ZVoice_config','ZVoice_Music',duanGet('ZVoice_config','ZVoice_Music'))+'</td></tr>'+
      '<tr><td colspan="4" style="color:var(--sub);font-size:11.5px">提示语 / 拼音 / 下发命令</td></tr>';
  for(let i=1;i<=30;i++){
    const c = duanGet('ZVoice_config','Zvoice_cmd'+i);
    if(!duanGet('ZVoice_config','Zvoice_tip'+i) && !duanGet('ZVoice_config','ZVoice_key'+i) && !c) continue;
    h += '<tr><td>'+i+'</td><td>'+_inp('ZVoice_config','Zvoice_tip'+i,duanGet('ZVoice_config','Zvoice_tip'+i))+
         '</td><td>'+_inp('ZVoice_config','ZVoice_key'+i,duanGet('ZVoice_config','ZVoice_key'+i))+
         '</td><td>'+_inp('ZVoice_config','Zvoice_cmd'+i,c)+'</td></tr>';
  }
  h += '</tbody></table>';
  const vb = $('#voiceBox'); if(vb) vb.innerHTML = h;

  // ---- [ps2_config] 手柄 ----
  const PS2_LIE = [
    ['RedPressName','红·按下·名'],['RedPressCmd','红·按下·令'],
    ['RedReleaseName','红·松开·名'],['RedReleaseCmd','红·松开·令'],
    ['GrnPressName','绿·按下·名'],['GrnPressCmd','绿·按下·令'],
    ['GrnReleaseName','绿·松开·名'],['GrnReleaseCmd','绿·松开·令']];
  h = '<table class="cfg"><thead><tr><th style="width:34px">#</th>'+
      PS2_LIE.map(c=>'<th>'+c[1]+'</th>').join('')+'</tr></thead><tbody>';
  for(let i=1;i<=16;i++){
    h += '<tr><td>'+i+'</td>'+PS2_LIE.map(c=>
      '<td>'+_inp('ps2_config','ps2'+c[0]+i, duanGet('ps2_config','ps2'+c[0]+i))+'</td>').join('')+'</tr>';
  }
  h += '</tbody></table>';
  const pb = $('#ps2Box'); if(pb) pb.innerHTML = h;

  // ---- [ir_config] 红外 3 页 × 21 键 ----
  h = '<table class="cfg"><thead><tr><th style="width:60px">页-键</th><th>名称</th>'+
      '<th>命令</th><th style="width:40px"></th></tr></thead><tbody>';
  for(let p=1;p<=3;p++) for(let k=1;k<=21;k++){
    const nm = 'irName'+p+'-'+k, cm = 'irCmd'+p+'-'+k;
    const c = duanGet('ir_config', cm);
    h += '<tr><td>'+p+'-'+k+'</td><td>'+_inp('ir_config',nm,duanGet('ir_config',nm))+'</td>'+
         '<td>'+_inp('ir_config',cm,c)+'</td><td>'+_faBtn(c)+'</td></tr>';
  }
  h += '</tbody></table>';
  const ib = $('#irBox'); if(ib) ib.innerHTML = h;
}
// /** 各扩展段「保存」按钮：整段回写 **/
async function _cunQuanBuDuan(duan_lie){
  for(const d of duan_lie){
    if(!ST.ini[d]) continue;
    await api('/api/ini/set', {duan:d, pairs:ST.ini[d]});
  }
}
$('#btnCySave').onclick  = ()=>_cunQuanBuDuan([...Array(16)].map((_,i)=>'CY'+i)).then(()=>toast('常用指令已保存'));
$('#btnLdSave').onclick  = ()=>_cunQuanBuDuan([...Array(64)].map((_,i)=>'LD'+i)).then(()=>toast('联动配置已保存'));
$('#btnBtnCfgSave').onclick = ()=>_cunQuanBuDuan(['btn_config']).then(()=>toast('按键配置已保存'));
$('#btnVoiceSave').onclick  = ()=>_cunQuanBuDuan(['ZVoice_config']).then(()=>toast('语音配置已保存'));
$('#btnPs2Save').onclick    = ()=>_cunQuanBuDuan(['ps2_config']).then(()=>toast('手柄配置已保存'));
$('#btnIrSave').onclick     = ()=>_cunQuanBuDuan(['ir_config']).then(()=>toast('红外配置已保存'));
$('#btnDgtSave').onclick    = ()=>_cunQuanBuDuan([...Array(16)].map((_,i)=>'DGT'+i)).then(()=>toast('槽位已保存'));
// /** 行内「发」按钮：把这一行的命令直接发给机械臂 **/
document.addEventListener('click', e=>{
  const t = e.target;
  if(!t.dataset || t.dataset.fa===undefined) return;
  const cmd = t.dataset.fa;
  if(!cmd) { toast('这一行还没填命令'); return; }
  jiBenDi(cmd);
  api('/api/send', {text:cmd}).then(()=>toast('已发送 '+cmd)).catch(err=>toast(err.message));
});

// ===========================================================================
// /** 总线页
//  **/
// ===========================================================================
function huaBus(){
  if(!ST) return;
  const box = $('#busCmdBox');
  if(!box) return;
  box.innerHTML = '';
  const id = Math.max(0, Math.min(255, +($('#busId').value||0)));
  const a  = $('#busA').value.trim();
  (ST.zong_xian_ming_ling||[]).forEach(([ming, fmt, can])=>{
    let cmd = fmt.replace('{id}', String(id).padStart(3,'0'));
    if(cmd.indexOf('{a') >= 0){
      if(!a) return;                       // 需要参数但没填 → 这个按钮先不显示
      cmd = cmd.replace('{a:03d}', String(a).padStart(3,'0')).replace('{a}', a);
    }
    const b = document.createElement('button');
    b.textContent = ming;
    if(can) b.textContent += '（'+can+'）';
    b.onclick = ()=>busFa(cmd);
    box.appendChild(b);
  });
}
async function busFa(cmd){
  const out = $('#busOut');
  try{
    jiBenDi(cmd);
    await api('/api/send', {text:cmd});
    if(out) out.textContent = '已发：'+cmd+'\n（回复看「操控」页报文区）';
  }catch(e){ if(out) out.textContent = '发送失败：'+e.message; else toast(e.message); }
}
$('#busId').addEventListener('input', huaBus);
$('#busA').addEventListener('input', huaBus);
$('#btnBusRaw').onclick = ()=>{ const v=$('#busRaw').value.trim(); if(v) busFa(v); };

// ===========================================================================
// /** 工具页：音乐同步 + 固件
//  **/
// ===========================================================================
function huaGongJu(){
  if(!ST) return;
  const gn = $('#gcNow');
  if(gn && ST.gong_cheng){
    const a = (ST.gong_cheng.pei_zhi||'').split(/[\\/]/).pop();
    const b = (ST.gong_cheng.dong_zuo||'').split(/[\\/]/).pop();
    gn.textContent = ST.gong_cheng.tong_yi_ge
      ? ('当前工程：'+a) : ('配置 '+a+' ＋ 动作组 '+b);
    const pp = $('#gcPath'), dd = $('#gcDir');
    if(pp && !pp.value && ST.gong_cheng.pei_zhi){
      pp.value = ST.gong_cheng.pei_zhi;
      if(dd) dd.value = ST.gong_cheng.pei_zhi.replace(/[\\/][^\\/]*$/, '');
    }
  }
  const mp = $('#musicPath');
  if(mp && !mp.dataset.done){
    mp.dataset.done = '1';
    mp.value = localStorage.getItem('jibot_music') || '';
    if(mp.value) $('#musicEl').src = 'file:///'+mp.value.replace(/\\/g,'/');
  }
}
$('#btnMusicPick').onclick = ()=>{
  const v = prompt('填音频文件的完整路径（本机播放，不上传）', $('#musicPath').value||'');
  if(v===null) return;
  $('#musicPath').value = v;
  localStorage.setItem('jibot_music', v);
  $('#musicEl').src = 'file:///'+String(v).replace(/\\/g,'/');
};
$('#btnMusicPlay').onclick = async ()=>{
  const el = $('#musicEl');
  _renWuKaiShi();
  const qi = +($('#qGroup')?$('#qGroup').value:3), zhi = +($('#zGroup')?$('#zGroup').value:7);
  const ci = Math.max(1, +($('#cTimes')?$('#cTimes').value:1));
  try{
    if(el.src) el.play().catch(()=>{});
    const r = await api('/api/dz/run_here', {start:qi, end:zhi, times:ci});
    toast('音乐起点已同步执行 '+r.cmd);
  }catch(e){
    jiBenDi('$DGT:'+qi+'-'+zhi+','+ci+'!');
    toast('未连串口，已记下 $DGT:'+qi+'-'+zhi+','+ci+'!');
  }
};
$('#btnMusicStop').onclick = async ()=>{
  const el = $('#musicEl'); if(el) { try{ el.pause(); }catch(e){} }
  const r = await tingZhiYunDong(); toast(r.msg);
};
$('#btnFwPick').onclick = ()=>{
  const v = prompt('固件文件完整路径（hex 或 bin）', $('#fwPath').value||'');
  if(v===null) return;
  $('#fwPath').value = v;
  api('/api/fw/info', {path:v}).then(r=>{
    $('#fwOut').textContent = r.ok ? ('文件：'+r.msg) : ('✗ '+r.msg);
  }).catch(e=>{ $('#fwOut').textContent = e.message; });
};
$('#btnFwProbe').onclick = async ()=>{
  const out = $('#fwOut');
  out.textContent = '正在探测…（会短暂断开日常串口）';
  try{
    const r = await api('/api/fw/probe', {});
    out.textContent = (r.ok ? '✓ ' : '✗ ') + r.msg +
      (r.ok ? ('\n端口：'+r.port+'\nBootloader 版本：'+r.version+
               '\n芯片 PID：'+r.pid+'（'+r.chip+'）') : '');
    await shuaXin();
  }catch(e){ out.textContent = '✗ '+e.message; }
};
$('#btnFwFlash').onclick = ()=>{
  const p = $('#fwPath').value.trim();
  const out = $('#fwOut');
  out.textContent = '本工程走串口 ISP，烧录请用 FlyMcu（手动选择串口和 hex；本机设置不入仓库）：\n'
    + '① BOOT0 拨到 1，按一下复位\n② 打开 FlyMcu，选 ' + (p||'firmware/MDK-ARM/JibotHAL/JibotHAL.hex')
    + '\n③ 选对 COM 口 / 115200，点【开始编程】\n④ 烧完 BOOT0 拨回 0，再复位\n'
    + '（先用上面的【探测芯片】确认能进 Bootloader，再操作更稳）';
};

// ===========================================================================
// /** 动作组页 · 列表结构按钮
//  **/
// ===========================================================================
$('#btnDzAdd').onclick = async ()=>{
  const ming = prompt('新动作名（接在列表最后）', '新动作');
  if(ming===null) return;
  try{ await api('/api/dz/insert', {at: ST.dong_zuo.length, name: ming});
       await shuaXin(); toast('已新建「'+ming+'」'); }catch(e){ toast(e.message); }
};
$('#btnDzIns').onclick = async ()=>{
  const ming = prompt('在当前位置（第 '+(dzIdx+1)+' 个）前面插入，名字：', '新动作');
  if(ming===null) return;
  try{ await api('/api/dz/insert', {at: dzIdx, name: ming});
       await shuaXin(); toast('已插入'); }catch(e){ toast(e.message); }
};
$('#btnDzDel').onclick = async ()=>{
  if(ST.dong_zuo.length <= 1){ toast('至少要留一个动作'); return; }
  const d = ST.dong_zuo[dzIdx];
  if(!confirm('删除动作「'+d.name+'」（连同它名下的 '+d.count+' 帧）？')) return;
  try{ await api('/api/dz/delete', {index: dzIdx});
       dzIdx = 0; zhenIdx = 0; await shuaXin(); toast('已删除'); }catch(e){ toast(e.message); }
};
$('#btnDzClear').onclick = async ()=>{
  if(!confirm('清空动作列表？每个动作名下的帧会一起删掉，只保留一个动作。')) return;
  try{
    let n = ST.dong_zuo.length;
    while(n > 1){ await api('/api/dz/delete', {index: n-1}); n--; }
    await api('/api/dz/rename', {index: 0, name: '动作0'});
    dzIdx = 0; zhenIdx = 0; await shuaXin(); toast('已清空');
  }catch(e){ toast(e.message); }
};
$('#btnDzUp').onclick = async ()=>{
  const r = await api('/api/dz/move', {index: dzIdx, dir: -1});
  if(!r.ok){ toast('已经在最上面'); return; }
  dzIdx = dzIdx - 1; await shuaXin();
};
$('#btnDzDown').onclick = async ()=>{
  const r = await api('/api/dz/move', {index: dzIdx, dir: 1});
  if(!r.ok){ toast('已经在最下面'); return; }
  dzIdx = dzIdx + 1; await shuaXin();
};

// ===========================================================================
// /** 动作组页 · 执行 / 下装 / 擦除
//  **/
// ===========================================================================
function _qzc(){
  return {start: +($('#qGroup').value||0), end: +($('#zGroup').value||0),
          times: Math.max(1, +($('#cTimes').value||1))};
}
$('#btnRunOff').onclick = async ()=>{
  const q = _qzc();
  _renWuKaiShi();
  try{
    const r = await api('/api/dz/run_here', q);
    $('#dzResult').innerHTML = '<div class="okbox">脱机执行：<span class="mono">'+r.cmd+'</span></div>';
  }catch(e){
    if(ST.chuan_kou.yi_lian){ $('#dzResult').textContent = e.message; return; }
    const cmd = '$DGT:'+q.start+'-'+q.end+','+q.times+'!';
    jiBenDi(cmd);
    $('#dzResult').innerHTML = '<div class="warnbox">未连串口，已记下 <span class="mono">'+cmd+'</span></div>';
  }
};
$('#btnRunOn').onclick = async ()=>{
  const q = _qzc();
  if(q.end < q.start){ toast('终止组不能小于起始组'); return; }
  const dai = _renWuKaiShi();
  $('#dzResult').innerHTML = '<div class="okbox">在线执行中…（逐帧下发，别关页面）</div>';
  let n = 0;
  for(let hao = q.start; hao <= q.end; hao++){
    if(dai !== _renWuDai) break;
    const z = ST.zhen.find(x => x.index === hao);
    if(!z){ $('#dzResult').textContent='缺少 G'+hao+'，已中止在线执行'; return; }
    const cao = z.zhou.slice(0,6);
    try{ await api('/api/play', {slots: cao}); }
    catch(e){ $('#dzResult').textContent='在线执行已中断，'+e.message; return; }
    n++;
    if(dai !== _renWuDai) break;
    if(!await _dengRenWu(zhenShiChang(cao), dai)) break;
  }
  if(dai !== _renWuDai){
    $('#dzResult').innerHTML = '<div class="warnbox">在线执行已请求停止；停止前已发 '+n+' 帧，未重新执行前不会再继续。</div>';
  }else{
    $('#dzResult').innerHTML = '<div class="okbox">在线执行完毕，共发 '+n+' 帧。</div>';
  }
};
$('#btnRunOne').onclick = async ()=>{
  const q = _qzc();
  _renWuKaiShi();
  try{
    const r = await api('/api/dz/run_here', {start: q.start, end: q.start, times: q.times});
    $('#dzResult').textContent = r.cmd;
  }catch(e){ $('#dzResult').textContent = e.message; }
};
$('#btnStopAll').onclick = async ()=>{ const r = await tingZhiYunDong(); toast(r.msg); };
$('#btnDlHere').onclick = async ()=>{
  const btn = $('#btnDlHere'), jiu = btn.textContent;
  _renWuKaiShi();
  btn.disabled = true; btn.textContent = '下装中…';
  try{
    const r = await api('/api/dz/download_here',
                        {index: dzIdx, gap: +($('#gap2').value||0.3)});
    const cls = (r && r.ok) ? 'okbox' : 'warnbox';
    $('#dzResult').innerHTML = '<div class="'+cls+'">'+xiaZaiWenAn(r)+
      (r && r.range ? '　范围 G'+r.range[0]+'~G'+r.range[1] : '')+'</div>';
  }catch(e){ toast(e.message); }
  finally{ btn.disabled = false; btn.textContent = jiu; }
};
$('#btnDlAll').onclick = ()=>xiaZai(null, $('#btnDlAll'));
$('#btnReadBack').onclick = async ()=>{
  const q = _qzc();
  $('#dzResult').innerHTML = '<div class="okbox">正在读回…</div>';
  try{
    const r = await api('/api/dz/readback', {start: q.start, end: q.end});
    const ks = Object.keys(r.groups).sort((a,b)=>a-b);
    $('#dzResult').innerHTML = '<div class="okbox">读到 '+ks.length+' 组：<br><span class="mono">'+
      (ks.map(k=>'G'+String(k).padStart(4,'0')+' = '+r.groups[k]).join('<br>') ||
       '（该范围内的槽位均为空）')+'</span></div>';
  }catch(e){ $('#dzResult').innerHTML = '<div class="warnbox">'+e.message+'</div>'; }
};
$('#btnEraseGroup').onclick = async ()=>{
  const q = _qzc();
  if(!confirm('擦除机械臂 Flash 里 G'+q.start+'~G'+q.end+' 的动作组？不可撤销。')) return;
  try{
    const r = await api('/api/dz/erase', {start: q.start, end: q.end});
    $('#dzResult').innerHTML = '<div class="warnbox">固件已确认擦除 <span class="mono">'+r.cmd+'</span></div>';
  }catch(e){ toast(e.message); }
};
$('#btnEraseAll').onclick = async ()=>{
  if(!confirm('擦除动作组区前 64 KB（G0000~G0255，共 256 组）？\n只影响前 256 组，不会清除开机设置；不可撤销，之后必须重新下装。')) return;
  try{
    const r = await api('/api/dz/erase_all', {});
    $('#dzResult').innerHTML = '<div class="warnbox">固件已确认擦除 <span class="mono">'+r.cmd+'</span></div>';
  }catch(e){ toast(e.message); }
};
$('#btnCheckGroup').onclick = async ()=>{
  const q = _qzc();
  if(q.start > q.end) [q.start,q.end]=[q.end,q.start];
  $('#dzResult').innerHTML = '<div class="okbox">正在读回比对…</div>';
  try{
    const r = await api('/api/dz/check', {start: q.start, end: q.end});
    let h = '<div class="okbox">检查 G'+q.start+'~G'+q.end+'：读到 '+r.read+' 组；'+
            (r.diff.length ? ('<b>发现 '+r.diff.length+' 处不一致</b>') :
                             '<b>与本地动作库完全一致</b>')+'。</div>';
    if(r.diff.length){
      h += '<div class="warnbox">' + r.diff.map(d=>
        'G'+String(d.index).padStart(4,'0')+'：'+d.zhuang_tai+
        (d.butong ? '（'+d.butong.map(b=>'轴'+b.zhou+' 机 P'+b.xia+' T'+b.xia_time+' / 本 P'+b.ben+' T'+b.ben_time).join('，')+'）' : '')
      ).join('<br>') + '</div>';
    }
    $('#dzResult').innerHTML = h;
  }catch(e){ $('#dzResult').innerHTML = '<div class="warnbox">'+e.message+'</div>'; }
};
$('#btnSetPre').onclick = async ()=>{
  const q = _qzc();
  const txt = '$DGT:'+q.start+'-'+q.end+','+q.times+'!';
  try{
    const r = await api('/api/dz/pre_cmd', {text: '<'+txt+'>'});
    if(r && r.ok){
      $('#dzResult').innerHTML = '<div class="okbox">已设为开机动作：<span class="mono">'+txt+
        '</span><br>（写进机械臂后掉电不丢，下次上电自动执行）</div>';
    }else{
      $('#dzResult').innerHTML = '<div class="warnbox">设置开机动作失败：'+((r&&r.error)||'固件未确认')+'</div>';
    }
  }catch(e){ toast(e.message); }
};
$('#btnClrPre').onclick = async ()=>{
  try{
    const r = await api('/api/dz/pre_cmd', {text: '<$!>'});
    if(r && r.ok){
      $('#dzResult').innerHTML = '<div class="okbox">已清空开机动作 <span class="mono">&lt;$!&gt;</span></div>';
    }else{
      $('#dzResult').innerHTML = '<div class="warnbox">清空开机动作失败：'+((r&&r.error)||'固件未确认')+'</div>';
    }
  }catch(e){ toast(e.message); }
};
$('#btnSoftReset').onclick = async ()=>{
  if(!confirm('软件复位单片机？串口会断开几秒，之后需重新连接。')) return;
  try{
    const r = await api('/api/dz/reset', {});
    $('#dzResult').innerHTML = '<div class="warnbox">已发 <span class="mono">'+r.cmd+'</span>：'+r.note+'</div>';
  }catch(e){ toast(e.message); }
};

// ===========================================================================
// /** 配置页 · 总控
//  **/
// ===========================================================================
async function _gaiBenDongZuo(hu, zhi){
  // /** 对当前动作的每一帧调用 hu(z, i) 修改，再逐帧写回 **/
  const zl = dangQianZhen();
  for(const hao of zl){
    const z = quZhen(hao).map(c=>({...c}));
    for(let i=0;i<6;i++) hu(z[i], i);
    await api('/api/frame', {index: hao, slots: z.slice()});
    const zz = ST.zhen.find(x=>x.index===hao);
    if(zz) zz.zhou = z;
  }
  huaZhenBiao(); huaZhou(); huaTu();
}
$('#btnCtlTime').onclick = async ()=>{
  const v = Math.max(0, +($('#ctlTime').value||1000));
  try{ await _gaiBenDongZuo((c)=>{ c.time = v; }, 0);
       toast('本动作全部帧的时间已置 '+v+' ms'); }catch(e){ toast(e.message); }
};
$('#btnCtlPwm').onclick = async ()=>{
  const v = Math.max(0, Math.min(2500, +($('#ctlPwm').value||1500)));
  try{ await _gaiBenDongZuo((c)=>{ c.pwm = v; }, 0);
       toast('本动作全部帧的 6 轴 PWM 已置 '+v); }catch(e){ toast(e.message); }
};
$('#btnCtlPwmSend').onclick = async ()=>{
  _renWuKaiShi();
  const v = Math.max(0, Math.min(2500, +($('#ctlPwm').value||1500)));
  const slots = Array.from({length:6}, (_,id)=>({id, pwm:v, time:1000}));
  try{ await api('/api/play', {slots}); toast('已下发 6 轴 → '+v); }
  catch(e){ toast(e.message); }
};
$('#btnCtlBias').onclick = async ()=>{
  const v = +($('#ctlBias').value||0);
  try{
    for(const s of ST.duo_ji){ await api('/api/steer', {id:s.id, field:'bias', value:v}); }
    await shuaXin(); toast('全部 '+ST.duo_ji.length+' 路的偏差已置 '+v);
  }catch(e){ toast(e.message); }
};
$('#btnBiasClear').onclick = ()=>{
  if(!confirm('下发 #255PDEB! 清空下位机里保存的偏差？')) return;
  jiBenDi('#255PDEB!');
  api('/api/send', {text:'#255PDEB!'}).then(()=>toast('已发送 #255PDEB!')).catch(e=>toast(e.message));
};

// ===========================================================================
// /** 工具页 · 工程文件（打开 / 追加 / 另存）
//  **/
// ===========================================================================
function gcLu(){
  const p = $('#gcPath');
  const v = p ? p.value.trim() : '';
  return v || ($('#gcFile') ? $('#gcFile').value : '');
}
function gcShuo(s, hao){
  const b = $('#gcMsg');
  if(b) b.innerHTML = '<div class="'+(hao?'okbox':'warnbox')+'">'+s+'</div>';
}
$('#btnGcList').onclick = async ()=>{
  const d = $('#gcDir').value.trim();
  gcShuo('正在列目录…', 1);
  try{
    const r = await api('/api/project/list', {dir: d});
    const sel = $('#gcFile'); sel.innerHTML = '';
    if(!r.files.length){
      sel.innerHTML = '<option>（这个目录下没有 .ini）</option>';
      gcShuo('目录 <span class="mono">'+r.dir+'</span> 下没有 .ini', 0);
      return;
    }
    r.files.forEach(f=>{
      const o = document.createElement('option');
      o.value = f.path;
      o.textContent = f.name + '   (' + (f.size/1024).toFixed(1) + ' KB)';
      sel.appendChild(o);
    });
    $('#gcPath').value = r.files[0].path;
    gcShuo('目录 <span class="mono">'+r.dir+'</span> 下找到 <b>'+r.files.length+'</b> 个 ini', 1);
  }catch(e){ gcShuo(e.message, 0); }
};
$('#gcFile').onchange = ()=>{ $('#gcPath').value = $('#gcFile').value; };
$('#btnGcOpen').onclick = async ()=>{
  const p = gcLu();
  if(!p){ gcShuo('先选文件或把完整路径填上', 0); return; }
  if(!confirm('打开工程：\n'+p+'\n\n当前内存里的配置和动作组会被换成这个文件的内容。\n'
            + '（这时还没落盘，要写文件再点顶部【保存到文件】）')) return;
  try{
    const r = await api('/api/project/open', {path: p});
    await shuaXin();
    gcShuo('已打开：<span class="mono">'+r.lu_jing+'</span><br>动作 '
         + r.dong_zuo + ' 个 · 帧 ' + r.zhen + ' 条 · 舵机 ' + r.duo_ji + ' 路', 1);
  }catch(e){ gcShuo('打开失败：'+e.message, 0); }
};
$('#btnGcAppend').onclick = async ()=>{
  const p = gcLu();
  if(!p){ gcShuo('先选文件或把完整路径填上', 0); return; }
  try{
    const r = await api('/api/project/append', {path: p});
    await shuaXin();
    gcShuo('已追加 <b>'+r.jia_le+'</b> 个动作，现在一共 <b>'+r.zong+'</b> 个'
         + (r.jia_le ? '' : '（对方文件里没读到动作）'), 1);
  }catch(e){ gcShuo('追加失败：'+e.message, 0); }
};
$('#btnGcSaveAs').onclick = async ()=>{
  const v = prompt('另存为的完整路径（建议以 .ini 结尾）', gcLu() || '');
  if(!v) return;
  try{
    const r = await api('/api/project/save_as', {path: v});
    await shuaXin();
    gcShuo('已另存为：<span class="mono">'+r.path+'</span><br>之后保存都写这个文件', 1);
  }catch(e){ gcShuo('另存失败：'+e.message, 0); }
};
// /** 板上固件自检：直接告诉你板子在跑什么 */
$('#btnBoardCheck').onclick = async ()=>{
  const b = $('#bdResult');
  b.innerHTML = '<div class="okbox">正在问板上固件…</div>';
  try{
    const r = await api('/api/board/check', {});
    let h = '<div class="'+(r.ben_gong_cheng?'okbox':'warnbox')+'">'
          + (r.ben_gong_cheng ? '✅ ' : '⚠ ') + r.msg
          + (r.module !== undefined && r.module !== '' ? '<br>module = <b>'+r.module+'</b>' : '<br>module = （空 —— 固件没有返回模块名）')
          + (r.bias ? '<br>bias = ' + r.bias : '') + '</div>';
    if(r.hui_bao && r.hui_bao.length){
      h += '<div class="mono" style="margin-top:6px;max-height:180px;overflow:auto">'
         + r.hui_bao.map(x=>x.replace(/</g,'&lt;')).join('<br>') + '</div>';
    }
    b.innerHTML = h;
    await shuaXin();
  }catch(e){ b.innerHTML = '<div class="warnbox">'+e.message+'</div>'; }
};

// ===========================================================================
// /** 序列编排（二次开发：动作脚本）
//  **/
// ===========================================================================
let SEQ = [];        // [{action, times, gap, wait}]

function seqHua(){
  const b = $('#seqBox');
  if(!SEQ.length){ b.innerHTML = '<div class="hint" style="padding:10px">序列还是空的 —— 上面选个动作点「＋ 加入序列」。</div>'; return; }
  let h = '<table style="width:100%;border-collapse:collapse;font-size:12px">'
        + '<tr style="text-align:left;color:var(--sub)"><th style="width:34px">#</th><th>动作</th>'
        + '<th style="width:52px">次数</th><th style="width:62px">间隔s</th><th style="width:56px">等待s</th>'
        + '<th style="width:120px">操作</th></tr>';
  SEQ.forEach((s,i)=>{
    h += '<tr style="border-top:1px solid var(--line)">'
       + '<td>'+(i+1)+'</td><td><b>'+String(s.action).replace(/</g,'&lt;')+'</b></td>'
       + '<td>'+s.times+'</td><td>'+s.gap+'</td><td>'+s.wait+'</td>'
       + '<td><button data-sq="up" data-i="'+i+'">↑</button>'
       +   '<button data-sq="dn" data-i="'+i+'">↓</button>'
       +   '<button data-sq="rm" data-i="'+i+'">删</button></td></tr>';
  });
  b.innerHTML = h + '</table>';
  b.querySelectorAll('button[data-sq]').forEach(bt=>{
    bt.onclick = ()=>{
      const i = +bt.dataset.i, k = bt.dataset.sq;
      if(k==='up' && i>0){ const t=SEQ[i-1]; SEQ[i-1]=SEQ[i]; SEQ[i]=t; }
      if(k==='dn' && i<SEQ.length-1){ const t=SEQ[i+1]; SEQ[i+1]=SEQ[i]; SEQ[i]=t; }
      if(k==='rm'){ SEQ.splice(i,1); }
      seqHua();
    };
  });
}

function seqShuo(html, hao){
  $('#seqMsg').innerHTML = '<div class="'+(hao===false?'warnbox':'okbox')+'">'+html+'</div>';
}

// /** 把动作列表填进下拉框 **/
function seqTianDongZuo(){
  const sel = $('#seqPick');
  if(!sel) return;
  const names = ((ST && ST.dong_zuo) || []).map(d=>d.name);
  sel.innerHTML = names.length ? names.map(n=>'<option>'+String(n).replace(/</g,'&lt;')+'</option>').join('')
                               : '<option>（没读到动作库）</option>';
}

$('#btnSeqAdd').onclick = ()=>{
  const a = $('#seqPick').value;
  if(!a || a.startsWith('（')) return;
  SEQ.push({action:a, times:Math.max(1,+$('#seqTimes').value||1),
            gap:+($('#seqGap').value||0.25), wait:+($('#seqWait').value||0.5)});
  seqHua(); seqShuo('已加入「'+a+'」，现在 '+SEQ.length+' 步', true);
};
$('#btnSeqClear').onclick = ()=>{ SEQ=[]; seqHua(); seqShuo('已清空', true); };

$('#btnSeqRun').onclick = async ()=>{
  if(!SEQ.length){ seqShuo('序列是空的', false); return; }
  if(!(ST && ST.chuan_kou && ST.chuan_kou.yi_lian)){ seqShuo('串口还没连上', false); return; }
  _renWuKaiShi();
  seqShuo('正在后台执行 '+SEQ.length+' 步…（进度看报文区）', true);
  $('#seqState').textContent = '执行中';
  try{ await api('/api/seq/run', {steps: SEQ}); }
  catch(e){ seqShuo('启动失败：'+e.message, false); $('#seqState').textContent='空闲'; }
};
$('#btnSeqStop').onclick = async ()=>{
  const r = await tingZhiYunDong();
  seqShuo(r.msg, r.ok);
  $('#seqState').textContent = r.ok ? '已请求停止' : '空闲';
};
$('#btnSeqSave').onclick = async ()=>{
  const n = ($('#seqName').value||'').trim();
  if(!n){ seqShuo('先填个序列名', false); return; }
  try{
    const r = await api('/api/seq/save', {name:n, steps:SEQ});
    seqShuo('已保存到 <span class="mono">'+r.path+'</span>', true);
    $('#btnSeqLs').click();
  }catch(e){ seqShuo('保存失败：'+e.message, false); }
};
$('#btnSeqLoad').onclick = async ()=>{
  const n = $('#seqSaved').value;
  if(!n || n.startsWith('（')) return;
  try{
    const r = await api('/api/seq/load', {name:n});
    SEQ = r.steps || []; $('#seqName').value = n; seqHua();
    seqShuo('已载入「'+n+'」，'+SEQ.length+' 步', true);
  }catch(e){ seqShuo(e.message, false); }
};
$('#btnSeqDel').onclick = async ()=>{
  const n = $('#seqSaved').value;
  if(!n || n.startsWith('（')) return;
  if(!confirm('删除序列「'+n+'」？')) return;
  try{ await api('/api/seq/del', {name:n}); $('#btnSeqLs').click(); seqShuo('已删除', true); }
  catch(e){ seqShuo(e.message, false); }
};
$('#btnSeqLs').onclick = async ()=>{
  try{
    const r = await api('/api/seq/ls', {});
    const sel = $('#seqSaved');
    sel.innerHTML = r.names.length ? r.names.map(n=>'<option>'+n+'</option>').join('')
                                   : '<option>（还没有保存过序列）</option>';
  }catch(e){}
};

// /** 轮询序列执行状态 **/
setInterval(async ()=>{
  try{
    const r = await api('/api/seq/state', {});
    const el = $('#seqState'); if(!el) return;
    el.textContent = r.running ? '执行中…' : '空闲';
    el.style.color = r.running ? '#ffc247' : '';
  }catch(e){}
}, 1200);

// ===========================================================================
// /** 定时把后端串口日志增量拉到前端报文区
//  **/
// ===========================================================================
let riZhiHao = 0, duRiZhi = false;
setInterval(async ()=>{
  if(duRiZhi) return;
  duRiZhi = true;
  try{
    const r = await api('/api/serial/log', {since:riZhiHao});
    r.log.forEach(l=>riZhi(l));
    riZhiHao = r.next || 0;
  }catch(e){}finally{ duRiZhi=false; }
}, 700);

shuaXin().then(()=>{
  jiaZaiDuanKou();
  huaTu();
});
window.addEventListener('resize', huaTu);
</script>
</body>
</html>
"""


# ===========================================================================
# /** 入口
#  **/
# ===========================================================================

def main():
    # /** 端口可用命令行第一个参数覆盖 **/
    duan_kou = HTTP_DUAN_KOU
    if len(sys.argv) > 1:
        try:
            duan_kou = int(sys.argv[1])
        except ValueError:
            pass

    if not os.path.exists(PEI_ZHI_INI):
        print("提示：未找到 %s，可先用 Zide 生成或复制一份过来。" % PEI_ZHI_INI)
    if not os.path.exists(DONG_ZUO_INI):
        print("提示：未找到 %s，新建动作保存时会自动创建。" % DONG_ZUO_INI)

    fu_wu = ThreadingHTTPServer(("127.0.0.1", duan_kou), Handler)
    wang_zhi = "http://127.0.0.1:%d" % duan_kou
    print("=" * 62)
    print(" Jibot 六轴机械臂 · 上位机 v7 已启动")
    print(" 浏览器打开： %s" % wang_zhi)
    print(" 串口支持： %s" % ("已就绪" if YOU_PY_SERIAL else "未安装 pyserial"))
    print(" 按 Ctrl+C 退出")
    print("=" * 62)
    try:
        webbrowser.open(wang_zhi)
    except Exception:
        pass
    try:
        fu_wu.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        fu_wu.server_close()
        try:
            CHUAN_KOU.duan_kai()
        except RuntimeError:
            ting_zhi_qing_qiu()
            with CHUAN_KOU_REN_WU_SUO:
                CHUAN_KOU.duan_kai()


if __name__ == "__main__":
    main()
