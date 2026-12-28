"""슬랙 #광고리포트 즉시 생성 (GitHub Actions, repository_dispatch 'report').
EVENT_JSON = {"channel","ts","thread_ts","user","text","files":[{"url","name","mimetype"}]}
메타 숫자·일별 추이는 메타 API(META_TOKEN)로, 게재 지면은 첨부 이미지로. 금액 미포함.
"""
import json, os, re, sys, subprocess, datetime, urllib.request, urllib.parse
sys.path.insert(0,os.path.dirname(__file__)); import slack_util as S
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ev=json.loads(os.environ["EVENT_JSON"]); ch=ev["channel"]; ts=ev.get("thread_ts") or ev["ts"]
raw=re.sub(r"<[^>]+>"," ",ev.get("text","")); q=re.sub(r"(리포트|보고서|메타|광고|결과|만들어\s*줘|주세요|부탁|요청|해\s*줘|금액\s*포함)"," ",raw); q=re.sub(r"\s+"," ",q).strip()
if not q: S.post(ch,ts,"📊 어느 현장 리포트인지 써 주세요 (예: 청라아크원 리포트)"); sys.exit(0)
V="v26.0"; TOK=os.environ["META_TOKEN"]; KST=datetime.timezone(datetime.timedelta(hours=9)); today=datetime.datetime.now(KST).strftime("%Y-%m-%d")
def g(path,**p):
    p["access_token"]=TOK
    p={k:(v if isinstance(v,str) else json.dumps(v)) for k,v in p.items()}
    with urllib.request.urlopen(f"https://graph.facebook.com/{V}/{path}?"+urllib.parse.urlencode(p),timeout=60) as r: return json.load(r)
accts=[a.strip() for a in os.environ.get("META_AD_ACCOUNTS","").split(",") if a.strip()] or [a["id"] for a in g("me/adaccounts",fields="id")["data"]]
norm=lambda s:re.sub(r"[\s·_\-()]","",str(s).lower())
hit=None
for a in accts:
    a=a if a.startswith("act_") else "act_"+a
    for c in g(f"{a}/campaigns",fields="id,name,effective_status,start_time,objective",limit=200)["data"]:
        if norm(q) in norm(c["name"]) and (hit is None or c["effective_status"]=="ACTIVE"): hit=c
if not hit: S.post(ch,ts,f"📊 '{q}'이(가) 들어간 메타 캠페인을 못 찾았어요. 캠페인 이름 일부로 다시 써 주세요."); sys.exit(0)
start=(hit.get("start_time") or today)[:10]
LEAD=["onsite_conversion.lead_grouped","lead","leadgen_grouped"]
def res(r):
    a={x["action_type"]:float(x["value"]) for x in r.get("actions",[]) or []}
    for k in LEAD:
        if a.get(k): return int(a[k]),"잠재고객"
    return int(a.get("link_click",0)),"링크 클릭"
tr={"since":start,"until":today}
life=g(f"{hit['id']}/insights",fields="impressions,reach,actions,date_start,date_stop",time_range=tr)["data"]
if not life: S.post(ch,ts,f"📊 {hit['name']} — 아직 노출 기록이 없어요."); sys.exit(0)
life=life[0]; nres,lab=res(life)
daily=g(f"{hit['id']}/insights",fields="reach,date_start",time_range=tr,time_increment=1,limit=100)["data"]
os.makedirs("/tmp/rep",exist_ok=True)
# 일별 도달 차트
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib import font_manager
for f in font_manager.findSystemFonts():
    if "NotoSansCJK" in f or "NotoSansKR" in f: plt.rcParams["font.family"]=font_manager.FontProperties(fname=f).get_name(); break
xs=[d["date_start"][5:].replace("-","/") for d in daily]; ys=[int(d.get("reach",0)) for d in daily]
fig,ax=plt.subplots(figsize=(10,3.6),dpi=150); ax.plot(xs,ys,color="#2ac3c6",lw=2.2,marker="o",ms=3)
ax.set_title("일별 도달",loc="left",fontsize=12); ax.grid(axis="y",alpha=.3); ax.spines[["top","right"]].set_visible(False)
ax.tick_params(axis="x",labelsize=8,rotation=0); step=max(1,len(xs)//8); ax.set_xticks(range(0,len(xs),step)); ax.set_xticklabels(xs[::step])
ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v,p:f"{int(v):,}")); fig.tight_layout(); fig.savefig("/tmp/rep/chart.png"); plt.close(fig)
# 첨부 이미지 = 게재 지면
pl=[]
for i,f in enumerate([f for f in ev.get("files",[]) if str(f.get("mimetype","")).startswith("image/")][:9]):
    p=f"/tmp/rep/p{i}"+os.path.splitext(f.get("name") or ".png")[1]
    try: S.download(f["url"],p); pl.append({"img":p,"platform":"","label":f"게재 지면 {i+1}"})
    except Exception as e: print("download fail",e)
# 캘린더에서 광고주·담당자
cal=json.load(open(os.path.join(ROOT,"calendar/data.json"),encoding="utf-8")).get("items",[])
ci=next((c for c in cal if norm(c.get("site","")) and (norm(c.get("site",""))[:4] in norm(hit["name"]) or norm(q) in norm(c.get("site",""))) and not c.get("sample")),{})
# 온티드 담당자: 글에 '담당 ○○' → 캘린더 담당자 → 글 올린 사람(직원 명단). 슬랙 표시 이름은 쓰지 않음
staff=json.load(open(os.path.join(ROOT,"ops/contacts.json"),encoding="utf-8"))
def staff_by_name(nm): return next((v for k,v in staff.items() if isinstance(v,dict) and v.get("name")==nm and v.get("manager",True)),None)
mm=re.search(r"담당(?:자)?\s*[:：]?\s*([가-힣]{2,4}?)(?:\s*(?:팀장|과장|대리|대표|실장|부장|차장|이사))?(?![가-힣])",raw)
who=(staff_by_name(mm.group(1)) if mm else None) or staff_by_name(ci.get("manager","")) or (staff.get(ev.get("user","")) if (staff.get(ev.get("user","")) or {}).get("manager",True) else None)
reporter=f"{who['name']} {who.get('title','')}".strip() if who else ""
OBJ={"OUTCOME_LEADS":"잠재고객 확보 (양식 제출)","OUTCOME_TRAFFIC":"랜딩페이지 방문 유도","OUTCOME_AWARENESS":"브랜드 인지도·도달","OUTCOME_ENGAGEMENT":"참여 유도"}
spec={"site":ci.get("site") or q,"client":ci.get("client") or "","reporter":f"온티드 {reporter}".strip(),"start":start,"base":today,"running":hit["effective_status"]=="ACTIVE",
 "meta":{"results":nres,"result_label":lab,"reach":int(life.get("reach",0)),"impressions":int(life.get("impressions",0)),"chart":"/tmp/rep/chart.png","placements":pl,
   "ops":{"광고 목표":OBJ.get(hit.get("objective",""),"잠재고객 확보 (양식 제출)"),"게재 지면":"Facebook · Instagram 피드 / 스토리","행동 유도 버튼":"더 알아보기 → 상담 신청 양식","운영 방식":"타겟별 광고 버전 자동 노출"}}}
json.dump(spec,open("/tmp/rep/spec.json","w"),ensure_ascii=False)
name=re.sub(r"[^\w가-힣]+","_",f"{spec['site']}_광고결과보고서_{today[5:].replace('-','')}")+".pdf"
r=subprocess.run([sys.executable,os.path.join(ROOT,"tools/make_report.py"),"/tmp/rep/spec.json","/tmp/rep/"+name],capture_output=True,text=True)
if r.returncode: print(r.stderr); S.post(ch,ts,"⚠️ 리포트를 만들지 못했어요. Claude가 1시간 안에 다시 처리해요."); sys.exit(1)
note=f"📊 리포트 준비됐어요 — {spec['site']} ({today[5:].replace('-','/')} 기준{', 광고 진행중' if spec['running'] else ''})\n{lab} {nres:,} · 도달 {int(life.get('reach',0)):,} · 노출 {int(life.get('impressions',0)):,}"
if not pl: note+="\n(게재 지면 이미지가 없어서 그 페이지는 빠졌어요 — 이미지를 첨부해서 다시 요청하면 들어가요)"
if re.search(r"유튜브|gfa|네이버|구글|카카오",raw,re.I): note+="\n(메타 외 매체는 캡처를 이 스레드에 올려 주시면 Claude가 추가해요)"
S.upload(ch,ts,["/tmp/rep/"+name],note)
