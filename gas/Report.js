/**
 * 步驟 14a｜月報計算（RPT-01、RPT-02、RPT-08、16.5）。全部由程式算，AI 不算數字。
 * 輸入是該月的「每日判斷表」列；輸出是一組工作表（二維陣列），不含姓名、手機、會員編號（NFR-03）。
 */
var BRANCHES_DEFAULT = ['信義館', '中山館', '板橋館', '新莊館', '內湖館'];
// 回填段裡代表「沒發出去」的狀態，月報沒發原因表要列出
// （寫成函式：Apps Script 載入檔案的順序不固定，頂層不能用別的檔案的變數）
function backfillNotSent() { return [STATUS.REMOVED, STATUS.UNCONFIRMED, STATUS.FAILED, STATUS.RECHECK, STATUS.NO_UPLOAD, STATUS.PRE_MISSED]; }

function sentRows(rows) { return rows.filter(function (r) { return COUNTED.indexOf(r['發送狀態']) >= 0; }); }

function effCounts(x) {
  var e = 0, f = 0, w = 0;
  x.forEach(function (r) { if (r['成效'] === '有效') e++; else if (r['成效'] === '無效') f++; else if (r['成效'] === '觀察中') w++; });
  return { 發送數: x.length, 有效: e, 無效: f, 觀察中: w, 已判定: e + f, 成效率: pct(e, e + f) };
}

function effTable(sends, by, keys) {
  var head = [by, '發送數', '有效', '無效', '觀察中', '已判定', '成效率'];
  var out = [head];
  keys.concat(['合計']).forEach(function (k) {
    var x = k === '合計' ? sends : sends.filter(function (r) { return r[by] === k; });
    var c = effCounts(x);
    out.push([k, c.發送數, c.有效, c.無效, c.觀察中, c.已判定, c.成效率]);
  });
  return out;
}

function matrixTable(sends, branches) {
  var out = [['分館', '關懷類型', '發送數', '有效', '已判定', '觀察中', '成效率']];
  branches.forEach(function (b) {
    PRIORITY.forEach(function (k) {
      var c = effCounts(sends.filter(function (r) { return r['分館'] === b && r['觸發'] === k; }));
      out.push([b, k, c.發送數, c.有效, c.已判定, c.觀察中, c.成效率]);
    });
  });
  return out;
}

function statusTable(sends) {
  var out = [['發送狀態', '發送數', '有效', '無效', '觀察中', '已判定', '成效率']];
  COUNTED.forEach(function (s) {
    var c = effCounts(sends.filter(function (r) { return r['發送狀態'] === s; }));
    out.push([s, c.發送數, c.有效, c.無效, c.觀察中, c.已判定, c.成效率]);
  });
  var t = effCounts(sends);
  out.push(['合計', t.發送數, t.有效, t.無效, t.觀察中, t.已判定, t.成效率]);
  return out;
}

/** 沒發原因表：每人每天只看選定的那一列（人次）；另列「優先順序較低」。 */
function reasonTable(rows, keys) {
  var first = {};
  rows.forEach(function (r) { var k = r['判斷日'] + '|' + r['會員編號']; if (!first[k]) first[k] = r; });
  var picked = Object.keys(first).map(function (k) { return first[k]; });
  var cols = REASON_ORDER.concat(backfillNotSent());
  var out = [['分館'].concat(cols).concat(['沒發人次小計', '優先順序較低（另有較重要的已處理）'])];
  keys.concat(['合計']).forEach(function (k) {
    var a = k === '合計' ? picked : picked.filter(function (r) { return r['分館'] === k; });
    var line = [k], tot = 0;
    cols.forEach(function (c) {
      var n = a.filter(function (r) {
        return REASON_ORDER.indexOf(c) >= 0 ? r['不發原因'] === c : (r['是否可發'] === '可發' && r['發送狀態'] === c);
      }).length;
      line.push(n); tot += n;
    });
    var low = rows.filter(function (r) { return r['不發原因'] === REASON.LOWER && (k === '合計' || r['分館'] === k); }).length;
    out.push(line.concat([tot, low]));
  });
  return out;
}

/**
 * 產生月報各工作表。opts: { month: '2026-10', asOf, branch（分館版才給）, branches, note: [額外說明], extra: {錯發則數, 漏發人次} }
 */
function buildMonthlyReport(rows, opts) {
  var branches = opts.branches || BRANCHES_DEFAULT;
  var scope = opts.branch ? rows.filter(function (r) { return r['分館'] === opts.branch; }) : rows;
  var sends = sentRows(scope);
  var keys = opts.branch ? [opts.branch] : branches;
  var notes = [
    ['說明'],
    ['期間：' + opts.month + ' 整月的關懷（依判斷日）；成效計算基準日：' + opts.asOf + '（資料到前一天）。'],
    ['資料快照日期：' + (opts.snapshotDate || opts.asOf) + '。'],
    ['有效的定義：生日／新會員／沉睡／到店減半＝發送隔天起 14 天內有到店；會籍到期＝到期日（含當天）前續約；私教剩2堂＝14 天內加購私教。'],
    ['判定日還沒到、也還沒回來的訊息記「觀察中」，不算進成效率。成效率＝有效 ÷ 已判定。'],
    ['發送數含「未綁定」與「人工發送」；「發送失敗」不算發送、也不算成效。'],
    ['所有數字由程式依固定規則計算，非 AI 估計。本月報不含會員姓名、手機、會員編號。']
  ];
  (opts.note || []).forEach(function (n) { notes.push([n]); });
  var sheets = [{ name: '說明', rows: notes }];
  sheets.push({ name: '依關懷類型', rows: effTable(sends, '觸發', PRIORITY).map(function (r, i) { return i ? r : ['關懷類型'].concat(r.slice(1)); }) });
  if (!opts.branch) sheets.push({ name: '依分館', rows: effTable(sends, '分館', branches) });
  sheets.push({ name: '分館×類型', rows: matrixTable(sends, keys) });
  sheets.push({ name: '依發送狀態', rows: statusTable(sends) });
  sheets.push({ name: '沒發原因', rows: reasonTable(scope, keys) });
  if (opts.extra) {
    var ex = [['項目', '數量', '說明']];
    ex.push(['錯發（則）', opts.extra.錯發則數 || 0, '實際有發，但依規則不可發或觸發不同；已算進發送數與成效']);
    ex.push(['漏發（人次）', opts.extra.漏發人次 || 0, '依規則可發、實際未發；不算進成效，請企業自行核對']);
    sheets.push({ name: '上線前比對', rows: ex });
  }
  return sheets;
}

/** 給 AI 的彙總表文字（不含個資）。 */
function reportToText(sheets) {
  return sheets.filter(function (s) { return s.name !== '說明'; }).map(function (s) {
    return '【' + s.name + '】\n' + s.rows.map(function (r) { return r.join('\t'); }).join('\n');
  }).join('\n\n');
}

/** 步驟 14c｜觀察裡的數字都出現在表上？回傳表上找不到的數字。 */
function numbersNotInTables(text, sheets) {
  var allowed = {};
  sheets.forEach(function (s) { s.rows.forEach(function (r) { r.forEach(function (v) {
    String(v).replace(/\d+(?:\.\d+)?%?/g, function (n) { allowed[n] = true; allowed[n.replace('%', '')] = true; return n; });
  }); }); });
  var miss = [];
  String(text).replace(/\d+(?:\.\d+)?%?/g, function (n) { if (!allowed[n]) miss.push(n); return n; });
  return miss;
}
