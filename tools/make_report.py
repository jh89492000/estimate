"""광고 결과 보고서 PDF (온티드 평소 형식, A4 가로).
사용: python3 tools/make_report.py spec.json out.pdf
spec.json 예 (이미지 경로는 spec 파일 기준 상대경로 가능):
{
 "site":"청라 아크원 푸르지오","client":"임수정 본부장","reporter":"온티드 장정훈 대리",
 "start":"2026-12-06","base":"2026-12-17","running":true,
 "meta":{"results":24,"result_label":"잠재고객","reach":37080,"impressions":69120,
   "chart":"chart.png",
   "placements":[{"img":"a.png","platform":"Facebook","label":"피드 · 소재 A"}],
   "ops":{"광고 목표":"잠재고객 확보 (양식 제출)","게재 지면":"Facebook · Instagram 피드 / 스토리","행동 유도 버튼":"더 알아보기 → 상담 신청 양식","운영 방식":"타겟별 광고 버전 자동 노출"}},
 "youtube":{"title":"...","channel":"구해줘아파트닷컴 @findyouapt","views":"2.5천회","upload":"2026-12-13","length":"10:40",
   "subs":"2.15만","url":"https://youtu.be/...","video_img":"v.png","channel_img":"c.png","summary":"105B 오션뷰 · 계약금 5%"},
 "others":[{"name":"네이버 GFA","stats":[["노출","12,345"],["클릭","321"]],"img":"gfa.png"}]
}
금액(지출·단가·예산)은 넣지 않습니다. 넣어도 표시하지 않습니다.
"""
import json, sys, os, html, datetime, base64, io
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__))
spec_path,out=sys.argv[1],sys.argv[2]; S=json.load(open(spec_path,encoding='utf-8')); BASE=os.path.dirname(os.path.abspath(spec_path))
e=lambda s:html.escape(str(s if s is not None else ''))
def img(p):
    if not p: return ''
    p=p if os.path.isabs(p) else os.path.join(BASE,p)
    ext=os.path.splitext(p)[1].lower().strip('.') or 'png'; ext='jpeg' if ext=='jpg' else ext
    return f"data:image/{ext};base64,"+base64.b64encode(open(p,'rb').read()).decode()
def num(n):
    try: return f"{int(str(n).replace(',','')):,}"
    except: return e(n)
d=lambda s:datetime.date.fromisoformat(s)
st,bs=d(S['start']),d(S['base']); days=(bs-st).days
dot=lambda s:s.replace('-','.'); md=lambda x:f"{x.month:02d}.{x.day:02d}"
run=S.get('running',True)
tag=f"<b>{'광고 진행중 · ' if run else ''}{days}일간 송출</b> &nbsp;{dot(S['base'])} 기준 보고"
pill=f'<div class="pill on"><i></i><b>{"광고 진행중" if run else "광고 종료"}</b> &nbsp;{md(bs)} 기준</div>'
foot=f'<div class="ft"><span>{e(S["site"])} · 광고 집행 결과 보고서</span><b>ONTID</b></div>'
M=S.get('meta'); Y=S.get('youtube'); O=S.get('others',[])
media=[x for x in [('메타' if M else None),('아나운서 유튜브' if Y else None)]+[o['name'] for o in O] if x]
_sp=S['site'].rsplit(' ',1)
site_h=e(_sp[0])+'<br>'+e(_sp[1]) if len(S['site'])>8 and len(_sp)==2 else e(S['site'])
pl=(M or {}).get('placements',[])
_fe=[x for x in pl if 'Facebook' in x.get('platform','') or '피드' in x.get('label','')] or pl
phones=''.join(f'<div class="ph ph{i+1}"><img src="{img(p["img"])}"></div>' for i,p in enumerate(_fe[:2][::-1]))
pages=[f'''<section class="pg cv"><div class="l"><div class="k">ONTID · AD REPORT</div><div class="tag"><i></i>{tag}</div>
<h1>{site_h}</h1><div class="sub">광고 집행 결과 보고서</div><div class="line"></div>
<div class="per">송출 기간<b>{dot(S['start'])} — {dot(S['base'])}</b></div></div>{phones}
<div class="meta">{f"<div><span>광고주</span><b>{e(S['client'])}님</b></div>" if S.get('client') else ''}<div><span>집행 매체</span><b>{e(' · '.join(media))}</b></div><div><span>보고</span><b>{e(S.get('reporter','온티드'))}</b></div></div></section>''']
boxes=''
if M: boxes+=f'''<div class="box"><div class="h"><span><i class="dot" style="background:#1877f2"></i>Meta</span><span style="color:#3b4a63">■ {days}일간 송출</span></div>
<h3>메타 광고</h3><p>Facebook · Instagram {e(M.get('result_label','잠재고객'))} 광고</p><div class="kp"><div class="d"><span>{e(M.get('result_label','잠재고객'))}</span><b>{num(M['results'])}</b><small>건</small></div><div><span>도달</span><b>{num(M['reach'])}</b></div><div><span>노출</span><b>{num(M['impressions'])}</b></div></div></div>'''
if Y:
    v=str(Y.get('views','')); vn,vu=(v[:-2],v[-2:]) if v.endswith('천회') or v.endswith('만회') else (v,'')
    boxes+=f'''<div class="box"><div class="h"><span><i class="dot" style="background:#e11d1d"></i>YouTube</span><span style="color:#3b4a63">■ {md(d(Y['upload'])) if Y.get('upload') else ''} 업로드</span></div>
<h3>아나운서 유튜브 촬영</h3><p>{e(Y.get('channel','').split(' @')[0])} 채널 · 모델하우스 현장 촬영 영상</p><div class="kp"><div class="d"><span>조회수</span><b>{e(vn)}</b><small>{e(vu)}</small></div><div><span>영상 길이</span><b>{e(Y.get('length',''))}</b></div><div><span>채널 구독자</span><b>{e(Y.get('subs',''))}</b></div></div></div>'''
for o in O:
    st3=o.get('stats',[])[:3]
    boxes+=f'''<div class="box"><div class="h"><span><i class="dot" style="background:#03c75a"></i>{e(o['name'])}</span></div><h3>{e(o['name'])}</h3><p>{e(o.get('desc',''))}</p><div class="kp">{''.join(f'<div class="{"d" if i==0 else ""}"><span>{e(k)}</span><b>{e(v)}</b></div>' for i,(k,v) in enumerate(st3))}</div></div>'''
pages.append(f'''<section class="pg"><div class="hd"><h2><span class="no">01</span>집행 현황</h2>{pill}</div>
<div class="per2"><div><span>광고 송출</span><div class="big">{days}일 <small>/ {dot(S['start'])} ~ {dot(S['base'])}</small></div></div><div class="r"><span>데이터 기준일</span><div class="big">{md(bs)}</div></div></div>
<div class="two" style="grid-template-columns:repeat({max(1,min(3,len(O)+bool(M)+bool(Y)))},1fr)">{boxes}</div>{foot}</section>''')
n=2
if M and pl:
    cols=max(3,min(9,len(pl)))
    cards=''.join(f'<figure><img src="{img(p["img"])}"><figcaption><i class="dot" style="background:{"#1877f2" if "Facebook" in p.get("platform","") else "#d6249f"}"></i>{e(p.get("platform",""))}<b>{e(p.get("label",""))}</b></figcaption></figure>' for p in pl)
    ops=''.join(f'<div><span>{e(k)}</span><b>{e(v)}</b></div>' for k,v in (M.get('ops') or {}).items())
    pages.append(f'''<section class="pg"><div class="hd"><h2><span class="no">{n:02d}</span>메타 광고 <small>게재 지면</small></h2>{pill}</div>
<div class="cards" style="grid-template-columns:repeat({cols},1fr)">{cards}</div><div class="ops">{ops}</div>{foot}</section>'''); n+=1
if M:
    ch=f'<div><div class="win"><div class="bar"><i></i><i></i><i></i> Meta 광고관리자 · 성과 개요</div><img src="{img(M["chart"])}"></div><div class="cap">일별 추이 · {md(st)} ~ {md(bs)} 집계</div></div>' if M.get('chart') else '<div></div>'
    pages.append(f'''<section class="pg"><div class="hd"><h2><span class="no">{n:02d}</span>메타 광고 <small>성과</small></h2>{pill}</div>
<div class="pf">{ch}<div class="st"><div class="d"><span>{e(M.get('result_label','잠재고객'))}</span><b>{num(M['results'])}</b><small>건</small></div><div><span>도달</span><b>{num(M['reach'])}</b><small>명</small></div><div><span>노출</span><b>{num(M['impressions'])}</b><small>회</small></div></div></div>{foot}</section>'''); n+=1
for o in O:
    st3=o.get('stats',[])
    pages.append(f'''<section class="pg"><div class="hd"><h2><span class="no">{n:02d}</span>{e(o['name'])} <small>성과</small></h2>{pill}</div>
<div class="pf" style="{'' if o.get('img') else 'grid-template-columns:1fr'}">{f'<div><div class="win"><div class="bar"><i></i><i></i><i></i> {e(o["name"])}</div><img src="{img(o["img"])}"></div></div>' if o.get('img') else '<div></div>'}<div class="st" style="{'' if o.get('img') else 'display:grid;grid-template-columns:repeat(%d,1fr);gap:5mm' % max(1,min(4,len(st3)))}">{''.join(f'<div class="{"d" if i==0 else ""}"><span>{e(k)}</span><b>{e(v)}</b></div>' for i,(k,v) in enumerate(st3[:4]))}</div></div>{foot}</section>'''); n+=1
if Y:
    qr=''
    try:
        import qrcode; buf=io.BytesIO(); qrcode.make(Y['url'],border=1).save(buf,format='PNG'); qr='data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()
    except Exception: pass
    up=(bs-d(Y['upload'])).days if Y.get('upload') else None
    pages.append(f'''<section class="pg"><div class="hd"><h2><span class="no">{n:02d}</span>아나운서 유튜브 <small>촬영 영상</small></h2><div class="pill"><i style="background:#e11d1d"></i><b>YouTube</b> &nbsp;{md(bs)} 기준</div></div>
<div class="yt"><div>{f'<div class="win"><div class="bar"><i></i><i></i><i></i> 영상 화면</div><img src="{img(Y["video_img"])}"></div>' if Y.get('video_img') else ''}</div>
<div>{f'<div class="win"><div class="bar"><i></i><i></i><i></i> 채널 · 동영상 목록</div><img src="{img(Y["channel_img"])}"></div>' if Y.get('channel_img') else ''}</div>
<div class="info"><div><span>영상 제목</span><b>{e(Y.get('title'))}</b></div><div><span>채널</span><b>{e(Y.get('channel'))}</b></div>
<div class="d"><span>조회수{f' (업로드 {up}일)' if up is not None else ''}</span><b>{e(Y.get('views'))}</b></div>
{f'<div class="q"><img src="{qr}"><div><span>영상 바로 보기</span><b>{e(Y["url"].replace("https://",""))}</b></div></div>' if qr else ''}</div></div>
<div class="ops r"><div><span>촬영 방식</span><b>아나운서 모델하우스 현장 촬영</b></div><div><span>영상 길이</span><b>{e(Y.get('length'))}</b></div><div><span>주요 내용</span><b>{e(Y.get('summary',''))}</b></div><div><span>게시 채널</span><b>{e(Y.get('channel','').split(' @')[0])}{f" (구독자 {e(Y['subs'])})" if Y.get('subs') else ''}</b></div></div>{foot}</section>'''); n+=1
css=open(os.path.join(HERE,'report','style.css.html'),encoding='utf-8').read()
doc=f'<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">{css}</head><body>{"".join(pages)}</body></html>'
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(); pg.set_content(doc); pg.wait_for_timeout(500)
    pg.pdf(path=out,width="297mm",height="210mm",print_background=True); b.close()
print(json.dumps({"pdf":out,"pages":len(pages)},ensure_ascii=False))
