"""步驟 7｜文案：給 AI 的資料、固定範本、自動檢查（MSG-01～MSG-12）。

交給 AI 的只有白名單資料：姓氏稱謂、分館、偏好課程、觸發代碼、該類型的優惠（MSG-06、MSG-11）。
全名、手機、生日、櫃台備註、其他會員的資料一律不給，AI 拿不到就不可能寫進訊息（MSG-03～05、DATA-10）。
"""
from __future__ import annotations

import re

from . import rules as R

TRIGGER_HINT = {
    "生日": "今天是會員生日",
    "會籍到期": "會員的會籍兩週後到期，提醒到期前續約",
    "新會員": "會員入會剛好一週",
    "私教剩2堂": "會員的私教課只剩 2 堂",
    "沉睡": "會員 30 天沒有到店",
    "到店減半": "會員上個月到店的次數變少",
}

PROMO = re.compile(r"\d+\s*折|折扣|免費|贈送|送\s*\d|加碼|個月|%|％|\d+\s*元|買一送一|優惠券|限時")


def title_of(name: str, gender: str) -> str:
    """MSG-08：姓＋先生／小姐。"""
    return (name or "")[:1] + ("先生" if gender == "男" else "小姐")


def facts(member, trigger: str, offers: dict) -> dict:
    """MSG-06 白名單。member 是 clean.Member。"""
    return {"稱謂": title_of(member.name, member.gender), "分館": member.branch, "偏好課程": member.course,
            "觸發": trigger, "優惠": offers[trigger]}


def prompt(f: dict) -> str:
    return "\n".join([
        "你是健身房總部行銷，要寫一則 LINE 關懷訊息給一位會員。請遵守：",
        f"1. 第一個詞就是稱謂「{f['稱謂']}」。",
        f"2. 原封不動寫出優惠「{f['優惠']}」，不能改數字、不能加碼、不能提其他優惠、折扣或期限。",
        f"3. 自然提到分館「{f['分館']}」和「{f['偏好課程']}」課，例如「{f['分館']}的{f['偏好課程']}課等你回來」；不要說「你常上的」。",
        "4. 不能提到任何健康、病痛、受傷、體重、減重、身材，也不能暗示。",
        "5. 不能提到其他人（朋友、同事、介紹人），除非優惠本身就有寫。",
        f"6. 最後一句一定是「{R.UNSUB_SENTENCE}」。",
        f"7. 全文含最後一句 {R.MAX_LEN} 字以內，口吻親切、像寫給他一個人，手機上一眼看完。",
        "8. 只輸出訊息本身，不要引號、不要說明。",
        f"情境：{TRIGGER_HINT.get(f['觸發'], f['觸發'])}。",
    ])


def from_template(f: dict, templates: dict) -> str:
    tpl = templates[f["觸發"]]
    text = (tpl.replace("{稱謂}", f["稱謂"]).replace("{分館}", f["分館"]).replace("{課程}", f["偏好課程"])
            .replace("{優惠}", f["優惠"]))
    return text + R.UNSUB_SENTENCE


def validate(text: str, f: dict, offers: dict, health_words: list[str]) -> list[str]:
    """MSG-10、MSG-11 自動檢查。回傳問題清單；空的＝通過。"""
    text = (text or "").strip()
    if not text:
        return ["文案是空的"]
    probs = []
    if len(text) > R.MAX_LEN:
        probs.append(f"超過 {R.MAX_LEN} 字（{len(text)} 字）")
    if not text.startswith(f["稱謂"]):
        probs.append(f"開頭不是「{f['稱謂']}」")
    if not text.endswith(R.UNSUB_SENTENCE):
        probs.append(f"結尾不是「{R.UNSUB_SENTENCE}」")
    offer = f["優惠"]
    if offer not in text:
        probs.append(f"沒有照寫優惠「{offer}」")
    rest = text.replace(offer, "").replace(R.UNSUB_SENTENCE, "")
    for k, o in offers.items():
        if k != f["觸發"] and o != offer and o in rest:
            probs.append(f"出現別種關懷的優惠「{o}」")
    extra = PROMO.findall(rest)
    if extra:
        probs.append("出現規定以外的優惠字詞：" + "、".join(sorted(set(extra))))
    for w in health_words:
        if w and w in text:
            probs.append(f"出現健康或體重相關字詞「{w}」")
    return probs


def check_label(text: str, probs: list[str]) -> str:
    return f"檢查通過：{len(text)}/{R.MAX_LEN} 字" if not probs else "；".join(probs)
