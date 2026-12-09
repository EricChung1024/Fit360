-- Fit360 會員關懷系統：Supabase（PostgreSQL）資料表。依 PRD v1.0。
-- 執行方式：Supabase 後台 → SQL Editor → 貼上整份 → Run（技術說明）。
-- 權限：所有表都開 RLS 且不給任何 policy，Supabase 公開 API（anon／authenticated）讀不到任何資料；
--       只有 Cloud Run 上的程式用資料庫連線字串存取，分館權限由程式控管（PERM-02、NFR-03）。

-- 使用者與職務（PERM-01、PERM-03：權限依職務，不依人名）
create table if not exists app_users (
  email       text primary key,
  staff_id    text not null,          -- 分館與人員.xlsx「人員編號」
  name        text not null,
  role        text not null check (role in ('行銷專員','行銷主管','店長','系統維護者')),
  branch      text not null default '總部',
  created_at  timestamptz not null default now()
);

-- 原始快照（DATA-11）：檔案原封不動保存，只讀不改。同一天可以上傳多次，每次一列。
create table if not exists snapshot_files (
  id            bigserial primary key,
  snapshot_date date not null,        -- 系統的「今天」
  kind          text not null,        -- members / checkins / purchases / pt / consent / legacy_sends / line / staff
  filename      text not null,
  content       bytea not null,
  sha256        text not null,
  row_count     int  not null,
  last_date     date,
  uploaded_by   text not null,
  uploaded_at   timestamptz not null default now()
);
create or replace function snapshot_files_readonly() returns trigger language plpgsql as $$
begin raise exception '原始快照只讀不改（DATA-11）'; end $$;
drop trigger if exists snapshot_files_readonly on snapshot_files;
create trigger snapshot_files_readonly before update on snapshot_files for each row execute function snapshot_files_readonly();
-- 保存期限 2 個月（DATA-11）：由程式刪除，每種檔案保留最近一份
create index if not exists snapshot_files_kind_date on snapshot_files (kind, snapshot_date, id);

-- 每日判斷表（DATA-12、PRD 5.3）：每位會員在每個判斷日一列。
create table if not exists judge_rows (
  judge_date date not null,
  member_id  text not null,
  -- 判斷段（產生後不改）
  snapshot_date date, judge_mode text not null,
  branch text, membership_type text, anomaly text not null, anomaly_note text,
  expiry_date date, expiry_source text, membership_valid text not null, expired_but_active text not null,
  consent_status text, consent_same_day_multi text not null, last_care_date date, sent_within_7d text not null,
  last_visit_date date, visit_days_last_month int, visit_days_prev_month int,
  pt_yesterday text not null, pt_left_yesterday int,
  m_birthday text not null, m_expiry text not null, m_new text not null, m_pt2 text not null, m_dormant text not null, m_drop text not null,
  triggers text not null default '', selected_trigger text not null default '', can_send text not null,
  reason text not null default '', lower_triggers text not null default '', line_bound text not null,
  -- 回填段（程式補上）
  send_source text, ai_draft text, edited text, staff_action text, remove_reason text, confirmed_by text,
  precheck_result text, backfill_reason text, sent_trigger text, send_status text,
  effect_due date, effect_result text, effect_basis text, mismatch text,
  primary key (judge_date, member_id)
);
create index if not exists judge_rows_member on judge_rows (member_id, judge_date);

-- 判斷段產生後不能改（DATA-12、AC-16）：資料庫層直接擋。
create or replace function judge_rows_freeze() returns trigger language plpgsql as $$
begin
  if (row(old.snapshot_date, old.judge_mode, old.branch, old.membership_type, old.anomaly, old.anomaly_note,
          old.expiry_date, old.expiry_source, old.membership_valid, old.expired_but_active, old.consent_status,
          old.consent_same_day_multi, old.last_care_date, old.sent_within_7d, old.last_visit_date,
          old.visit_days_last_month, old.visit_days_prev_month, old.pt_yesterday, old.pt_left_yesterday,
          old.m_birthday, old.m_expiry, old.m_new, old.m_pt2, old.m_dormant, old.m_drop, old.triggers,
          old.selected_trigger, old.can_send, old.reason, old.lower_triggers, old.line_bound)
      is distinct from
      row(new.snapshot_date, new.judge_mode, new.branch, new.membership_type, new.anomaly, new.anomaly_note,
          new.expiry_date, new.expiry_source, new.membership_valid, new.expired_but_active, new.consent_status,
          new.consent_same_day_multi, new.last_care_date, new.sent_within_7d, new.last_visit_date,
          new.visit_days_last_month, new.visit_days_prev_month, new.pt_yesterday, new.pt_left_yesterday,
          new.m_birthday, new.m_expiry, new.m_new, new.m_pt2, new.m_dormant, new.m_drop, new.triggers,
          new.selected_trigger, new.can_send, new.reason, new.lower_triggers, new.line_bound)) then
    raise exception '每日判斷表的判斷段產生後不能修改（DATA-12）';
  end if;
  return new;
end $$;
drop trigger if exists judge_rows_freeze on judge_rows;
create trigger judge_rows_freeze before update on judge_rows for each row execute function judge_rows_freeze();

-- 文案（MSG-11、MSG-12）：產生後保存，重新整理不重產生；按「重新產生」才換。
create table if not exists drafts (
  judge_date date not null, member_id text not null, trigger text not null,
  text text not null, ai_text text not null, source text not null, note text, check_result text,
  generated_at timestamptz not null default now(),
  primary key (judge_date, member_id)
);

-- 發送紀錄（DATA-13、SEND-02、16.2）：欄位沿用發送紀錄_1001-1031.csv，另加系統欄位。
create table if not exists send_log (
  id bigserial primary key,
  send_date date not null, member_id text not null, branch text, trigger text not null,
  message text, status text not null, confirmed_by text,
  sent_at timestamptz, fail_reason text, source text not null,   -- 系統發送／上線前人工發送
  manual_marked_by text, manual_marked_at timestamptz
);
-- 同一位會員同一天只能送出一次（FLOW-06：避免兩位專員重複按發送）
create unique index if not exists send_log_once on send_log (send_date, member_id) where status <> '發送失敗';  -- 失敗原因另存 fail_reason

-- 系統記錄的 LINE 封鎖／解除封鎖（CON-07～CON-09），和同意與退訂紀錄一起判斷最新一筆。
create table if not exists consent_line (
  id bigserial primary key,
  member_id text not null, date date not null, action text not null, source text not null,
  before_status text, line_user_id text, created_at timestamptz not null default now(),
  registered_by text, registered_at timestamptz          -- CON-09：專員到會員系統登錄後勾選
);

-- LINE webhook 原始事件（重送時用 webhook_event_id 去重）
create table if not exists line_events (
  id bigserial primary key,
  webhook_event_id text unique, received_at timestamptz not null default now(),
  event text, line_user_id text, unblocked boolean, text text, result text
);

-- 隔離清單（DATA-07）：可以顯示原始值給專員
create table if not exists quarantine (
  judge_date date not null, member_id text not null, branch text, problem text, raw jsonb,
  resolved_by text, resolved_at timestamptz,
  primary key (judge_date, member_id)
);

-- 設定表（PERM-05）：優惠、範本、假日表、天數門檻、「今天」
create table if not exists settings (
  key text primary key, value jsonb not null, updated_by text, updated_at timestamptz not null default now()
);

-- 月報（RPT-01～RPT-13）：全館版與分館版
create table if not exists monthly_reports (
  month text not null, scope text not null,   -- '全館' 或分館名
  as_of date not null, snapshot_date date, payload jsonb not null, observations text, obs_ok boolean,
  created_at timestamptz not null default now(),
  primary key (month, scope)
);

-- 執行紀錄
create table if not exists run_log (
  id bigserial primary key, at timestamptz not null default now(), judge_date date, kind text, result text, detail text, by_user text
);

alter table app_users enable row level security;
alter table snapshot_files enable row level security;
alter table judge_rows enable row level security;
alter table drafts enable row level security;
alter table send_log enable row level security;
alter table consent_line enable row level security;
alter table line_events enable row level security;
alter table quarantine enable row level security;
alter table settings enable row level security;
alter table monthly_reports enable row level security;
alter table run_log enable row level security;
