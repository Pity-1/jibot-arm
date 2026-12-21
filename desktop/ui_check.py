#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# /**
#  * ============================================================================
#  *  界面无头自查：不用人看屏幕，也能确认页面排版和交互没坏
#  * ----------------------------------------------------------------------------
#  *  做法：把 preview.html 复制一份，注入诊断脚本 → 用 Edge 无头浏览器跑真实 DOM →
#  *        模拟拖动 6 条滑块、点动作列表、点帧表，把结果读回来；
#  *        再把机械臂画布降采样成 ASCII 缩略图写进报告（文本也能看出臂形）。
#  *  产物： ui_report.txt（结论 + ASCII 缩略图）、ui_screenshot.png（整页快照）、
#  *         model_preview.png（只留 3D 那块画布，默认姿态，用来看机械臂长什么样）
#  *  运行： python ui_check.py
#  * ============================================================================
#  **/

# /** 标准库 **/
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time

MU_LU = os.path.dirname(os.path.abspath(__file__))
YUAN = os.path.join(MU_LU, "preview.html")
LIN = os.path.join(MU_LU, "_diag_preview.html")
LIN3 = os.path.join(MU_LU, "_3d_preview.html")
JPG = os.path.join(MU_LU, "ui_screenshot.png")
JPG3 = os.path.join(MU_LU, "model_preview.png")
BAO = os.path.join(MU_LU, "ui_report.txt")

# /** 只把 3D 画布留出来的 CSS —— 用来自查"机械臂长什么样" **/
JIAN_3D = """
<style>
body *{visibility:hidden !important;}
#armCv{visibility:visible !important;position:fixed !important;left:0 !important;
      top:0 !important;width:1180px !important;height:740px !important;display:block !important;}
</style>
"""

# /** 找一台 Chromium 系浏览器（Edge 优先） **/
EDGE_HOU_XUAN = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]

DIAG = """
<script>
(function(){
  var n = 0;
  var t = setInterval(function(){
    n++;
    var rows = document.querySelectorAll('#axisBox .axis');
    if(rows.length !== 6 && n < 60) return;
    clearInterval(t);
    var jie = { n_zhou: rows.length, zhou: [], cuo: [] };
    rows.forEach(function(row){
      var i = +row.dataset.zhou;
      var rg = row.querySelector('input[type=range]');
      var nm = row.querySelector('input[data-num]');
      jie.zhou.push({ zhou: i, min: +rg.min, max: +rg.max,
                      disabled: rg.disabled, val0: +rg.value,
                      nm0: nm ? +nm.value : null,
                      txt: (row.querySelector('.jd')||{}).textContent || '' });
    });
    // 逐个拖动 6 条滑块，看滑块/数字框/读数是否都跟着走
    var hua = [];
    rows.forEach(function(row){
      var i = +row.dataset.zhou;
      var rg = row.querySelector('input[type=range]');
      var target = (+rg.value === 2000) ? 1600 : 2000;
      rg.value = target;
      rg.dispatchEvent(new Event('input', {bubbles:true}));
      var nm = row.querySelector('input[data-num]');
      hua.push({ zhou: i, want: target, gotRange: +rg.value,
                 gotNum: nm ? +nm.value : null,
                 jt: (document.getElementById('jt'+i)||{}).textContent || '' });
    });
    jie.hua = hua;
    jie.dzTitle = (document.getElementById('dzTitle')||{}).textContent || '';
    jie.dzMeta  = (document.getElementById('dzMeta')||{}).textContent || '';
    jie.n_zhen  = document.querySelectorAll('#zhenTb tr').length;
    jie.zhen_biao = Array.prototype.map.call(
      document.querySelectorAll('table.zhen thead th'),
      function(th){ return th.textContent; });
    jie.n_kuai  = document.querySelectorAll('#quickBox button').length;
    jie.kuai    = Array.prototype.map.call(document.querySelectorAll('#quickBox button'),
                                           function(b){ return b.textContent; });
    jie.n_steer = document.querySelectorAll('#steerTable tbody tr').length;
    jie.you_shitu = { armCv: !!document.getElementById('armCv'),
                      vPhoto: !!document.getElementById('vPhoto'),
                      svgPhoto: !!document.getElementById('svgPhoto'),
                      svgSide: !!document.getElementById('svgSide'),
                      svgTop: !!document.getElementById('svgTop') };
    jie.kv = ['kvX','kvY','kvZ','kvA0','kvA1','kvA2','kvA3','kvGrip'].map(function(k){
      return (document.getElementById(k)||{}).textContent || ''; });
    jie.cv = (function(){ var c = document.getElementById('armCv');
      return c ? (c.width + 'x' + c.height) : '-'; })();
    jie.anNiu = ['btnRunAction','btnPlay','btnPlayAxis','btnSplit','btnPlayAction',
                 'btnStopPlay','btnDownloadDz','btnConnect']
      .map(function(id){ return id + ':' + (document.getElementById(id)?'有':'缺'); });

    // —— 点【前抓】，确认页面只显示前抓的数据 ——
    var qian = null;
    Array.prototype.forEach.call(document.querySelectorAll('#dzList .dzitem'),
      function(e){ if(e.textContent.indexOf('前抓') >= 0 && !qian) qian = e; });
    if(qian){
      qian.click();
      var tb = document.querySelectorAll('#zhenTb tr');
      jie.qianzhua = {
        clicked: true,
        title: (document.getElementById('dzTitle')||{}).textContent || '',
        meta: (document.getElementById('dzMeta')||{}).textContent || '',
        n_zhen: tb.length,
        zhen_hang: Array.prototype.map.call(tb, function(tr){
          return Array.prototype.map.call(tr.querySelectorAll('td'), function(td){
            return td.textContent.replace(/\\s+/g,' ').trim(); }).join(' | '); }),
        zhou: Array.prototype.map.call(document.querySelectorAll('#axisBox .axis'),
          function(row){
            var i = +row.dataset.zhou;
            var rg = row.querySelector('input[type=range]');
            return { zhou: i, pwm: +rg.value,
                     txt: (row.querySelector('.jd')||{}).textContent || '' };
          })
      };
    } else {
      jie.qianzhua = { clicked: false };
    }

    // —— 机械臂画布：像素统计 + ASCII 缩略图 ——
    var cv = document.getElementById('armCv');
    jie.cv_pix = 0; jie.cv_art = '';
    if(cv){
      try{
        var g = cv.getContext('2d'), W = cv.width, H = cv.height;
        var img = g.getImageData(0,0,W,H).data;
        var CH = ' .:-=+*#%@', CW = 96, CHh = 30, out = '';
        for(var r=0;r<CHh;r++){
          var line = '';
          for(var c=0;c<CW;c++){
            var s=0, m=0;
            var x0=Math.floor(c*W/CW), x1=Math.floor((c+1)*W/CW);
            var y0=Math.floor(r*H/CHh), y1=Math.floor((r+1)*H/CHh);
            for(var y=y0;y<y1;y+=2) for(var x=x0;x<x1;x+=2){
              var i=(y*W+x)*4;
              if(img[i+3]>230){
                jie.cv_pix++;
                s += 1 - (0.299*img[i]+0.587*img[i+1]+0.114*img[i+2])/255;
              }
              m++;
            }
            line += CH[Math.min(CH.length-1, Math.floor((m?s/m*2.6:0)*CH.length))];
          }
          out += line + '\\n';
        }
        jie.cv_art = out;
      }catch(e){ jie.cuo.push('画布读取失败：'+e); }
    }

    // —— 四个视角预设都点一遍，每个视角都得画出东西 ——
    jie.v3 = [];
    Array.prototype.forEach.call(document.querySelectorAll('[data-v3]'), function(b){
      b.click();
      try{
        var c2 = document.getElementById('armCv');
        var d2 = c2.getContext('2d').getImageData(0,0,c2.width,c2.height).data;
        var cnt = 0;
        for(var i=3;i<d2.length;i+=16) if(d2[i]>40) cnt++;
        jie.v3.push(b.textContent + ':' + cnt);
      }catch(e){ jie.v3.push(b.textContent + ':ERR'); }
    });
    document.querySelector('[data-v3="3d"]').click();   // 截图前切回立体视角

    // 记录实际请求。所有接口仍由静态预览模拟，不打开任何串口。
    const rawFetch = window.fetch, calls = [];
    const wait = ms => new Promise(r => setTimeout(r, ms));
    window.fetch = async function(url, opts){
      if(['/api/run_action','/api/run_named','/api/send','/api/play_stop','/api/servo','/api/play'].includes(url)) calls.push(url);
      if(url === '/api/run_named'){
        await wait(275);
        return __resp({ok:false, not_found:true});
      }
      return rawFetch(url, opts);
    };
    if($('#chkLive').checked || $('#chkSync').checked) jie.cuo.push('实时下发和同步播放必须默认关闭');
    // —— 点【演一遍】：应该立刻进入播放态，并停在第 1 帧 ——
    document.getElementById('btnPlayAction').click();
    jie.play_txt = document.getElementById('btnPlayAction').textContent;
    jie.play_zhen = (function(){
      var r = document.querySelector('#zhenTb tr.on');
      return r ? r.getAttribute('data-zhen') : '-'; })();
    document.getElementById('btnStopPlay').click();

    // —— 点【下装并执行】：必须真的发请求（这个按钮曾经没绑事件，点了完全没反应）——
    jie.run_btn = '(没有出提示，按钮可能是死的)';
    // —— 新增的 5 个面板：逐个点开，数行数，确认真的渲染出来了 ——
    function dianTab(tp){
      var b = document.querySelector('#tabBar button[data-tp=' + tp + ']');
      if(b) b.click();
    }
    function hou(sel){ return document.querySelectorAll(sel).length; }
    function kai(tp){
      var p = document.getElementById('tp-' + tp);
      return !!(p && p.className.indexOf('on') >= 0);
    }
    jie.tab_shu  = hou('#tabBar button');
    jie.pane_shu = hou('.tabpane');
    jie.ye = {};
    dianTab('dongzuo');
    jie.ye.dongzuo = { kai: kai('dongzuo'), hang: hou('#dzTabCfg tbody tr') };
    dianTab('peizhi');
    jie.ye.peizhi = { kai: kai('peizhi'), steer: hou('#steerCfgTab tbody tr'),
                      dgt: hou('#dgtTab tbody tr'),
                      global: hou('#globalBox input') };
    dianTab('kuozhan');
    jie.ye.kuozhan = { kai: kai('kuozhan'),
                       cy: hou('#cyBox tbody tr'), ld: hou('#ldBox tbody tr'),
                       ps2: hou('#ps2Box tbody tr'), ir: hou('#irBox tbody tr'),
                       btn: hou('#btnCfgBox tbody tr'), voice: hou('#voiceBox tbody tr') };
    dianTab('zongxian');
    jie.ye.zongxian = { kai: kai('zongxian'), ming: hou('#busCmdBox button') };
    // 点第一条总线命令，看输出区有没有回话
    var bc = document.querySelector('#busCmdBox button');
    if(bc) bc.click();
    dianTab('gongju');
    jie.ye.gongju = { kai: kai('gongju'), fw: !!document.getElementById('fwOut'),
                      music: !!document.getElementById('musicEl'),
                      // 序列编排（二次开发）
                      xu_lie: ['seqName','seqSaved','seqPick','seqBox','seqState']
                              .every(function(i){ return !!document.getElementById(i); }),
                      xu_lie_an_niu: ['btnSeqAdd','btnSeqRun','btnSeqStop','btnSeqSave',
                                      'btnSeqLoad','btnSeqDel','btnSeqClear','btnSeqLs']
                              .every(function(i){ return !!document.getElementById(i); }),
                      xu_lie_xuan_xiang: (document.getElementById('seqPick')||{options:[]}).options.length,
                      // 点一下「＋ 加入序列」，看步骤表真的长出一行
                      xu_lie_jia: (function(){
                        var b = document.getElementById('btnSeqAdd');
                        if(!b) return 'no-btn';
                        b.click();
                        var t = document.querySelectorAll('#seqBox table tr').length;
                        return t;   // 表头 + 1 步 = 2
                      })() };
    dianTab('caokong');
    jie.caokong_hui = kai('caokong');

    // /** 这条放在最后读：点完总线命令后 async 才写完 #busOut **/
    setTimeout(function(){
      var bo = document.getElementById('busOut');
      jie.bus_out = bo ? bo.textContent : '';
    }, 400);

    // —— 3D 画布：抓像素证明它真出图了（不是空画布）——
    jie.canvas_you = !!document.getElementById('armCv');
    var n0 = document.querySelectorAll('.tip').length;
    document.getElementById('btnRunAction').click();
    setTimeout(async function(){
      const tips = Array.from(document.querySelectorAll('.tip')).slice(n0);
      const run = tips.find(t=>/已下装|下装成功/.test(t.textContent));
      if(run) jie.run_btn = run.textContent;
      if(!calls.includes('/api/run_action')) jie.cuo.push('下装并执行没有发出请求');
      if(location.protocol === 'http:'){
        const check = (label, expected) => {
          const sent = calls.splice(0).join(',');
          if(sent !== expected) jie.cuo.push(label+'，实际请求 '+sent);
        };
        try{
          ST.chuan_kou.yi_lian = __MOCK.state.chuan_kou.yi_lian = true;
          calls.length = 0;
          const front = Array.from(document.querySelectorAll('#quickBox button')).find(b=>b.textContent==='前抓');
          front.click(); await wait(80); $('#btnStop').click(); await wait(450);
          check('快捷动作取消后仍有下发', '/api/run_named,/api/play_stop');
          $('#chkLive').checked = true;
          const slide = document.querySelector('#axisBox input[type=range]');
          function move(){
            slide.value = +slide.value + 1;
            slide.dispatchEvent(new Event('input', {bubbles:true}));
          }
          move(); await wait(350); check('实时下发对照', '/api/servo');
          move(); $('#btnStop').click(); await wait(350); check('停止后仍有下发', '/api/play_stop');
          move(); $('#chkLive').click(); await wait(350); check('取消实时仍有下发', '');
          dianTab('dongzuo'); $('#qGroup').value = '3'; $('#zGroup').value = '5';
          $('#btnRunOn').click(); await wait(100); $('#btnStopAll').click(); await wait(1250);
          check('在线停止后仍有下发', '/api/play,/api/play_stop');
          jie.control = true;
        }catch(e){ jie.cuo.push('控制回归未完成 '+e); }
      }
      var pre = document.createElement('pre');
      pre.id = '__diag';
      pre.textContent = JSON.stringify(jie);
      document.body.appendChild(pre);
      // /** 页面把诊断结果回传本地小服务。
      //     注意：静态预览页把 window.fetch 整个 mock 掉了，必须用 sendBeacon/XHR **/
      try{
        var wb = JSON.stringify(jie);
        if(navigator.sendBeacon){
          navigator.sendBeacon('/__diag', new Blob([wb], {type:'application/json'}));
        } else {
          var x = new XMLHttpRequest(); x.open('POST','/__diag',true); x.send(wb);
        }
      }catch(e){}
    }, 600);
  }, 120);
})();
</script>
"""

HANG = []


def shu_chu(wen=""):
    # /** 同时进报告缓冲与控制台 **/
    HANG.append(wen)
    try:
        print(wen)
    except Exception:
        pass


def zhao_liu_lan_qi():
    for c in EDGE_HOU_XUAN:
        if os.path.exists(c):
            return c
    return None


def zhu_ru():
    s = io.open(YUAN, "r", encoding="utf-8").read()
    s = s.replace("</body>", DIAG + "</body>", 1)
    io.open(LIN, "w", encoding="utf-8").write(s)
    # /** 同一份页面再来一个"只有 3D"的版本，专门用来出模型预览图（不带诊断脚本，姿态是干净的默认值）**/
    s3 = io.open(YUAN, "r", encoding="utf-8").read()
    io.open(LIN3, "w", encoding="utf-8").write(s3.replace("</head>", JIAN_3D + "</head>", 1))


def pao(bin, can):
    r = subprocess.run([bin] + can, capture_output=True, text=True, timeout=240,
                       encoding="utf-8", errors="replace")
    return r.stdout or ""


def qu_diag(bin_lan, chao_shi=120):
    # /**
    #  * 取页面诊断结果。
    #  * 注意：本机 Edge 的新版无头模式 **--dump-dom 不出任何东西**（--screenshot 正常），
    #  * 所以这里绕开它：本地起一个小服务，让 Edge 打开 http://127.0.0.1:port/，
    #  * 页面算完诊断后主动 POST 回 /__diag，我们再取回来（同源，不会被 CORS 拦）。
    #  **/
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    ye_mian = io.open(LIN, "r", encoding="utf-8").read().encode("utf-8")
    jie_guo = {}
    dao_le = threading.Event()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(ye_mian)))
            self.end_headers()
            self.wfile.write(ye_mian)

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            jie_guo["json"] = self.rfile.read(n).decode("utf-8", "replace")
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")
            dao_le.set()

    fu = ThreadingHTTPServer(("127.0.0.1", 0), H)
    duan = fu.server_address[1]
    threading.Thread(target=fu.serve_forever, daemon=True).start()

    p = subprocess.Popen([bin_lan, "--headless=new", "--no-first-run",
                          "--use-gl=angle", "--use-angle=swiftshader",
                          "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist",
                          "--user-data-dir=" + os.path.join(MU_LU, "_edge_tmp"),
                          "--window-size=1600,1400",
                          "--virtual-time-budget=30000",
                          "http://127.0.0.1:%d/" % duan],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        dao_le.wait(chao_shi)
    finally:
        try:
            p.kill()
        except Exception:
            pass
        fu.shutdown()
        fu.server_close()
    return jie_guo.get("json", "")


def qing_li():
    # /** 收尾：删掉中间文件与无头浏览器的临时 profile **/
    for n in ("_diag_preview.html", "_diag_dom.html", "_3d_preview.html"):
        p = os.path.join(MU_LU, n)
        if os.path.exists(p):
            os.remove(p)
    for n in ("_edge_tmp", "_edge_tmp2", "_edge_tmp3"):
        p = os.path.join(MU_LU, n)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)


def main():
    shu_chu("=" * 60)
    shu_chu(" Jibot 上位机 · 界面无头自查")
    shu_chu("=" * 60)

    bin_lan = zhao_liu_lan_qi()
    if not bin_lan:
        shu_chu("!! 没找到 Edge/Chrome，跳过")
        return 1
    if not os.path.exists(YUAN):
        shu_chu("!! 没找到 preview.html，先跑 python make_preview.py")
        return 1

    zhu_ru()
    wb = qu_diag(bin_lan)
    if not wb:
        shu_chu("!! 没拿到页面回传的诊断结果（页面可能报错，检查 preview.html）")
        return 1
    jie = json.loads(wb)

    cuo = []
    shu_chu("\n[1] 六个轴（默认动作）")
    shu_chu("  共 %d 条" % jie["n_zhou"])
    for z in jie["zhou"]:
        shu_chu("   轴%d  范围 %d~%d  disabled=%s  初值=%s  数字框=%s"
                % (z["zhou"], z["min"], z["max"], z["disabled"], z["val0"], z["nm0"]))
        shu_chu("        %s" % z["txt"].strip())

    shu_chu("\n[2] 逐条拖动（换一个值，看滑块 / 数字框 / 读数是否都跟着走）")
    for h in jie["hua"]:
        ok = (h["want"] == h["gotRange"] == h["gotNum"])
        if not ok:
            cuo.append("轴%d" % h["zhou"])
        shu_chu("   轴%d  目标 %s → 滑块 %s / 数字框 %s   %s"
                % (h["zhou"], h["want"], h["gotRange"], h["gotNum"], "OK" if ok else "!!"))
        shu_chu("        %s" % h["jt"].strip())

    shu_chu("\n[3] 点【前抓】后页面是否只显示前抓的数据")
    q = jie.get("qianzhua") or {}
    if not q.get("clicked"):
        cuo.append("动作列表里找不到前抓")
        shu_chu("   !! 没在动作列表里找到『前抓』")
    else:
        shu_chu("   标题：%s    范围：%s" % (q["title"], q["meta"]))
        shu_chu("   帧表 %d 行（列：%s）" % (q["n_zhen"], " / ".join(jie["zhen_biao"])))
        for hang in q["zhen_hang"]:
            shu_chu("     %s" % hang)
        for z in q["zhou"]:
            shu_chu("     轴%d  PWM=%s  %s" % (z["zhou"], z["pwm"], z["txt"].strip()))
        if q["n_zhen"] != 5:
            cuo.append("前抓帧表行数不是 5")

    shu_chu("\n[4] 机械臂渲染（画布 %s，实体像素采样 %s 个）"
            % (jie["cv"], jie["cv_pix"]))
    for ln in jie["cv_art"].rstrip("\n").split("\n"):
        shu_chu("   |" + ln)
    if jie["cv_pix"] < 300:
        cuo.append("机械臂画布几乎没画出东西（实体像素 %s）" % jie["cv_pix"])
    shu_chu("   四个视角都点过了（后为实体像素数）：%s" % "  ".join(jie["v3"]))
    for yi in jie["v3"]:
        if yi.split(":")[-1] in ("ERR", "0"):
            cuo.append("视角 %s 没画出东西" % yi)
    shu_chu("   点【演一遍】：按钮=\"%s\"，帧表高亮组号=%s"
            % (jie["play_txt"], jie["play_zhen"]))
    if "演一遍中" not in jie["play_txt"]:
        cuo.append("【演一遍】没进入播放态")
    if jie["play_zhen"] in ("-", "", None):
        cuo.append("播放时帧表没有高亮当前帧")
    shu_chu("   点【下装并执行】后的提示：%s" % jie.get("run_btn", "-"))
    if not ("已下装" in (jie.get("run_btn") or "") or "下装成功" in (jie.get("run_btn") or "")):
        cuo.append("【下装并执行】点了没反应（按钮没绑事件或没提示）")

    shu_chu("\n[5] 版面")
    shu_chu("   抓放快捷键 %d 个：%s" % (jie["n_kuai"], " ".join(jie["kuai"])))
    shu_chu("   舵机偏差默认 %d 行（应为 6）" % jie["n_steer"])
    shu_chu("   关键元素：%s" % jie["you_shitu"])
    shu_chu("   关节读数：%s" % jie["kv"])
    shu_chu("   关键按钮：%s" % jie["anNiu"])

    if jie["n_zhou"] != 6:
        cuo.append("轴数不是 6")
    if jie["n_steer"] != 6:
        cuo.append("偏差表行数不是 6")
    if not jie["you_shitu"]["armCv"]:
        cuo.append("没有机械臂画布")
    if jie["you_shitu"]["vPhoto"] or jie["you_shitu"]["svgPhoto"]:
        cuo.append("还有实拍视图残留")
    if jie["you_shitu"]["svgSide"] or jie["you_shitu"]["svgTop"]:
        cuo.append("还留着旧的线条视图")
    if not jie.get("control"):
        cuo.append("未完成模拟连接检查")
    cuo.extend(jie["cuo"])

    shu_chu("\n[6] 3D 画布（运动学实体模型）")
    shu_chu("   #armCv 存在=%s，实心像素 %s 个" % (jie.get("canvas_you"), jie.get("cv_pix")))
    if not jie.get("canvas_you"):
        cuo.append("找不到 #armCv 画布")
    if (jie.get("cv_pix") or 0) < 300:
        cuo.append("3D 画布没画出东西（实体像素 %s）" % jie.get("cv_pix"))

    shu_chu("\n[7] 新增面板（对齐Zide 的那 5 个 Tab）")
    shu_chu("   顶部 Tab %d 个、面板 %d 个" % (jie.get("tab_shu", 0), jie.get("pane_shu", 0)))
    if jie.get("tab_shu") != 6 or jie.get("pane_shu") != 6:
        cuo.append("Tab/面板数量不是 6 个")
    ye = jie.get("ye") or {}

    def _ye(tp, miao, yao_qiu):
        # /** yao_qiu: {键: 期望值}；-1 表示只要 > 0 **/
        d = ye.get(tp) or {}
        if not d.get("kai"):
            cuo.append("面板『%s』点不开" % miao)
            shu_chu("   !! %s 面板点开失败" % miao)
            return
        ji = []
        for k, want in yao_qiu.items():
            got = d.get(k, -1)
            ok = (got > 0) if want == -1 else (got == want)
            if not ok:
                cuo.append("%s.%s=%s(应为 %s)" % (miao, k, got, want))
            ji.append("%s=%s%s" % (k, got, "" if ok else "!!"))
        shu_chu("   %-6s %s" % (miao, "  ".join(ji)))

    _ye("dongzuo", "动作组", {"hang": 10})
    _ye("peizhi", "配置", {"steer": 32, "dgt": 16, "global": 3})
    _ye("kuozhan", "扩展", {"cy": 16, "ld": 64, "ps2": 16, "ir": 63, "btn": 27, "voice": -1})
    _ye("zongxian", "总线", {"ming": -1})
    d = ye.get("gongju") or {}
    if not d.get("kai"):
        cuo.append("面板『工具』点不开")
    if not (d.get("fw") and d.get("music")):
        cuo.append("工具面板缺固件输出区或音乐控件")
    shu_chu("   工具  固件输出区=%s  音乐播放器=%s" % (d.get("fw"), d.get("music")))
    if not d.get("xu_lie"):
        cuo.append("工具面板缺序列编排控件（seqName/seqPick/seqBox…）")
    if not d.get("xu_lie_an_niu"):
        cuo.append("工具面板缺序列编排按钮（btnSeqAdd…）")
    if (d.get("xu_lie_xuan_xiang") or 0) < 10:
        cuo.append("序列动作下拉框没填上动作（%s 项，应为 10）" % d.get("xu_lie_xuan_xiang"))
    if d.get("xu_lie_jia") != 2:
        cuo.append("点「＋加入序列」后步骤表没长出一行（行数=%s，应为 2=表头+1步）"
                   % d.get("xu_lie_jia"))
    shu_chu("   工具  序列控件=%s 序列按钮=%s 动作下拉=%s 项 加入后表格行数=%s"
            % (d.get("xu_lie"), d.get("xu_lie_an_niu"),
               d.get("xu_lie_xuan_xiang"), d.get("xu_lie_jia")))
    if not jie.get("caokong_hui"):
        cuo.append("切回『操控』后面板没恢复显示")
    shu_chu("   切回操控面板：%s" % ("正常" if jie.get("caokong_hui") else "!!"))
    bo = (jie.get("bus_out") or "").replace("\n", " / ")
    shu_chu("   点总线命令后输出区：%s" % bo[:120])
    if "已发" not in bo:
        cuo.append("总线命令点了没反应（#busOut 没回话）")

    # 截图：同一份带诊断的页面，等虚拟时间跑完再拍
    # 注意：**不能加 --disable-gpu**，否则 WebGL 那一层不会被合成进截图
    for _p in (JPG, JPG3):          # /** 先删旧图：不然"等文件出现"的循环会立刻放行，拿到上一版的图 **/
        if os.path.exists(_p):
            os.remove(_p)
    pao(bin_lan, ["--headless=new", "--no-first-run",
                  "--use-gl=angle", "--use-angle=swiftshader",
                  "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist",
                  "--user-data-dir=" + os.path.join(MU_LU, "_edge_tmp2"),
                  "--window-size=1600,1400", "--hide-scrollbars",
                  "--virtual-time-budget=30000", "--screenshot=" + JPG,
                  "file:///" + LIN.replace("\\", "/")])
    for _ in range(120):          # 无头 Edge 有时进程先退出、截图稍后才落盘
        if os.path.exists(JPG) and os.path.getsize(JPG) > 1000:
            break
        time.sleep(0.5)
    shu_chu("\n   截图：%s" % ("已生成 " + os.path.basename(JPG) if os.path.exists(JPG) else "生成失败"))
    pao(bin_lan, ["--headless=new", "--no-first-run",
                  "--use-gl=angle", "--use-angle=swiftshader",
                  "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist",
                  "--user-data-dir=" + os.path.join(MU_LU, "_edge_tmp3"),
                  "--window-size=1180,740", "--hide-scrollbars",
                  "--virtual-time-budget=25000", "--screenshot=" + JPG3,
                  "file:///" + LIN3.replace("\\", "/")])
    for _ in range(120):          # 无头 Edge 有时进程先退出、截图稍后才落盘
        if os.path.exists(JPG3) and os.path.getsize(JPG3) > 1000:
            break
        time.sleep(0.5)
    shu_chu("   3D 模型：%s" % ("已生成 " + os.path.basename(JPG3) if os.path.exists(JPG3) else "生成失败"))

    shu_chu("\n" + "=" * 60)
    if cuo:
        shu_chu(" 结果：有问题 -> %s" % "；".join(cuo))
    else:
        shu_chu(" 结果：全部通过（6 条轴都能调、页面只显示当前动作、机械臂是实体渲染）")
    shu_chu("=" * 60)

    io.open(BAO, "w", encoding="utf-8").write("\n".join(HANG) + "\n")
    qing_li()
    return 1 if cuo else 0


if __name__ == "__main__":
    sys.exit(main())
