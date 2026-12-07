/**
 * 規則常數（出處見流程圖與訪談逐字稿）。
 * 優惠、範本、假日表的「實際值」以試算表「設定表」為準（PERM-05），這裡只是預設值。
 */

// 觸發優先順序（逐字稿 [03:28]）
var PRIORITY = ['生日', '會籍到期', '新會員', '私教剩2堂', '沉睡', '到店減半'];

// 預設優惠（逐字稿 [05:04]）；正式值放設定表_優惠
var DEFAULT_OFFER = {
  '生日': '生日當月免費團課 1 堂',
  '會籍到期': '到期前續約享 95 折',
  '新會員': '免費體態檢測 1 次',
  '私教剩2堂': '加購私教 10 堂送 1 堂',
  '沉睡': '回店可免費帶 1 位朋友體驗',
  '到店減半': '免費團課 1 堂'
};

// 不發原因的判斷順序（步驟 6｜PRI）：前面一個成立就記那個
var REASON = {
  ANOMALY: '資料異常',
  INVALID: '會籍失效',
  CONSENT_PENDING: '同意紀錄待確認',   // 同一天多筆同意/退訂【待訪談】先暫停
  UNSUB: '已退訂',
  NO_CONSENT: '未同意行銷',
  RECENT: '7天內已發過',
  LOWER: '優先順序較低'
};
var REASON_ORDER = [REASON.ANOMALY, REASON.INVALID, REASON.CONSENT_PENDING, REASON.UNSUB, REASON.NO_CONSENT, REASON.RECENT];

// 發送狀態（回填段）
var STATUS = {
  PENDING: '待確認',
  SENT: '已發送',
  UNBOUND: '未綁定',
  MANUAL: '人工發送',
  FAILED: '發送失敗',
  REMOVED: '人工移除',
  UNCONFIRMED: '未確認',
  RECHECK: '發送前複查不發',
  NO_UPLOAD: '當天未上傳資料',
  PRE_MISSED: '上線前未發'
};
// 算「發過」的狀態（七天限制 CON-04、逐字稿 [06:35]）；發送失敗、人工移除不算
var COUNTED = [STATUS.SENT, STATUS.UNBOUND, STATUS.MANUAL];

// 每份上傳檔要有的欄位（步驟 2｜DATA-07）
var FILES = {
  members: { label: '會員名冊', cols: ['會員編號', '姓名', '性別', '生日', '手機', '分館', '入會日', '會籍類型', '會籍到期日', '偏好課程', '櫃台備註'], daily: true },
  checkins: { label: '到店紀錄', cols: ['會員編號', '打卡時間', '分館'], daily: true, dateCol: '打卡時間' },
  purchases: { label: '會籍購買紀錄', cols: ['單號', '會員編號', '日期', '類型', '方案', '原到期日', '會籍到期日', '堂數', '金額'], daily: true, dateCol: '日期' },
  pt: { label: '私教上課紀錄', cols: ['會員編號', '上課日', '教練', '剩餘堂數'], daily: true, dateCol: '上課日' },
  consent: { label: '同意與退訂紀錄', cols: ['會員編號', '日期', '動作', '來源'], daily: true, dateCol: '日期' },
  staff: { label: '分館與人員', cols: ['人員編號', '姓名', '職務', '所屬'], daily: false },   // 另加一欄 Email 才能登入確認頁
  line: { label: 'LINE綁定對照表', cols: ['類型', '編號', '姓名', '職務或分館', 'LINE userId'], daily: false },
  legacySends: { label: '上線前發送紀錄', cols: ['發送日', '會員編號', '分館', '觸發', '訊息', '狀態', '確認者'], daily: false, dateCol: '發送日' }
};

// 文案不能出現的健康、體重相關字詞（逐字稿 [05:29]、[05:44]）
var HEALTH_WORDS = ['減重', '減肥', '瘦', '體重', '公斤', 'kg', '血壓', '糖尿病', '開刀', '手術', '受傷', '舊傷', '復健',
  '產後', '懷孕', '氣喘', '吸入劑', '病', '疼痛', '膝蓋', '腰椎', '椎間盤', '肩膀', '血糖', '心臟'];

var UNSUB_SENTENCE = '回覆「退訂」可停止接收。';
var MAX_LEN = 150;
