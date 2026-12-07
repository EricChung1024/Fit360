/**
 * 試算表讀寫。所有儲存格一律存成純文字（避免手機開頭 0、日期被 Google 自動轉換）。
 */
var _ss = null;
function ss() {
  if (_ss) return _ss;
  var id = prop('SPREADSHEET_ID');
  _ss = id ? SpreadsheetApp.openById(id) : SpreadsheetApp.getActiveSpreadsheet();
  if (!_ss) throw new Error('找不到主試算表：請在指令碼屬性設定 SPREADSHEET_ID');
  return _ss;
}

function sheetOf(name, cols) {
  var sh = ss().getSheetByName(name);
  if (!sh) {
    sh = ss().insertSheet(name);
    if (cols) {
      sh.getRange(1, 1, 1, cols.length).setValues([cols]).setFontWeight('bold');
      sh.setFrozenRows(1);
    }
  }
  return sh;
}

/** 讀整張表成物件陣列（用顯示值，全部是字串）。 */
function readObjects(name) {
  var sh = ss().getSheetByName(name);
  if (!sh || sh.getLastRow() < 1) return [];
  return rowsToObjects(sh.getDataRange().getDisplayValues());
}

function readHeader(name) {
  var sh = ss().getSheetByName(name);
  if (!sh || sh.getLastRow() < 1) return [];
  return sh.getRange(1, 1, 1, sh.getLastColumn()).getDisplayValues()[0].map(function (h) { return String(h).trim(); });
}

/** 整張表覆寫。 */
function writeObjects(name, cols, objs) {
  var sh = sheetOf(name, cols);
  sh.clearContents();
  var rows = objectsToRows(objs, cols);
  var rg = sh.getRange(1, 1, rows.length, cols.length);
  rg.setNumberFormat('@');
  rg.setValues(rows);
  sh.getRange(1, 1, 1, cols.length).setFontWeight('bold');
  sh.setFrozenRows(1);
}

/** 二維陣列（含表頭）整張覆寫，給上傳原始檔用。 */
function writeValues(name, values) {
  var sh = sheetOf(name);
  sh.clearContents();
  if (!values.length) return;
  var w = values[0].length;
  values = values.map(function (r) { r = r.slice(0, w); while (r.length < w) r.push(''); return r; });
  var rg = sh.getRange(1, 1, values.length, w);
  rg.setNumberFormat('@');
  rg.setValues(values);
  sh.setFrozenRows(1);
}

function appendObjects(name, cols, objs) {
  if (!objs.length) return;
  var sh = sheetOf(name, cols);
  var head = readHeader(name);
  if (!head.length || !head[0]) { sh.getRange(1, 1, 1, cols.length).setValues([cols]); head = cols; }
  var rows = objs.map(function (o) { return head.map(function (c) { return o[c] === undefined || o[c] === null ? '' : o[c]; }); });
  var rg = sh.getRange(sh.getLastRow() + 1, 1, rows.length, head.length);
  rg.setNumberFormat('@');
  rg.setValues(rows);
}

function judgeKey(r) { return (r['判斷日'] || r['發送日']) + '|' + r['會員編號'] + '|' + r['觸發']; }

/**
 * 只改回填段：依 key 更新判斷表的指定列（判斷段不動，DATA-12）。
 * updates: { key: {欄: 值} }
 */
function updateJudge(updates) {
  var keys = Object.keys(updates);
  if (!keys.length) return;
  var sh = sheetOf(SHEET.JUDGE, JUDGE_COLS);
  var vals = sh.getDataRange().getDisplayValues();
  var head = vals[0];
  var ci = {}; head.forEach(function (h, i) { ci[h] = i; });
  var touched = false;
  for (var i = 1; i < vals.length; i++) {
    var k = vals[i][ci['判斷日']] + '|' + vals[i][ci['會員編號']] + '|' + vals[i][ci['觸發']];
    var u = updates[k];
    if (!u) continue;
    Object.keys(u).forEach(function (c) {
      if (JUDGE_COLS.indexOf(c) < JUDGE_COLS.indexOf('文案')) throw new Error('判斷段不能修改：' + c);
      if (ci[c] !== undefined) vals[i][ci[c]] = u[c];
    });
    touched = true;
  }
  if (!touched) return;
  var rg = sh.getRange(1, 1, vals.length, head.length);
  rg.setNumberFormat('@');
  rg.setValues(vals);
}

function log(T, type, result, msg) {
  appendObjects(SHEET.RUNLOG, RUNLOG_COLS, [{ 時間: nowText(), 判斷日: T, 類型: type, 結果: result, 說明: msg }]);
}

/** 設定表：優惠與範本、假日表、健康字詞（PERM-05）。沒有就用預設值。 */
function loadConfig() {
  var offers = {}, tpls = {};
  for (var k in DEFAULT_OFFER) offers[k] = DEFAULT_OFFER[k];
  readObjects(SHEET.OFFER).forEach(function (r) {
    if (r['觸發'] && r['優惠']) offers[r['觸發']] = r['優惠'];
    if (r['觸發'] && r['範本']) tpls[r['觸發']] = r['範本'];
  });
  var hol = {};
  readObjects(SHEET.HOLIDAY).forEach(function (r) { var d = toIso(r['日期']); if (d) hol[d] = true; });
  var hw = readObjects(SHEET.HEALTH).map(function (r) { return r['字詞']; }).filter(String);
  return { offers: offers, templates: tpls, holidays: hol, healthWords: hw.length ? hw : HEALTH_WORDS };
}

function staffList() { return readObjects(FILES.staff.label).filter(function (r) { return r['人員編號']; }); }

function branchList() {
  var b = [];
  staffList().forEach(function (r) { if (r['所屬'] && r['所屬'] !== '總部' && b.indexOf(r['所屬']) < 0) b.push(r['所屬']); });
  return b.length ? b : BRANCHES_DEFAULT;
}

/** LINE 綁定對照表：{ 編號: userId } */
function lineMap() {
  var m = {};
  readObjects(FILES.line.label).forEach(function (r) { if (r['LINE userId']) m[normId(r['編號'])] = r['LINE userId']; });
  return m;
}
