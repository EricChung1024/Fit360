// 把 gas/ 裡的純函式檔載入同一個 context（跟 Apps Script 的共用全域一樣），給 Node 測試用。
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const PURE = ['Util.js', 'Rules.js', 'Clean.js', 'Engine.js', 'Effect.js', 'Message.js', 'Report.js'];

function loadGas() {
  const ctx = vm.createContext({ console });
  for (const f of PURE) vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'gas', f), 'utf8'), ctx, { filename: f });
  return ctx;
}

function parseCsv(text) {
  const rows = []; let row = []; let cur = ''; let q = false;
  text = text.replace(/^﻿/, '');
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (q) {
      if (ch === '"' && text[i + 1] === '"') { cur += '"'; i++; }
      else if (ch === '"') q = false;
      else cur += ch;
    } else if (ch === '"') q = true;
    else if (ch === ',') { row.push(cur); cur = ''; }
    else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && text[i + 1] === '\n') i++;
      row.push(cur); rows.push(row); row = []; cur = '';
    } else cur += ch;
  }
  if (cur !== '' || row.length) { row.push(cur); rows.push(row); }
  return rows;
}

function readTable(ctx, file) {
  return ctx.rowsToObjects(parseCsv(fs.readFileSync(file, 'utf8')));
}

module.exports = { loadGas, parseCsv, readTable };
