"""슬랙 #견적서 즉시 생성 (GitHub Actions, repository_dispatch 'estimate').
입력: EVENT_JSON = {"channel","ts","thread_ts","user","text"}
"""
import json, os, re, subprocess, sys, datetime
sys.path.insert(0,os.path.dirname(__file__)); import slack_util as S
ev=json.loads(os.environ["EVENT_JSON"]); ch=ev["channel"]; ts=ev.get("thread_ts") or ev["ts"]
raw=re.sub(r"<[^>]+>"," ",ev.get("text","")).strip()
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TITLES="본부장|부장|팀장|과장|차장|대리|실장|이사|대표|상무|전무|사장|소장|주임|사원|매니저|원장"
MED=r"(아나운서|meta|메타|페이스북|인스타|sns|유튜브|youtube|쇼츠|gfa|네이버|파워\s*링크|구글|gdn|디[맨멘]드\s*젠|카카오|모먼트|lms|문자|숏폼|영상\s*제작|홈페이지|랜딩)"
# 담당자 지정
mgr=None
m=re.search(r"담당(?:자)?\s*[:：]?\s*([가-힣]{2,4}?)\s*("+TITLES+r")(?![가-힣])",raw) or re.search(r"담당(?:자)?\s*[:：]?\s*([가-힣]{2,4})()",raw)
if m: mgr=(m.group(1),m.group(2) or ""); raw=(raw[:m.start()]+" "+raw[m.end():]).strip()
vat=None
m=re.search(r"(?:부가세|vat)\s*[:：]?\s*(\d+(?:\.\d+)?)\s*%",raw,re.I)
if m: vat=m.group(1); raw=(raw[:m.start()]+" "+raw[m.end():]).strip()
lines=[l.strip() for l in raw.splitlines() if l.strip()]
labeled=any(re.match(r"^(광고주|현장|프로젝트|공급받는)",l) for l in lines)
head=""; body=raw
if not labeled:
    first=re.split(MED,raw,maxsplit=1,flags=re.I)
    head=first[0].strip(" ,/·"); body=raw[len(first[0]):]
site=client=""
if head:
    m=re.match(r"^(.*?)\s*([가-힣]{2,4}?)\s*("+TITLES+r")\s*(.*)$",head)
    if m and m.group(1).strip(): site,client=m.group(1).strip(),m.group(2)+" "+m.group(3)
    else:
        parts=head.split()
        if len(parts)>=2: site,client=" ".join(parts[:-1]),parts[-1]
        elif parts: site=parts[0]
# 담당자 정보
contacts=json.load(open(os.path.join(ROOT,"ops/contacts.json"),encoding="utf-8"))
def find_by_name(nm):
    for k,v in contacts.items():
        if isinstance(v,dict) and v.get("name")==nm and v.get("manager",True): return v
info=None
if mgr:
    info=find_by_name(mgr[0]) or {"name":mgr[0],"title":mgr[1]}
    if mgr[1]: info={**info,"title":mgr[1]}
else:
    info=contacts.get(ev.get("user","")) or None
    if info and info.get("manager") is False:
        S.post(ch,ts,f"📄 {info['name']} {info.get('title','')}님은 담당자로 등록돼 있지 않아요. 글에 `담당 장정훈 과장`처럼 담당자를 적어서 다시 올려 주세요.")
        sys.exit(0)
    if not info:
        p=S.user(ev.get("user",""))
        info=find_by_name(p["name"]) or p
if not info.get("tel") or not info.get("mail"):
    S.post(ch,ts,f"📄 견적서 담당자({info.get('name') or '작성자'}) 연락처·이메일이 등록돼 있지 않아요. 이 댓글에 `연락처 010-… 이메일 …`로 알려주시면 Claude가 등록 후 만들어 드려요.")
    sys.exit(0)
txt=[]
if client: txt.append(f"광고주 : {client}")
if site: txt.append(f"현장 : {site}")
txt+= [f"담당자 : {info['name']} {info.get('title','')}".strip(), f"연락처 : {info['tel']}", f"이메일 : {info['mail']}"]
if info.get("dept"): txt.append(f"소속 : {info['dept']}")
if vat: txt.append(f"부가세 : {vat}%")
txt.append(body if not labeled else raw)
today=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
name=re.sub(r"[^\w가-힣]+","_",f"견적서_{site or '현장'}_{client or ''}_{today:%m%d}").strip("_")
patch={}
if site: patch["proj"]=site
if client: patch["client"]=client
pf="/tmp/patch.json"; json.dump(patch,open(pf,"w"),ensure_ascii=False)
r=subprocess.run([sys.executable,os.path.join(ROOT,"tools/make_estimate.py"),"--text","\n".join(txt),"--out","/tmp/est","--name",name,"--state-patch",pf],capture_output=True,text=True)
if r.returncode!=0: print(r.stderr); S.post(ch,ts,"⚠️ 견적서를 만들지 못했어요. Claude가 1시간 안에 다시 처리해요."); sys.exit(1)
out=json.loads(r.stdout); st=out["state"]; items=st.get("items",[])
def amt(s):
    try: return int(re.sub(r"[^\d]","",str(s)) or 0)
    except: return 0
tot=sum(amt(i.get("amt")) for i in items); v=float(st.get("vat") or 10)
desc=" · ".join(f"{i.get('media') if i.get('media')!='직접입력' else i.get('name')} {i.get('period','')} {i.get('amt')}" for i in items if i.get("media") or i.get("name"))
msg=(f"📄 견적서 준비됐어요 — 광고주 {st.get('client') or '-'} · {st.get('proj') or '-'} · 담당 {info['name']} {info.get('title','')}\n"
     f"• {desc}\n• 공급가 {tot:,}원 + 부가세({v:g}%) {int(tot*v/100):,}원 = *{tot+int(tot*v/100):,}원*\n"
     f"잘못된 부분은 이 스레드에 댓글로 (예: \"메타 400으로\", \"광고주명 이태양으로\").")
if not site or not client: msg+="\n(현장·광고주를 추측했어요 — 다르면 댓글로 알려주세요)"
S.upload(ch,ts,[f for f in out["files"] if f.endswith((".pdf",".xlsx"))],msg)
