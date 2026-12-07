/**
 * 第一次使用：在 Apps Script 編輯器選 setup 執行一次。
 * 會建立所有工作表、預設設定值，並安裝排程。
 */
function setup() {
  sheetOf(SHEET.JUDGE, JUDGE_COLS);
  sheetOf(SHEET.SENDLOG, SEND_COLS);
  sheetOf(SHEET.LINE_EVENTS, LINE_EVENT_COLS);
  sheetOf(SHEET.LINE_CONSENT, LINE_CONSENT_COLS);
  sheetOf(SHEET.BLOCK_TODO, BLOCK_TODO_COLS);
  sheetOf(SHEET.QUARANTINE, QUAR_COLS);
  sheetOf(SHEET.RUNLOG, RUNLOG_COLS);
  sheetOf(SHEET.UPLOADLOG, UPLOAD_COLS);
  sheetOf(SHEET.LINE_FRIENDS, FRIEND_COLS);
  if (!readObjects(SHEET.OFFER).length) {
    writeObjects(SHEET.OFFER, ['觸發', '優惠', '範本'], PRIORITY.map(function (k) {
      return { 觸發: k, 優惠: DEFAULT_OFFER[k], 範本: DEFAULT_TEMPLATES[k] };
    }));
  }
  if (!readObjects(SHEET.HOLIDAY).length) {
    writeObjects(SHEET.HOLIDAY, ['日期', '名稱'], [{ 日期: '2027-01-01', 名稱: '元旦（請依人事行政總處行事曆補齊國定假日）' }]);
  }
  if (!readObjects(SHEET.HEALTH).length) {
    writeObjects(SHEET.HEALTH, ['字詞'], HEALTH_WORDS.map(function (w) { return { 字詞: w }; }));
  }
  if (!readHeader(FILES.staff.label).length) {
    writeObjects(FILES.staff.label, FILES.staff.cols.concat(['Email']), []);
  }
  if (!readHeader(FILES.line.label).length) {
    writeObjects(FILES.line.label, FILES.line.cols, []);
  }
  installTriggers();
  return '完成：請到「分館與人員」補上每位人員的 Email，再部署網頁應用程式。';
}

function installTriggers() {
  ScriptApp.getProjectTriggers().forEach(function (t) {
    if (['processLineEvents', 'nightly', 'monthlyIfDue'].indexOf(t.getHandlerFunction()) >= 0) ScriptApp.deleteTrigger(t);
  });
  ScriptApp.newTrigger('processLineEvents').timeBased().everyMinutes(5).create();   // 步驟 15：封鎖／解除封鎖
  ScriptApp.newTrigger('nightly').timeBased().atHour(23).everyDays(1).inTimezone(TZ).create(); // 步驟 13：成效
  ScriptApp.newTrigger('monthlyIfDue').timeBased().atHour(8).everyDays(1).inTimezone(TZ).create(); // 步驟 14：月報
}

/** 示範用：把 Drive「參考資料」裡的 Google 試算表直接匯入（不用手動下載 CSV）。ids: { members: '試算表ID', … } */
function importFromSheets(ids) {
  Object.keys(ids).forEach(function (k) {
    var values = SpreadsheetApp.openById(ids[k]).getSheets()[0].getDataRange().getDisplayValues();
    var head = values[0].map(function (h) { return String(h).trim(); });
    var miss = FILES[k].cols.filter(function (c) { return head.indexOf(c) < 0; });
    if (miss.length) throw new Error(FILES[k].label + ' 少了欄位：' + miss.join('、'));
    writeValues(FILES[k].label, values);
  });
  appendObjects(SHEET.UPLOADLOG, UPLOAD_COLS, Object.keys(ids).map(function (k) {
    return { 上傳時間: nowText(), 檔案: FILES[k].label, 列數: '', 最後資料日期: '', 快照: 'https://docs.google.com/spreadsheets/d/' + ids[k] };
  }));
}
