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
async function handle(env, ev) {
  const raw = clean(ev.text).replace(/<[^>]+>/g, " ");
  const query = raw.replace(STOP, " ").replace(/\s+/g, " ").trim();
  const where = { channel: ev.channel, thread_ts: ev.thread_ts || ev.ts, unfurl_links: false, unfurl_media: false };
  try {
    const rows = await lookup(env, query);
    if (!rows.length) return slack(env, "chat.postMessage", { ...where, text: `📊 '${query}'이(가) 들어간 메타 캠페인을 못 찾았어요. 캠페인 이름의 일부로 다시 써 주세요 (예: 청라아크원).` });
    const head = `📊 *메타 성과 ${query ? `'${query}'` : "진행중 전체"}*  ·  ${md(kstToday())} 기준  ·  캠페인 ${rows.length}개`;
    const plain = `${head}\n\n${rows.map(r => r.text).join("\n\n")}`;
    if (query) {
      await slack(env, "chat.postMessage", { ...where, text: head, blocks: [{ type: "section", text: { type: "mrkdwn", text: head + "\n캠페인별로 소재 원본 이미지와 소재별 성과를 이어서 올려요." } }] });
      for (const r of rows) {
        const x = await slack(env, "chat.postMessage", { ...where, text: r.text, blocks: detailBlocks(r) });
        if (!x.ok) {
          // 이미지 하나라도 못 불러오면 이미지별로 나눠서 다시
          await slack(env, "chat.postMessage", { ...where, text: r.text, blocks: detailBlocks({ ...r, imgs: [] }).slice(0, 1) });
          for (const i of r.imgs.slice(0, 20)) await slack(env, "chat.postMessage", { ...where, text: i.name, blocks: detailBlocks({ text: `*${r.name}*`, imgs: [i] }).slice(1) });
        }
      }
      await slack(env, "chat.postMessage", { ...where, text: "전체 성과 페이지", blocks: [{ type: "context", elements: [{ type: "mrkdwn", text: "<https://jh89492000.github.io/estimate/meta/|📈 전체 성과 페이지>  ·  금액은 표시하지 않아요  ·  이미지를 눌러 크게 보고 저장할 수 있어요" }] }] });
      return;
    }
    const r1 = await slack(env, "chat.postMessage", { ...where, text: plain.slice(0, 3900), blocks: toBlocks(head, rows) });
    if (!r1.ok) {
      // 이미지 문제로 실패하면 이미지 없이 다시
      const r2 = await slack(env, "chat.postMessage", { ...where, text: plain.slice(0, 3900), blocks: toBlocks(head, rows.map(r => ({ ...r, imgs: [] }))) });
      if (!r2.ok) await slack(env, "chat.postMessage", { ...where, text: plain.slice(0, 3900) });
    }
  } catch (e) {
    await slack(env, "chat.postMessage", { ...where, text: `📊 메타 성과를 가져오지 못했어요 — ${String(e.message).slice(0, 120)}\n(토큰이 만료됐다면 관리자에게 알려주세요)` });
  }
}
const CH_EST = "C0CT0PR6NH5", CH_REP = "C0CT0PR7R8F", CH_RES = "C0CVCQ2P6QH"; // #견적서, #광고리포트, #광고성과
const MEDIA = /(아나운서|meta|메타|페이스북|인스타|sns|유튜브|youtube|쇼츠|gfa|파워\s*링크|gdn|디[맨멘]드\s*젠|카카오|모먼트|lms|문자|숏폼|영상\s*제작|홈페이지|랜딩)/i;
async function dispatch(env, type, ev, extra = {}) {
  const r = await fetch("https://api.github.com/repos/jh89492000/estimate/dispatches", { method: "POST",
    headers: { authorization: `Bearer ${env.GH_TOKEN}`, accept: "application/vnd.github+json", "user-agent": "ontid-bot", "content-type": "application/json" },
    body: JSON.stringify({ event_type: type, client_payload: { channel: ev.channel, ts: ev.ts, thread_ts: ev.thread_ts || "", user: ev.user, text: clean(ev.text).slice(0, 3000), ...extra } }) });
  const label = type === "estimate" ? "📄 견적서 만드는 중이에요… (1분 정도)" : "📊 리포트 만드는 중이에요… (1~2분)";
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
    const auto = /^[📊📄🔔📅💰⏳📌📝⚠️]/u.test(txt.trim());
    const top = !ev.thread_ts || ev.thread_ts === ev.ts;
    if (!auto && (isMsg || fileShare) && top && ev.channel === CH_EST && MEDIA.test(txt) && /\d|서비스/.test(txt))
      ctx.waitUntil(dispatch(env, "estimate", ev));
    else if (!auto && (isMsg || fileShare) && top && ev.channel === CH_REP && /리포트|보고서/.test(txt))
      ctx.waitUntil(dispatch(env, "report", ev, { files: (ev.files || []).map(f => ({ url: f.url_private_download || f.url_private, name: f.name, mimetype: f.mimetype })) }));
    else if ((isMsg || isMention) && ev.channel === CH_RES && top && !auto)
      ctx.waitUntil(handle(env, ev));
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
