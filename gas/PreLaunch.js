/**
 * 流程圖頁 3｜上線前月份（10 月）重算（步驟 17｜RPT-11）。
 * 先在確認頁上傳「上線前發送紀錄」（發送紀錄_1001-1031.csv），再執行。
 */
function runPreLaunch(month) {
  month = month || '2026-10';
  var T0 = month + '-01';
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  var extra, note;
  try {
    var legacy = readObjects(FILES.legacySends.label).map(function (r) {
      return { 發送日: toIso(r['發送日']), 會員編號: normId(r['會員編號']), 分館: r['分館'], 觸發: r['觸發'], 訊息: r['訊息'], 狀態: r['狀態'], 確認者: r['確認者'] };
    });
    if (!legacy.length) throw new Error('請先上傳「上線前發送紀錄」');
    var d = loadAll();
    // 七天限制看實際發送紀錄；月初往前 7 天沒有紀錄就當作沒發（DATA-08）
    var actual = legacy.map(function (s) { return Object.assign({}, s, { 狀態: STATUS.MANUAL }); });
    var rows = [];
    for (var x = T0; x.slice(0, 7) === month; x = addDays(x, 1)) {
      rows = rows.concat(runDay(x, d.P, { sends: actual, holidays: d.cfg.holidays, source: '依規則重算' }));
    }
    var idx = {};
    rows.forEach(function (r) { idx[judgeKey(r)] = r; });
    // 逐筆回填實際發送：「已發送」記成「人工發送」，來源「上線前人工發送」（DATA-09）
    var wrong = 0;
    legacy.forEach(function (s) {
      var k = judgeKey(s), r = idx[k];
      if (r && r['是否可發'] === '可發') {
        r['發送狀態'] = STATUS.MANUAL; r['發送備註'] = '上線前人工發送'; r['文案'] = s['訊息']; r['確認者'] = s['確認者']; r['比對'] = '一致';
        return;
      }
      wrong++; // 錯發：以「則」計算，算進發送數與成效，不算進沒發原因
      if (!r) {
        var m = d.P.members.filter(function (mm) { return mm['會員編號'] === s['會員編號']; })[0] || {};
        r = { 判斷日: s['發送日'], 會員編號: s['會員編號'], 姓名: m['姓名'] || '', 性別: m['性別'] || '', 分館: s['分館'], 觸發: s['觸發'],
          觸發依據: '依規則今天不符合這種關懷', 是否可發: '', 不發原因: '', 會籍到期日: '', 同意狀態: '', 偏好課程: m['偏好課程'] || '', 判斷來源: '依規則重算' };
        rows.push(r); idx[k] = r;
      }
      r['發送狀態'] = STATUS.MANUAL; r['發送備註'] = '上線前人工發送'; r['文案'] = s['訊息']; r['確認者'] = s['確認者'];
      r['比對'] = '錯發' + (r['不發原因'] ? '（依規則不發：' + r['不發原因'] + '）' : '');
    });
    // 漏發：依規則可發、實際沒發 → 回填「上線前未發」，以「人次」計算，不算進成效（RPT-10）
    var missed = 0;
    rows.forEach(function (r) {
      if (r['是否可發'] === '可發' && !r['發送狀態']) { r['發送狀態'] = STATUS.PRE_MISSED; r['比對'] = '漏發'; missed++; }
    });
    // 成效只評估實際發出的訊息
    var T = todayIso();
    rows.forEach(function (r) {
      if (r['發送狀態'] !== STATUS.MANUAL) return;
      var e = judgeEffect({ 發送日: r['判斷日'], 會員編號: r['會員編號'], 觸發: r['觸發'], 狀態: STATUS.MANUAL }, d.P, T);
      r['成效'] = e.成效; r['判定日'] = e.判定日; r['判定方式'] = e.判定方式; r['佐證'] = e.佐證;
    });
    // 寫回判斷表（先清掉這個月舊的重算結果）
    var keep = readObjects(SHEET.JUDGE).filter(function (r) { return !(r['判斷日'].slice(0, 7) === month && r['判斷來源'] === '依規則重算'); });
    writeObjects(SHEET.JUDGE, JUDGE_COLS, keep.concat(rows));
    // 發送紀錄也補進來（七天限制、成效都看它）
    var have = {};
    readObjects(SHEET.SENDLOG).forEach(function (s) { have[judgeKey(s)] = true; });
    appendObjects(SHEET.SENDLOG, SEND_COLS, legacy.filter(function (s) { return !have[judgeKey(s)]; }).map(function (s) {
      return { 發送日: s['發送日'], 會員編號: s['會員編號'], 分館: s['分館'], 觸發: s['觸發'], 訊息: s['訊息'], 狀態: STATUS.MANUAL, 確認者: s['確認者'], 發送時間: '', 失敗原因: '', 來源: '上線前人工發送' };
    }));
    extra = { 錯發則數: wrong, 漏發人次: missed };
    note = ['本月判斷依規則重算，發送依實際發送紀錄（上線前沒有快照與每日確認紀錄，所以沒有確認點②）。',
      '漏發是「依規則可發、實際未發」的中性說法，請企業自行核對。錯發 ' + wrong + ' 則、漏發 ' + missed + ' 人次。'];
    log(T, '上線前重算', '完成', month + '：錯發 ' + wrong + ' 則、漏發 ' + missed + ' 人次');
  } finally { lock.releaseLock(); }
  // 接頁 2：14a～14e
  return buildAndDeliver(month, { note: note, extra: extra });
}
