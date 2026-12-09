"""AI 只寫文字：每日文案（MSG-11、MSG-12）、月報三點觀察（RPT-06、RPT-13）。

AI 不判斷名單、不計算任何數字（PRD 0.2、逐字稿 [07:57]）。
用 Gemini API 付費方案：付費方案的資料不會被拿去改進模型（TECH-01、TECH-02）。
金鑰放環境變數 GEMINI_API_KEY（Cloud Run 用 Secret Manager 帶入），不寫進程式。
"""
from __future__ import annotations

import os
import re

import httpx

from . import message as M

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class AIError(Exception):
    pass


def generate(prompt: str, *, temperature: float = 0.8) -> str:
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        raise AIError("未設定 GEMINI_API_KEY")
    model = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
    try:
        r = httpx.post(API.format(model=model), headers={"x-goog-api-key": key},
                       json={"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                             "generationConfig": {"temperature": temperature}}, timeout=30)
    except httpx.HTTPError as e:
        raise AIError(f"連不上 Gemini：{e}") from e
    if r.status_code != 200:
        raise AIError(f"Gemini 回應 {r.status_code}：{r.text[:200]}")
    parts = ((r.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts).strip()


def write_message(f: dict, cfg: dict, gen=generate) -> dict:
    """MSG-11、MSG-12：AI 寫 → 自動檢查 → 不通過重新產生（最多 2 次）→ 還是不通過改用固定範本。

    回傳 {text, ai_text, source: 'AI'|'範本', note, check}
    """
    tries: list[str] = []
    if os.environ.get("GEMINI_API_KEY") or gen is not generate:
        base = M.prompt(f)
        for i in range(3):
            p = base + (f"\n上一版沒通過檢查：{tries[-1]}。請修正後重寫。" if tries else "")
            try:
                text = gen(p)
            except AIError as e:
                tries.append(str(e))
                continue
            text = re.sub(r'^["「『]|["」』]$', "", text.strip()).strip()
            probs = M.validate(text, f, cfg["offers"], cfg["health_words"])
            if not probs:
                return {"text": text, "ai_text": text, "source": "AI", "note": f"第 {i + 1} 次通過" if i else "",
                        "check": M.check_label(text, [])}
            tries.append("；".join(probs))
    t = M.from_template(f, cfg["templates"])
    probs = M.validate(t, f, cfg["offers"], cfg["health_words"])
    why = "AI 三次都沒通過檢查：" + " / ".join(tries) if tries else "未設定 AI 金鑰"
    return {"text": t, "ai_text": t, "source": "範本", "note": "已改用範本（" + why + "）", "check": M.check_label(t, probs)}


_NUM = re.compile(r"\d+(?:\.\d+)?")


def numbers_not_in(text: str, tables_text: str) -> list[str]:
    """RPT-07：觀察裡的每個數字都要出現在彙總表上。"""
    allowed = set(_NUM.findall(tables_text))
    allowed |= {n.rstrip("0").rstrip(".") for n in allowed if "." in n}
    return [n for n in _NUM.findall(text) if n not in allowed and n.rstrip("0").rstrip(".") not in allowed]


def write_observations(tables_text: str, gen=generate) -> dict:
    """RPT-06、RPT-13 目前假設 A：重新產生最多 2 次；還是不通過就不放，月報照常交付。"""
    if not os.environ.get("GEMINI_API_KEY") and gen is generate:
        return {"ok": False, "text": "未設定 AI 金鑰，本期沒有 AI 觀察"}
    prompt = ("以下是健身房會員關懷月報的彙總表（不含個資）。請用繁體中文寫三點觀察，每點一行，開頭用 1. 2. 3.，"
              "例如哪一館或哪種關懷特別好或特別需要注意。只能引用表上出現過的數字，不能自己計算新的數字"
              "（例如差距、平均、倍數）。不要提到任何會員。\n\n" + tables_text)
    last: list[str] = []
    for _ in range(3):
        try:
            text = gen(prompt + (f"\n上一版出現表上沒有的數字：{'、'.join(last)}，請只用表上的數字。" if last else ""), temperature=0.4)
        except AIError as e:
            last = [str(e)]
            continue
        # 編號 1. 2. 3. 不算數字
        body = re.sub(r"(?m)^\s*[1-3][.、]\s*", "", text)
        miss = numbers_not_in(body, tables_text)
        if not miss:
            return {"ok": True, "text": text.strip()}
        last = miss
    return {"ok": False, "text": "本期 AI 觀察未通過數字檢查"}
