/**
 * 步驟 3｜清理資料：生日、手機統一格式，用會員編號串接（DATA-01～05、DATA-10）。
 * 看不懂的會員標成「資料異常」、列入隔離清單（DATA-07），這位會員不發。
 */

function normId(s) { return String(s || '').trim().toUpperCase(); }

/** 生日：1990/3/5、1990-03-05、民國 79/03/05 都接受（逐字稿 [04:15]）。看不懂回傳 null。 */
function parseBday(s) {
  s = String(s || '').trim();
  var m = s.match(/^(\d{2,4})[\/-](\d{1,2})[\/-](\d{1,2})$/);
  if (!m) return null;
  var y = +m[1], mo = +m[2], d = +m[3];
  if (y < 1000) y += 1911; // 民國年
  if (mo < 1 || mo > 12 || d < 1 || d > 31) return null;
  return [y, mo, d];
}

/** 手機：去掉橫線、+886 改回 0、補回試算表吃掉的開頭 0。 */
function normPhone(s) {
  var x = String(s || '').replace(/\D/g, '');
  if (x.indexOf('886') === 0) x = '0' + x.slice(3);
  if (x.length === 9) x = '0' + x;
  return x;
}

/**
 * raw：{ members, purchases, checkins, pt, consent }，各為物件陣列（欄名→字串）
 * branches：分館名稱清單（可省略）
 * 回傳清理後資料與 anomalies：[{會員編號, 問題}]
 */
function cleanData(raw, branches) {
  var anomalies = [];
  var seen = {};
  var members = [];
  (raw.members || []).forEach(function (r, i) {
    var id = normId(r['會員編號']);
    var probs = [];
    if (!/^M\d+$/.test(id)) probs.push('會員編號格式不對（第 ' + (i + 2) + ' 列：' + r['會員編號'] + '）');
    var b = parseBday(r['生日']);
    if (!b) probs.push('生日看不懂：' + r['生日']);
    if (r['性別'] !== '男' && r['性別'] !== '女') probs.push('性別看不懂：' + r['性別']);
    if (branches && branches.length && branches.indexOf(r['分館']) < 0) probs.push('分館不在分館表：' + r['分館']);
    if (!String(r['姓名'] || '').trim()) probs.push('沒有姓名');
    if (seen[id]) probs.push('會員編號重複');
    seen[id] = true;
    var m = {};
    for (var k in r) m[k] = r[k];
    m['會員編號'] = id;
    m.bday = b;
    m['手機'] = normPhone(r['手機']);
    m.anomaly = probs.join('；');
    if (probs.length) anomalies.push({ 會員編號: id, 姓名: r['姓名'], 分館: r['分館'], 問題: m.anomaly });
    members.push(m);
  });
  // 重複編號：兩筆都標異常
  var dup = groupBy(members, function (m) { return m['會員編號']; });
  members.forEach(function (m) {
    if (dup[m['會員編號']].length > 1 && m.anomaly.indexOf('會員編號重複') < 0) {
      m.anomaly = (m.anomaly ? m.anomaly + '；' : '') + '會員編號重複';
      anomalies.push({ 會員編號: m['會員編號'], 姓名: m['姓名'], 分館: m['分館'], 問題: m.anomaly });
    }
  });

  function fixIds(arr) {
    return (arr || []).map(function (r) { var o = {}; for (var k in r) o[k] = r[k]; o['會員編號'] = normId(r['會員編號']); return o; });
  }
  var checkins = fixIds(raw.checkins).map(function (r) { r.date = toIso(r['打卡時間']); return r; })
    .filter(function (r) { return r.date; });
  var purchases = fixIds(raw.purchases).map(function (r) {
    r['日期'] = toIso(r['日期']); r['原到期日'] = toIso(r['原到期日']); r['會籍到期日'] = toIso(r['會籍到期日']); return r;
  });
  var pt = fixIds(raw.pt).map(function (r) { r['上課日'] = toIso(r['上課日']); r['剩餘堂數'] = parseInt(r['剩餘堂數'], 10); return r; });
  var consent = fixIds(raw.consent).map(function (r, i) { r['日期'] = toIso(r['日期']); r.idx = i; return r; });
  return { members: members, checkins: checkins, purchases: purchases, pt: pt, consent: consent, anomalies: anomalies };
}
