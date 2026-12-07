/**
 * 流程圖頁 2｜步驟 14：月報。每月第一個上班日自動產生上個月的，不設確認點（RPT-07、RPT-13）。
 */

/** 每天早上的排程：今天是第一個上班日、上個月月報還沒做 → 做。 */
function monthlyIfDue() {
  var T = todayIso();
  var cfg = loadConfig();
  var p = T.split('-').map(Number);
  if (T !== firstWorkday(p[0], p[1], cfg.holidays)) return;
  var month = prevMonthEnd(T).slice(0, 7);
  var done = readObjects(SHEET.RUNLOG).some(function (r) { return r['類型'] === '月報' && r['說明'].indexOf(month) === 0; });
  if (!done) buildAndDeliver(month, {});
}

/**
 * 14a 算月報 → 14b AI 三點觀察 → 14c 數字比對 → 14d 全館版＋分館版 → 14e LINE 通知。
 * opts: { note: [額外說明], extra: {錯發則數, 漏發人次} }
 */
function buildAndDeliver(month, opts) {
  var T = todayIso();
  var d = loadAll();
  updateEffects(T, d);
  var rows = readObjects(SHEET.JUDGE).filter(function (r) { return r['判斷日'].slice(0, 7) === month; });
  var branches = branchList();
  var base = { month: month, asOf: T, branches: branches, note: opts.note, extra: opts.extra, snapshotDate: lastSnapshotDate() };
  var full = buildMonthlyReport(rows, base);
  var obs = writeObservations(full);
  var folder = reportFolder(month);
  var staff = staffList();
  var links = {};
  links['全館'] = writeReportFile(folder, month + ' 會員關懷月報_全館', full, obs);
  share(links['全館'].id, staff.filter(function (s) { return s['職務'] === '行銷主管' || isMarketing(s); }));
  branches.forEach(function (b) {
    var sheets = buildMonthlyReport(rows, Object.assign({}, base, { branch: b }));
    // 分館版的 AI 觀察只放全館觀察裡提到這一館的句子，避免看到別館數字（PERM-02）
    var lines = obs.ok ? obs.text.split('\n').filter(function (l) { return l.indexOf(b) >= 0 && !branches.some(function (o) { return o !== b && l.indexOf(o) >= 0; }); }) : [];
    links[b] = writeReportFile(folder, month + ' 會員關懷月報_' + b, sheets, { ok: obs.ok, text: lines.length ? lines.join('\n') : (obs.ok ? '本期 AI 觀察沒有只談本館的內容' : obs.text) });
    share(links[b].id, staff.filter(function (s) { return s['職務'] === '店長' && s['所屬'] === b; }));
  });
  // 14e｜LINE 通知（連結需要登入 Google 帳號才看得到）
  notifyStaff(function (s) { return s['職務'] === '行銷主管'; }, '【Fit360】' + month + ' 會員關懷月報（全館）已完成：' + links['全館'].url + '\n可在試算表「檔案 → 下載 → PDF」。');
  branches.forEach(function (b) {
    notifyStaff(function (s) { return s['職務'] === '店長' && s['所屬'] === b; }, '【Fit360】' + month + ' ' + b + ' 會員關懷月報已完成：' + links[b].url + '\n可在試算表「檔案 → 下載 → PDF」。');
  });
  log(T, '月報', '完成', month + ' 全館與 ' + branches.length + ' 個分館；AI 觀察' + (obs.ok ? '通過' : '：' + obs.text));
  return links;
}

function lastSnapshotDate() {
  var last = '';
  readObjects(SHEET.UPLOADLOG).forEach(function (r) { var d = toIso(r['上傳時間']); if (d > last) last = d; });
  return last;
}

function reportFolder(month) {
  var id = prop('REPORT_FOLDER_ID');
  var root;
  if (id) root = DriveApp.getFolderById(id);
  else {
    root = DriveApp.createFolder('Fit360 月報');
    PropertiesService.getScriptProperties().setProperty('REPORT_FOLDER_ID', root.getId());
  }
  var it = root.getFoldersByName(month);
  return it.hasNext() ? it.next() : root.createFolder(month);
}

function writeReportFile(folder, title, sheets, obs) {
  var book = SpreadsheetApp.create(title);
  var file = DriveApp.getFileById(book.getId());
  file.moveTo(folder);
  var first = book.getSheets()[0];
  sheets.concat([{ name: 'AI 觀察', rows: [['三點觀察（數字已和表格比對）'], [obs.text]] }]).forEach(function (s, i) {
    var sh = i === 0 ? first.setName(s.name) : book.insertSheet(s.name);
    var w = Math.max.apply(null, s.rows.map(function (r) { return r.length; }));
    var vals = s.rows.map(function (r) { r = r.slice(); while (r.length < w) r.push(''); return r; });
    sh.getRange(1, 1, vals.length, w).setValues(vals);
    sh.getRange(1, 1, 1, w).setFontWeight('bold');
    sh.autoResizeColumns(1, w);
  });
  return { id: book.getId(), url: book.getUrl() };
}

function share(fileId, people) {
  var f = DriveApp.getFileById(fileId);
  people.forEach(function (s) { if (s['Email']) try { f.addViewer(s['Email']); } catch (e) { log(todayIso(), '月報', '警告', '無法分享給 ' + s['人員編號'] + '：' + e.message); } });
}
