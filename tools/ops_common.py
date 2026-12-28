"""온티드 운영 공통: 캠페인 → 현장/광고주/담당자, 담당자 → 슬랙 ID. 금액은 다루지 않음."""
import json, re, datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KST = dt.timezone(dt.timedelta(hours=9))
TITLES = "팀장님|팀장|실장님|실장|본부장님|본부장|부장님|부장|이사님|이사|대표님|대표|과장|차장|상무|대리|사원|주임"
NOISE = r"\s*(재송출\d*|신규|시간설정|사이드|기존영상|이미지\S*|홈페이지\S*|추가건|영상|-\s*예산 수정)(?=\s|$)"


def now():
    return dt.datetime.now(KST)


def load(p, default):
    try:
        return json.loads((ROOT / p).read_text(encoding="utf-8"))
    except Exception:
        return default


def save(p, obj):
    (ROOT / p).write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def norm(s):
    return re.sub(r"\s+", "", str(s or "")).lower()


def plain_name(s):
    return re.sub(rf"\s*({TITLES})$", "", str(s or "").strip())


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


def item_status(i, today):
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


def campaigns(today=None):
    """meta/data.json 캠페인에 site/client/manager/end를 붙여 돌려줌."""
    today = today or now().date().isoformat()
    meta = load("meta/data.json", {"campaigns": []})
    items = [i for i in load("calendar/data.json", {"items": []}).get("items", []) if not i.get("sample")]
    assign = load("calendar/assign.json", {}).get("campaigns", {})
    out = []
    for c in meta.get("campaigns", []):
        nm = norm(c["name"])
        hit = next((i for i in items if item_status(i, today) != "cancel" and any(len(norm(i.get(k))) >= 2 and norm(i.get(k)) in nm for k in ("client", "site"))), None)
        ov = assign.get(c["id"]) or assign.get(c["name"]) or {}
        site, client = parse_name(c["name"])
        out.append(dict(c, site=ov.get("site") or site, client=ov.get("client") or client,
                        manager=plain_name(ov.get("manager") or (hit or {}).get("manager") or "") or "",
                        end=c.get("stop") or (hit or {}).get("end") or "", item=hit))
    return out, items, meta


def live(camps, meta):
    upd = (meta.get("updated_at") or now().date().isoformat())[:10]
    cutoff = (dt.date.fromisoformat(upd) - dt.timedelta(days=2)).isoformat()
    return [c for c in camps if c.get("status") == "active" and any((x.get("impressions") or 0) > 0 and x.get("date", "") >= cutoff for x in c.get("daily") or [])]


_members = None


def slack_id(name):
    """담당자 이름 → 슬랙 사용자 ID (ops/members.json 우선, 없으면 슬랙 프로필 이름으로 찾기)."""
    global _members
    name = plain_name(name)
    if not name:
        return None
    fixed = load("ops/members.json", {})
    if fixed.get(name):
        return fixed[name]
    for k, v in load("ops/contacts.json", {}).items():
        if k.startswith("U") and isinstance(v, dict) and v.get("name") == name and v.get("manager", True):
            return k
    if _members is None:
        import slack_util as S
        _members = []
        cur = ""
        for _ in range(10):
            d = S.api("users.list", {"limit": 200, **({"cursor": cur} if cur else {})}, get=True)
            for u in d.get("members", []) or []:
                if u.get("deleted") or u.get("is_bot"):
                    continue
                p = u.get("profile", {}) or {}
                _members.append((u["id"], {norm(x) for x in (u.get("real_name"), p.get("real_name"), p.get("display_name"), u.get("name")) if x}))
            cur = (d.get("response_metadata") or {}).get("next_cursor")
            if not cur:
                break
    for uid, names in _members:
        if norm(name) in names or any(norm(name) in n for n in names):
            return uid
    return None
