from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor


OUTPUT = Path(__file__).resolve().parents[1] / "app" / "templates" / "resume_template.docx"


def set_bottom_border(paragraph, color="CBD5E1", size=6) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = p_pr.find(qn("w:pBdr"))
    if p_bdr is None:
        p_bdr = OxmlElement("w:pBdr")
        p_pr.append(p_bdr)
    bottom = p_bdr.find(qn("w:bottom"))
    if bottom is None:
        bottom = OxmlElement("w:bottom")
        p_bdr.append(bottom)
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(size))
    bottom.set(qn("w:space"), "2")
    bottom.set(qn("w:color"), color)


def create_template() -> None:
    document = Document()
    section = document.sections[0]
    section.page_width = Mm(210)
    section.page_height = Mm(297)
    section.top_margin = Mm(14)
    section.bottom_margin = Mm(14)
    section.left_margin = Mm(16)
    section.right_margin = Mm(16)

    normal = document.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(11)
    normal.font.color.rgb = RGBColor(0, 0, 0)

    title_style = document.styles["Title"]
    title_style.font.name = "Times New Roman"
    title_style.font.size = Pt(24)
    title_style.font.bold = True
    title_style.font.color.rgb = RGBColor(0, 0, 0)

    subtitle_style = document.styles.add_style("ResumeSubtitle", 1)
    subtitle_style.font.name = "Times New Roman"
    subtitle_style.font.size = Pt(12)
    subtitle_style.font.italic = True
    subtitle_style.font.color.rgb = RGBColor(0, 0, 0)

    contact_style = document.styles.add_style("ResumeContact", 1)
    contact_style.font.name = "Times New Roman"
    contact_style.font.size = Pt(10)
    contact_style.font.color.rgb = RGBColor(0, 0, 0)

    section_style = document.styles.add_style("ResumeSectionHeading", 1)
    section_style.font.name = "Times New Roman"
    section_style.font.size = Pt(11.5)
    section_style.font.bold = True
    section_style.font.all_caps = True
    section_style.font.color.rgb = RGBColor(0, 0, 0)

    entry_style = document.styles.add_style("ResumeEntryHeading", 1)
    entry_style.font.name = "Times New Roman"
    entry_style.font.size = Pt(11.5)
    entry_style.font.bold = True
    entry_style.font.color.rgb = RGBColor(0, 0, 0)

    body_style = document.styles.add_style("ResumeBody", 1)
    body_style.font.name = "Times New Roman"
    body_style.font.size = Pt(11)
    body_style.font.color.rgb = RGBColor(0, 0, 0)

    bullet_style = document.styles.add_style("ResumeBullet", 1)
    bullet_style.base_style = document.styles["List Bullet"]
    bullet_style.font.name = "Times New Roman"
    bullet_style.font.size = Pt(10.8)
    bullet_style.font.color.rgb = RGBColor(0, 0, 0)

    spacer_style = document.styles.add_style("ResumeSpacer", 1)
    spacer_style.font.name = "Times New Roman"
    spacer_style.font.size = Pt(2)

    p = document.add_paragraph("{{name}}", style="Title")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(0)

    p = document.add_paragraph("{{headline}}", style="ResumeSubtitle")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(2)

    p = document.add_paragraph("{{contact_line}}", style="ResumeContact")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(8)

    add_section(document, "SUMMARY", "{{summary}}")
    add_section(document, "TECHNICAL SKILLS", "{{skills}}")
    add_section(document, "EXPERIENCE", "{{experience}}")
    add_section(document, "PROJECTS", "{{projects}}")
    add_section(document, "EDUCATION", "{{education}}")
    add_section(document, "CERTIFICATIONS", "{{certifications}}")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(OUTPUT))


def add_section(document: Document, heading: str, placeholder: str) -> None:
    heading_paragraph = document.add_paragraph(heading, style="ResumeSectionHeading")
    heading_paragraph.paragraph_format.space_before = Pt(8)
    heading_paragraph.paragraph_format.space_after = Pt(4)
    set_bottom_border(heading_paragraph, color="000000", size=8)

    placeholder_style = "ResumeBody"
    if placeholder in {"{{experience}}", "{{projects}}", "{{education}}"}:
        placeholder_style = "ResumeEntryHeading"
    elif placeholder == "{{certifications}}":
        placeholder_style = "ResumeBody"

    placeholder_paragraph = document.add_paragraph(placeholder, style=placeholder_style)
    placeholder_paragraph.paragraph_format.space_after = Pt(4)


if __name__ == "__main__":
    create_template()
