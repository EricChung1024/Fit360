/**
 * 共用小工具（純函式，不碰 Google 服務，Node 測試也能用）。
 * 日期一律用 'YYYY-MM-DD' 字串，避免時區問題。
 */

function addDays(iso, n) {
  var p = iso.split('-').map(Number);
  var d = new Date(Date.UTC(p[0], p[1] - 1, p[2] + n));
  return d.toISOString().slice(0, 10);
}

function weekday(iso) { // 0=週日 … 6=週六
  var p = iso.split('-').map(Number);
  return new Date(Date.UTC(p[0], p[1] - 1, p[2])).getUTCDay();
}

function toIso(s) {
  if (s === null || s === undefined) return '';
  s = String(s).trim();
  if (!s) return '';
  var m = s.match(/^(\d{4})[\/-](\d{1,2})[\/-](\d{1,2})/);
  if (!m) return '';
  return m[1] + '-' + pad2(m[2]) + '-' + pad2(m[3]);
}

function pad2(x) { x = String(x); return x.length < 2 ? '0' + x : x; }

function monthStart(iso) { return iso.slice(0, 8) + '01'; }

function prevMonthEnd(iso) { return addDays(monthStart(iso), -1); }

function isLeap(y) { return (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0; }

/** 每月第一個上班日：跳過週六日和設定表「假日表」裡的日期。 */
function firstWorkday(y, mo, holidays) {
  var hs = holidays || {};
  var x = y + '-' + pad2(mo) + '-01';
  while (weekday(x) === 0 || weekday(x) === 6 || hs[x]) x = addDays(x, 1);
  return x;
}

/** 表格（第一列是欄名的二維陣列）轉成物件陣列。全部轉成去頭尾空白的字串。 */
function rowsToObjects(values) {
  if (!values || !values.length) return [];
  var head = values[0].map(function (h) { return String(h).replace(/^﻿/, '').trim(); });
  var out = [];
  for (var i = 1; i < values.length; i++) {
    var r = values[i];
    if (r.every(function (v) { return v === '' || v === null || v === undefined; })) continue;
    var o = {};
    for (var j = 0; j < head.length; j++) if (head[j]) o[head[j]] = r[j] === null || r[j] === undefined ? '' : String(r[j]).trim();
    out.push(o);
  }
  return out;
}

function objectsToRows(objs, cols) {
  return [cols].concat(objs.map(function (o) {
    return cols.map(function (c) { return o[c] === undefined || o[c] === null ? '' : o[c]; });
  }));
}

function groupBy(arr, keyFn) {
  var g = {};
  arr.forEach(function (x) { var k = keyFn(x); (g[k] = g[k] || []).push(x); });
  return g;
}

/** 依多個欄位穩定排序（字串比較）。 */
function sortBy(arr, keys) {
  return arr.map(function (x, i) { return [x, i]; }).sort(function (a, b) {
    for (var k = 0; k < keys.length; k++) {
      var av = a[0][keys[k]], bv = b[0][keys[k]];
      if (av < bv) return -1;
      if (av > bv) return 1;
    }
    return a[1] - b[1];
  }).map(function (p) { return p[0]; });
}

function pct(a, b) { return b ? (Math.round(a / b * 1000) / 10).toFixed(1) + '%' : '—'; }
