// 用假的 Google 服務（記憶體裡的試算表、假 LINE）把整條流程跑一遍：
// 上傳 → 10 月重算＋月報 → 11/2 名單 → 確認、移除、修改 → 推播 → 人工發送 → LINE 封鎖 → 隔天名單。
// 用法：node test/integration.js <資料夾>
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const D = process.argv[2];
if (!D) { console.log('用法：node test/integration.js <資料夾>'); process.exit(0); }

// ---------- 假的 Google 服務 ----------
const books = {}; let idSeq = 0;
function makeBook(name) {
  const id = 'book' + (++idSeq); const sheets = [];
  const book = {
    getId: () => id, getUrl: () => 'https://docs.google.com/spreadsheets/d/' + id,
    getSheets: () => sheets,
    getSheetByName: n => sheets.find(s => s.name === n) || null,
    insertSheet: n => { const s = makeSheet(n); sheets.push(s); return s; },
    name
  };
  sheets.push(makeSheet('工作表1'));
  books[id] = book; return book;
}
function makeSheet(name) {
  const s = { name, data: [] };
  const width = () => s.data.reduce((m, r) => Math.max(m, r.length), 0);
  s.getLastRow = () => s.data.length;
  s.getLastColumn = () => width();
  s.setName = n => { s.name = n; return s; };
  s.setFrozenRows = () => s; s.autoResizeColumns = () => s; s.clearContents = () => { s.data = []; return s; };
  s.getDataRange = () => s.getRange(1, 1, Math.max(1, s.data.length), Math.max(1, width()));
  s.getRange = (r, c, nr, nc) => {
    nr = nr || 1; nc = nc || 1;
    const rg = {
      setNumberFormat: () => rg, setFontWeight: () => rg,
      setValues: v => {
        for (let i = 0; i < nr; i++) {
          while (s.data.length < r + i) s.data.push([]);
          const row = s.data[r - 1 + i];
          for (let j = 0; j < nc; j++) { while (row.length < c + j) row.push(''); row[c - 1 + j] = v[i][j] === undefined || v[i][j] === null ? '' : String(v[i][j]); }
        }
        return rg;
      },
      getDisplayValues: () => {
        const out = [];
        for (let i = 0; i < nr; i++) { const row = s.data[r - 1 + i] || []; const o = []; for (let j = 0; j < nc; j++) o.push(row[c - 1 + j] === undefined ? '' : row[c - 1 + j]); out.push(o); }
        return out;
      }
    };
    return rg;
  };
  return s;
}
const main = makeBook('main');
const props = { SPREADSHEET_ID: main.getId(), LINE_CHANNEL_ACCESS_TOKEN: 'test-token', TODAY_OVERRIDE: '2026-11-02' };
const pushes = []; let failNext = false; const geminiReplies = [];
const folders = {}; let fseq = 0;
function makeFolder(name) {
  const f = { id: 'f' + (++fseq), name, kids: [], getId: () => f.id,
    getFoldersByName: n => { const k = f.kids.filter(x => x.name === n); let i = 0; return { hasNext: () => i < k.length, next: () => k[i++] }; },
    createFolder: n => { const c = makeFolder(n); f.kids.push(c); return c; },
    createFile: (n, body) => ({ getUrl: () => 'https://drive/' + n }) };
  folders[f.id] = f; return f;
}
const shared = [];
const G = {
  console,
  SpreadsheetApp: { openById: id => books[id], getActiveSpreadsheet: () => null, create: n => makeBook(n) },
  PropertiesService: { getScriptProperties: () => ({ getProperty: k => (k in props ? props[k] : null), setProperty: (k, v) => { props[k] = v; } }) },
  LockService: { getScriptLock: () => ({ tryLock: () => true, waitLock: () => true, releaseLock: () => {} }) },
  Utilities: {
    formatDate: () => props.TODAY_OVERRIDE + ' 09:00:00',
    parseCsv: t => require('./load').parseCsv(t).filter(r => r.length > 1 || r[0] !== ''),
    getUuid: () => 'uuid'
  },
  UrlFetchApp: { fetch: (url, o) => {
    if (url.includes('generativelanguage')) {
      const t = geminiReplies.length ? geminiReplies.shift() : '';
      return { getResponseCode: () => 200, getContentText: () => JSON.stringify({ candidates: [{ content: { parts: [{ text: t }] } }] }) };
    }
    const p = JSON.parse(o.payload); pushes.push(p);
    if (failNext) { failNext = false; return { getResponseCode: () => 400, getContentText: () => '{"message":"Failed to send messages"}' }; }
    return { getResponseCode: () => 200, getContentText: () => '{}' };
  } },
  DriveApp: { createFolder: n => makeFolder(n), getFolderById: id => folders[id],
    getFileById: id => ({ moveTo: () => {}, addViewer: e => shared.push([books[id].name, e]) }) },
  MimeType: { CSV: 'text/csv' },
  Session: { getActiveUser: () => ({ getEmail: () => 's01@example.com' }) },
  ScriptApp: { getService: () => ({ getUrl: () => 'https://script.google.com/macros/s/x/exec' }), getProjectTriggers: () => [], newTrigger: () => { const t = { timeBased: () => t, everyMinutes: () => t, atHour: () => t, everyDays: () => t, inTimezone: () => t, create: () => t }; return t; } }
};
const ctx = vm.createContext(G);
for (const f of fs.readdirSync(path.join(__dirname, '..', 'gas')).filter(f => f.endsWith('.js')).sort()) {
  vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'gas', f), 'utf8'), ctx, { filename: f });
}
const run = code => vm.runInContext(code, ctx);

let fails = 0;
function ok(c, m) { if (c) console.log('  ✓ ' + m); else { fails++; console.log('  ✗ ' + m); } }
const csv = n => fs.readFileSync(path.join(D, n + '.csv'), 'utf8');

console.log('設定與上傳');
run('setup()');
const staffCsv = '人員編號,姓名,職務,所屬,Email\nS01,許靜雯,行銷專員,總部,s01@example.com\nS02,賴冠廷,行銷專員,總部,s02@example.com\nS03,曾子芸,行銷主管,總部,s03@example.com\n' +
  ['信義館', '中山館', '板橋館', '新莊館', '內湖館'].map((b, i) => `S0${i + 4},店長${i},店長,${b},s0${i + 4}@example.com`).join('\n');
const lineCsv = csv('line').replace(/\r/g, '').split('\n').map((l, i) => i === 0 || !l.trim() ? l : l.replace(/,$/, ',U' + l.split(',')[1])).join('\n');
ctx.__files = { members: csv('members'), checkins: csv('checkins'), purchases: csv('purchases'), pt: csv('pt'), consent: csv('consent'), staff: staffCsv, line: lineCsv, legacySends: csv('sends') };
const up = run('uploadFiles(__files)');
ok(up.ok, '上傳 8 份檔：' + up.files.join('、'));
ctx.__bad = { members: '會員編號,姓名\nM1,王' };
ok(!run('uploadFiles(__bad)').ok, '欄位對不上的檔整批不收');

console.log('\n10 月重算（頁 3）');
run('runPreLaunch("2026-10")');
const rl = run('readObjects(SHEET.RUNLOG)');
console.log('  ' + rl.filter(r => r.類型 !== '上傳').map(r => r.類型 + '：' + r.說明).join('\n  '));
const full = Object.values(books).find(b => b.name.includes('全館'));
const byType = full.getSheetByName('依關懷類型').data;
ok(byType[byType.length - 1][1] === '168', '10 月月報發送數 168');
ok(Object.values(books).filter(b => b.name.includes('月報_')).length === 6, '產生全館版＋5 個分館版');
ok(shared.some(([n, e]) => n.includes('信義館') && e === 's04@example.com') && !shared.some(([n, e]) => n.includes('信義館') && e === 's05@example.com'), '分館月報只分享給自己分館店長');
ok(pushes.some(p => p.to === 'US03' && p.messages[0].text.includes('全館')), 'LINE 通知行銷主管（月報連結）');
const brText = JSON.stringify(Object.values(books).filter(b => b.name.includes('月報_')).map(b => b.getSheets().map(s => s.data)));
ok(!/M\d{4}/.test(brText), '月報不含會員編號');

console.log('\n11/2 每日名單（頁 1）');
pushes.length = 0;
const r1 = run('dailyRun("2026-11-02")');
console.log('  ' + r1.message);
const J = () => run('readObjects(SHEET.JUDGE)').filter(r => r.判斷日 === '2026-11-02');
const can = J().filter(r => r.是否可發 === '可發');
ok(can.length === 29, '可發 29 人（和舊版一致）');
ok(can.every(r => r.發送狀態 === '待確認' && r.文案來源 === '已改用範本'), '沒有 AI 金鑰時全部改用範本、等待確認');
ok(pushes.some(p => p.to === 'US01' && p.messages[0].text.includes('可發 29 人')), 'LINE 通知行銷專員確認');
ok(run('dailyRun("2026-11-02")').already, '同一天不會重複產生');

console.log('\n確認點② → 發送');
const key = r => r.判斷日 + '|' + r.會員編號 + '|' + r.觸發;
const boundRow = can.find(r => ['M0067', 'M0180', 'M0196'].includes(r.會員編號));
const others = can.filter(r => r !== boundRow);
pushes.length = 0;
ctx.__acts = [
  { key: key(others[0]), action: 'remove', reason: '' },
  { key: key(others[1]), action: 'remove', reason: '會員剛客訴' },
  { key: key(others[2]), action: 'edit', text: others[2].文案.replace('。回覆', '，祝你減重成功。回覆') },
  { key: key(others[3]), action: 'edit', text: others[3].文案.replace(/^(.{3})/, '$1～') },
  { key: key(others[4]), action: 'confirm' }
].concat(boundRow ? [{ key: key(boundRow), action: 'confirm' }] : []);
const res = run('submitActions(__acts)');
res.forEach(r => console.log('    ' + r.key + '：' + r.msg));
ok(!res[0].ok, '移除沒填原因會擋下');
ok(res[1].ok, '移除有原因 → 人工移除');
ok(!res[2].ok && res[2].msg.includes('健康'), '修改後有健康字詞 → 擋下退回');
ok(res[3].ok, '修改後通過 → 發出修改版');
const after = J();
ok(after.find(r => key(r) === key(others[1])).發送狀態 === '人工移除', '判斷表回填「人工移除」');
ok(after.find(r => key(r) === key(others[4])).發送狀態 === '未綁定', '沒綁定 → 未綁定');
if (boundRow) {
  ok(after.find(r => key(r) === key(boundRow)).發送狀態 === '已發送', '有綁定 → LINE 推播 → 已發送（' + boundRow.會員編號 + '）');
  ok(pushes.some(p => p.to === 'U' + boundRow.會員編號), '推播送到綁定的 userId');
} else console.log('  （測試會員今天沒有在可發名單，略過推播檢查）');
const sl = run('readObjects(SHEET.SENDLOG)').filter(r => r.發送日 === '2026-11-02');
ok(sl.length === (boundRow ? 3 : 2), '發送紀錄寫入 ' + sl.length + ' 筆（移除的不寫）');
ok(sl.find(r => r.會員編號 === others[3].會員編號).訊息.includes('～'), '發送紀錄存的是專員修改後的版本');
ok(!run('submitActions(__acts)')[4].ok, '已處理過的不能再發一次');

console.log('\n人工發送（步驟 12）');
ctx.__k = [key(others[4])];
ok(run('markManual(__k)') === 1, '勾選人工發送 1 則');
ok(J().find(r => key(r) === key(others[4])).發送狀態 === '人工發送', '判斷表改成人工發送');
ok(run('readObjects(SHEET.SENDLOG)').find(r => r.會員編號 === others[4].會員編號 && r.發送日 === '2026-11-02').狀態 === '人工發送', '發送紀錄也改成人工發送');

console.log('\n推播失敗');
const c4 = J().filter(r => r.是否可發 === '可發' && r.發送狀態 === '待確認');
run(`appendObjects(FILES.line.label, FILES.line.cols, [{ 類型: '會員', 編號: '${c4[0].會員編號}', 姓名: '', 職務或分館: '', 'LINE userId': 'Ufail' }])`);
failNext = true;
ctx.__a = [{ key: key(c4[0]), action: 'confirm' }];
const rf = run('submitActions(__a)');
ok(!rf[0].ok && rf[0].msg.includes('發送失敗'), '推播失敗 → 發送失敗（原因）：' + rf[0].msg);
ok(run('recentSet("2026-11-05", readObjects(SHEET.SENDLOG))')[c4[0].會員編號] === undefined, '發送失敗不算發過（不擋七天）');


console.log('\nLINE 封鎖（步驟 15～16）');
run(`appendObjects(SHEET.LINE_EVENTS, LINE_EVENT_COLS, [
  { 收到時間: '2026-11-02 10:00:00', 事件: 'unfollow', 'LINE userId': 'UM0180', 文字: '', 解除封鎖: '' },
  { 收到時間: '2026-11-02 10:05:00', 事件: 'follow', 'LINE userId': 'Unew-friend', 文字: '', 解除封鎖: '' }])`);
run('processLineEvents()');
const lc = run('readObjects(SHEET.LINE_CONSENT)');
ok(lc.some(r => r.會員編號 === 'M0180' && r.動作 === '退訂' && r.來源 === 'LINE 封鎖'), '封鎖 → 記一筆退訂（LINE 封鎖）');
ok(run('readObjects(SHEET.BLOCK_TODO)').some(r => r.會員編號 === 'M0180'), '列進「封鎖名單_待登錄」');
ok(run('readObjects(SHEET.LINE_FRIENDS)').some(r => r['LINE userId'] === 'Unew-friend'), '新好友 userId 記到「LINE好友」方便綁定');
ok(run('recheckMember("M0180", "2026-11-02", loadAll().P, [])') === '已退訂', '當天封鎖，發送前複查就會擋下');
run(`appendObjects(SHEET.LINE_EVENTS, LINE_EVENT_COLS, [{ 收到時間: '2026-11-03 08:00:00', 事件: 'follow', 'LINE userId': 'UM0180', 文字: '', 解除封鎖: 'true' }])`);
run('processLineEvents()');
const lc2 = run('readObjects(SHEET.LINE_CONSENT)').filter(r => r.會員編號 === 'M0180');
ok(lc2[lc2.length - 1].來源 === 'LINE 解除封鎖' && lc2[lc2.length - 1].動作 === lc2[0].封鎖前狀態, '解除封鎖 → 恢復封鎖前狀態（' + lc2[0].封鎖前狀態 + '）');

console.log('\n隔天（11/4，中間漏了 11/3）');
props.TODAY_OVERRIDE = '2026-11-04';
const r2 = run('dailyRun("2026-11-04")');
console.log('  ' + r2.message);
const all = run('readObjects(SHEET.JUDGE)');
ok(all.filter(r => r.判斷日 === '2026-11-02' && r.發送狀態 === '待確認').length === 0, '11/2 沒人確認的回填「未確認」');
ok(all.some(r => r.判斷日 === '2026-11-03' && r.判斷來源 === '補產生'), '漏掉的 11/3 補產生判斷表');
ok(all.filter(r => r.判斷日 === '2026-11-03' && r.是否可發 === '可發').every(r => r.發送狀態 === '當天未上傳資料'), '補產生的可發記「當天未上傳資料」，不補發');
ok(all.some(r => r.判斷日 === '2026-11-04' && r.判斷來源 === '每日'), '11/4 名單產生');

console.log('\nAI 文案與月報觀察（假的 Gemini）');
props.GEMINI_API_KEY = 'test';
ctx.__row = { 姓名: '王小明', 性別: '男', 分館: '信義館', 偏好課程: '飛輪', 觸發: '沉睡', 會籍到期日: '' };
geminiReplies.push('王先生好久不見，祝你減重順利！回店可免費帶 1 位朋友體驗。回覆「退訂」可停止接收。',
  '王先生好久不見！信義館的飛輪課想你了，回店可免費帶 1 位朋友體驗，一起來流汗吧。回覆「退訂」可停止接收。');
let w = run('writeMessage(__row, loadConfig())');
ok(w.source === 'AI' && w.check.includes('第 2 次'), '第一次有健康字詞 → AI 重新產生 → 通過');
geminiReplies.push('送你三個月免費', '送你三個月免費', '送你三個月免費');
w = run('writeMessage(__row, loadConfig())');
ok(w.source === '已改用範本' && w.text.startsWith('王先生'), '重新產生 2 次仍不通過 → 改用範本');
ctx.__sheets = run('buildMonthlyReport(readObjects(SHEET.JUDGE).filter(function(r){return r.判斷日.slice(0,7)==="2026-10"}), { month: "2026-10", asOf: "2026-11-02" })');
geminiReplies.push('1. 成效率 88.8%', '1. 成效率 88.8%', '1. 成效率 88.8%');
ok(run('writeObservations(__sheets)').text === '本期 AI 觀察未通過數字檢查', '觀察數字對不上表 → 不放 AI 觀察');
geminiReplies.push('1. 新會員成效率 93.3% 最高\n2. 到店減半 31.6% 最低\n3. 合計 168 則');
ok(run('writeObservations(__sheets)').ok, '觀察數字都在表上 → 通過');

console.log(fails ? '\n失敗 ' + fails + ' 項' : '\n全部通過');
process.exit(fails ? 1 : 0);
