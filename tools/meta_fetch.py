"""메타 광고 성과 가져오기 (GitHub Actions에서 30분마다 실행).
비밀값 META_TOKEN(시스템 사용자 토큰, ads_read) 필요. 금액(지출·단가·예산)은 요청하지도 저장하지도 않습니다.
광고 계정: META_AD_ACCOUNTS (쉼표 구분, 예: act_460966095767035). 비우면 토큰이 볼 수 있는 계정 전부.
"""
import json, os, sys, time, urllib.parse, urllib.request, datetime
V=os.environ.get("META_API_VERSION","v26.0"); TOKEN=os.environ.get("META_TOKEN","").strip()
if not TOKEN: sys.exit("META_TOKEN 비밀값이 없어요")
BASE=f"https://graph.facebook.com/{V}/"
KST=datetime.timezone(datetime.timedelta(hours=9)); now=datetime.datetime.now(KST)
def get(path,**q):
    q["access_token"]=TOKEN; url=BASE+path+"?"+urllib.parse.urlencode(q); out=[]
    while url:
        for i in range(3):
            try:
                with urllib.request.urlopen(url,timeout=60) as r: d=json.load(r); break
            except urllib.error.HTTPError as e:
                body=e.read().decode()[:400]
                if i==2 or e.code<500: sys.exit(f"메타 API 오류 {e.code}: {body}")
                time.sleep(5)
        out+=d.get("data",[]) if "data" in d else [d]
        url=d.get("paging",{}).get("next")
    return out
LEAD=["onsite_conversion.lead_grouped","lead","leadgen_grouped","offsite_conversion.fb_pixel_lead"]
def leads(row):
    acts={a["action_type"]:float(a.get("value",0)) for a in row.get("actions",[]) or []}
    for k in LEAD:
        if acts.get(k): return int(acts[k])
    return 0
def results(row,objective):
    acts={a["action_type"]:float(a.get("value",0)) for a in row.get("actions",[]) or []}
    for k in LEAD:
        if acts.get(k): return int(acts[k]),"잠재고객"
    if "link_click" in acts: return int(acts["link_click"]),"링크 클릭"
    return 0,"결과"
accts=[a.strip() for a in os.environ.get("META_AD_ACCOUNTS","").split(",") if a.strip()]
if not accts: accts=[a["id"] for a in get("me/adaccounts",fields="id,name",limit=100)]
since=(now-datetime.timedelta(days=150)).strftime("%Y-%m-%d"); until=now.strftime("%Y-%m-%d")
d30=(now-datetime.timedelta(days=30)).strftime("%Y-%m-%d")
F="campaign_id,campaign_name,impressions,reach,frequency,inline_link_clicks,inline_link_click_ctr,actions,date_start,date_stop"
camps=[]
for act in accts:
    act=act if act.startswith("act_") else "act_"+act
    info=get(act,fields="name")[0]
    meta={c["id"]:c for c in get(f"{act}/campaigns",fields="id,name,effective_status,start_time,stop_time,objective",limit=200,
          filtering=json.dumps([{"field":"effective_status","operator":"IN","value":["ACTIVE","PAUSED","CAMPAIGN_PAUSED","ADSET_PAUSED","IN_PROCESS","WITH_ISSUES","COMPLETED"]}]))}
    life={r["campaign_id"]:r for r in get(f"{act}/insights",level="campaign",fields=F,time_range=json.dumps({"since":since,"until":until}),limit=500)}
    daily={}
    for r in get(f"{act}/insights",level="campaign",fields="campaign_id,impressions,reach,inline_link_clicks,actions,date_start",time_range=json.dumps({"since":d30,"until":until}),time_increment=1,limit=500):
        daily.setdefault(r["campaign_id"],[]).append(r)
    ads={}
    for r in get(f"{act}/insights",level="ad",fields="campaign_id,ad_name,impressions,reach,inline_link_clicks,inline_link_click_ctr,actions",time_range=json.dumps({"since":since,"until":until}),limit=500):
        ads.setdefault(r["campaign_id"],[]).append(r)
    for cid,r in life.items():
        m=meta.get(cid,{}); obj=m.get("objective","")
        res,lab=results(r,obj)
        camps.append({"id":cid,"account":info.get("name",act),"name":r.get("campaign_name") or m.get("name"),
          "status":m.get("effective_status","").lower(),"start":(m.get("start_time") or r["date_start"])[:10],"stop":(m.get("stop_time") or "")[:10],
          "first_day":r["date_start"],"last_day":r["date_stop"],"result_label":lab,"results":res,
          "reach":int(r.get("reach",0)),"impressions":int(r.get("impressions",0)),"frequency":round(float(r.get("frequency",0)),2),
          "clicks":int(r.get("inline_link_clicks",0) or 0),"ctr":round(float(r.get("inline_link_click_ctr",0) or 0),2),
          "daily":sorted([{"date":x["date_start"],"reach":int(x.get("reach",0)),"impressions":int(x.get("impressions",0)),"clicks":int(x.get("inline_link_clicks",0) or 0),"leads":leads(x),"results":results(x,obj)[0]} for x in daily.get(cid,[])],key=lambda x:x["date"]),
          "ads":sorted([{"name":a.get("ad_name"),"results":results(a,obj)[0],"reach":int(a.get("reach",0)),"impressions":int(a.get("impressions",0)),
                 "clicks":int(a.get("inline_link_clicks",0) or 0),"ctr":round(float(a.get("inline_link_click_ctr",0) or 0),2)} for a in ads.get(cid,[])],key=lambda a:-a["results"])})
order={"active":0}
camps.sort(key=lambda c:(order.get(c["status"],1),c["last_day"]),reverse=False)
camps.sort(key=lambda c:(order.get(c["status"],1),"".join(chr(255-ord(ch)) for ch in c["last_day"])))
out={"updated_at":now.strftime("%Y-%m-%dT%H:%M"),"note":"금액 항목은 수집하지 않음","campaigns":camps}
os.makedirs("meta",exist_ok=True)
old=open("meta/data.json").read() if os.path.exists("meta/data.json") else ""
new=json.dumps(out,ensure_ascii=False,indent=1)
strip=lambda s:"\n".join(l for l in s.splitlines() if '"updated_at"' not in l)
if strip(old)!=strip(new) or not old: open("meta/data.json","w").write(new); print("updated",len(camps))
else: print("no change")
