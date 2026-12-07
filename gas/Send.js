/**
 * 確認點②之後：步驟 8～12。
 */

/** 目前登入的人是誰（依「分館與人員」的 Email 欄）。任一位行銷專員都能確認（FLOW-03）。 */
function currentStaff() {
  var email = (Session.getActiveUser().getEmail() || '').toLowerCase();
  var s = staffList().filter(function (r) { return String(r['Email'] || '').toLowerCase() === email && email; })[0];
  if (s && isMarketing(s)) return { id: s['人員編號'], name: s['姓名'], email: email };
  return { id: '', name: '', email: email, denied: true };
}

/**
 * 步驟 8～11。actions: [{ key, action: 'confirm'|'edit'|'remove', text, reason }]
 * - 移除：一定要填原因，回填「人工移除」，不算發過（PRI-05、CON-06）
 * - 修改：再檢查一次，不通過就擋下退回專員（MSG-10）
 * - 確認：發送前用最新資料重新檢查資格（步驟 9），有綁定就推播，沒綁定記「未綁定」（步驟 10）
 * - 寫入發送紀錄，同時回填判斷表（步驟 11）
 */
function submitActions(actions) {
  var who = currentStaff();
  if (who.denied) throw new Error('你的帳號（' + who.email + '）不是行銷專員，不能確認發送');
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    processLineEventsUnlocked(); // 先吃進最新的封鎖／退訂
    var d = loadAll();
    var rows = {};
    readObjects(SHEET.JUDGE).forEach(function (r) { rows[judgeKey(r)] = r; });
    var bound = lineMap();
    var sends = d.sends.slice();
    var upd = {}, newSends = [], results = [];
    var now = nowText();
    actions.forEach(function (a) {
      var r = rows[a.key];
      if (!r) { results.push({ key: a.key, ok: false, msg: '找不到這一列' }); return; }
      if (r['發送狀態'] !== STATUS.PENDING) { results.push({ key: a.key, ok: false, msg: '這一列已經處理過（' + r['發送狀態'] + '）' }); return; }
      var u = { 確認者: who.name, 確認時間: now };
      if (a.action === 'remove') {
        if (!String(a.reason || '').trim()) { results.push({ key: a.key, ok: false, msg: '移除要填原因' }); return; }
        u['專員動作'] = '移除'; u['移除原因'] = a.reason; u['發送狀態'] = STATUS.REMOVED;
        upd[a.key] = u; results.push({ key: a.key, ok: true, msg: '已移除' });
        return;
      }
      var text = r['文案'];
      u['專員動作'] = '確認';
      if (a.action === 'edit') {
        var probs = validateMessage(a.text, r, d.cfg.offers, d.cfg.healthWords);
        if (probs.length) { results.push({ key: a.key, ok: false, msg: '修改後的文案沒通過：' + probs.join('；') }); return; }
        text = String(a.text).trim();
        u['專員動作'] = '修改'; u['文案'] = text; u['文案來源'] = '專員修改'; u['文案檢查'] = '通過';
      }
      // 步驟 9｜發送前複查
      var T = r['判斷日'];
      var why = recheckMember(r['會員編號'], T, d.P, sends);
      if (why) {
        u['發送狀態'] = STATUS.RECHECK; u['發送備註'] = why;
        upd[a.key] = u; results.push({ key: a.key, ok: false, msg: '發送前複查不發：' + why });
        return;
      }
      // 步驟 10｜發送（發出去的是專員改過的版本，逐字稿 [06:01]）
      var uid = bound[r['會員編號']];
      var st, err = '';
      if (!uid) st = STATUS.UNBOUND;
      else {
        var res = linePush(uid, text);
        st = res.ok ? STATUS.SENT : STATUS.FAILED;
        err = res.ok ? '' : res.error;
      }
      u['發送狀態'] = st; u['發送時間'] = nowText(); u['發送備註'] = err;
      upd[a.key] = u;
      var s = { 發送日: T, 會員編號: r['會員編號'], 分館: r['分館'], 觸發: r['觸發'], 訊息: text, 狀態: st, 確認者: who.name, 發送時間: u['發送時間'], 失敗原因: err, 來源: '系統' };
      newSends.push(s); sends.push(s);
      results.push({ key: a.key, ok: st !== STATUS.FAILED, msg: st + (err ? '：' + err : '') });
    });
    // 步驟 11｜先寫發送紀錄，再回填判斷表；不一致以發送紀錄為準（DATA-13）
    appendObjects(SHEET.SENDLOG, SEND_COLS, newSends);
    updateJudge(upd);
    return results;
  } finally { lock.releaseLock(); }
}

/**
 * 步驟 12｜手動傳給未綁定會員後勾選「人工發送」。
 * 只能改最新一份名單（隔天新名單產生前截止，SEND-06）。
 */
function markManual(keys) {
  var who = currentStaff();
  if (who.denied) throw new Error('你的帳號不是行銷專員');
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    var all = readObjects(SHEET.JUDGE);
    var latest = all.reduce(function (m, r) { return r['判斷來源'] === '每日' && r['判斷日'] > m ? r['判斷日'] : m; }, '');
    var ok = {}, upd = {};
    all.forEach(function (r) {
      var k = judgeKey(r);
      if (keys.indexOf(k) >= 0 && r['判斷日'] === latest && r['發送狀態'] === STATUS.UNBOUND) {
        ok[k] = true;
        upd[k] = { 發送狀態: STATUS.MANUAL, 發送備註: '人工發送（' + who.name + ' ' + nowText() + '）' };
      }
    });
    // 發送紀錄也一起改
    var sh = sheetOf(SHEET.SENDLOG, SEND_COLS);
    var vals = sh.getDataRange().getDisplayValues();
    var ci = {}; vals[0].forEach(function (h, i) { ci[h] = i; });
    for (var i = 1; i < vals.length; i++) {
      var k = vals[i][ci['發送日']] + '|' + vals[i][ci['會員編號']] + '|' + vals[i][ci['觸發']];
      if (ok[k] && vals[i][ci['狀態']] === STATUS.UNBOUND) {
        vals[i][ci['狀態']] = STATUS.MANUAL;
        vals[i][ci['確認者']] = vals[i][ci['確認者']] + '／人工發送：' + who.name;
      }
    }
    sh.getRange(1, 1, vals.length, vals[0].length).setNumberFormat('@').setValues(vals);
    updateJudge(upd);
    return Object.keys(ok).length;
  } finally { lock.releaseLock(); }
}
