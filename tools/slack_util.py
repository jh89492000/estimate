"""슬랙 API 도우미 (GitHub Actions에서 사용). 비밀값 SLACK_BOT_TOKEN."""
import json, os, urllib.request, urllib.parse, mimetypes
TOK=os.environ.get("SLACK_BOT_TOKEN","")
def api(method, data=None, get=False):
    if get:
        req=urllib.request.Request(f"https://slack.com/api/{method}?"+urllib.parse.urlencode(data or {}),headers={"Authorization":f"Bearer {TOK}"})
    else:
        req=urllib.request.Request(f"https://slack.com/api/{method}",data=json.dumps(data or {}).encode(),headers={"Authorization":f"Bearer {TOK}","Content-Type":"application/json; charset=utf-8"})
    with urllib.request.urlopen(req,timeout=60) as r: d=json.load(r)
    if not d.get("ok"): print("slack error",method,d.get("error"))
    return d
def post(channel, thread_ts, text): return api("chat.postMessage",{"channel":channel,"thread_ts":thread_ts,"text":text,"unfurl_links":False})
def upload(channel, thread_ts, paths, comment=None):
    files=[]
    for p in paths:
        size=os.path.getsize(p); name=os.path.basename(p)
        d=api("files.getUploadURLExternal",{"filename":name,"length":size},get=True)
        if not d.get("ok"): continue
        req=urllib.request.Request(d["upload_url"],data=open(p,"rb").read(),headers={"Content-Type":mimetypes.guess_type(name)[0] or "application/octet-stream"})
        urllib.request.urlopen(req,timeout=120).read()
        files.append({"id":d["file_id"],"title":name})
    if files:
        body={"files":files,"channel_id":channel}
        if thread_ts: body["thread_ts"]=thread_ts
        if comment: body["initial_comment"]=comment
        return api("files.completeUploadExternal",body)
def download(url, path):
    req=urllib.request.Request(url,headers={"Authorization":f"Bearer {TOK}"})
    with urllib.request.urlopen(req,timeout=120) as r: open(path,"wb").write(r.read())
def user(uid):
    d=api("users.info",{"user":uid},get=True).get("user",{}) or {}
    p=d.get("profile",{}) or {}
    return {"name":p.get("real_name") or d.get("real_name") or p.get("display_name") or "", "title":p.get("title",""),"tel":p.get("phone",""),"mail":p.get("email","")}
