// 온티드 슬랙 봇 (Cloudflare Worker) — #광고성과에 현장명을 쓰면 메타 성과를 바로 답합니다.
// 비밀값: SLACK_SIGNING_SECRET, SLACK_BOT_TOKEN, META_TOKEN, GH_TOKEN / 변수(선택): META_AD_ACCOUNTS, ALERT_CHANNEL
// #견적서 한 줄 요청, #광고리포트 "○○ 리포트"는 GitHub Actions(bot.yml)로 넘겨 파일을 만들어 스레드에 올립니다.
// 금액(지출·단가·예산)은 요청하지 않습니다.
const V = "v26.0";
const LEAD = ["onsite_conversion.lead_grouped", "lead", "leadgen_grouped", "offsite_conversion.fb_pixel_lead"];
const STOP = /(메타|meta|광고|성과|결과|숫자|수치|알려\s*줘|알려\s*주세요|보여\s*줘|주세요|좀|현황|지금|오늘|까지|요청|확인|부탁|해\s*줘)/gi;
const n = v => Number(v || 0).toLocaleString("ko-KR");
const md = s => { const m = String(s || "").match(/^\d{4}-(\d{2})-(\d{2})/); return m ? `${+m[1]}/${+m[2]}` : ""; };
const kstToday = () => new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10);
const clean = t => { let x = String(t || "").normalize("NFC"); const i = x.search(/다음을\s*사용하여|사용하여\s*보냄|Sent\s+using/i); if (i >= 0) x = x.slice(0, i); return x.replace(/[\s*_>]+$/, "").trim(); };
const norm = s => String(s || "").toLowerCase().replace(/[\s·_\-()[\]]/g, "");

async function verify(req, body, secret) {
  const ts = req.headers.get("x-slack-request-timestamp"), sig = req.headers.get("x-slack-signature");
  if (!ts || !sig || Math.abs(Date.now() / 1000 - Number(ts)) > 300) return false;
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const mac = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(`v0:${ts}:${body}`));
  const hex = "v0=" + [...new Uint8Array(mac)].map(b => b.toString(16).padStart(2, "0")).join("");
  if (hex.length !== sig.length) return false;
  let d = 0; for (let i = 0; i < hex.length; i++) d |= hex.charCodeAt(i) ^ sig.charCodeAt(i);
  return d === 0;
}
async function meta(env, path, q = {}) {
  const u = new URL(`https://graph.facebook.com/${V}/${path}`);
  Object.entries({ ...q, access_token: env.META_TOKEN }).forEach(([k, v]) => u.searchParams.set(k, typeof v === "string" ? v : JSON.stringify(v)));
  let out = [], url = u.toString();
  for (let page = 0; url && page < 10; page++) {
    const r = await fetch(url), d = await r.json();
    if (d.error) throw new Error(d.error.message);
    out = out.concat(d.data ?? [d]); url = d.paging?.next;
  }
  return out;
}
const results = row => {
  const a = Object.fromEntries((row.actions || []).map(x => [x.action_type, Number(x.value)]));
  for (const k of LEAD) if (a[k]) return [a[k], "잠재고객"];
  if (a.link_click) return [a.link_click, "링크 클릭"];
  return [0, "결과"];
};
async function accounts(env) {
  const list = (env.META_AD_ACCOUNTS || "").split(",").map(s => s.trim()).filter(Boolean);
  if (list.length) return list.map(a => a.startsWith("act_") ? a : "act_" + a);
  return ["act_460966095767035"];
}
const CF = "name,effective_status,creative{image_url,image_hash,video_id,thumbnail_url,object_type,object_story_spec{video_data{video_id,image_url,image_hash},link_data{image_hash,picture,child_attachments{image_hash,picture,video_id}}},asset_feed_spec{images{hash},videos{video_id,thumbnail_url}}}";
async function creatives(env, act, campaignId, since, until) {
  // 광고(소재)별 원본 이미지 + 광고별 성과. 같은 이미지는 한 번만.
  try {
    const [ads, rows] = await Promise.all([
      meta(env, `${campaignId}/ads`, { fields: CF, limit: 100 }),
      meta(env, `${campaignId}/insights`, { level: "ad", fields: "ad_id,impressions,reach,inline_link_clicks,inline_link_click_ctr,actions", time_range: { since, until }, limit: 200 }).catch(() => [])]);
    const stat = Object.fromEntries(rows.filter(r => r.ad_id).map(r => [r.ad_id, r]));
    const hashes = new Set(), videos = new Set();
    const parts = ads.map(a => {
      const c = a.creative || {}, os = c.object_story_spec || {}, ld = os.link_data || {}, vd = os.video_data || {}, af = c.asset_feed_spec || {};
      const h = [c.image_hash, ld.image_hash, vd.image_hash, ...(ld.child_attachments || []).map(x => x.image_hash), ...(af.images || []).map(x => x.hash)].filter(Boolean);
      const v = [c.video_id, vd.video_id, ...(ld.child_attachments || []).map(x => x.video_id), ...(af.videos || []).map(x => x.video_id)].filter(Boolean);
      h.forEach(x => hashes.add(x)); v.forEach(x => videos.add(x));
      return { a, h, v, fallback: c.image_url || vd.image_url || ld.picture || c.thumbnail_url };
    });
    const himg = {};
    if (hashes.size) {
      const imgs = await meta(env, `${act}/adimages`, { hashes: [...hashes], fields: "hash,url,permalink_url,width,height" }).catch(() => []);
      imgs.forEach(i => { himg[i.hash] = i.url || i.permalink_url; });
    }
    const vimg = {};
    await Promise.all([...videos].slice(0, 20).map(async id => {
      const [d] = await meta(env, id, { fields: "picture,thumbnails{uri,is_preferred,width}" }).catch(() => [{}]);
      const th = (d?.thumbnails?.data || []).sort((x, y) => (y.is_preferred - x.is_preferred) || (y.width - x.width))[0];
      vimg[id] = th?.uri || d?.picture;
    }));
    const seen = new Set(), out = [];
    parts.sort((x, y) => (y.a.effective_status === "ACTIVE") - (x.a.effective_status === "ACTIVE"));
    for (const p of parts) {
      const urls = [...p.h.map(x => ({ u: himg[x], video: false })), ...p.v.map(x => ({ u: vimg[x], video: true }))].filter(x => x.u);
      if (!urls.length && p.fallback) urls.push({ u: p.fallback, video: p.v.length > 0 });
      const st = stat[p.a.id] || {};
      const [res, lab] = results(st);
      urls.forEach((x, i) => {
        const key = x.u.split("?")[0];
        if (seen.has(key)) return;
        seen.add(key);
        out.push({ url: x.u, video: x.video, name: (p.a.name || "소재") + (urls.length > 1 ? ` (${i + 1})` : ""), on: p.a.effective_status === "ACTIVE",
          stat: st.impressions ? `${lab} ${n(res)} · 노출 ${n(st.impressions)} · 클릭 ${n(st.inline_link_clicks)}` : "" });
      });
    }
    return out;
  } catch (e) { return []; }
}
async function lookup(env, query) {
  const want = norm(query), today = kstToday(), lines = [];
  for (const act of await accounts(env)) {
    const camps = await meta(env, `${act}/campaigns`, { fields: "id,name,effective_status,start_time,stop_time", limit: 200,
      filtering: [{ field: "effective_status", operator: "IN", value: ["ACTIVE", "PAUSED", "CAMPAIGN_PAUSED", "ADSET_PAUSED", "COMPLETED", "WITH_ISSUES", "IN_PROCESS"] }] });
    const hit = camps.filter(c => want ? norm(c.name).includes(want) : c.effective_status === "ACTIVE");
    const max = want ? 8 : 6;
    await Promise.all(hit.slice(0, max).map(async (c, idx) => {
      const since = (c.start_time || today).slice(0, 10);
      const [[r], imgs] = await Promise.all([
        meta(env, `${c.id}/insights`, { fields: "impressions,reach,inline_link_clicks,inline_link_click_ctr,frequency,actions,date_start,date_stop", time_range: { since, until: today } }),
        creatives(env, act, c.id, since, today)]);
      const st = c.effective_status === "ACTIVE" ? "🟢 진행중" : c.effective_status === "COMPLETED" ? "⚪ 종료" : "⏸️ 중지";
      if (!r || !r.date_start) { lines[idx] = { name: c.name, text: `*${c.name}*\n${st}  ·  아직 노출 기록이 없어요`, imgs }; return; }
      const [res, lab] = results(r);
      lines[idx] = { name: c.name, imgs,
        text: `*${c.name}*\n${st}  ·  ${md(r.date_start)}~${md(r.date_stop)}\n🎯 ${lab} *${n(res)}*\n👀 도달 ${n(r.reach)}  ·  노출 ${n(r.impressions)}\n👆 클릭 ${n(r.inline_link_clicks)}  ·  CTR ${Number(r.inline_link_click_ctr || 0).toFixed(2)}%` };
    }));
  }
  return lines.filter(Boolean);
}
function detailBlocks(r) {
  const b = [{ type: "section", text: { type: "mrkdwn", text: r.text } }];
  if (!r.imgs.length) b.push({ type: "context", elements: [{ type: "mrkdwn", text: "소재 이미지를 불러오지 못했어요" }] });
  r.imgs.slice(0, 20).forEach((i, k) => {
    const title = `${k + 1}. ${i.name}${i.video ? " 🎬영상" : ""}${i.on ? "" : " (꺼짐)"}`.slice(0, 1900);
    b.push({ type: "image", image_url: i.url, alt_text: i.name.slice(0, 1900), title: { type: "plain_text", text: title } });
    if (i.stat) b.push({ type: "context", elements: [{ type: "mrkdwn", text: i.stat }] });
  });
  return b.slice(0, 50);
}
function toBlocks(head, rows) {
  const b = [{ type: "section", text: { type: "mrkdwn", text: head } }];
  for (const r of rows) {
    if (b.length > 44) break;
    b.push({ type: "divider" });
    const sec = { type: "section", text: { type: "mrkdwn", text: r.text } };
    if (r.imgs[0]) sec.accessory = { type: "image", image_url: r.imgs[0].url, alt_text: r.imgs[0].name.slice(0, 200) };
    b.push(sec);
    const more = r.imgs.slice(1, 10);
    if (more.length) b.push({ type: "context", elements: [...more.map(i => ({ type: "image", image_url: i.url, alt_text: i.name.slice(0, 200) })), { type: "mrkdwn", text: `소재 ${r.imgs.length}개` }].slice(0, 10) });
  }
  b.push({ type: "context", elements: [{ type: "mrkdwn", text: "<https://jh89492000.github.io/estimate/meta/|📈 전체 성과 페이지>  ·  금액은 표시하지 않아요" }] });
  return b;
}
async function slack(env, method, body) {
  const r = await fetch(`https://slack.com/api/${method}`, { method: "POST", headers: { "content-type": "application/json; charset=utf-8", authorization: `Bearer ${env.SLACK_BOT_TOKEN}` }, body: JSON.stringify(body) });
  return r.json();
}
async function handle(env, ev, ctx2) {
  const raw = clean(ev.text).replace(/<[^>]+>/g, " ");
  const query = raw.replace(STOP, " ").replace(/\s+/g, " ").trim();
  const where = { channel: ev.channel, thread_ts: ev.thread_ts || ev.ts, unfurl_links: false, unfurl_media: false };
  try {
    const rows = await lookup(env, query);
    if (!rows.length) return slack(env, "chat.postMessage", { ...where, text: `📊 '${query}'이(가) 들어간 메타 캠페인을 못 찾았어요. 캠페인 이름의 일부로 다시 써 주세요 (예: 청라아크원).` });
    const head = `📊 *메타 성과 ${query ? `'${query}'` : "진행중 전체"}*  ·  ${md(kstToday())} 기준  ·  캠페인 ${rows.length}개`;
    const plain = `${head}\n\n${rows.map(r => r.text).join("\n\n")}`;
    const r1 = await slack(env, "chat.postMessage", { ...where, text: plain.slice(0, 3900), blocks: toBlocks(head, rows) });
    if (!r1.ok) {
      // 이미지 문제로 실패하면 이미지 없이 다시
      const r2 = await slack(env, "chat.postMessage", { ...where, text: plain.slice(0, 3900), blocks: toBlocks(head, rows.map(r => ({ ...r, imgs: [] }))) });
      if (!r2.ok) await slack(env, "chat.postMessage", { ...where, text: plain.slice(0, 3900) });
    }
    if (query) await dispatch(env, "preview", ev, { query }, "🖼️ 광고별 게재 지면 미리보기(피드·스토리·릴스) 이미지 만드는 중이에요… (2~3분)");
  } catch (e) {
    await slack(env, "chat.postMessage", { ...where, text: `📊 메타 성과를 가져오지 못했어요 — ${String(e.message).slice(0, 120)}\n(토큰이 만료됐다면 관리자에게 알려주세요)` });
  }
}
// ── #광고현황: "담당 이름: 캠페인, 캠페인" → calendar/assign.json 즉시 반영
const CH_STATUS = "C0CTE6MGG86";
const TITLE_RE = /\s*(팀장님|팀장|실장님|실장|본부장님|본부장|부장님|부장|이사님|이사|대표님|대표|과장|차장|상무|대리|사원|주임|님)$/;
const b64e = s => { const b = new TextEncoder().encode(s); let x = ""; for (let i = 0; i < b.length; i += 0x8000) x += String.fromCharCode(...b.subarray(i, i + 0x8000)); return btoa(x); };
const b64d = s => new TextDecoder().decode(Uint8Array.from(atob(s.replace(/\n/g, "")), c => c.charCodeAt(0)));
async function gh(env, path, init = {}) {
  const r = await fetch(`https://api.github.com/repos/jh89492000/estimate/contents/${path}`, { ...init,
    headers: { authorization: `Bearer ${env.GH_TOKEN}`, accept: "application/vnd.github+json", "user-agent": "ontid-bot", "content-type": "application/json" } });
  return r.json();
}
async function assignCmd(env, ev) {
  const t = clean(ev.text).replace(/<[^>]+>/g, " ").trim();
  const m = t.match(/^담당\s*(해제|[^:：\n]{1,20}?)\s*[:：]\s*([\s\S]+)$/);
  if (!m) return false;
  const where = { channel: ev.channel, thread_ts: ev.ts, unfurl_links: false };
  const release = m[1].trim() === "해제";
  const mgr = release ? "" : m[1].trim().replace(TITLE_RE, "");
  const wants = m[2].split(/[,，\n]/).map(x => x.trim()).filter(Boolean);
  try {
    const camps = [];
    for (const act of await accounts(env)) camps.push(...await meta(env, `${act}/campaigns`, { fields: "id,name,effective_status", limit: 300 }));
    const file = await gh(env, "calendar/assign.json");
    const data = JSON.parse(b64d(file.content || "") || "{}");
    data.campaigns = data.campaigns || {};
    const done = [], miss = [];
    for (const w0 of wants) {
      const parts = w0.split("/").map(x => x.trim());
      const w = norm(parts[0]);
      const site = (parts.find(x => /^현장\s/.test(x)) || "").replace(/^현장\s*/, "");
      const client = (parts.find(x => /^광고주\s/.test(x)) || "").replace(/^광고주\s*/, "");
      let hit = camps.filter(c => norm(c.name) === w);
      if (!hit.length) hit = camps.filter(c => norm(c.name).includes(w));
      if (!w || !hit.length) { miss.push(parts[0]); continue; }
      for (const c of hit) {
        if (release) delete data.campaigns[c.id];
        else data.campaigns[c.id] = { ...(data.campaigns[c.id] || {}), manager: mgr, name: c.name, ...(site ? { site } : {}), ...(client ? { client } : {}) };
        done.push(c.name);
      }
    }
    if (done.length) {
      data.updated_at = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 16);
      const r = await gh(env, "calendar/assign.json", { method: "PUT", body: JSON.stringify({ message: `담당 ${release ? "해제" : "지정"}: ${mgr} (${done.length}개)`, content: b64e(JSON.stringify(data, null, 1) + "\n"), sha: file.sha }) });
      if (!r.content) throw new Error(r.message || "저장 실패");
    }
    const uniq = [...new Set(done)];
    let msg = uniq.length ? `✅ ${release ? "담당 해제" : `담당 *${mgr}*`} — ${uniq.length}개 캠페인\n${uniq.map(x => `• ${x}`).join("\n")}\n_캘린더·알림에 1~2분 안에 반영돼요_` : "";
    if (miss.length) msg += `${msg ? "\n\n" : ""}⚠️ 못 찾은 캠페인: ${miss.join(", ")}\n캠페인 이름의 일부로 다시 써 주세요.`;
    await slack(env, "chat.postMessage", { ...where, text: msg });
  } catch (e) {
    await slack(env, "chat.postMessage", { ...where, text: `⚠️ 담당 지정을 저장하지 못했어요 — ${String(e.message).slice(0, 120)}` });
  }
  return true;
}
const CH_EST = "C0CT0PR6NH5", CH_REP = "C0CT0PR7R8F", CH_RES = "C0CVCQ2P6QH"; // #견적서, #광고리포트, #광고성과
const MEDIA = /(아나운서|meta|메타|페이스북|인스타|sns|유튜브|youtube|쇼츠|gfa|파워\s*링크|gdn|디[맨멘]드\s*젠|카카오|모먼트|lms|문자|숏폼|영상\s*제작|홈페이지|랜딩)/i;
async function dispatch(env, type, ev, extra = {}, label0 = "") {
  const r = await fetch("https://api.github.com/repos/jh89492000/estimate/dispatches", { method: "POST",
    headers: { authorization: `Bearer ${env.GH_TOKEN}`, accept: "application/vnd.github+json", "user-agent": "ontid-bot", "content-type": "application/json" },
    body: JSON.stringify({ event_type: type, client_payload: { channel: ev.channel, ts: ev.ts, thread_ts: ev.thread_ts || "", user: ev.user, text: clean(ev.text).slice(0, 3000), ...extra } }) });
  const label = label0 || (type === "estimate" ? "📄 견적서 만드는 중이에요… (1분 정도)" : "📊 리포트 만드는 중이에요… (1~2분)");
  await slack(env, "chat.postMessage", { channel: ev.channel, thread_ts: ev.thread_ts || ev.ts, text: r.ok ? label : `⚠️ 자동 생성을 시작하지 못했어요 (${r.status}). Claude가 1시간 안에 처리해요.` });
}
export default {
  async fetch(req, env, ctx) {
    if (req.method !== "POST") return new Response("ontid bot ok");
    const body = await req.text();
    if (!(await verify(req, body, env.SLACK_SIGNING_SECRET))) return new Response("bad signature", { status: 401 });
    const p = JSON.parse(body);
    if (p.type === "url_verification") return new Response(p.challenge);
    if (req.headers.get("x-slack-retry-num")) return new Response("ok");
    const ev = p.event || {};
    const isMsg = ev.type === "message" && !ev.subtype && !ev.bot_id;
    const isMention = ev.type === "app_mention";
    const txt = clean(ev.text);
    const fileShare = ev.type === "message" && ev.subtype === "file_share" && !ev.bot_id;
    const auto = /^(?:[📊📄🔔📅💰⏳📌📝📘⚠️✅🖼️🚨]|:(?:pushpin|memo|blue_book|bar_chart|page_facing_up|bell|date|moneybag|hourglass_flowing_sand|hourglass|warning|white_check_mark|frame_with_picture|rotating_light|calendar):)/u.test(txt.trim());
    const top = !ev.thread_ts || ev.thread_ts === ev.ts;
    if (!auto && (isMsg || fileShare) && top && ev.channel === CH_EST && MEDIA.test(txt) && /\d|서비스/.test(txt))
      ctx.waitUntil(dispatch(env, "estimate", ev));
    else if (!auto && (isMsg || fileShare) && top && ev.channel === CH_REP && /리포트|보고서/.test(txt))
      ctx.waitUntil(dispatch(env, "report", ev, { files: (ev.files || []).map(f => ({ url: f.url_private_download || f.url_private, name: f.name, mimetype: f.mimetype })) }));
    else if (isMsg && ev.channel === CH_STATUS && !auto && /^담당/.test(txt))
      ctx.waitUntil(assignCmd(env, ev));
    else if ((isMsg || isMention) && ev.channel === CH_RES && top && !auto)
      ctx.waitUntil(handle(env, ev, ctx));
    return new Response("ok");
  },
  // 매일 아침 토큰 만료 확인 → 7일 이내면 알림
  async scheduled(event, env, ctx) {
    try {
      const u = `https://graph.facebook.com/${V}/debug_token?input_token=${env.META_TOKEN}&access_token=${env.META_TOKEN}`;
      const d = (await (await fetch(u)).json()).data || {};
      const left = d.expires_at ? (d.expires_at * 1000 - Date.now()) / 864e5 : 999;
      if (d.is_valid === false || left < 7)
        await slack(env, "chat.postMessage", { channel: env.ALERT_CHANNEL || "C0CTE6MGG86",
          text: d.is_valid === false ? "⚠️ 메타 연동 토큰이 만료됐어요 — 새 토큰 발급이 필요해요." : `⏳ 메타 연동 토큰이 ${Math.ceil(left)}일 뒤 만료돼요 — 새로 발급해 주세요.` });
    } catch (e) {}
  },
};
