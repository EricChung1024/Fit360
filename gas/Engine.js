/**
 * 會員關懷規則引擎（步驟 4～6）。純函式：同一份資料、同一個判斷日 → 同一份名單（逐字稿 [04:03]）。
 * 資料只看到判斷日前一天為止。
 */

/** 先把資料建好索引，之後每天重算都共用（10 月重算要跑 31 天）。 */
function prepareData(clean) {
  var byMem = function (arr) { return groupBy(arr, function (r) { return r['會員編號']; }); };
  var purch = byMem(clean.purchases);
  var ci = byMem(clean.checkins);
  var ciDays = {};
  Object.keys(ci).forEach(function (k) {
    var s = {}; ci[k].forEach(function (r) { s[r.date] = true; });
    ciDays[k] = Object.keys(s).sort();          // 同一天算一次；不分分館（轉館照算，逐字稿 [04:36]）
  });
  var ptByDay = groupBy(clean.pt, function (r) { return r['上課日']; });
  var cons = byMem(sortBy(clean.consent, ['日期', 'idx']));
  return { members: clean.members, purch: purch, ciDays: ciDays, ptByDay: ptByDay, consent: cons, clean: clean };
}

/**
 * 會籍到期日判定順序（逐字稿 [01:38]）。
 * 回傳 { exp: 'YYYY-MM-DD' 或 ''（月繳無到期）, src, isMember }
 */
function expiryOn(mid, D0, P, rosterExp) {
  var pm = (P.purch[mid] || []).filter(function (r) { return r['類型'] === '入會' || r['類型'] === '續約'; });
  var before = sortBy(pm.filter(function (r) { return r['日期'] < D0; }), ['日期', '單號']);
  if (before.length) {
    var r = before[before.length - 1];
    return { exp: r['會籍到期日'], src: '購買紀錄 ' + r['單號'] + '（' + r['類型'] + '）', isMember: true };
  }
  var after = sortBy(pm, ['日期', '單號']);
  if (after.some(function (r) { return r['類型'] === '入會'; })) return { exp: '', src: '那天之後才入會', isMember: false };
  if (after.length) return { exp: after[0]['原到期日'], src: '最早續約 ' + after[0]['單號'] + ' 的原到期日', isMember: true };
  return { exp: toIso(rosterExp), src: '會員名冊', isMember: true };
}

function joinDate(m, P) {
  var j = toIso(m['入會日']);
  var jp = (P.purch[m['會員編號']] || []).filter(function (r) { return r['類型'] === '入會'; });
  if (jp.length) j = jp[0]['日期'];
  return j;
}

/**
 * 同意狀態：看最新一筆（逐字稿 [03:04]）。cutoffInclusive=true 時連當天也算（發送前複查用）。
 * 同一天最新日期有多筆且動作不同 → pending（CON-03【待訪談】先暫停，交專員確認）。
 */
function consentOn(mid, T, P, cutoffInclusive) {
  var rs = (P.consent[mid] || []).filter(function (r) { return cutoffInclusive ? r['日期'] <= T : r['日期'] < T; });
  if (!rs.length) return { act: '', pending: false };
  var last = rs[rs.length - 1];
  var sameDay = rs.filter(function (r) { return r['日期'] === last['日期']; });
  var acts = {}; sameDay.forEach(function (r) { acts[r['動作']] = true; });
  return { act: last['動作'], src: last['來源'], pending: Object.keys(acts).length > 1 };
}

/** 七天限制：不含今天往前七天，收過任何一則（含未綁定、人工發送）就不發（逐字稿 [03:20]、[06:35]）。 */
function recentSet(T, sends, includeToday) {
  var from = addDays(T, -7);
  var s = {};
  (sends || []).forEach(function (r) {
    var st = r['狀態'] || STATUS.SENT;
    if (COUNTED.indexOf(st) < 0) return;
    if (r['發送日'] >= from && (includeToday ? r['發送日'] <= T : r['發送日'] < T)) s[normId(r['會員編號'])] = true;
  });
  return s;
}

/** 到店減半：每月第一個上班日看一次（逐字稿 [02:33]、[02:53]）。 */
function dropSet(T, P, holidays) {
  var out = {};
  var p = T.split('-').map(Number);
  if (T !== firstWorkday(p[0], p[1], holidays)) return out;
  var Y = addDays(T, -1);
  var lmEnd = prevMonthEnd(T), lmStart = monthStart(lmEnd);
  var pmEnd = addDays(lmStart, -1), pmStart = monthStart(pmEnd);
  Object.keys(P.ciDays).forEach(function (mid) {
    var days = P.ciDays[mid].filter(function (d) { return d <= Y; });
    var a = days.filter(function (d) { return d >= lmStart && d <= lmEnd; }).length;
    var b = days.filter(function (d) { return d >= pmStart && d <= pmEnd; }).length;
    if (b >= 4 && a * 2 <= b) out[mid] = (+pmStart.slice(5, 7)) + '月 ' + b + ' 天 → ' + (+lmStart.slice(5, 7)) + '月 ' + a + ' 天';
  });
  return out;
}

function lastVisitBefore(mid, Y, P) {
  var d = P.ciDays[mid] || [];
  for (var i = d.length - 1; i >= 0; i--) if (d[i] <= Y) return d[i];
  return '';
}

/**
 * 算出某一天 T 的判斷段（步驟 4～6）。
 * opts: { sends: 發送紀錄陣列, holidays: {日期:true}, source: '每日' }
 * 每位符合至少一種觸發的會員，每種觸發一列；第一列是選定觸發。
 */
function runDay(T, P, opts) {
  opts = opts || {};
  var Y = addDays(T, -1);
  var drop = dropSet(T, P, opts.holidays);
  var ptSet = {};
  (P.ptByDay[Y] || []).forEach(function (r) { if (r['剩餘堂數'] === 2) ptSet[r['會員編號']] = true; });
  var recent = recentSet(T, opts.sends, false);
  var leap = isLeap(+T.slice(0, 4));
  var tm = +T.slice(5, 7), td = +T.slice(8, 10);
  var rows = [];
  P.members.forEach(function (m) {
    var mid = m['會員編號'];
    var join = joinDate(m, P);
    if (join && join >= T) return; // 那天還不是會員
    var e = expiryOn(mid, T, P, m['會籍到期日']);
    var trig = [];
    if (m.bday) {
      var mo = m.bday[1], da = m.bday[2];
      if ((mo === tm && da === td) || (mo === 2 && da === 29 && !leap && tm === 2 && td === 28)) trig.push(['生日', '生日 ' + mo + '/' + da]);
    }
    if (e.exp && e.exp === addDays(T, 14)) trig.push(['會籍到期', '到期日 ' + e.exp + '（' + e.src + '）']);
    if (join && join === addDays(T, -7)) trig.push(['新會員', '入會日 ' + join]);
    if (ptSet[mid]) trig.push(['私教剩2堂', Y + ' 上完課剩 2 堂']);
    var lv = lastVisitBefore(mid, Y, P);
    if (lv && lv === addDays(T, -30)) trig.push(['沉睡', '最後到店 ' + lv]);
    if (drop[mid]) trig.push(['到店減半', drop[mid]]);
    if (!trig.length) return;
    trig.sort(function (a, b) { return PRIORITY.indexOf(a[0]) - PRIORITY.indexOf(b[0]); });
    var c = consentOn(mid, T, P, false);
    var valid = e.isMember && (!e.exp || e.exp >= T);
    var reason = '';
    if (m.anomaly) reason = REASON.ANOMALY;
    else if (!valid) reason = REASON.INVALID;
    else if (c.pending) reason = REASON.CONSENT_PENDING;
    else if (c.act === '退訂') reason = REASON.UNSUB;
    else if (c.act !== '同意行銷') reason = REASON.NO_CONSENT;
    else if (recent[mid]) reason = REASON.RECENT;
    trig.forEach(function (t, i) {
      var rr = (reason || i === 0) ? reason : REASON.LOWER;
      rows.push({
        判斷日: T, 會員編號: mid, 姓名: m['姓名'], 性別: m['性別'], 分館: m['分館'],
        觸發: t[0], 觸發依據: t[1], 是否可發: rr ? '不發' : '可發', 不發原因: rr,
        會籍到期日: e.exp ? e.exp : (e.isMember ? '月繳（無到期日）' : ''),
        同意狀態: c.act + (c.src && c.src.indexOf('LINE ') === 0 ? '（' + c.src + '）' : ''),
        偏好課程: m['偏好課程'], 判斷來源: opts.source || '每日'
      });
    });
  });
  return rows;
}

/**
 * 步驟 9｜發送前用已讀入的最新資料重新檢查資格（FLOW-05、PRI-02）。
 * 回傳不發原因；空字串＝可以發。
 */
function recheckMember(mid, T, P, sends) {
  var m = P.members.filter(function (x) { return x['會員編號'] === mid; })[0];
  if (!m || m.anomaly) return REASON.ANOMALY;
  var e = expiryOn(mid, T, P, m['會籍到期日']);
  if (!(e.isMember && (!e.exp || e.exp >= T))) return REASON.INVALID;
  var c = consentOn(mid, T, P, true);
  if (c.pending) return REASON.CONSENT_PENDING;
  if (c.act === '退訂') return REASON.UNSUB;
  if (c.act !== '同意行銷') return REASON.NO_CONSENT;
  if (recentSet(T, sends, false)[mid]) return REASON.RECENT;
  // 今天已經有另一則發出（例如重複按確認）也不再發
  if ((sends || []).some(function (s) { return s['發送日'] === T && normId(s['會員編號']) === mid && COUNTED.indexOf(s['狀態']) >= 0; })) return REASON.RECENT;
  return '';
}
