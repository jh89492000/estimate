"""견적서 자동 생성 (예약 작업용).
사용:
  python3 tools/make_estimate.py --text "요청 문장" --out files/견적서 [--state-patch patch.json] [--png]
- 견적서 생성기(index.html)에 요청 문장을 넣어 자동 채우기 → PDF·엑셀(+선택 PNG) 저장.
- 결과를 JSON으로 출력: files(저장 경로), summary(인식 결과 문구), state(인식된 값).
- 인식이 틀렸으면 --state-patch 로 고친 값(JSON: 덮어쓸 키만, items는 통째로)을 넣고 다시 실행.
외부 CDN 대신 tools/vendor 의 라이브러리를 씁니다.
"""
import argparse, base64, json, os, re, sys
from playwright.sync_api import sync_playwright
HERE=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(HERE)
V={'html2canvas':'html2canvas.min.js','jspdf':'jspdf.umd.min.js','exceljs':'exceljs.min.js'}
ap=argparse.ArgumentParser(); ap.add_argument('--text',required=True); ap.add_argument('--out',default='files/견적서')
ap.add_argument('--state-patch'); ap.add_argument('--png',action='store_true'); ap.add_argument('--name')
a=ap.parse_args()
def route(r):
    u=r.request.url
    for k,f in V.items():
        if k in u and u.endswith('.js'): return r.fulfill(path=os.path.join(HERE,'vendor',f),content_type='application/javascript')
    if u.startswith('http'): return r.abort()
    r.continue_()
os.makedirs(os.path.join(ROOT,a.out),exist_ok=True)
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={'width':1300,'height':1100})
    errs=[]; pg.on('pageerror',lambda e:errs.append(str(e)))
    pg.route('**/*',route)
    pg.add_init_script("window.__saved={};window.__testSave=(n,b)=>{const r=new FileReader();r.onload=()=>window.__saved[n]=r.result;r.readAsDataURL(b)}")
    pg.goto('file://'+os.path.join(ROOT,'index.html')); pg.evaluate('localStorage.clear()'); pg.reload()
    pg.fill('#q',a.text); pg.click('#qgo'); pg.wait_for_timeout(600)
    summary=pg.locator('#qres').inner_text()
    st=json.loads(pg.evaluate('localStorage.getItem("ontid-est")'))
    if a.state_patch:
        st.update(json.load(open(a.state_patch,encoding='utf-8')))
        pg.evaluate('s=>localStorage.setItem("ontid-est",s)',json.dumps(st,ensure_ascii=False)); pg.reload(); pg.wait_for_timeout(400)
    pg.click('#pdf'); pg.wait_for_timeout(4000); pg.click('#xlsx'); pg.wait_for_timeout(3000)
    if a.png: pg.click('#png'); pg.wait_for_timeout(3000)
    files=[]
    for n,d in pg.evaluate('window.__saved').items():
        if a.name: n=a.name+os.path.splitext(n)[1]
        n=re.sub(r'[^\w가-힣 .\-()]','',n)
        path=os.path.join(a.out,n); open(os.path.join(ROOT,path),'wb').write(base64.b64decode(d.split(',')[1])); files.append(path)
    b.close()
print(json.dumps({'files':files,'summary':summary,'errors':errs,'state':{k:st.get(k) for k in ('clabel','client','proj','region','items','bankOn')}},ensure_ascii=False,indent=1))
