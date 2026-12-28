#!/usr/bin/env python3
"""월요일 아침: 담당자별 '지난주 내 캠페인 성과 + 게재 지면 이미지'를 슬랙 DM으로.
weekly.yml에서 실행. 금액 없음. 담당 미지정 캠페인은 #광고현황에 숫자만 요약.
환경변수 WEEKLY_ONLY=이름 이면 그 사람에게만(테스트용).
"""
import asyncio, json, os, sys, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import slack_util as S
import ops_common as O
import bot_preview as P

STATUS_CH = "C0CTE6MGG86"


def md(d):
    return f"{int(d[5:7])}/{int(d[8:10])}"


def n(x):
    return f"{int(x or 0):,}"


def week_stats(cid, since, until):
    try:
        r = P.g(f"{cid}/insights", fields="impressions,reach,inline_link_clicks,inline_link_click_ctr,actions", time_range={"since": since, "until": until})
    except Exception as e:
        print("insights fail", cid, e); return None
    if not r or not r[0].get("impressions"):
        return None
    r = r[0]
    acts = {a["action_type"]: float(a.get("value", 0)) for a in r.get("actions", []) or []}
    lead = next((int(acts[k]) for k in ("lead", "onsite_conversion.lead_grouped", "offsite_conversion.fb_pixel_lead", "leadgen_grouped") if acts.get(k)), 0)
    return {"leads": lead, "reach": r.get("reach"), "impr": r.get("impressions"), "clicks": r.get("inline_link_clicks"), "ctr": float(r.get("inline_link_click_ctr") or 0)}


def top_ad(cid):
    ads = P.g(f"{cid}/ads", fields="id,name,effective_status,creative{id}", limit=50)
    ads.sort(key=lambda a: a.get("effective_status") != "ACTIVE")
    return ads[0] if ads else None


async def main():
    N = O.now()
    mon = N.date() - dt.timedelta(days=N.weekday() + 7)   # 지난주 월요일
    sun = mon + dt.timedelta(days=6)
    since, until = mon.isoformat(), sun.isoformat()
    camps, _, meta = O.campaigns(N.date().isoformat())
    # 지난주에 노출이 있었던 캠페인
    ran = [c for c in camps if any(since <= x.get("date", "") <= until and x.get("impressions", 0) > 0 for x in c.get("daily") or [])]
    by_mgr = {}
    for c in ran:
        by_mgr.setdefault(c["manager"] or "", []).append(c)
    only = os.environ.get("WEEKLY_ONLY", "").strip()
    head_period = f"{md(since)}~{md(until)}"
    unassigned = by_mgr.pop("", [])
    for mgr, cs in sorted(by_mgr.items()):
        if only and O.plain_name(only) != mgr:
            continue
        uid = os.environ.get("WEEKLY_TO") or O.slack_id(mgr)  # WEEKLY_TO: 테스트로 다른 사람에게
        if not uid:
            unassigned += cs; continue
        dm = S.api("conversations.open", {"users": uid}).get("channel", {}).get("id")
        if not dm:
            print("DM 열기 실패", mgr); continue
        lines, ads = [], []
        for c in sorted(cs, key=lambda c: c["name"]):
            st = week_stats(c["id"], since, until)
            if not st:
                continue
            onoff = "🟢" if c.get("status") == "active" else "⏸️"
            lines.append(f"{onoff} *{c['name']}*\n    🎯 잠재고객 *{n(st['leads'])}*  ·  👀 도달 {n(st['reach'])}  ·  노출 {n(st['impr'])}  ·  👆 클릭 {n(st['clicks'])} ({st['ctr']:.2f}%)")
            try:
                a = top_ad(c["id"])
                if a:
                    ads.append({"camp": c["name"], "ad": a, "on": a.get("effective_status") == "ACTIVE", "camp_on": c.get("status") == "active"})
            except Exception as e:
                print("ad fail", e)
        if not lines:
            continue
        text = f"📊 *{mgr}님 지난주 캠페인 성과* ({head_period}) · {len(lines)}개\n\n" + "\n\n".join(lines) + "\n\n_광고주 보고에 그대로 쓰셔도 돼요 · 금액 제외_"
        S.api("chat.postMessage", {"channel": dm, "text": text, "unfurl_links": False})
        if ads:
            files = await P.render(ads[:10])
            if files:
                S.upload(dm, None, [str(f) for f in files], comment=f"🖼️ 캠페인별 게재 지면 ({len(files)}개)")
    if unassigned and not only:
        rows = []
        for c in sorted(unassigned, key=lambda c: c["name"]):
            st = week_stats(c["id"], since, until)
            if st:
                rows.append(f"• {c['name']} — 잠재고객 {n(st['leads'])} · 노출 {n(st['impr'])}")
        if rows:
            S.api("chat.postMessage", {"channel": STATUS_CH, "unfurl_links": False,
                  "text": f"📊 *지난주 성과 — 담당 미지정 캠페인* ({head_period})\n" + "\n".join(rows[:40]) + "\n_담당을 지정하면 다음 주부터 담당자에게 DM으로 가요: `담당 이름: 캠페인명`_"})


if __name__ == "__main__":
    asyncio.run(main())
