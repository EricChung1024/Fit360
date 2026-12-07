/**
 * 每日關懷流程（流程圖頁 1，步驟 1～7）。
 */

/**
 * 步驟 1～2｜上傳資料檔。files: { members: csv文字, checkins: …, … }
 * 欄位對不上 → 整批不收、通知專員（DATA-07）；收下的檔案存成當天原始快照（DATA-11）。
 * 沒重新上傳的檔案沿用最近一版（DATA-06【假設】）。
 */
function uploadFiles(files) {
  var T = todayIso();
  var parsed = {}, errors = [];
  Object.keys(files).forEach(function (k) {
    if (!FILES[k] || !files[k]) return;
    var values = Utilities.parseCsv(String(files[k]).replace(/^﻿/, ''));
    var head = (values[0] || []).map(function (h) { return String(h).replace(/^﻿/, '').trim(); });
    var missing = FILES[k].cols.filter(function (c) { return head.indexOf(c) < 0; });
    if (missing.length) errors.push(FILES[k].label + ' 少了欄位：' + missing.join('、'));
    else parsed[k] = values;
  });
  if (errors.length) {
    log(T, '上傳', '停止', errors.join('；'));
    notifyStaff(isMarketing, '【Fit360】資料檔欄位對不上，今天的名單沒有產生：' + errors.join('；'));
    return { ok: false, errors: errors };
  }
  var folder = snapshotFolder(T);
  var logs = [];
  Object.keys(parsed).forEach(function (k) {
    var values = parsed[k];
    writeValues(FILES[k].label, values);
    var f = folder.createFile(FILES[k].label + '.csv', files[k], MimeType.CSV);
    var last = '';
    if (FILES[k].dateCol) {
      var ci = values[0].map(function (h) { return String(h).trim(); }).indexOf(FILES[k].dateCol);
      values.slice(1).forEach(function (r) { var d = toIso(r[ci]); if (d > last) last = d; });
    }
    logs.push({ 上傳時間: nowText(), 檔案: FILES[k].label, 列數: values.length - 1, 最後資料日期: last, 快照: f.getUrl() });
  });
  appendObjects(SHEET.UPLOADLOG, UPLOAD_COLS, logs);
  return { ok: true, files: logs.map(function (l) { return l.檔案 + ' ' + l.列數 + ' 列'; }) };
}

function snapshotFolder(T) {
  var id = prop('SNAPSHOT_FOLDER_ID');
  var root;
  if (id) root = DriveApp.getFolderById(id);
  else {
    root = DriveApp.createFolder('Fit360 原始快照');
    PropertiesService.getScriptProperties().setProperty('SNAPSHOT_FOLDER_ID', root.getId());
  }
  var it = root.getFoldersByName(T);
  return it.hasNext() ? it.next() : root.createFolder(T);
}

function isMarketing(s) { return s['職務'] === '行銷專員'; }

/** 讀最新快照＋系統自己的紀錄，整理成規則引擎要的資料。 */
function loadAll() {
  var raw = {};
  ['members', 'purchases', 'checkins', 'pt', 'consent'].forEach(function (k) { raw[k] = readObjects(FILES[k].label); });
  // 系統依 LINE 封鎖／解除封鎖記的同意紀錄，排在上傳的同意紀錄後面
  raw.consent = raw.consent.concat(readObjects(SHEET.LINE_CONSENT).map(function (r) {
    return { 會員編號: r['會員編號'], 日期: r['日期'], 動作: r['動作'], 來源: r['來源'] };
  }));
  var clean = cleanData(raw, branchList());
  var P = prepareData(clean);
  // 發送紀錄＋還沒併進來的上線前發送紀錄（七天限制要看，逐字稿 [03:20]）
  var sends = readObjects(SHEET.SENDLOG), have = {};
  sends.forEach(function (s) { have[judgeKey(s)] = true; });
  readObjects(FILES.legacySends.label).forEach(function (r) {
    var s = { 發送日: toIso(r['發送日']), 會員編號: normId(r['會員編號']), 分館: r['分館'], 觸發: r['觸發'], 狀態: STATUS.MANUAL, 來源: '上線前人工發送' };
    if (!have[judgeKey(s)]) sends.push(s);
  });
  return { P: P, clean: clean, sends: sends, cfg: loadConfig() };
}

/** 步驟 2｜檔案最後日期比昨天還舊 → 只警告、流程繼續（DATA-07、FLOW-07、AC-10）。 */
function staleWarnings(T) {
  var Y = addDays(T, -1), warn = [];
  ['checkins', 'purchases', 'pt', 'consent'].forEach(function (k) {
    var rows = readObjects(FILES[k].label), last = '';
    rows.forEach(function (r) { var d = toIso(r[FILES[k].dateCol]); if (d > last) last = d; });
    if (last && last < Y) warn.push(FILES[k].label + ' 只到 ' + last);
  });
  return warn;
}

/** 步驟 2｜欄位名稱對得上？（試算表被手動改過也會擋下）。 */
function headerErrors() {
  var errs = [];
  ['members', 'checkins', 'purchases', 'pt', 'consent', 'staff', 'line'].forEach(function (k) {
    var head = readHeader(FILES[k].label);
    if (!head.length) { errs.push('還沒有「' + FILES[k].label + '」'); return; }
    var miss = FILES[k].cols.filter(function (c) { return head.indexOf(c) < 0; });
    if (miss.length) errs.push(FILES[k].label + ' 少了欄位：' + miss.join('、'));
  });
  return errs;
}

/**
 * 產生某一天的名單（步驟 2～7），並把前幾天沒人確認的回填「未確認」。
 * force=true：今天的名單還沒有人動過時可以重產生（例如重新上傳後）。
 */
function dailyRun(T, force) {
  T = T || todayIso();
  var lock = LockService.getScriptLock();
  lock.waitLock(30000);
  try {
    var errs = headerErrors();
    if (errs.length) {
      log(T, '每日名單', '停止', errs.join('；'));
      notifyStaff(isMarketing, '【Fit360】' + T + ' 資料欄位對不上，名單沒有產生，請到確認頁查看。');
      return { ok: false, errors: errs };
    }
    processLineEventsUnlocked();
    var all = readObjects(SHEET.JUDGE);
    var existing = all.filter(function (r) { return r['判斷日'] === T; });
    if (existing.length) {
      var touched = existing.some(function (r) { return r['專員動作'] || (r['發送狀態'] && r['發送狀態'] !== STATUS.PENDING); });
      if (touched || !force) return { ok: true, already: true, message: T + ' 的名單已經產生過了' };
      writeObjects(SHEET.JUDGE, JUDGE_COLS, all.filter(function (r) { return r['判斷日'] !== T; }));
      all = readObjects(SHEET.JUDGE);
    }
    // 步驟 8｜前幾天當天沒人確認 → 回填「未確認」，不補發（FLOW-04）
    var upd = {};
    all.forEach(function (r) { if (r['判斷日'] < T && r['發送狀態'] === STATUS.PENDING) upd[judgeKey(r)] = { 發送狀態: STATUS.UNCONFIRMED }; });
    updateJudge(upd);

    var d = loadAll();
    var warn = staleWarnings(T);
    var opts = { sends: d.sends, holidays: d.cfg.holidays };
    var newRows = [];

    // 步驟 2｜之前有漏上傳的日期？補產生判斷表，可發的記「當天未上傳資料」，不補發（DATA-14）
    var lastDay = '';
    all.forEach(function (r) { if (r['判斷來源'] === '每日' && r['判斷日'] < T && r['判斷日'] > lastDay) lastDay = r['判斷日']; });
    if (lastDay) {
      for (var x = addDays(lastDay, 1), n = 0; x < T && n < 31; x = addDays(x, 1), n++) {
        runDay(x, d.P, { sends: d.sends, holidays: d.cfg.holidays, source: '補產生' }).forEach(function (r) {
          if (r['是否可發'] === '可發') r['發送狀態'] = STATUS.NO_UPLOAD;
          newRows.push(r);
        });
      }
    }

    // 步驟 3｜看不懂的會員 → 隔離清單
    appendObjects(SHEET.QUARANTINE, QUAR_COLS, d.clean.anomalies.map(function (a) {
      return { 判斷日: T, 會員編號: a['會員編號'], 姓名: a['姓名'], 分館: a['分館'], 問題: a['問題'] };
    }));

    // 步驟 4～6｜判斷段
    var rows = runDay(T, d.P, opts);
    // 步驟 7a～7c｜只替「可發」的會員寫文案、自動檢查
    var bound = lineMap();
    var unbound = 0;
    rows.forEach(function (r) {
      if (r['是否可發'] !== '可發') return;
      var w = writeMessage(r, d.cfg);
      r['文案'] = w.text; r['文案來源'] = w.source; r['文案檢查'] = w.check;
      r['發送狀態'] = STATUS.PENDING;
      if (!bound[r['會員編號']]) unbound++;
    });
    appendObjects(SHEET.JUDGE, JUDGE_COLS, newRows.concat(rows));
    var nCan = rows.filter(function (r) { return r['是否可發'] === '可發'; }).length;
    var msg = '今天可發 ' + nCan + ' 人，其中 ' + unbound + ' 人未綁定' + (warn.length ? '；警告：' + warn.join('、') : '') +
      (newRows.length ? '；補產生漏掉日期 ' + newRows.length + ' 列' : '') +
      (d.clean.anomalies.length ? '；資料異常 ' + d.clean.anomalies.length + ' 位' : '');
    log(T, '每日名單', '完成', msg);
    updateEffects(T, d);
    var url = ScriptApp.getService().getUrl();
    notifyStaff(isMarketing, '【Fit360】' + T + ' 關懷名單已產生：' + msg + (url ? '\n請確認：' + url : ''));
    return { ok: true, message: msg, warnings: warn };
  } finally { lock.releaseLock(); }
}

/**
 * 步驟 13｜每天依最新快照判定成效，回填判斷表（EFF、DATA-12）。
 * 發送紀錄是準：先用發送紀錄校正判斷表的發送狀態（DATA-13）。
 */
function updateEffects(T, d) {
  T = T || todayIso();
  d = d || loadAll();
  var byKey = {};
  d.sends.forEach(function (s) { byKey[judgeKey(s)] = s; });
  var upd = {};
  readObjects(SHEET.JUDGE).forEach(function (r) {
    var k = judgeKey(r), s = byKey[k], u = {};
    var st = r['發送狀態'];
    if (s && s['狀態'] !== st) { u['發送狀態'] = s['狀態']; st = s['狀態']; }
    if (COUNTED.indexOf(st) >= 0) {
      var e = judgeEffect({ 發送日: r['判斷日'], 會員編號: r['會員編號'], 觸發: r['觸發'], 狀態: st }, d.P, T);
      if (e.成效 !== r['成效'] || e.判定日 !== r['判定日']) { u['成效'] = e.成效; u['判定日'] = e.判定日; u['判定方式'] = e.判定方式; u['佐證'] = e.佐證; }
    }
    if (Object.keys(u).length) upd[k] = u;
  });
  updateJudge(upd);
}

/** 晚上排程：處理 LINE 事件、更新成效。 */
function nightly() {
  processLineEvents();
  updateEffects(todayIso());
}
