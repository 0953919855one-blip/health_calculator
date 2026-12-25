"""以 reportlab 產生 PDF 健康報告（使用內建 CID 繁體中文字型，不需另外附字型檔）。"""
from datetime import datetime
from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _register_cjk_font() -> str:
    """優先使用系統 CJK TTF/TTC 字型，找不到時退回 STSong-Light（避免 MSung-Light 在部分閱讀器亂碼）。"""
    candidates = [
        (r"C:\Windows\Fonts\msjh.ttc", 0),
        (r"C:\Windows\Fonts\mingliu.ttc", 0),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
        ("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", 0),
        ("/usr/share/fonts/truetype/noto/NotoSansTC-Regular.ttf", None),
        ("/usr/share/fonts/opentype/noto/NotoSansTC-Regular.otf", None),
        ("/System/Library/Fonts/PingFang.ttc", 0),
    ]
    for path, subidx in candidates:
        if Path(path).exists():
            try:
                if subidx is None:
                    pdfmetrics.registerFont(TTFont("CJK", path))
                else:
                    pdfmetrics.registerFont(TTFont("CJK", path, subfontIndex=subidx))
                return "CJK"
            except Exception:
                continue
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    return "STSong-Light"


FONT = _register_cjk_font()

_INDIGO = colors.HexColor("#4f46e5")


def _style(name: str, size: int, color=colors.black, leading: int | None = None) -> ParagraphStyle:
    return ParagraphStyle(name, fontName=FONT, fontSize=size, textColor=color, leading=leading or size + 6)


def _table(rows: list[list[str]], widths: list[float], header: bool = True) -> Table:
    t = Table(rows, colWidths=widths)
    style = [
        ("FONTNAME", (0, 0), (-1, -1), FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), _INDIGO), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    t.setStyle(TableStyle(style))
    return t


def build_pdf(d: dict) -> bytes:
    """d 需包含：basic(list[(label,value)])、summary(list[(label,value)])、
    indicators(list[dict(name,value,unit,rule,bad)])、tips(list[(title,body)])、ms_text、score。"""
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title="心血管與代謝健康風險評估報告",
    )
    h1 = _style("h1", 20, _INDIGO)
    h2 = _style("h2", 13, _INDIGO)
    body = _style("body", 10)
    small = _style("small", 8, colors.HexColor("#64748b"))
    W = A4[0] - 36 * mm

    story = [
        Paragraph("心血管與代謝健康風險評估報告", h1),
        Paragraph(datetime.now().strftime("產生時間：%Y-%m-%d %H:%M"), small),
        Spacer(1, 8),
        Paragraph(f"綜合健康分數：<b>{d['score']}</b> / 100　｜　評估結果：<b>{d['ms_text']}</b>", _style("big", 13)),
        Spacer(1, 10),
        Paragraph("一、基本資料", h2),
        _table([[k, str(v)] for k, v in d["basic"]], [W * 0.35, W * 0.65], header=False),
        Spacer(1, 10),
        Paragraph("二、關鍵健康指標", h2),
        _table([["項目", "數值"]] + [[k, str(v)] for k, v in d["summary"]], [W * 0.5, W * 0.5]),
        Spacer(1, 10),
        Paragraph("三、代謝症候群五大指標（國健署標準，符合 3 項以上即為代謝症候群）", h2),
        _table(
            [["指標", "您的數值", "異常標準", "判定"]]
            + [
                [i["name"], f'{i["value"]} {i["unit"]}', f'{i["rule"]} {i["unit"]}', "異常" if i["bad"] else "正常"]
                for i in d["indicators"]
            ],
            [W * 0.25, W * 0.25, W * 0.3, W * 0.2],
        ),
        Spacer(1, 10),
        Paragraph("四、個人化建議", h2),
    ]
    if d["tips"]:
        for title, text in d["tips"]:
            story.append(Paragraph(f"<b>{title}</b>：{text}", body))
            story.append(Spacer(1, 4))
    else:
        story.append(Paragraph("各項指標良好，請持續維持規律作息、均衡飲食與每週至少 150 分鐘運動。", body))
    story += [
        Spacer(1, 14),
        Paragraph("本報告僅供健康參考，不能取代專業醫療診斷。如有不適請諮詢醫師。", small),
    ]
    doc.build(story)
    return buf.getvalue()
