/**
 * AI（Gemini）只寫文字：每日文案（步驟 7b）、月報三點觀察（步驟 14b）。
 * AI 不判斷名單、不計算任何數字（PRD 0.2）。
 */
function geminiGenerate(prompt) {
  var key = prop('GEMINI_API_KEY');
  if (!key) throw new Error('未設定 GEMINI_API_KEY');
  var model = prop('GEMINI_MODEL', 'gemini-3.8-flash');
  var res = UrlFetchApp.fetch('https://generativelanguage.googleapis.com/v1beta/models/' + encodeURIComponent(model) + ':generateContent', {
    method: 'post',
    contentType: 'application/json',
    headers: { 'x-goog-api-key': key },
    payload: JSON.stringify({ contents: [{ role: 'user', parts: [{ text: prompt }] }], generationConfig: { temperature: 0.8 } }),
    muteHttpExceptions: true
  });
  if (res.getResponseCode() !== 200) throw new Error('Gemini 回應 ' + res.getResponseCode() + '：' + res.getContentText().slice(0, 200));
  var j = JSON.parse(res.getContentText());
  var parts = (((j.candidates || [])[0] || {}).content || {}).parts || [];
  return parts.map(function (p) { return p.text || ''; }).join('').trim();
}

/**
 * 步驟 7b～7c：AI 寫 → 自動檢查 → 不通過重新產生（最多 2 次）→ 仍不通過改用固定範本（MSG-12）。
 * 回傳 { text, source, check }
 */
function writeMessage(row, cfg) {
  var tries = [];
  if (prop('GEMINI_API_KEY')) {
    var prompt = buildPrompt(aiFacts(row, cfg.offers));
    for (var i = 0; i < 3; i++) {
      var text = '';
      try { text = geminiGenerate(prompt + (tries.length ? '\n上一版沒通過檢查：' + tries[tries.length - 1] + '，請修正。' : '')); }
      catch (e) { tries.push(String(e.message || e)); continue; }
      text = text.replace(/^["「『]|["」』]$/g, '').trim();
      var probs = validateMessage(text, row, cfg.offers, cfg.healthWords);
      if (!probs.length) return { text: text, source: 'AI', check: '通過' + (i ? '（第 ' + (i + 1) + ' 次）' : '') };
      tries.push(probs.join('；'));
    }
  }
  var t = templateMessage(row, cfg.offers, cfg.templates);
  var p2 = validateMessage(t, row, cfg.offers, cfg.healthWords);
  return {
    text: t,
    source: '已改用範本',
    check: (p2.length ? '範本也未通過：' + p2.join('；') : '範本通過') + (tries.length ? '｜AI 未通過：' + tries.join(' / ') : '｜未設定 AI 金鑰')
  };
}

/** 步驟 14b～14c：AI 寫三點觀察，數字比對；重新產生最多 2 次，仍不通過就不放（RPT-13）。 */
function writeObservations(sheets) {
  if (!prop('GEMINI_API_KEY')) return { text: '未設定 AI 金鑰，本期無 AI 觀察', ok: false };
  var table = reportToText(sheets);
  var prompt = '以下是健身房會員關懷月報的彙總表（不含個資）。請用繁體中文寫「三點觀察」，每點一行、開頭用 1. 2. 3.，' +
    '例如哪一館的哪種關懷特別好或特別弱。只能引用表上出現過的數字，不能自己計算新的數字（例如不要自己算差距或平均）。\n\n' + table;
  var last = [];
  for (var i = 0; i < 3; i++) {
    var text;
    try { text = geminiGenerate(prompt + (last.length ? '\n上一版出現表上沒有的數字：' + last.join('、') + '，請只用表上的數字。' : '')); }
    catch (e) { last = [String(e.message || e)]; continue; }
    var miss = numbersNotInTables(text, sheets);
    if (!miss.length) return { text: text, ok: true };
    last = miss;
  }
  return { text: '本期 AI 觀察未通過數字檢查', ok: false };
}
