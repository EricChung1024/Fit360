"""TEST-01 假資料：欄位格式和企業的 8 份資料完全相同，另外存放，不和企業資料混在一起。"""
from __future__ import annotations

import csv
import io

import openpyxl

BRANCHES = ["信義館", "中山館", "板橋館", "新莊館", "內湖館"]


def csv_bytes(head: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(head)
    w.writerows(rows)
    return buf.getvalue().encode("utf-8")


def staff_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "分館"
    ws.append(["分館", "地區", "電話", "營業時間", "店長"])
    for b in BRANCHES:
        ws.append([b, "", "", "", ""])
    ws2 = wb.create_sheet("人員")
    ws2.append(["人員編號", "姓名", "職務", "所屬", "在系統裡做什麼"])
    ws2.append(["S01", "測試專員", "行銷專員", "總部", ""])
    ws2.append(["S04", "測試店長", "店長", "信義館", ""])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class Fake:
    def __init__(self):
        self.members, self.checkins, self.purchases, self.pt, self.consent, self.sends, self.line = [], [], [], [], [], [], []

    def member(self, mid, *, name="王小明", gender="男", bday="1990-01-15", branch="信義館", join="2025-01-01",
               mtype="年約", exp="2027-01-01", course="瑜珈", note="", agree=True):
        self.members.append([mid, name, gender, bday, "0912-345-678", branch, join, mtype, exp if mtype != "月繳自動扣款" else "", course, note])
        if agree is not None:
            self.consent.append([mid, join, "同意行銷" if agree else "不同意行銷", "入會表單"])
        return self

    def visit(self, mid, *dates, branch="信義館"):
        for d in dates:
            self.checkins.append([mid, f"{d} 18:00", branch])
        return self

    def files(self) -> dict:
        return {
            "members": csv_bytes(["會員編號", "姓名", "性別", "生日", "手機", "分館", "入會日", "會籍類型", "會籍到期日", "偏好課程", "櫃台備註"], self.members),
            "checkins": csv_bytes(["會員編號", "打卡時間", "分館"], self.checkins),
            "purchases": csv_bytes(["單號", "會員編號", "日期", "類型", "方案", "原到期日", "會籍到期日", "堂數", "金額"], self.purchases),
            "pt": csv_bytes(["會員編號", "上課日", "教練", "剩餘堂數"], self.pt),
            "consent": csv_bytes(["會員編號", "日期", "動作", "來源"], self.consent),
            "legacy_sends": csv_bytes(["發送日", "會員編號", "分館", "觸發", "訊息", "狀態", "確認者"], self.sends),
            "line": csv_bytes(["類型", "編號", "姓名", "職務或分館", "LINE userId"], self.line),
            "staff": staff_xlsx(),
        }
