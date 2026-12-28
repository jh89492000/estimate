#!/usr/bin/env python3
"""#광고성과: 캠페인 광고의 '게재 지면' 미리보기(광고관리자 미리보기와 같은 모양)를 이미지로 만들어 스레드에 올린다.
GitHub Actions(bot.yml, event 'preview')에서 실행. 비밀값 META_TOKEN, SLACK_BOT_TOKEN. 금액은 다루지 않는다.
EVENT_JSON = {"channel","thread_ts","query"}
"""
import asyncio, json, os, re, sys, urllib.parse, urllib.request, html
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, str(Path(__file__).parent))
import slack_util as S

V = "v26.0"
TOK = os.environ["META_TOKEN"]
EV = json.loads(os.environ.get("EVENT_JSON") or "{}")
CH, TS, Q = EV.get("channel"), EV.get("thread_ts") or EV.get("ts"), EV.get("query", "")
OUT = Path("preview_out"); OUT.mkdir(exist_ok=True)

FORMATS = [  # (ad_format, 라벨, 아이콘 색)
    ("MOBILE_FEED_STANDARD", "Facebook 피드", "fb"),
    ("INSTAGRAM_STANDARD", "Instagram 피드", "ig"),
    ("INSTAGRAM_STORY", "Instagram 스토리", "ig"),
    ("FACEBOOK_STORY_MOBILE", "Facebook 스토리", "fb"),
    ("MARKETPLACE_MOBILE", "Facebook Marketplace", "fb"),
    ("INSTAGRAM_REELS", "Instagram 릴스", "ig"),
]
MAX_ADS = int(os.environ.get("PREVIEW_MAX_ADS", "6"))


def g(path, **p):
    p["access_token"] = TOK
    p = {k: (v if isinstance(v, str) else json.dumps(v)) for k, v in p.items()}
    url = f"https://graph.facebook.com/{V}/{path}?" + urllib.parse.urlencode(p)
    out = []
    for _ in range(10):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                d = json.load(r)
        except urllib.error.HTTPError as e:
            d = json.load(e)
        if "error" in d:
            raise RuntimeError(d["error"].get("message"))
        if "data" not in d:
            return [d]
        out += d["data"]
        url = d.get("paging", {}).get("next")
        if not url:
            break
    return out


def norm(s):
    return re.sub(r"[\s·_\-()\[\]]", "", str(s or "").lower())


def accounts():
    lst = [a.strip() for a in (os.environ.get("META_AD_ACCOUNTS") or "").split(",") if a.strip()]
    return [a if a.startswith("act_") else "act_" + a for a in lst] or ["act_460966095767035"]


def pick_ads():
    want = norm(Q)
    picked = []
    for act in accounts():
        camps = g(f"{act}/campaigns", fields="id,name,effective_status", limit=200,
                  filtering=[{"field": "effective_status", "operator": "IN", "value": ["ACTIVE", "PAUSED", "CAMPAIGN_PAUSED", "ADSET_PAUSED", "COMPLETED", "WITH_ISSUES", "IN_PROCESS"]}])
        hit = [c for c in camps if want and want in norm(c["name"])]
        hit.sort(key=lambda c: c["effective_status"] != "ACTIVE")
        for c in hit[:8]:
            ads = g(f"{c['id']}/ads", fields="id,name,effective_status,creative{id}", limit=100)
            ads.sort(key=lambda a: a.get("effective_status") != "ACTIVE")
            seen = set()
            for a in ads:
                cid = (a.get("creative") or {}).get("id") or a["id"]
                if cid in seen:
                    continue
                seen.add(cid)
                picked.append({"camp": c["name"], "camp_on": c["effective_status"] == "ACTIVE", "ad": a, "on": a.get("effective_status") == "ACTIVE"})
    # 켜진 광고 우선, 최대 MAX_ADS
    picked.sort(key=lambda x: (not x["camp_on"], not x["on"]))
    return picked[:MAX_ADS]


def iframe_of(ad_id, fmt):
    try:
        d = g(f"{ad_id}/previews", ad_format=fmt)
    except Exception as e:
        print("preview fail", ad_id, fmt, e)
        return None
    body = (d[0] if d else {}).get("body", "")
    m = re.search(r'src="([^"]+)"', body)
    if not m:
        return None
    w = re.search(r'width="(\d+)"', body); h = re.search(r'height="(\d+)"', body)
    return html.unescape(m.group(1)), int(w.group(1)) if w else 400, int(h.group(1)) if h else 700


async def shoot(browser, sem, src, w, h, path):
    async with sem:
        ctx = await browser.new_context(viewport={"width": w, "height": h + 300}, device_scale_factor=2, locale="ko-KR")
        page = await ctx.new_page()
        try:
            await page.goto(src, wait_until="networkidle", timeout=45000)
        except Exception:
            pass
        await page.wait_for_timeout(2500)
        # 영상: 첫 장면이 보일 때까지 재생 후 멈춤 (최대 10초)
        try:
            await page.evaluate("""async () => {
              const vs=[...document.querySelectorAll('video')]; if(!vs.length) return;
              vs.forEach(v=>{v.muted=true; try{v.play()}catch(e){}});
              const t0=Date.now();
              while(Date.now()-t0<10000 && vs.some(v=>v.readyState<3 || v.currentTime<0.8)) await new Promise(r=>setTimeout(r,250));
              vs.forEach(v=>{try{v.pause()}catch(e){}});
            }""")
            await page.wait_for_timeout(500)
        except Exception:
            pass
        await page.screenshot(path=str(path), full_page=True)
        await ctx.close()
        return path


FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc"


def font(sz):
    for f in (FONT, "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"):
        try:
            return ImageFont.truetype(f, sz)
        except Exception:
            pass
    return ImageFont.load_default()


def icon(d, x, y, kind):
    if kind == "fb":
        d.ellipse((x, y, x + 30, y + 30), fill="#1877F2")
        d.text((x + 10, y - 1), "f", font=font(26), fill="white")
    else:
        d.rounded_rectangle((x, y, x + 30, y + 30), radius=9, outline="#333", width=3)
        d.ellipse((x + 8, y + 8, x + 22, y + 22), outline="#333", width=3)


def compose(tiles, title, path):
    """tiles: [(label, kind, png)] → 광고관리자 미리보기처럼 가로로 나란히"""
    TH = 1100  # 타일 높이(px, 2배율)
    imgs = []
    for label, kind, p in tiles:
        im = Image.open(p).convert("RGB")
        # 미리보기 주변 흰 여백 잘라내기
        from PIL import ImageChops
        bg = Image.new("RGB", im.size, im.getpixel((2, 2)))  # 모서리 색(흰색/검정) 기준
        box = ImageChops.difference(im, bg).convert("L").point(lambda v: 255 if v > 18 else 0).getbbox()
        if box:
            im = im.crop(box)
        if im.height > 1300:  # 너무 긴 것만 줄이고, 나머지는 실제 비율·크기 그대로(광고관리자 미리보기처럼)
            im = im.resize((int(im.width * 1300 / im.height), 1300), Image.LANCZOS)
        imgs.append((label, kind, im))
    TH = max(i.height for _, _, i in imgs)
    pad, head, top = 36, 70, 96
    widths = [max(460, i.width) for _, _, i in imgs]
    W = pad + sum(w + pad for w in widths)
    H = top + head + TH + pad
    canvas = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(canvas)
    d.text((pad, 26), title, font=font(40), fill="#111")
    x = pad
    for (label, kind, im), tw in zip(imgs, widths):
        icon(d, x, top + 12, kind)
        d.text((x + 44, top + 8), label, font=font(30), fill="#222")
        card = Image.new("RGB", (tw, TH), "#f0f2f5")
        card.paste(im, ((tw - im.width) // 2, 0))
        canvas.paste(card, (x, top + head))
        d.rounded_rectangle((x - 1, top + head - 1, x + tw, top + head + TH), radius=14, outline="#dcdfe4", width=2)
        x += tw + pad
    canvas.save(path, quality=92)
    return path


async def render(ads):
    """ads: [{camp, ad:{id,name}, on}] → 광고별 게재 지면 합성 이미지 경로 목록"""
    from playwright.async_api import async_playwright
    async with async_playwright() as pw:
        try:  # 영상(H.264) 재생을 위해 크롬 우선
            browser = await pw.chromium.launch(channel="chrome", args=["--autoplay-policy=no-user-gesture-required"])
        except Exception as e:
            print("chrome 없음, chromium 사용", e)
            browser = await pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        sem = asyncio.Semaphore(4)
        jobs = []
        for i, x in enumerate(ads):
            for fmt, label, kind in FORMATS:
                fr = iframe_of(x["ad"]["id"], fmt)
                if fr:
                    jobs.append((i, label, kind, shoot(browser, sem, fr[0], fr[1], fr[2], OUT / f"{i}_{fmt}.png")))
        done = await asyncio.gather(*[j[3] for j in jobs], return_exceptions=True)
        await browser.close()
    by_ad = {}
    for (i, label, kind, _), res in zip(jobs, done):
        if isinstance(res, Exception):
            print("shot fail", label, res); continue
        by_ad.setdefault(i, []).append((label, kind, res))
    files = []
    for i, x in enumerate(ads):
        if i not in by_ad:
            continue
        name = f"{x['camp']} · {x['ad'].get('name', '광고')}{'' if x['on'] else ' (꺼짐)'}"
        safe = re.sub(r"[^\w가-힣 .-]", "", name).strip()[:80] or f"ad{i}"
        files.append(compose(by_ad[i], name, OUT / f"{safe} 게재지면.jpg"))
    return files


async def main():
    if not (CH and TS and Q):
        print("missing payload"); return
    try:
        ads = pick_ads()
    except Exception as e:
        S.post(CH, TS, f"⚠️ 게재 지면 미리보기를 만들지 못했어요 — {str(e)[:120]}"); return
    if not ads:
        S.post(CH, TS, f"🖼️ '{Q}' 캠페인에서 미리보기할 광고를 못 찾았어요."); return
    files = await render(ads)
    if not files:
        S.post(CH, TS, "⚠️ 게재 지면 미리보기를 불러오지 못했어요. 잠시 뒤 다시 요청해 주세요."); return
    S.upload(CH, TS, [str(f) for f in files], comment=f"🖼️ 게재 지면 미리보기 — 광고 {len(files)}개 (눌러서 크게 보기·다운로드)")


if __name__ == "__main__":
    asyncio.run(main())
