#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""campus-notice-kit / notice_build.py  --  v3
输入一份要素 JSON，先体检、再渲染三份通知文案。
用法：
    python notice_build.py examples/notice_input.json -o out/
    python notice_build.py examples/notice_input.json -o out/ --today 2026-12-01
v2 变更：修目的句标点、备注移尾、群聊版压到 120 字内、提醒文案去重、actions 兼容字符串、新增 --today 复现参数。
v3 变更：短活动名剥掉「组织/举办/开展」、提醒文案改写成完整句子（修「明天截止截止」「。，有问题找我」等语病）、无截止时间时提醒改用「活动开始」口径。
"""

import argparse
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TPL = ROOT / "references" / "templates"

REQUIRED = [
    ("title", "通知标题（干什么事）"),
    ("organizer", "落款单位（谁发的）"),
    ("audience", "接收对象（发给谁）"),
    ("time_start", "活动时间（年月日+时分）"),
    ("place", "活动地点"),
    ("actions", "参加要求（至少 1 条）"),
    ("signup", "报名方式（怎么报名）"),
    ("contact", "联系人（有事找谁）"),
]

TIME_FMT = "%Y-%m-%d %H:%M"
TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
WEEK = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
ACTION_VERB = re.compile(r"(请|需|须|务必|携带|提交|填写|准时|提前|穿着|扫码|到场|准备|报名|加入)")


def cn_date(dt):
    return "{}年{}月{}日".format(dt.year, dt.month, dt.day)


def cn_datetime(s):
    dt = datetime.strptime(s, TIME_FMT)
    return "{}年{}月{}日（{}）{:02d}:{:02d}".format(
        dt.year, dt.month, dt.day, WEEK[dt.weekday()], dt.hour, dt.minute)


def has(v):
    if v is None:
        return False
    if isinstance(v, str):
        return bool(v.strip())
    if isinstance(v, (list, tuple)):
        return len(v) > 0
    return True


def as_list(v):
    """actions 允许传字符串（用换行/分号分隔），统一成列表。"""
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return [str(x).strip() for x in v if str(x).strip()]
    return [x.strip() for x in re.split(r"[；;\n]", str(v)) if x.strip()]


def short_name(title):
    """把「关于（组织/举办/开展）……的通知」剥成短活动名，给群聊/提醒用。"""
    t = re.sub(r"^关于", "", title).replace("的通知", "").replace("通知", "")
    t = re.sub(r"^(组织|举办|开展|召开|进行)", "", t)
    t = t.strip(" ，,。")
    return t if len(t) <= 20 else t[:20] + "…"


def do_line(signup):
    """把「在社区群接龙表填写姓名+学号」这类报名方式说成一句能独立读的话。"""
    s = (signup or "").strip().rstrip("。")
    if not s:
        return "需要参加的尽快联系我"
    return s if re.match(r"^(请|需)", s) else "请" + s


def check(data, today):
    rows = []
    errors = 0
    for key, label in REQUIRED:
        ok = has(data.get(key))
        if not ok:
            errors += 1
        rows.append(("OK" if ok else "缺", label, "" if ok else "缺这一项，收件人无法判断该做什么"))

    warnings = 0
    ts = (data.get("time_start") or "").strip() if has(data.get("time_start")) else None
    if ts:
        if not TIME_RE.match(ts):
            warnings += 1
            rows.append(("提醒", "时间格式", "请写成 2026-12-10 19:00（年-月-日 时:分）"))
        else:
            dt = datetime.strptime(ts, TIME_FMT)
            if dt < today:
                warnings += 1
                rows.append(("提醒", "时间已过去", "活动时间早于今天，确认年份/日期有没有写错"))
            if dt.hour >= 22 or dt.hour < 7:
                warnings += 1
                rows.append(("提醒", "时间点不合适", "22:00 之后或 7:00 之前发活动，到场率通常很低"))

    place = (data.get("place") or "").strip()
    if place and ("待定" in place or "另行通知" in place):
        warnings += 1
        rows.append(("提醒", "地点含糊", "地点没定会让一半人来私聊问，能定就定下来"))

    acts = as_list(data.get("actions"))
    for i, a in enumerate(acts, 1):
        if not ACTION_VERB.search(a):
            warnings += 1
            rows.append(("提醒", "要求第{}条缺动作".format(i), "写成「请+动作」，例如「请携带学生证」"))

    dl = (data.get("deadline") or "").strip()
    if not dl:
        warnings += 1
        rows.append(("提醒", "没有报名截止", "没有截止时间，大家都会拖到最后一天"))
    else:
        try:
            dl_dt = datetime.strptime(dl, TIME_FMT)
            if ts and TIME_RE.match(ts):
                if dl_dt > datetime.strptime(ts, TIME_FMT):
                    warnings += 1
                    rows.append(("提醒", "截止晚于活动", "报名截止应早于活动开始"))
            if dl_dt < today:
                warnings += 1
                rows.append(("提醒", "截止已过", "截止时间早于今天，这条通知发出去已经报不上了"))
        except ValueError:
            warnings += 1
            rows.append(("提醒", "截止时间格式不对", "同样写成 2026-12-08 20:00"))

    passed = len(REQUIRED) - errors
    score = max(0, round(passed / len(REQUIRED) * 100) - 5 * errors - 2 * warnings)
    return score, rows, errors, warnings


def render(tpl_name, ctx):
    tpl = (TPL / tpl_name).read_text(encoding="utf-8")
    for k, v in ctx.items():
        tpl = tpl.replace("{{%s}}" % k, str(v))
    return tpl


def build(data, today):
    ts = data["time_start"].strip()
    dt = datetime.strptime(ts, TIME_FMT)
    acts = as_list(data["actions"])
    signup = (data.get("signup") or "").strip()
    deadline = (data.get("deadline") or "").strip()
    notes = (data.get("notes") or "").strip()
    contact = data["contact"].strip()
    sn = short_name(data["title"].strip())

    purpose = (data.get("purpose") or "").strip().rstrip("。")
    purpose_line = ("{}，现将有关事项通知如下：".format(purpose) if purpose
                    else "现将有关事项通知如下：")

    signup_line = ("{}，报名截止：{}。".format(signup, cn_datetime(deadline)) if deadline
                   else "{}。".format(signup))

    ctx = {
        "title": data["title"].strip(),
        "organizer": data["organizer"].strip(),
        "audience": data["audience"].strip(),
        "time_start": cn_datetime(ts),
        "place": data["place"].strip(),
        "actions_numbered": "\n".join("{}. {}".format(i, a) for i, a in enumerate(acts, 1)),
        "signup_line": signup_line,
        "contact": contact,
        "purpose_line": purpose_line,
        "notes_line": ("备注：{}。".format(notes.rstrip("。")) if notes else ""),
        "today_cn": cn_date(today),
    }
    formal = render("notice_formal.md", ctx)

    # 群聊版：压到 120 字内，一行一件事
    deadline_txt = ("截止 " + cn_datetime(deadline)) if deadline else "现场直接来"
    chat = "【{}】\n地点：{}\n时间：{}\n{}\n{}\n找{}".format(
        sn, data["place"].strip(), cn_datetime(ts), deadline_txt, signup, contact)
    ctx_chat = {"short_name": sn, "place": data["place"].strip(), "time": cn_datetime(ts),
                "deadline": deadline_txt, "signup": signup, "contact": contact}
    chat = render("notice_chat.txt", ctx_chat)

    # 提醒时间线：锚点=截止时间（有截止时），无截止则用活动开始
    if deadline:
        anchor = datetime.strptime(deadline, TIME_FMT)
        anchor_kind = "报名截止"
    else:
        anchor = dt
        anchor_kind = "活动开始"

    t3, t1, t0 = anchor - timedelta(days=3), anchor - timedelta(days=1), anchor
    half = dt - timedelta(minutes=30)
    d_anchor = cn_datetime(anchor.strftime(TIME_FMT))
    d_half = cn_datetime(half.strftime(TIME_FMT))
    rctx = {
        "title": sn,
        "anchor_label": "{} {}".format(anchor_kind, d_anchor),
        "t3_date": cn_date(t3),
        "t1_date": cn_date(t1),
        "t0_date": cn_date(t0),
        "t30_time": d_half,
        "t3_text": "【提醒】{}还有 3 天（{}）。{}有问题随时找我。".format(
            anchor_kind if anchor_kind == "报名截止" else "活动",
            d_anchor, do_line(signup) + "，"),
        "t1_text": ("【明天截止】{}的{}明天 {} 就截止。{}还没办的今天务必办完。".format(
            sn, anchor_kind, "{:02d}:{:02d}".format(anchor.hour, anchor.minute), do_line(signup) + "，")
            if anchor_kind == "报名截止" else
            "【明天开始】{}明天 {} 在{}，{}请提前到场。".format(
                sn, "{:02d}:{:02d}".format(anchor.hour, anchor.minute), data["place"].strip(), data["audience"].strip())),
        "t0_text": "【今天截止】{}，{}。".format(
            anchor_label_of(anchor_kind, anchor), do_line(signup)),
        "t30_text": "【半小时后开始】{}在{}开始，{}请提前到场。".format(
            sn, data["place"].strip(), data["audience"].strip()),
    }
    reminder = render("reminder_timeline.md", rctx)
    return formal, chat, reminder


def anchor_label_of(kind, anchor):
    if kind == "报名截止":
        return "今日 {} 报名截止".format("{:02d}:{:02d}".format(anchor.hour, anchor.minute))
    return "今天 {} 开始".format("{:02d}:{:02d}".format(anchor.hour, anchor.minute))


def main():
    ap = argparse.ArgumentParser(description="校园通知体检 + 三版本文案生成")
    ap.add_argument("input", help="要素 JSON 文件")
    ap.add_argument("-o", "--outdir", default="out", help="输出目录")
    ap.add_argument("--today", help="把「今天」固定成 YYYY-MM-DD，便于复现结果")
    args = ap.parse_args()

    today = (datetime.strptime(args.today, "%Y-%m-%d")
             if args.today else datetime.now())
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    score, rows, errors, warnings = check(data, today)

    print("要素体检：{} 分（{} 项必填，缺 {} 项，{} 条提醒）".format(score, len(REQUIRED), errors, warnings))
    for lvl, label, msg in rows:
        print("  [{}] {}{}".format(lvl, label, (" — " + msg) if msg else ""))

    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)
    md = ["# 要素体检报告", "", "| 项目 | 结果 | 说明 |", "|---|---|---|"]
    md += ["| {} | {} | {} |".format(r[1], r[0], r[2]) for r in rows]
    md += ["", "**得分：{} 分**（满分 100，低于 75 分不建议直接发出）".format(score)]
    (out / "体检报告.md").write_text("\n".join(md), encoding="utf-8")

    if errors > 0:
        print("\n有 {} 项必填要素缺失，先补齐再渲染正式通知（已输出体检报告）。".format(errors))
        sys.exit(2)

    formal, chat, reminder = build(data, today)
    (out / "正式通知.md").write_text(formal, encoding="utf-8")
    (out / "群聊短版.txt").write_text(chat, encoding="utf-8")
    (out / "提醒时间线.md").write_text(reminder, encoding="utf-8")
    print("\n群聊短版字数：{}（建议 ≤120）".format(len(chat.replace("\n", ""))))
    print("已生成：正式通知.md / 群聊短版.txt / 提醒时间线.md")


if __name__ == "__main__":
    main()
