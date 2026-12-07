/**
 * 步驟 13｜成效判定（EFF-01～EFF-08）。
 * asOf：今天；資料只看到 asOf 前一天。
 * - 生日／新會員／沉睡／到店減半：發送隔天起 14 天內有打卡＝有效【待訪談】
 * - 會籍到期：在到期日（含當天）以前續約＝有效【待訪談】
 * - 私教剩2堂：發送後 14 天內加購私教課（任何堂數）＝有效
 * 判定日未到記「觀察中」；已經回來／已續約就直接算有效（EFF-07）。
 * 發送失敗不判定（EFF-03）；未綁定、人工發送照樣判定（EFF-08）。
 */
function judgeEffect(send, P, asOf) {
  var st = send['狀態'] || send['發送狀態'];
  if (COUNTED.indexOf(st) < 0) return { 成效: '', 判定日: '', 判定方式: '不判定（' + st + '）', 佐證: '' };
  var D0 = send['發送日'] || send['判斷日'];
  var mid = normId(send['會員編號']);
  var t = send['觸發'];
  var Y = addDays(asOf, -1);
  if (t === '生日' || t === '新會員' || t === '沉睡' || t === '到店減半') {
    var judge = addDays(D0, 14);
    var start = addDays(D0, 1);
    var days = (P.ciDays[mid] || []).filter(function (d) { return d >= start && d <= judge && d <= Y; });
    var basis = start + '~' + judge + ' 是否到店';
    if (days.length) return { 成效: '有效', 判定日: judge, 判定方式: basis, 佐證: '到店 ' + days[0] };
    return { 成效: judge > Y ? '觀察中' : '無效', 判定日: judge, 判定方式: basis, 佐證: '' };
  }
  if (t === '私教剩2堂') {
    var j2 = addDays(D0, 14);
    var hit = (P.purch[mid] || []).filter(function (r) { return r['類型'] === '私教課' && r['日期'] > D0 && r['日期'] <= j2 && r['日期'] <= Y; });
    var b2 = addDays(D0, 1) + '~' + j2 + ' 是否加購私教';
    if (hit.length) return { 成效: '有效', 判定日: j2, 判定方式: b2, 佐證: hit.map(function (r) { return r['單號']; }).join(', ') };
    return { 成效: j2 > Y ? '觀察中' : '無效', 判定日: j2, 判定方式: b2, 佐證: '' };
  }
  // 會籍到期
  var m = P.members.filter(function (x) { return x['會員編號'] === mid; })[0];
  var e = expiryOn(mid, D0, P, m ? m['會籍到期日'] : '');
  if (!e.exp) return { 成效: '', 判定日: '', 判定方式: '找不到到期日，無法判定', 佐證: '' };
  var ren = (P.purch[mid] || []).filter(function (r) { return r['類型'] === '續約' && r['日期'] > D0 && r['日期'] <= e.exp && r['日期'] <= Y; });
  var b3 = '到期日 ' + e.exp + '（含當天）前是否續約';
  if (ren.length) return { 成效: '有效', 判定日: e.exp, 判定方式: b3, 佐證: ren.map(function (r) { return r['單號']; }).join(', ') };
  return { 成效: e.exp > Y ? '觀察中' : '無效', 判定日: e.exp, 判定方式: b3, 佐證: '' };
}
