import html, runpy, subprocess, sys, io, os
from pathlib import Path

ROOT = Path(r"C:\Users\kk蒂大王a\Desktop\刘衡慧_C4_交付")
KIT = ROOT / "source" / "campus-notice-kit"
RUNS = ROOT / "source" / "runs"

def run_case(name, inp, outdir):
    r = subprocess.run([sys.executable, str(KIT / "scripts/notice_build.py"), str(inp),
                        "-o", str(outdir), "--today", "2026-12-01"],
                       capture_output=True, text=True, encoding="utf-8", cwd=str(KIT))
    (RUNS / (name + "_console.txt")).write_text(r.stdout, encoding="utf-8")
    return r.stdout.strip(), r.returncode

ok_console, ok_code = run_case("demo_formal", KIT / "examples/notice_input.json", RUNS / "final")
bad_console, bad_code = run_case("demo_bad", KIT / "examples/notice_input_bad.json", RUNS / "bad")

formal = (RUNS / "final" / "正式通知.md").read_text(encoding="utf-8")
chat = (RUNS / "final" / "群聊短版.txt").read_text(encoding="utf-8")
remind = (RUNS / "final" / "提醒时间线.md").read_text(encoding="utf-8")
report = (RUNS / "bad" / "体检报告.md").read_text(encoding="utf-8")

def pre(t):
    return html.escape(t)

CSS = """
body{margin:0;background:#eef1f5;font-family:"Microsoft YaHei","PingFang SC",sans-serif;padding:28px 34px;color:#1f2430;}
.wrap{width:1180px;margin:0 auto;}
h1{font-size:26px;margin:0 0 4px;}
.sub{color:#5b6475;font-size:14px;margin-bottom:20px;}
.row{display:flex;gap:18px;align-items:flex-start;}
.col{flex:1;}
.card{background:#fff;border-radius:12px;box-shadow:0 2px 10px rgba(20,30,60,.08);padding:16px 18px;margin-bottom:16px;}
.card h2{font-size:15px;margin:0 0 10px;color:#2b3a55;letter-spacing:.5px;}
.term{background:#1b2230;color:#d8e2f0;border-radius:10px;padding:14px 16px;font-family:Consolas,monospace;font-size:13px;line-height:1.65;white-space:pre-wrap;}
.green{color:#7fd88f;}.red{color:#ff8f8f;}.amber{color:#ffd479;}
.doc{font-size:13.5px;line-height:1.9;white-space:pre-wrap;border-left:3px solid #4a7cf7;padding-left:14px;}
.chat{background:#e9f0ff;border-radius:10px;padding:12px 14px;font-size:13.5px;line-height:1.8;white-space:pre-wrap;}
.tag{display:inline-block;font-size:11px;padding:2px 8px;border-radius:20px;background:#e6ecf7;color:#3d5680;margin-left:6px;}
"""

BODY = f"""
<div class="wrap">
  <h1>campus-notice-kit · 校园通知工坊 <span class="tag">C4 demo</span></span></h1>
  <div class="sub">输入一份要素 JSON → 8 项体检打分 → 输出正式通知 / 群聊短版 / 提醒时间线　｜　Python 3.13.18 · Windows · 无第三方依赖</div>
  <div class="row">
    <div class="col" style="flex:1.05">
      <div class="card">
        <h2>① 正常样例运行（退出码 {ok_code}）</h2>
        <div class="term">{pre(ok_console)}</div>
      </div>
      <div class="card">
        <h2>② 写残的样例被拦下（退出码 {bad_code}，只输出体检报告）</h2>
        <div class="term">{pre(bad_console)}</div>
      </div>
      <div class="card">
        <h2>③ 群聊短版（{len(chat.replace(chr(10), ''))} 字，一屏读完）</h2>
        <div class="chat">{pre(chat)}</div>
      </div>
    </div>
    <div class="col">
      <div class="card">
        <h2>④ 生成的正式通知（可直接贴群公告）</h2>
        <div class="doc">{pre(formal)}</div>
      </div>
      <div class="card">
        <h2>⑤ 提醒时间线（复制即发）</h2>
        <div class="doc" style="border-left-color:#e5a13a;">{pre(remind)}</div>
      </div>
    </div>
  </div>
</div>
"""

page = f"<!doctype html><html><head><meta charset='utf-8'><style>{CSS}</style></head><body>{BODY}</body></html>"
out = RUNS / "demo.html"
out.write_text(page, encoding="utf-8")
print("html:", out)
print("ok_code", ok_code, "bad_code", bad_code)

