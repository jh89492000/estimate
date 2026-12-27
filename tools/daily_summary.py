#!/usr/bin/env python3
"""#광고현황 일일 요약 텍스트를 만든다 (금액 없음).
사용: python3 tools/daily_summary.py [YYYY-MM-DD]  → 표준출력에 슬랙 메시지
"""
import json, re, sys, datetime as dt
from pathlib import Path
from collections import OrderedDict

ROOT = Path(__file__).resolve().parent.parent
TITLES = "팀장님|팀장|실장님|실장|본부장님|본부장|부장님|부장|이사님|이사|대표님|대표|과장|차장|상무"
NOISE = r"\s*(재송출\d*|신규|시간설정|사이드|기존영상|이미지\S*|홈페이지\S*|추가건|영상|-\s*예산 수정)(?=\s|$)"
DOW = "월화수목금토일"


def load(p, default):
    try:
        return json.loads((ROOT / p).read_text(encoding="utf-8"))
    except Exception:
        return default


def parse_name(n):
    x = re.sub(NOISE, " ", str(n or ""))
    x = re.sub(r"\s*\d+\s*$", "", x)
    x = re.sub(r"[_\s]+", " ", x).strip()
    m = re.match(rf"^(.*\S)\s+([가-힣]{{2,3}})\s*({TITLES})$", x)
    if m:
        return m[1], m[2]
    m = re.match(r"^(.*\S)\s+([가-힣]{2,3})$", x)
    if m and len(m[1]) >= 2:
        return m[1], m[2]
    m = re.match(rf"^(.*?)([가-힣]{{2,3}})({TITLES})\s*(.*)$", x)
    if m and (m[1] or m[4]):
        return (m[1] + " " + m[4]).strip() or x, m[2]
    return x, ""


def norm(s):
    return re.sub(r"\s+", "", str(s or "")).lower()


def md(d):
    return f"{int(d[5:7])}/{int(d[8:10])}"


def main():
    today = sys.argv[1] if len(sys.argv) > 1 else dt.datetime.utcnow().__add__(dt.timedelta(hours=9)).strftime("%Y-%m-%d")
    T = dt.date.fromisoformat(today)
    cal = load("calendar/data.json", {"items": []})
    meta = load("meta/data.json", {"campaigns": []})
    assign = load("calendar/assign.json", {}).get("campaigns", {})

    items = [i for i in cal.get("items", []) if not i.get("sample")]

    def st(i):
        s = i.get("status")
        if s in ("cancel", "end"):
            return s
        if i.get("end") and i["end"] < today:
            return "end"
        if s == "pause":
            return "pause"
        if i.get("start") and i["start"] > today:
            return "wait"
        return s or "run"

    upd = (meta.get("updated_at") or today)[:10]
    cutoff = (dt.date.fromisoformat(upd) - dt.timedelta(days=2)).isoformat()
    live = [c for c in meta.get("campaigns", []) if c.get("status") == "active" and any((x.get("impressions") or 0) > 0 and x.get("date", "") >= cutoff for x in c.get("daily") or [])]

    rows, matched = [], set()
    for c in live:
        nm = norm(c["name"])
        hit = next((i for i in items if st(i) != "cancel" and any(len(norm(i.get(k))) >= 2 and norm(i.get(k)) in nm for k in ("client", "site"))), None)
        if hit:
            matched.add(hit["id"])
        ov = assign.get(c["id"]) or assign.get(c["name"]) or {}
        site, client = parse_name(c["name"])
        rows.append({
            "site": ov.get("site") or site,
            "client": ov.get("client") or client,
            "manager": ov.get("manager") or (hit or {}).get("manager") or "미지정",
            "end": c.get("stop") or (hit or {}).get("end"),
        })
    for i in items:
        if i["id"] in matched or st(i) not in ("run", "pause"):
            continue
        rows.append({"site": i.get("site", ""), "client": i.get("client", ""), "manager": i.get("manager") or "미지정", "end": i.get("end")})

    n_run = len(rows) - sum(1 for i in items if i["id"] not in matched and st(i) == "pause")
    n_pause = sum(1 for i in items if i["id"] not in matched and st(i) == "pause")
    n_wait = sum(1 for i in items if st(i) == "wait")

    L = [f"📅 *{T.month}/{T.day} ({DOW[T.weekday()]}) 광고 현황*",
         f"🟢 진행중 *{n_run}*      🟡 대기 *{n_wait}*      ⏸️ 중지 *{n_pause}*"]

    week_end = (T + dt.timedelta(days=6)).isoformat()
    ending = sorted([r for r in rows if r["end"] and today <= r["end"] <= week_end], key=lambda r: r["end"])
    if ending:
        L += ["", f"⏰ *이번 주 종료 {len(ending)}건*"]
        by_day = OrderedDict()
        for r in ending:
            sites = by_day.setdefault(r["end"], OrderedDict())
            sites[r["site"]] = sites.get(r["site"], 0) + 1
        for d, sites in by_day.items():
            if d == today:
                label = "🔴 `오늘`"
            elif d == (T + dt.timedelta(days=1)).isoformat():
                label = "🟠 `내일`"
            else:
                label = f"🔵 `{md(d)}`"
            L.append(f"{label}  " + "  ·  ".join(f"{k} ({v})" if v > 1 else k for k, v in sites.items()))

    def posted(i):
        try:
            return dt.datetime.fromtimestamp(float(i["id"]), dt.timezone(dt.timedelta(hours=9))).date().isoformat()
        except Exception:
            return ""
    y = (T - dt.timedelta(days=1)).isoformat()
    new = [i.get("site", "") for i in items if st(i) != "cancel" and posted(i) >= y]
    if new:
        L += ["", "🆕 *새 요청*  " + "  ·  ".join(new)]

    unassigned = sum(1 for r in rows if r["manager"] == "미지정")
    foot = "📆 <https://jh89492000.github.io/estimate/calendar/|캘린더 보기>"
    if unassigned:
        foot = f"👤 담당 미지정 {unassigned}건      " + foot
    L += ["", foot]
    print("\n".join(L))


if __name__ == "__main__":
    main()
