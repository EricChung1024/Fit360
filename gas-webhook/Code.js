/**
 * LINE webhook 接收器（步驟 15｜CON-07、TECH-02）。
 * 另開一個 Apps Script 專案部署，「以我的身分執行、任何人（含匿名）可存取」，因為 LINE 不會登入 Google。
 * 只做一件事：把事件原封不動寫進主試算表的「LINE事件」表，由主專案每 5 分鐘處理。
 *
 * 指令碼屬性：
 *   SPREADSHEET_ID  主試算表 ID
 *   WEBHOOK_KEY     自己設的一串亂碼；LINE Developers 的 Webhook URL 填 <部署網址>?key=<WEBHOOK_KEY>
 *
 * 註：Apps Script 讀不到 HTTP 標頭，沒辦法驗 X-Line-Signature，所以改用網址裡的 WEBHOOK_KEY 擋掉陌生請求。
 */
function doPost(e) {
  var props = PropertiesService.getScriptProperties();
  var key = props.getProperty('WEBHOOK_KEY');
  if (!key || !e || !e.parameter || e.parameter.key !== key) return out('forbidden');
  var body = {};
  try { body = JSON.parse(e.postData.contents); } catch (err) { return out('bad json'); }
  var events = body.events || [];
  if (!events.length) return out('ok'); // LINE 後台按「Verify」時是空的
  var sh = SpreadsheetApp.openById(props.getProperty('SPREADSHEET_ID')).getSheetByName('LINE事件');
  var now = Utilities.formatDate(new Date(), 'Asia/Taipei', 'yyyy-MM-dd HH:mm:ss');
  var rows = events.map(function (ev) {
    var when = ev.timestamp ? Utilities.formatDate(new Date(ev.timestamp), 'Asia/Taipei', 'yyyy-MM-dd HH:mm:ss') : now;
    return [when, ev.type || '', (ev.source || {}).userId || '',
      ev.type === 'message' && ev.message && ev.message.type === 'text' ? ev.message.text : '',
      ev.type === 'follow' && ev.follow && ev.follow.isUnblocked ? 'true' : '',
      JSON.stringify(ev).slice(0, 2000), ''];
  });
  var rg = sh.getRange(sh.getLastRow() + 1, 1, rows.length, rows[0].length);
  rg.setNumberFormat('@');
  rg.setValues(rows);
  return out('ok');
}

function out(t) { return ContentService.createTextOutput(t); }
