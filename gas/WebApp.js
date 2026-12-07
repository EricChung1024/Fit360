/**
 * 「表單系統」：Apps Script 網頁（手機也能開，逐字稿 [08:43]）。
 * 部署成網頁應用程式時選「以存取網頁應用程式的使用者身分執行」，
 * 並把主試算表只分享給行銷專員（店長只收月報檔，看不到這裡）。
 */
function doGet() {
  return HtmlService.createTemplateFromFile('Index').evaluate()
    .setTitle('Fit360 會員關懷')
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

function guard() {
  var who = currentStaff();
  if (who.denied) throw new Error('你的帳號（' + (who.email || '未登入') + '）不在「分館與人員」的行銷專員名單（Email 欄）裡');
  return who;
}

/** 確認頁需要的資料。T 不給就用今天；示範時可指定日期。 */
function apiDashboard(T) {
  var who = guard();
  T = T || todayIso();
  var rows = readObjects(SHEET.JUDGE).filter(function (r) { return r['判斷日'] === T; });
  var bound = lineMap();
  var all = readObjects(SHEET.JUDGE);
  var latest = all.reduce(function (m, r) { return r['判斷來源'] === '每日' && r['判斷日'] > m ? r['判斷日'] : m; }, '');
  var pick = function (r) {
    return { key: judgeKey(r), 會員編號: r['會員編號'], 姓名: r['姓名'], 分館: r['分館'], 觸發: r['觸發'], 觸發依據: r['觸發依據'],
      是否可發: r['是否可發'], 不發原因: r['不發原因'], 文案: r['文案'], 文案來源: r['文案來源'], 文案檢查: r['文案檢查'],
      發送狀態: r['發送狀態'], 發送備註: r['發送備註'], 確認者: r['確認者'], 綁定: !!bound[r['會員編號']] };
  };
  var logs = readObjects(SHEET.RUNLOG).filter(function (l) { return l['判斷日'] === T; }).slice(-5);
  return {
    who: who.name, T: T, latest: latest,
    sendable: rows.filter(function (r) { return r['是否可發'] === '可發'; }).map(pick),
    notSent: rows.filter(function (r) { return r['是否可發'] !== '可發'; }).map(pick),
    logs: logs,
    quarantine: readObjects(SHEET.QUARANTINE).filter(function (q) { return q['判斷日'] === T; }),
    blockTodo: readObjects(SHEET.BLOCK_TODO).filter(function (b) { return !b['已登錄']; }),
    offers: loadConfig().offers
  };
}

function apiUpload(files) { guard(); return uploadFiles(files); }
function apiRun(T, force) { guard(); return dailyRun(T || todayIso(), !!force); }
function apiSubmit(actions) { return submitActions(actions); }
function apiManual(keys) { return markManual(keys); }
function apiCheck(key, text) {
  guard();
  var r = readObjects(SHEET.JUDGE).filter(function (x) { return judgeKey(x) === key; })[0];
  var cfg = loadConfig();
  return validateMessage(text, r, cfg.offers, cfg.healthWords);
}
function apiPreLaunch(month) { guard(); var l = runPreLaunch(month); return l['全館'].url; }

function include(name) { return HtmlService.createHtmlOutputFromFile(name).getContent(); }
