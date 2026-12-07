/**
 * 設定：工作表名稱、欄位、指令碼屬性。
 * 憑證一律放「專案設定 → 指令碼屬性」，不要寫進程式：
 *   SPREADSHEET_ID            主試算表 ID（容器繫結專案可不填）
 *   LINE_CHANNEL_ACCESS_TOKEN LINE Messaging API 的 Channel access token（長期）
 *   GEMINI_API_KEY            Gemini API 金鑰（沒填就全部改用固定範本）
 *   GEMINI_MODEL              選填，預設 gemini-3.8-flash
 *   SNAPSHOT_FOLDER_ID        選填，原始快照放哪個雲端資料夾（沒填會自動建立）
 *   REPORT_FOLDER_ID          選填，月報放哪個雲端資料夾（沒填會自動建立）
 *   TODAY_OVERRIDE            選填，示範用「今天」，例如 2026-11-02
 */
var TZ = 'Asia/Taipei';

var SHEET = {
  JUDGE: '每日判斷表',
  SENDLOG: '發送紀錄',
  OFFER: '設定_優惠與範本',
  HOLIDAY: '設定_假日表',
  HEALTH: '設定_健康字詞',
  LINE_EVENTS: 'LINE事件',           // webhook 專案寫進來的原始事件
  LINE_CONSENT: '同意紀錄_LINE',      // 系統依封鎖／解除封鎖／回覆退訂自動記的同意紀錄
  BLOCK_TODO: '封鎖名單_待登錄',       // 步驟 16：給專員到會員系統登錄
  QUARANTINE: '隔離清單',
  RUNLOG: '執行紀錄',
  UPLOADLOG: '上傳紀錄',
  LINE_FRIENDS: 'LINE好友',
  LEGACY_SENDS: '上線前發送紀錄'
};

var JUDGE_COLS = [
  // 判斷段（產生後不改，DATA-12）
  '判斷日', '會員編號', '姓名', '性別', '分館', '觸發', '觸發依據', '是否可發', '不發原因', '會籍到期日', '同意狀態', '偏好課程', '判斷來源',
  // 回填段
  '文案', '文案來源', '文案檢查', '專員動作', '移除原因', '確認者', '確認時間', '發送狀態', '發送時間', '發送備註', '比對',
  '成效', '判定日', '判定方式', '佐證'
];
var SEND_COLS = ['發送日', '會員編號', '分館', '觸發', '訊息', '狀態', '確認者', '發送時間', '失敗原因', '來源'];
var LINE_EVENT_COLS = ['收到時間', '事件', 'LINE userId', '文字', '解除封鎖', '原始資料', '處理結果'];
var LINE_CONSENT_COLS = ['會員編號', '日期', '動作', '來源', '封鎖前狀態', 'LINE userId', '時間'];
var BLOCK_TODO_COLS = ['日期', '會員編號', '姓名', '分館', '事件', '請到會員系統登錄', '已登錄'];
var QUAR_COLS = ['判斷日', '會員編號', '姓名', '分館', '問題'];
var RUNLOG_COLS = ['時間', '判斷日', '類型', '結果', '說明'];
var UPLOAD_COLS = ['上傳時間', '檔案', '列數', '最後資料日期', '快照'];
var FRIEND_COLS = ['時間', '事件', 'LINE userId', '最近文字'];

function prop(k, dflt) {
  var v = PropertiesService.getScriptProperties().getProperty(k);
  return v === null || v === '' ? (dflt === undefined ? '' : dflt) : v;
}

function todayIso() {
  return prop('TODAY_OVERRIDE') || Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd');
}

function nowText() { return Utilities.formatDate(new Date(), TZ, 'yyyy-MM-dd HH:mm:ss'); }
