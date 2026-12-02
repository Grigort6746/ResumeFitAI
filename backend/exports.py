import os
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from docx import Document
from docx.shared import Cm, Pt

LABELS = {"summary": "О себе", "experience": "Опыт работы", "projects": "Проекты", "skills": "Навыки", "education": "Образование", "achievements": "Достижения и сертификаты", "languages": "Иностранные языки", "links": "Профессиональные ссылки"}


def lines(resume):
    c = resume.content
    yield "name", c.name or "Резюме"
    if c.headline:
        yield "headline", c.headline
    contacts = " · ".join(x for x in [c.city, c.phone, c.email] if x)
    if contacts:
        yield "body", contacts
    for section in resume.order:
        if section in resume.hidden:
            continue
        value = getattr(c, section)
        if not value:
            continue
        yield "section", LABELS[section]
        if section == "summary":
            yield "body", value
            continue
        for e in value:
            heading = " — ".join(x for x in [e.title, e.organization] if x)
            if heading:
                yield "entry", heading
            dates = " — ".join(x for x in [e.start, e.end] if x)
            if dates:
                yield "meta", dates
            if e.description:
                yield "body", e.description
            if e.url:
                yield "body", e.url


def font_path():
    choices = [os.environ.get("RESUMEFIT_FONT", ""), "C:/Windows/Fonts/arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf", "/Library/Fonts/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for choice in choices:
        if choice and Path(choice).is_file():
            return choice
    raise RuntimeError("Не найден шрифт с кириллицей. Укажите путь к TTF в RESUMEFIT_FONT.")


def pdf(resume):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import SimpleDocTemplate, Paragraph

    if "ResumeFont" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("ResumeFont", font_path()))
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=(210 * mm, 297 * mm), leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm, title=resume.title, author=resume.content.name)
    styles = {}
    for kind, size, before in [("name", 23, 0), ("headline", 13, 5), ("section", 12, 14), ("entry", 10.5, 7), ("meta", 9, 2), ("body", 10, 3)]:
        styles[kind] = ParagraphStyle(kind, fontName="ResumeFont", fontSize=size, leading=size * 1.45, spaceBefore=before, spaceAfter=3, alignment=TA_LEFT, textColor=colors.HexColor("#172338"), keepWithNext=kind in {"section", "entry", "name", "headline"}, splitLongWords=True)
    story = [Paragraph(escape(text).replace("\n", "<br/>"), styles[kind]) for kind, text in lines(resume)]
    doc.build(story)
    return output.getvalue()


def docx(resume):
    doc = Document()
    s = doc.sections[0]
    s.page_width, s.page_height = Cm(21), Cm(29.7)
    s.top_margin = s.bottom_margin = Cm(1.8)
    s.left_margin = s.right_margin = Cm(2)
    doc.styles["Normal"].font.name = "Arial"
    doc.styles["Normal"].font.size = Pt(10)
    doc.core_properties.title = resume.title
    doc.core_properties.author = resume.content.name
    for kind, text in lines(resume):
        p = doc.add_paragraph()
        run = p.add_run(text)
        if kind == "name":
            run.font.size = Pt(23)
            run.bold = True
        elif kind in {"section", "entry", "headline"}:
            run.bold = True
            run.font.size = Pt(12 if kind != "entry" else 10)
            p.paragraph_format.keep_with_next = True
        if kind == "section":
            p.paragraph_format.space_before = Pt(12)
    output = BytesIO()
    doc.save(output)
    return output.getvalue()
