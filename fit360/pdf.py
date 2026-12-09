"""月報 PDF（RPT-12「支援 PDF 檔案下載」）。用設計系統的 paper 主題（文件用），顏色讀 tokens.resolved.json。

字型用 reportlab 內建的繁體中文 CID 字型（MSung-Light），不用另外裝字型檔（技術說明）。
"""
from __future__ import annotations

import io
import json
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

STATIC = Path(__file__).parent / "web" / "static"
TOK = json.loads((STATIC / "tokens.resolved.json").read_text(encoding="utf-8"))
P = TOK["themes"]["paper"]
FONT = "MSung-Light"
pdfmetrics.registerFont(UnicodeCIDFont(FONT))


def c(name: str):
    return colors.HexColor(P[name])


S_TITLE = ParagraphStyle("t", fontName=FONT, fontSize=18, leading=24, textColor=c("text"))
S_SEC = ParagraphStyle("s", fontName=FONT, fontSize=12, leading=17, textColor=c("text"), spaceBefore=8, spaceAfter=4)
S_BODY = ParagraphStyle("b", fontName=FONT, fontSize=9, leading=13, textColor=c("text"))
S_NOTE = ParagraphStyle("n", fontName=FONT, fontSize=8, leading=11, textColor=c("text-muted"))
S_KICK = ParagraphStyle("k", fontName=FONT, fontSize=8, leading=11, textColor=c("kicker"))


def table(head: list, rows: list[list], widths=None) -> Table:
    t = Table([head] + rows, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), FONT), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("TEXTCOLOR", (0, 0), (-1, -1), c("text")),
        ("BACKGROUND", (0, 0), (-1, 0), c("surface-1")),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, c("line")),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def render(rep: dict, observations: str, obs_ok: bool) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                            title=f"{rep['month']} 會員關懷月報 {rep['branch']}")
    s = []
    logo = Image(str(STATIC / "pixel-bunny-320.png"), width=14 * mm, height=14 * mm)
    s.append(Table([[logo, Paragraph(f"超派健身聚樂館 會員關懷系統<br/>{rep['month']} 會員關懷月報｜{rep['branch']}", S_TITLE)]],
                   colWidths=[18 * mm, None], style=[("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    s.append(Paragraph(f"MONTHLY REPORT · {rep['month']}　資料快照 {rep.get('snapshot_date') or '未記錄'}　成效計算基準日 {rep['as_of']}", S_KICK))
    tot = rep["by_trigger"][-1]
    s.append(Spacer(1, 4 * mm))
    s.append(table(["發送", "已判定", "有效", "成效率（有效 ÷ 已判定）", "觀察中"],
                   [[f"{tot['發送數']} 則", f"{tot['已判定']} 則", f"{tot['有效']} 則", tot["成效率"], f"{tot['觀察中']} 則"]]))
    s.append(Paragraph("AI 三點觀察" + ("" if obs_ok else "（本期沒有通過數字檢查或沒有產生）"), S_SEC))
    s.append(Paragraph((observations or "").replace("\n", "<br/>"), S_BODY))
    cols = ["發送數", "有效", "無效", "觀察中", "成效率"]
    s.append(Paragraph("依關懷類型", S_SEC))
    s.append(table(["關懷類型"] + cols, [[r["關懷類型"]] + [r[k] for k in cols] for r in rep["by_trigger"]]))
    if len(rep["by_branch"]) > 1:
        s.append(Paragraph("依分館", S_SEC))
        s.append(table(["分館"] + cols, [[r["分館"]] + [r[k] for k in cols] for r in rep["by_branch"]]))
    s.append(Paragraph("分館 × 關懷類型", S_SEC))
    s.append(table(["分館", "關懷類型", "發送數", "有效", "已判定", "觀察中", "成效率"],
                   [[r["分館"], r["關懷類型"], r["發送數"], r["有效"], r["已判定"], r["觀察中"], r["成效率"]] for r in rep["matrix"] if r["發送數"]]))
    s.append(Paragraph("依發送狀態", S_SEC))
    s.append(table(["發送狀態"] + cols, [[r["發送狀態"]] + [r[k] for k in cols] for r in rep["by_status"]]))
    s.append(Paragraph(f"發送失敗 {rep['failed']} 則，不算發送也不算成效。", S_NOTE))
    s.append(Paragraph("沒發的原因（人次／人數）", S_SEC))
    rc = rep["reason_cols"]
    s.append(table(["分館"] + rc + ["小計", "優先順序較低（筆）"],
                   [[r["分館"]] + [f"{r[k]['人次']}／{r[k]['人數']}" for k in rc] + [f"{r['小計']['人次']}／{r['小計']['人數']}", r["優先順序較低"]] for r in rep["reasons"]]))
    k = rep["counts"]
    s.append(Paragraph(f"符合至少一種關懷 {k['符合人次']} 人次＝發出 {k['發出']}＋沒發 {k['沒發']}。", S_NOTE))
    s.append(Paragraph("說明", S_SEC))
    for n in rep["notes"]:
        s.append(Paragraph("・" + n, S_NOTE))
    doc.build(s)
    return buf.getvalue()
