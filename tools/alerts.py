#!/usr/bin/env python3
"""성과 이상 알림 + 종료 3일 전 알림 → 담당자 슬랙 DM (미지정이면 #광고현황).
meta.yml에서 30분마다 meta_fetch 다음에 실행. 같은 알림은 한 번만(ops/alerts_state.json). 금액 없음.
"""
import json, os, sys, urllib.parse, urllib.request, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import slack_util as S
import ops_common as O

STATUS_CH = "C0CTE6MGG86"  # #광고현황
CAL = "https://jh89492000.github.io/estimate/calendar/"
V = "v26.0"


def md(d):
    return f"{int(d[5:7])}/{int(d[8:10])}"


def graph(path, **p):
    p["access_token"] = os.environ["META_TOKEN"]
    p = {k: (v if isinstance(v, str) else json.dumps(v)) for k, v in p.items()}
    url = f"https://graph.facebook.com/{V}/{path}?" + urllib.parse.urlencode(p)
    out = []
    for _ in range(10):
        with urllib.request.urlopen(url, timeout=60) as r:
            d = json.load(r)
        out += d.get("data", [])
        url = (d.get("paging") or {}).get("next")
        if not url:
            break
    return out


def main():
    N = O.now()
    if not (8 <= N.hour < 21):
        print("알림 시간 아님"); return
    today = N.date().isoformat()
    y1 = (N.date() - dt.timedelta(days=1)).isoformat()
    y2 = (N.date() - dt.timedelta(days=2)).isoformat()
    state = O.load("ops/alerts_state.json", {})
    # 30일 지난 기록 정리
    old = (N.date() - dt.timedelta(days=30)).isoformat()
    state = {k: v for k, v in state.items() if v >= old}
    camps, items, meta = O.campaigns(today)
    lv = O.live(camps, meta)
    alerts = []  # (key, manager, text)

    for c in lv:
        day = {x["date"]: x for x in c.get("daily") or []}
        a, b = day.get(y1, {}), day.get(y2, {})
        # ① 잠재고객 이틀 연속 0건 (노출은 충분한데)
        if c.get("result_label") == "잠재고객" and a.get("impressions", 0) >= 300 and b.get("impressions", 0) >= 300 \
                and "leads" in a and a.get("leads", 0) == 0 and b.get("leads", 0) == 0:
            alerts.append((f"zero:{c['id']}:{y1}", c, f"🚨 *잠재고객 이틀 연속 0건*\n*{c['name']}*\n{md(y2)} 노출 {b.get('impressions',0):,} · {md(y1)} 노출 {a.get('impressions',0):,} — 소재·타겟·폼을 확인해 주세요."))
        # ② CTR 급락: 어제 CTR이 직전 7일 평균의 절반 미만
        prev = [day[d] for d in sorted(day) if y1 > d >= (N.date() - dt.timedelta(days=8)).isoformat() and "clicks" in day[d]]
        pi, pc = sum(x["impressions"] for x in prev), sum(x["clicks"] for x in prev)
        if "clicks" in a and a.get("impressions", 0) >= 1000 and pi >= 3000 and pc > 0:
            ctr_y, ctr_p = a["clicks"] / a["impressions"] * 100, pc / pi * 100
            if ctr_y < ctr_p * 0.5:
                alerts.append((f"ctr:{c['id']}:{y1}", c, f"📉 *CTR 급락*\n*{c['name']}*\n{md(y1)} CTR {ctr_y:.2f}% (직전 7일 평균 {ctr_p:.2f}%) — 소재 피로도·노출 지면을 확인해 주세요."))

    # ③ 광고 거부·오류
    try:
        accts = [a.strip() if a.strip().startswith("act_") else "act_" + a.strip() for a in (os.environ.get("META_AD_ACCOUNTS") or "").split(",") if a.strip()] or ["act_460966095767035"]
        live_ids = {c["id"] for c in camps if c.get("status") == "active"}
        byid = {c["id"]: c for c in camps}
        for act in accts:
            for ad in graph(f"{act}/ads", fields="id,name,effective_status,campaign_id,issues_info{error_summary,error_message}", limit=200,
                            filtering=[{"field": "effective_status", "operator": "IN", "value": ["DISAPPROVED", "WITH_ISSUES"]}]):
                if ad.get("campaign_id") not in live_ids:
                    continue
                c = byid[ad["campaign_id"]]
                why = "; ".join(i.get("error_summary") or i.get("error_message") or "" for i in ad.get("issues_info") or []).strip("; ")
                lab = "광고 거부됨" if ad["effective_status"] == "DISAPPROVED" else "광고 오류"
                alerts.append((f"issue:{ad['id']}:{ad['effective_status']}", c, f"⛔ *{lab}*\n*{c['name']}* · {ad.get('name','')}" + (f"\n사유: {why[:200]}" if why else "") + "\n광고관리자에서 확인해 주세요."))
    except Exception as e:
        print("광고 상태 확인 실패", e)

    # ④ 종료 3일 전 (오전 9시 이후)
    if N.hour >= 9:
        d3 = (N.date() + dt.timedelta(days=3)).isoformat()
        seen = set()
        for c in lv:
            if c.get("end") == d3:
                seen.add(id(c.get("item")) if c.get("item") else None)
                alerts.append((f"end:{c['id']}:{d3}", c, f"⏰ *3일 뒤 종료* ({md(d3)})\n*{c['name']}*\n연장 여부를 광고주와 미리 확인해 주세요."))
        for i in items:
            if i.get("end") == d3 and O.item_status(i, today) in ("run", "pause") and id(i) not in seen:
                c = {"name": f"{i.get('site','')} {i.get('media','')}".strip(), "manager": O.plain_name(i.get("manager", "")), "id": str(i.get("id"))}
                alerts.append((f"end:item:{i.get('id')}:{d3}", c, f"⏰ *3일 뒤 종료* ({md(d3)})\n*{c['name']}*\n연장 여부를 광고주와 미리 확인해 주세요."))

    # 받는 사람별로 한 메시지에 묶어서 보냄
    groups = {}
    for key, c, text in alerts:
        if key in state:
            continue
        uid = O.slack_id(c.get("manager", "")) or STATUS_CH
        groups.setdefault(uid, []).append((key, c, text))
    sent = 0
    for uid, lst in groups.items():
        body = "\n\n".join(t for _, _, t in lst)
        if uid == STATUS_CH:
            body = f"🔔 *담당 미지정 캠페인 알림 {len(lst)}건*\n\n" + body + "\n\n_`담당 이름: 캠페인명`으로 지정하면 다음부터 담당자 DM으로 가요._"
        else:
            body = f"🔔 *내 캠페인 알림 {len(lst)}건*\n\n" + body
        r = S.api("chat.postMessage", {"channel": uid, "text": (body + f"\n<{CAL}|📆 캘린더>")[:3900], "unfurl_links": False})
        if r.get("ok"):
            for key, _, _ in lst:
                state[key] = today
            sent += len(lst)
    O.save("ops/alerts_state.json", state)
    print("알림", sent, "건 / 후보", len(alerts))


if __name__ == "__main__":
    main()
