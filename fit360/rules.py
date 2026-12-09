"""規則常數。依 PRD v1.0（2026-12-06）。

規則編號（例如 PRI-02）是程式、測試和 PRD 對照用的固定代號。
【假設】【待訪談】的規則集中在 settings.py，方便之後修改（PRD 0.2）。
"""

# 4.1 關懷類型代碼，依優先順序（逐字稿 [00:56]、[03:28]）。代碼與發送紀錄「觸發」逐字一致。
TRIGGERS = ["生日", "會籍到期", "新會員", "私教剩2堂", "沉睡", "到店減半"]

# 5.3「沒發原因」的固定詞（PRI-02、DATA-07、16.3）
R_ANOMALY = "資料異常"
R_INVALID = "會籍失效"
R_UNSUB = "已退訂"
R_NO_CONSENT = "未同意"
R_RECENT = "七天內已發"
R_LOWER = "優先順序較低"
# 依序檢查，記第一個成立的（DATA-07 排在 PRI-02 之前）
REASON_ORDER = [R_ANOMALY, R_INVALID, R_UNSUB, R_NO_CONSENT, R_RECENT]

# 回填段「回填沒發原因」（PRI-05、FLOW-04、FLOW-05、DATA-14、RPT-11）
B_REMOVED = "人工移除"
B_UNCONFIRMED = "未確認"
B_NO_UPLOAD = "當天未上傳資料"
B_PRE_MISSED = "上線前未發"

# 發送狀態（SEND-03、FLOW-06）
S_SENT = "已發送"
S_FAILED = "發送失敗"
S_UNBOUND = "未綁定"
S_MANUAL = "人工發送"
S_TEST = "測試（未實際發送）"  # TEST-01：假資料的模擬發送
# 算「發過」的狀態（CON-04、CON-05、SEND-05）；發送失敗不算（FLOW-06）
COUNTED = (S_SENT, S_UNBOUND, S_MANUAL, S_TEST)

# 發送來源（5.3 回填段）
SRC_SYSTEM = "系統發送"
SRC_PRELAUNCH = "上線前人工發送"

# 判斷方式
MODE_DAILY = "每日"
MODE_RECALC = "依規則重算"     # 上線前月份（RPT-11）
MODE_BACKFILL = "補產生"        # 某天沒上傳資料（DATA-14）

# 同意與退訂紀錄的「動作」
A_AGREE = "同意行銷"
A_DISAGREE = "不同意行銷"
A_UNSUB = "退訂"
# 系統記錄的 LINE 封鎖／解除封鎖來源（CON-07、CON-08）
SRC_LINE_BLOCK = "LINE 封鎖"
SRC_LINE_UNBLOCK = "LINE 解除封鎖"

MONTHLY = "月繳自動扣款"

UNSUB_SENTENCE = "回覆「退訂」可停止接收。"  # MSG-08
MAX_LEN = 150                                 # MSG-02

# 成效（EFF-01）
VISIT_TYPE = ("生日", "新會員", "沉睡", "到店減半")
EFF_OK = "有效"
EFF_NG = "無效"
EFF_WAIT = "觀察中"
