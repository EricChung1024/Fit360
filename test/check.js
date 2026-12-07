// 用真實資料跑一遍規則引擎，檢查結果。
// 用法：node test/check.js <資料夾：members/purchases/checkins/pt/consent/sends.csv> [舊版 Python 輸出資料夾]
const assert = require('assert');
const path = require('path');
const fs = require('fs');
const { loadGas, readTable } = require('./load');

const G = loadGas();
let fails = 0;
function ok(cond, msg) { if (cond) console.log('  ✓ ' + msg); else { fails++; console.log('  ✗ ' + msg); } }

console.log('單元檢查');
ok(JSON.stringify(G.parseBday('79/03/05')) === '[1990,3,5]', '民國年生日');
ok(JSON.stringify(G.parseBday('1990/3/5')) === '[1990,3,5]', '斜線生日');
ok(G.parseBday('三月五日') === null, '看不懂的生日回傳 null');
ok(G.normPhone('+886995976646') === '0995976646', '+886 手機');
ok(G.normPhone('972773008') === '0972773008', '補回開頭 0');
ok(G.firstWorkday(2026, 11, {}) === '2026-11-02', '11 月第一個上班日');
ok(G.firstWorkday(2026, 11, { '2026-11-02': true }) === '2026-11-03', '假日表會跳過');
ok(G.addDays('2026-03-01', -1) === '2026-02-28', '日期加減');

const D = process.argv[2];
if (!D) { console.log(fails ? '\n失敗 ' + fails : '\n全部通過（沒給資料夾，只跑單元檢查）'); process.exit(fails ? 1 : 0); }
const raw = {};
for (const k of ['members', 'purchases', 'checkins', 'pt', 'consent']) raw[k] = readTable(G, path.join(D, k + '.csv'));
const sends = readTable(G, path.join(D, 'sends.csv'));
const clean = G.cleanData(raw, G.BRANCHES_DEFAULT);
const P = G.prepareData(clean);
console.log('\n資料：會員 ' + clean.members.length + '、資料異常 ' + clean.anomalies.length);

console.log('\n11/2 名單');
const L = G.runDay('2026-11-02', P, { sends });
const can = L.filter(r => r.是否可發 === '可發');
console.log('  列數 ' + L.length + '，可發 ' + can.length);
ok(can.every(r => r === L.find(x => x.會員編號 === r.會員編號)), '每人最多一則可發，而且是最優先那種');

console.log('\n10 月重算 vs 實際發送');
let R = [];
for (let i = 0; i < 31; i++) R = R.concat(G.runDay(G.addDays('2026-10-01', i), P, { sends, source: '依規則重算' }));
const key = r => (r.判斷日 || r.發送日) + '|' + r.會員編號 + '|' + r.觸發;
const can10 = new Set(R.filter(r => r.是否可發 === '可發').map(key));
const act = new Set(sends.map(key));
const wrong = [...act].filter(k => !can10.has(k)), miss = [...can10].filter(k => !act.has(k));
console.log('  重算可發 ' + can10.size + ' 則，實際發送 ' + act.size + ' 則；錯發 ' + wrong.length + '、漏發 ' + miss.length);

console.log('\n文案檢查');
const offers = G.DEFAULT_OFFER;
const msgs = can.map(r => G.templateMessage(r, offers));
ok(msgs.every((m, i) => G.validateMessage(m, can[i], offers).length === 0), '所有範本文案都通過檢查（' + msgs.length + ' 則）');
const r0 = can[0];
ok(G.validateMessage(msgs[0].replace('。回覆', '，祝你減重成功。回覆'), r0, offers).some(p => p.includes('健康')), '擋下健康字詞');
ok(G.validateMessage(msgs[0] + '再送你三個月免費會籍', r0, offers).length > 0, '擋下自己加碼');
ok(G.validateMessage('x'.repeat(160), r0, offers).some(p => p.includes('超過')), '擋下超過 150 字');
ok(G.validateMessage(msgs[0].replace(G.UNSUB_SENTENCE, ''), r0, offers).some(p => p.includes('結尾')), '擋下沒有退訂句');

console.log('\n10 月成效（基準日 11/2）');
const eff = sends.map(s => Object.assign({}, s, G.judgeEffect(Object.assign({ 狀態: '已發送' }, s), P, '2026-11-02')));
const cnt = {}; eff.forEach(e => cnt[e.成效] = (cnt[e.成效] || 0) + 1);
console.log('  ' + JSON.stringify(cnt));

console.log('\n月報');
const rows10 = R.map(r => Object.assign({}, r, { 發送狀態: '' }));
const idx = {}; rows10.forEach(r => idx[key(r)] = r);
eff.forEach(e => { const r = idx[key(e)]; if (r) { r.發送狀態 = '人工發送'; r.成效 = e.成效; } });
const rep = G.buildMonthlyReport(rows10, { month: '2026-10', asOf: '2026-11-02', extra: { 錯發則數: wrong.length, 漏發人次: miss.length } });
const byType = rep.find(s => s.name === '依關懷類型').rows;
console.log(byType.map(r => '  ' + r.join('\t')).join('\n'));
ok(byType[byType.length - 1][1] === sends.length, '月報發送數 = 實際發送 ' + sends.length + ' 則');
ok(G.numbersNotInTables('信義館沉睡回流 ' + byType[5][6], rep).length === 0, '表上有的數字可以通過');
ok(G.numbersNotInTables('成效率高達 99.9%', rep).length > 0, '表上沒有的數字會被擋');
const text = JSON.stringify(G.buildMonthlyReport(rows10, { month: '2026-10', asOf: '2026-11-02', branch: '信義館' }));
ok(!/M\d{4}/.test(text) && !clean.members.some(m => text.includes(m.姓名)), '分館月報不含會員編號、姓名');

const PY = process.argv[3];
if (PY && fs.existsSync(PY)) {
  console.log('\n和舊版 Python 結果比對');
  const pk = r => r.日期 + '|' + r.會員編號 + '|' + r.觸發 + '|' + (r.是否發送 === '發送' ? '可發' : '不發') + '|' + r.不發原因;
  const jk = r => r.判斷日 + '|' + r.會員編號 + '|' + r.觸發 + '|' + r.是否可發 + '|' + r.不發原因;
  const cmp = (a, b, name) => {
    const A = new Set(a.map(pk)), B = new Set(b.map(jk));
    const d1 = [...A].filter(x => !B.has(x)), d2 = [...B].filter(x => !A.has(x));
    ok(!d1.length && !d2.length, name + ' 完全一致（' + A.size + ' 列）' + (d1.length + d2.length ? ' 差異：' + d1.concat(d2).slice(0, 5) : ''));
  };
  cmp(readTable(G, path.join(PY, 'today.csv')), L, '11/2 名單');
  cmp(readTable(G, path.join(PY, 'oct_replay.csv')), R, '10 月每日重算');
  const pe = readTable(G, path.join(PY, 'oct_effect.csv'));
  const diff = pe.map((p, i) => [p, eff[i]]).filter(([p, j]) => p.成效 !== j.成效);
  const why = {}; diff.forEach(([p, j]) => { const k = p.觸發 + '：' + p.成效 + '→' + j.成效; why[k] = (why[k] || 0) + 1; });
  console.log('  成效和舊版不同 ' + diff.length + ' 則（依流程圖 EFF-05、EFF-07 的新規則）：' + JSON.stringify(why));
  ok(diff.every(([p, j]) => p.成效 === '觀察中' || p.觸發 === '會籍到期'), '差異只來自「已回來直接算有效」和「到期日含當天」');
}

console.log(fails ? '\n失敗 ' + fails + ' 項' : '\n全部通過');
process.exit(fails ? 1 : 0);
