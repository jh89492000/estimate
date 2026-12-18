# #가망고객 후속 알림 규칙

> 자동 답글은 직원 계정 이름으로 올라갑니다. 📄 📊 🔔 📅 💰 ⏳ 📌 📝 로 시작하는 글·댓글과 "빠진 칸이 있어요"·"알려주세요" 같은 자동 질문은 자동화가 쓴 것이므로 요청·수정으로 읽지 않습니다.

채널 **#가망고객** (`C0CTGV5C606`). 데이터: `prospects/data.json`.

## 읽기
- `[가망고객 등록]` 글(또는 현장·고객이 담긴 글) = 한 건. id = ts. 담당자 = 기본은 글 올린 사람(author_id, author), 글이나 댓글에 "담당 ○○"/"담당자 ○○로 변경"이 있으면 그 사람으로 바꾸고 알림 멘션도 그 사람에게.
- 칸: 현장명, 고객, 진행 단계(첫 미팅/제안/견적 발송/계약 임박), 예상 매체·예산, 상황 메모, 다음 액션(날짜 → next_date YYYY-MM-DD).
- 스레드 댓글: 작성자가 단계·다음 액션을 바꾸면 반영. 작성자가 아닌 사람의 댓글 또는 👀🔥✅❌ 반응 = 관리자 피드백 → `last_feedback_at`(KST 날짜시각), `feedback_by`.
- 반응 ✅ → status `won`(계약), ❌ → `drop`, 🔥 → `hot: true`.
- 저장 칸(페이지가 씀): id, site, client, manager, author_id, stage, media(예상 매체·예산), memo, next_action, next_date, created(등록일), hot, status, slack_url,
  feedback: 스레드 댓글 전부를 시간순으로 `{by(이름), at(YYYY-MM-DDTHH:MM), text, self}` — 담당자 본인 댓글은 `self: true`, 관리자(다른 사람) 댓글은 self 없음. 반응도 `{by, at, text:"🔥 집중 표시"}`처럼 기록. 자동 알림 글은 넣지 않음.
- `sample: true` 항목(예시)은 수정하지 않음.
- 페이지: https://jh89492000.github.io/estimate/prospects/ (담당자별 보기)

## 아침 알림 (오전 9시 이후 첫 실행, 하루 한 번, `ops/state.json`의 `prospects_alert_date`)
#가망고객에 한 글로 올립니다. 해당이 없으면 그 줄은 생략, 전부 없으면 글을 올리지 않음.
```
🔔 MM/DD 가망고객 체크
📌 오늘 다음 액션: <@작성자> 현장(고객) — 액션, ...
⏰ 지난 액션(업데이트 필요): <@작성자> 현장 (M/D), ...
💬 피드백 대기 2일 이상: 현장(작성자, 등록 M/D), ...
🔥 집중 관리 중: 현장, ...
👉 담당자별 보기 https://jh89492000.github.io/estimate/prospects/
```
- 피드백 대기: status가 won/drop이 아니고, 등록 후 2일 이상 지났는데 `last_feedback_at`이 없는 건.

## 하지 않는 것
- 고객 연락처는 data.json에 저장하지 않음(현장·고객 이름·단계만).
