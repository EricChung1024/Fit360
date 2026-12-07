/**
 * LINE 官方帳號（Messaging API）。
 * - 推播：步驟 10（SEND-01）、月報通知：步驟 14e（RPT-12）
 * - 封鎖／解除封鎖：步驟 15、16（CON-07～CON-09）。webhook 由 gas-webhook 專案收，寫進「LINE事件」表，這裡負責處理。
 */
function linePush(userId, text) {
  var token = prop('LINE_CHANNEL_ACCESS_TOKEN');
  if (!token) return { ok: false, error: '未設定 LINE_CHANNEL_ACCESS_TOKEN' };
  try {
    var res = UrlFetchApp.fetch('https://api.line.me/v2/bot/message/push', {
      method: 'post',
      contentType: 'application/json',
      headers: { Authorization: 'Bearer ' + token, 'X-Line-Retry-Key': Utilities.getUuid() },
      payload: JSON.stringify({ to: userId, messages: [{ type: 'text', text: text }] }),
      muteHttpExceptions: true
    });
    var code = res.getResponseCode();
    if (code === 200) return { ok: true };
    var msg = '';
    try { msg = JSON.parse(res.getContentText()).message; } catch (e) { msg = res.getContentText().slice(0, 120); }
    return { ok: false, error: 'HTTP ' + code + ' ' + msg };
  } catch (e) {
    return { ok: false, error: String(e.message || e) };
  }
}

/** 依職務通知人員（綁定對照表裡「人員」那幾列）。role 例：'行銷專員'、'行銷主管'、'店長'。 */
function notifyStaff(filterFn, text) {
  var map = lineMap();
  var sent = [];
  staffList().filter(filterFn).forEach(function (s) {
    var uid = map[normId(s['人員編號'])];
    if (uid) { var r = linePush(uid, text); if (r.ok) sent.push(s['人員編號']); }
  });
  return sent;
}

/**
 * 處理 webhook 收到的事件（每 5 分鐘一次，發送前也會先跑一次）。
 * unfollow（封鎖）→ 記一筆退訂，來源「LINE 封鎖」（CON-07）
 * follow 且 isUnblocked（解除封鎖）→ 恢復封鎖前的同意狀態，來源「LINE 解除封鎖」（CON-08）
 * 文字「退訂」→ 記一筆退訂，來源「LINE 回覆退訂」【假設：文案結尾的退訂句】
 * 都列進「封鎖名單_待登錄」給專員到會員系統登錄（步驟 16、CON-09）
 */
function processLineEvents() {
  var lock = LockService.getScriptLock();
  if (!lock.tryLock(20000)) return;
  try { processLineEventsUnlocked(); } finally { lock.releaseLock(); }
}

/** 已經拿到鎖的流程（每日名單、確認發送）直接呼叫這個。 */
function processLineEventsUnlocked() {
  {
    var sh = sheetOf(SHEET.LINE_EVENTS, LINE_EVENT_COLS);
    var vals = sh.getDataRange().getDisplayValues();
    if (vals.length < 2) return;
    var head = vals[0], ci = {}; head.forEach(function (h, i) { ci[h] = i; });
    var uid2mem = {};
    readObjects(FILES.line.label).forEach(function (r) { if (r['LINE userId'] && r['類型'] === '會員') uid2mem[r['LINE userId']] = normId(r['編號']); });
    var members = {};
    readObjects(FILES.members.label).forEach(function (m) { members[normId(m['會員編號'])] = m; });
    var lc = readObjects(SHEET.LINE_CONSENT);
    var consentAll = readObjects(FILES.consent.label);
    var newConsent = [], todo = [], friends = [];
    for (var i = 1; i < vals.length; i++) {
      var r = vals[i];
      if (r[ci['處理結果']]) continue;
      var ev = r[ci['事件']], uid = r[ci['LINE userId']], text = r[ci['文字']];
      var when = r[ci['收到時間']], day = toIso(when) || todayIso();
      var mid = uid2mem[uid];
      var result = '';
      if (!mid) {
        friends.push({ 時間: when, 事件: ev, 'LINE userId': uid, 最近文字: text });
        result = '不在綁定對照表，已記到「LINE好友」';
      } else if (ev === 'unfollow' || (ev === 'message' && text.trim() === '退訂')) {
        var before = lastConsent(mid, consentAll, lc.concat(newConsent));
        var src = ev === 'unfollow' ? 'LINE 封鎖' : 'LINE 回覆退訂';
        newConsent.push({ 會員編號: mid, 日期: day, 動作: '退訂', 來源: src, 封鎖前狀態: before, 'LINE userId': uid, 時間: when });
        todo.push(todoRow(day, mid, members[mid], src, '退訂'));
        if (ev === 'message') linePush(uid, '已為您停止接收關懷訊息。如果之後想再收到，請洽櫃台。');
        result = '已記退訂（' + src + '）';
      } else if (ev === 'follow' && r[ci['解除封鎖']] === 'true') {
        var all = lc.concat(newConsent).filter(function (x) { return x['會員編號'] === mid && x['來源'] === 'LINE 封鎖'; });
        var restore = all.length ? all[all.length - 1]['封鎖前狀態'] : '';
        if (restore && restore !== '退訂') {
          newConsent.push({ 會員編號: mid, 日期: day, 動作: restore, 來源: 'LINE 解除封鎖', 封鎖前狀態: '', 'LINE userId': uid, 時間: when });
          todo.push(todoRow(day, mid, members[mid], 'LINE 解除封鎖', restore));
          result = '已恢復封鎖前狀態：' + restore;
        } else result = '解除封鎖，但封鎖前不是同意狀態，維持不變';
      } else result = '略過（' + ev + '）';
      vals[i][ci['處理結果']] = result;
    }
    appendObjects(SHEET.LINE_CONSENT, LINE_CONSENT_COLS, newConsent);
    appendObjects(SHEET.BLOCK_TODO, BLOCK_TODO_COLS, todo);
    appendObjects(SHEET.LINE_FRIENDS, FRIEND_COLS, friends);
    sh.getRange(1, 1, vals.length, head.length).setNumberFormat('@').setValues(vals);
  }
}

function lastConsent(mid, uploaded, lineRows) {
  var rs = sortBy(uploaded.filter(function (r) { return normId(r['會員編號']) === mid; })
    .map(function (r, i) { return { d: toIso(r['日期']), i: i, a: r['動作'] }; })
    .concat(lineRows.filter(function (r) { return r['會員編號'] === mid; }).map(function (r, i) { return { d: r['日期'], i: 100000 + i, a: r['動作'] }; })), ['d', 'i']);
  return rs.length ? rs[rs.length - 1].a : '';
}

function todoRow(day, mid, m, ev, act) {
  return { 日期: day, 會員編號: mid, 姓名: m ? m['姓名'] : '', 分館: m ? m['分館'] : '', 事件: ev, 請到會員系統登錄: act, 已登錄: '' };
}
