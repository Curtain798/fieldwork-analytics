"""Make the small, synthetic bilingual brief shipped with PDF Atlas."""

import argparse
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen.canvas import Canvas


INK = "#152D35"
MUTED = "#48626A"
TEAL = "#0E655A"
RULE = "#A9BCB7"
WIDTH, HEIGHT = A4
LEFT, RIGHT = 52, WIDTH - 52


def write_line(pdf, x, y, value, font="Helvetica", size=12, color=INK):
    pdf.setFillColor(HexColor(color))
    pdf.setFont(font, size)
    pdf.drawString(x, y, value)


def page_frame(pdf, label):
    pdf.setFillColor(HexColor("#F7F6F0"))
    pdf.rect(0, 0, WIDTH, HEIGHT, fill=1, stroke=0)
    pdf.setFillColor(HexColor(TEAL))
    pdf.rect(LEFT, HEIGHT - 57, RIGHT - LEFT, 4, fill=1, stroke=0)
    write_line(pdf, LEFT, HEIGHT - 83, "FIELDWORK ANALYTICS", "Helvetica-Bold", 10, TEAL)
    pdf.setStrokeColor(HexColor(RULE))
    pdf.setLineWidth(0.6)
    pdf.line(LEFT, 61, RIGHT, 61)
    write_line(pdf, LEFT, 41, "Synthetic example  /  PDF Atlas", size=9, color=MUTED)
    pdf.setFont("Helvetica", 9)
    pdf.drawRightString(RIGHT, 41, label)


def quarter_table(pdf, top):
    grid = [
        ("Quarter", "Revenue (USD thousands)", "Orders"),
        ("Q1 2025", "120", "2,000"),
        ("Q2 2025", "150", "2,400"),
        ("Q3 2025", "132", "2,100"),
    ]
    boundaries = (LEFT, LEFT + 124, LEFT + 334, RIGHT)
    row_height = 41
    for i, values in enumerate(grid):
        y = top - i * row_height
        pdf.setFillColor(HexColor(TEAL if i == 0 else "#FFFFFF"))
        pdf.rect(LEFT, y - row_height, RIGHT - LEFT, row_height, stroke=0, fill=1)
        for col, value in enumerate(values):
            write_line(pdf, boundaries[col] + 12, y - 25, value,
                       "Helvetica-Bold" if i == 0 else "Helvetica",
                       11 if i == 0 else 12, "#FFFFFF" if i == 0 else INK)
    pdf.setLineWidth(0.7)
    pdf.setStrokeColor(HexColor(RULE))
    for x in boundaries:
        pdf.line(x, top, x, top - row_height * len(grid))
    for i in range(len(grid) + 1):
        pdf.line(LEFT, top - i * row_height, RIGHT, top - i * row_height)


def make_example(path):
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    pdf = Canvas(str(path), pagesize=A4, invariant=1, pageCompression=1)
    pdf.setTitle("Quarterly operations brief")
    pdf.setAuthor("Fieldwork Analytics")
    page_frame(pdf, "Quarterly figures")
    write_line(pdf, LEFT, 690, "Quarterly operations brief", "Times-Bold", 30)
    write_line(pdf, LEFT, 655, "A retailer tracks revenue and order volume across three quarters.", size=12)
    write_line(pdf, LEFT, 592, "Trading results", "Helvetica-Bold", 16)
    quarter_table(pdf, 568)
    write_line(pdf, LEFT, 348, "Operating context", "Helvetica-Bold", 16)
    write_line(pdf, LEFT, 319, "Because freight costs rose, delivery margins narrowed.")
    write_line(pdf, LEFT, 291, "If stock falls below the reorder point, the team replenishes inventory.")
    write_line(pdf, LEFT, 263, "Because demand recovered in Q2 2025, revenue increased.")
    write_line(pdf, LEFT, 225, "Other measures", "Helvetica-Bold", 16)
    write_line(pdf, LEFT, 196, "The return window was 7 days. The retailer worked with 18 suppliers.")
    pdf.showPage()

    page_frame(pdf, "Operations notes")
    write_line(pdf, LEFT, 690, "运营简报", "STSong-Light", 30)
    write_line(pdf, LEFT, 651, "客户体验与库存管理", "STSong-Light", 15, TEAL)
    write_line(pdf, LEFT, 575, "客户投诉率", "STSong-Light", 19)
    write_line(pdf, LEFT, 541, "2024年投诉率为4%，2025年投诉率为3%。", "STSong-Light", 14)
    write_line(pdf, LEFT, 459, "经营说明", "STSong-Light", 19)
    write_line(pdf, LEFT, 424, "由于运费上涨，配送利润率下降。", "STSong-Light", 14)
    write_line(pdf, LEFT, 384, "如果库存低于补货点，团队就会补货。", "STSong-Light", 14)
    pdf.showPage()
    pdf.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path,
                        default=Path(__file__).with_name("quarterly-brief.pdf"))
    make_example(parser.parse_args().output)
