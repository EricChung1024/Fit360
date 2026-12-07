/**
 * 步驟 7b、7c｜文案。AI 只拿到：姓氏稱謂、分館、偏好課程、觸發代碼、優惠（MSG-06）。
 * 櫃台備註、健康資料、手機、會員編號一律不給 AI。
 */

function titleOf(row) { return String(row['姓名']).charAt(0) + (row['性別'] === '男' ? '先生' : '小姐'); }

/** 給 AI 的資料（只有這五樣）。 */
function aiFacts(row, offers) {
  return { 稱謂: titleOf(row), 分館: row['分館'], 偏好課程: row['偏好課程'], 觸發: row['觸發'], 優惠: offers[row['觸發']] };
}

function buildPrompt(f) {
  return [
    '你是健身房總部行銷，要寫一則 LINE 關懷訊息給會員。規則：',
    '1. 開頭第一個字就是稱謂「' + f.稱謂 + '」。',
    '2. 一定要原封不動寫出優惠「' + f.優惠 + '」，不能改數字、不能加碼、不能提別的優惠或折扣。',
    '3. 自然提到分館「' + f.分館 + '」和他常上的「' + f.偏好課程 + '」課。',
    '4. 不能提到任何健康、病痛、體重、減重、身材的字。',
    '5. 結尾最後一句一定是「' + UNSUB_SENTENCE + '」。',
    '6. 全文（含結尾句）' + MAX_LEN + ' 字以內，口吻親切、像寫給他一個人。',
    '7. 只輸出訊息本身，不要引號、不要說明。',
    '關懷類型：' + f.觸發 + (f.觸發 === '會籍到期' ? '（會籍兩週後到期，提醒續約）' :
      f.觸發 === '沉睡' ? '（30 天沒來店）' : f.觸發 === '到店減半' ? '（上個月來的次數變少）' :
        f.觸發 === '私教剩2堂' ? '（私教課只剩 2 堂）' : f.觸發 === '新會員' ? '（入會剛好一週）' : '（今天生日）')
  ].join('\n');
}

/** 固定範本（AI 兩次重寫仍不通過時改用，MSG-12）。範本可在設定表覆寫，用 {稱謂}{分館}{課程}{優惠}{到期} 代入。 */
var DEFAULT_TEMPLATES = {
  '生日': '{稱謂}生日快樂！{分館}送你{優惠}，期待在{課程}課幫你慶生。',
  '會籍到期': '{稱謂}您好，您的會籍將在 {到期} 到期，{優惠}，{分館}的{課程}課繼續陪你練。',
  '新會員': '{稱謂}歡迎加入超派！入會一週了，在{分館}練得習慣嗎？送你{優惠}，幫你把{課程}練得更順。',
  '私教剩2堂': '{稱謂}您好，你的私教課只剩 2 堂囉！現在{優惠}，{分館}教練繼續陪你進步。',
  '沉睡': '{稱謂}好久不見！{分館}想你了，{優惠}，一起回來上{課程}吧。',
  '到店減半': '{稱謂}最近比較忙嗎？{分館}送你{優惠}，有空回來上{課程}動一動。'
};

function templateMessage(row, offers, templates) {
  var tpl = (templates && templates[row['觸發']]) || DEFAULT_TEMPLATES[row['觸發']];
  var exp = '';
  if (row['觸發'] === '會籍到期' && /^\d{4}-\d{2}-\d{2}$/.test(row['會籍到期日'])) exp = (+row['會籍到期日'].slice(5, 7)) + '/' + (+row['會籍到期日'].slice(8, 10));
  return tpl.replace(/\{稱謂\}/g, titleOf(row)).replace(/\{分館\}/g, row['分館']).replace(/\{課程\}/g, row['偏好課程'])
    .replace(/\{優惠\}/g, offers[row['觸發']]).replace(/\{到期\}/g, exp) + UNSUB_SENTENCE;
}

/**
 * 步驟 7c｜自動檢查文案（MSG-11）。回傳問題清單；空陣列＝通過。
 * 優惠和設定一致、沒有健康字詞、150 字內、開頭稱謂、結尾退訂句。
 */
function validateMessage(text, row, offers, healthWords) {
  var probs = [];
  text = String(text || '').trim();
  if (!text) return ['文案是空的'];
  if (text.length > MAX_LEN) probs.push('超過 ' + MAX_LEN + ' 字（' + text.length + ' 字）');
  var title = titleOf(row);
  if (text.indexOf(title) !== 0) probs.push('開頭不是稱謂「' + title + '」');
  if (text.slice(-UNSUB_SENTENCE.length) !== UNSUB_SENTENCE) probs.push('結尾不是「' + UNSUB_SENTENCE + '」');
  var offer = offers[row['觸發']];
  if (text.indexOf(offer) < 0) probs.push('沒有照寫優惠「' + offer + '」');
  var rest = text.split(offer).join('');
  Object.keys(offers).forEach(function (k) {
    if (k !== row['觸發'] && offers[k] !== offer && rest.indexOf(offers[k]) >= 0) probs.push('出現別種關懷的優惠「' + offers[k] + '」');
  });
  var extra = rest.match(/\d+\s*折|折扣|免費|贈送|加碼|個月|%|％|\d+\s*元|買一送一/g);
  if (extra) probs.push('出現優惠以外的優惠字詞：' + extra.join('、'));
  (healthWords || HEALTH_WORDS).forEach(function (w) { if (w && text.indexOf(w) >= 0) probs.push('出現健康相關字詞「' + w + '」'); });
  return probs;
}
