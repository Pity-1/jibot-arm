#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# /**
#  * ============================================================================
#  *  生成静态预览页 preview.html
#  *  —— 把运行时的页面 + 真实 ini 数据打进去，不用起服务、不装 pyserial，
#  *     双击就能看界面长什么样。所有接口都被 mock 掉，只看不写。
#  *  重新生成： python make_preview.py
#  * ============================================================================
#  **/

# /** 标准库 **/
import importlib.util
import json
import os

MU_LU = os.path.dirname(os.path.abspath(__file__))


def jia_zai():
    # /** 加载后端模块（不启动服务） **/
    lu_jing = os.path.join(MU_LU, "jibot_controller.py")
    gui_ge = importlib.util.spec_from_file_location("jibot_controller", lu_jing)
    mo_kuai = importlib.util.module_from_spec(gui_ge)
    gui_ge.loader.exec_module(mo_kuai)
    return mo_kuai


def main():
    M = jia_zai()
    zhuang_tai = M.DONG_ZUO_KU.qu_zhuang_tai()
    zhuang_tai["chuan_kou"] = {"you_py_serial": False, "yi_lian": False,
                               "duan_kou": "", "bo_te_lu": 115200, "shou_zi_shu": 0}
    # /** 静态预览不写入本机绝对路径，只保留文件名 **/
    for jian in ("pei_zhi_lu", "dong_zuo_lu"):
        if zhuang_tai.get(jian):
            zhuang_tai[jian] = os.path.basename(zhuang_tai[jian])
    if "gong_cheng" in zhuang_tai:
        for jian in ("pei_zhi", "dong_zuo"):
            if zhuang_tai["gong_cheng"].get(jian):
                zhuang_tai["gong_cheng"][jian] = os.path.basename(zhuang_tai["gong_cheng"][jian])

    ye = M.PAGE
    for an, huan in (("<title>", "<title>[静态预览] "),):
        if an not in ye:
            raise SystemExit("页面结构变了，找不到锚点：%s" % an)
        ye = ye.replace(an, huan, 1)

    # /** 所有接口都 mock 掉：只看界面，不落盘、不连串口 **/
    mo_ni = """
<script>
const __MOCK = { state: %s, ports: %s, log: {log: []} };
function __resp(o){ return {ok:true, status:200, json:async()=>o, text:async()=>JSON.stringify(o)}; }
window.fetch = async function(u, o){
  u = String(u);
  if(u.indexOf('/api/state')>=0) return __resp(__MOCK.state);
  if(u.indexOf('/api/serial/ports')>=0) return __resp(__MOCK.ports);
  if(u.indexOf('/api/serial/log')>=0) return __resp(__MOCK.log);
  if(u.indexOf('/api/play_stop')>=0) return __resp({ok:false, sent:false, error:'静态预览，已取消本机任务，未连接设备'});
  if(u.indexOf('/api/run_action')>=0 || u.indexOf('/api/run_named')>=0)
    return __resp({ok:true, sent:5, acked:5, no_ack:0, expected:5, range:[3,7],
                   executed:true, path:'（静态预览，未落盘）'});
  return __resp({ok:true, path:'（静态预览，未落盘）', sent:0, made:0});
};
</script>
""" % (json.dumps(zhuang_tai, ensure_ascii=False),
       json.dumps({"you_py_serial": False,
                   "ports": [{"device": "COM3", "desc": "（静态预览示例）"}]},
                  ensure_ascii=False))
    ye = ye.replace("<body>", "<body>\n" + mo_ni, 1)

    # /** 底部提示条 **/
    tiao = """
<script>
(function(){
  var b = document.createElement('div');
  b.textContent = '静态预览：图形与数据来自真实 ini，按钮不会落盘、不连串口。'
                + '要真正操控机械臂请运行 jibot_controller.py';
  b.style.cssText = 'position:fixed;left:50%%;transform:translateX(-50%%);bottom:12px;'
    + 'background:#111827;color:#fde68a;padding:7px 16px;border-radius:999px;'
    + 'font-size:12.5px;z-index:99;box-shadow:0 4px 14px rgba(0,0,0,.25)';
  document.body.appendChild(b);
})();
</script>
"""
    ye = ye.replace("</body>", tiao + "</body>", 1)

    chu = os.path.join(MU_LU, "preview.html")
    with open(chu, "w", encoding="utf-8") as f:
        f.write(ye)
    print("已生成 %s（%.1f KB）" % (chu, os.path.getsize(chu) / 1024.0))
    print("  动作 %d 个、帧 %d 条、可动点 %d 个"
          % (len(zhuang_tai["dong_zuo"]), len(zhuang_tai["zhen"]),
             len(zhuang_tai["zhou_xian_shi_xu"])))


if __name__ == "__main__":
    main()
