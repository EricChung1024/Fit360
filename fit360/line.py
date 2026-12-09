"""LINE 官方帳號 Messaging API（SEND-01、FLOW-06、CON-07、CON-08、RPT-12）。

憑證放環境變數（Cloud Run 用 Secret Manager 帶入）：
  LINE_CHANNEL_ACCESS_TOKEN  推播用
  LINE_CHANNEL_SECRET        驗證 webhook 簽章用
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import uuid

import httpx

PUSH = "https://api.line.me/v2/bot/message/push"
QUOTA = "https://api.line.me/v2/bot/message/quota"
QUOTA_USED = "https://api.line.me/v2/bot/message/quota/consumption"


def _token() -> str:
    return os.environ.get("LINE_CHANNEL_ACCESS_TOKEN", "")


def failure_reason(status: int, body: str) -> str:
    """FLOW-06：把 LINE 的回應翻成專員看得懂的失敗原因。"""
    if status in (400, 404) and ("to" in body or "user" in body.lower()):
        return "使用者 ID 不存在"
    if status == 429 and "monthly limit" in body.lower():
        return "當月額度不足"
    if status == 401:
        return "系統設定錯誤（權杖無效）"
    if status >= 500:
        return "LINE 伺服器錯誤"
    if status == 429:
        return "當月額度不足" if "limit" in body.lower() else "傳送太頻繁"
    return f"HTTP {status}"


def push(user_id: str, text: str, retry_key: str | None = None) -> tuple[bool, str]:
    """推播一則文字。回傳 (成功?, 失敗原因)。不自動重發（FLOW-06）。"""
    token = _token()
    if not token:
        return False, "系統設定錯誤（未設定 LINE 權杖）"
    try:
        r = httpx.post(PUSH, headers={"Authorization": f"Bearer {token}", "X-Line-Retry-Key": retry_key or str(uuid.uuid4())},
                       json={"to": user_id, "messages": [{"type": "text", "text": text}]}, timeout=15)
    except httpx.HTTPError as e:
        return False, f"連不上 LINE：{e}"
    if r.status_code == 200:
        return True, ""
    return False, failure_reason(r.status_code, r.text)


def quota_left() -> int | None:
    """FLOW-06 一般建議：發送前先看當月額度。查不到回傳 None（不擋）。"""
    token = _token()
    if not token:
        return None
    try:
        h = {"Authorization": f"Bearer {token}"}
        q = httpx.get(QUOTA, headers=h, timeout=10).json()
        if q.get("type") != "limited":
            return None
        used = httpx.get(QUOTA_USED, headers=h, timeout=10).json().get("totalUsage", 0)
        return int(q.get("value", 0)) - int(used)
    except Exception:  # noqa: BLE001
        return None


def verify_signature(body: bytes, signature: str) -> bool:
    secret = os.environ.get("LINE_CHANNEL_SECRET", "")
    if not secret or not signature:
        return False
    mac = hmac.new(secret.encode(), body, hashlib.sha256).digest()
    return hmac.compare_digest(base64.b64encode(mac).decode(), signature)


def parse_events(payload: dict) -> list[dict]:
    """webhook 事件 → [{event, user_id, unblocked, text, timestamp_ms, webhook_event_id}]"""
    out = []
    for e in payload.get("events", []):
        src = e.get("source", {})
        if src.get("type") != "user":
            continue
        out.append({
            "event": e.get("type", ""),
            "user_id": src.get("userId", ""),
            "unblocked": bool((e.get("follow") or {}).get("isUnblocked")),
            "text": (e.get("message") or {}).get("text", "") if e.get("type") == "message" else "",
            "timestamp_ms": e.get("timestamp", 0),
            "webhook_event_id": e.get("webhookEventId", ""),
        })
    return out
