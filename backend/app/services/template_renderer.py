from __future__ import annotations

from pathlib import Path
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from docx.text.paragraph import Paragraph

from backend.app.models.resume import CustomSectionItem, OptimizedResume, ResumeRequest
from backend.app.services.contact_links import contact_link_label, normalize_contact_url


class ResumeDocxRenderer:
    def __init__(self, template_path: Path) -> None:
        self.template_path = template_path

    def render(self, payload: ResumeRequest, optimized: OptimizedResume, output_path: Path) -> Path:
        document = Document(str(self.template_path))

        name_paragraph = self._find_placeholder_paragraph(document, "{{name}}")
        headline_paragraph = self._find_placeholder_paragraph(document, "{{headline}}")
        contact_paragraph = self._find_placeholder_paragraph(document, "{{contact_line}}")
        skills_paragraph = self._find_placeholder_paragraph(document, "{{skills}}")

        if name_paragraph is not None:
            name_paragraph.text = payload.name.strip()
            self._apply_name_format(name_paragraph)
        if headline_paragraph is not None:
            headline_paragraph.text = (payload.title or optimized.headline or "Technology Professional").strip()
            self._apply_headline_format(headline_paragraph)
        if contact_paragraph is not None:
            self._write_contact_line(contact_paragraph, payload)
            self._apply_contact_format(contact_paragraph)

        # Keep header clean: no divider above the SUMMARY section.
        # Explicitly override any style-inherited bottom borders under name/headline.
        self._set_no_bottom_border(name_paragraph)
        self._set_no_bottom_border(headline_paragraph)
        self._set_no_bottom_border(contact_paragraph)

        self._replace_text_placeholder(document, "{{summary}}", optimized.summary or payload.summary)
        skills_anchor = self._fill_skill_groups(document, skills_paragraph, payload, optimized)

        section_anchor_map = {
            "experience": self._fill_experience(document, optimized.experience),
            "projects": self._fill_projects(document, optimized.projects),
            "education": self._fill_education(document, optimized.education),
            "certifications": self._fill_certifications(document, optimized.certifications),
        }
        self._fill_custom_sections(document, payload, section_anchor_map, skills_anchor or skills_paragraph)

        document.save(str(output_path))
        return output_path

    def _build_contact_line(self, payload: ResumeRequest) -> str:
        parts = [
            payload.phone,
            payload.email,
            payload.location,
            contact_link_label("linkedin", payload.linkedin),
            contact_link_label("github", payload.github),
        ]
        return " | ".join([part.strip() for part in parts if part and part.strip()])

    def _write_contact_line(self, paragraph: Paragraph, payload: ResumeRequest) -> None:
        paragraph.clear()
        self._tighten_paragraph(paragraph, space_before=0, space_after=4)
        plain_parts = [part.strip() for part in [payload.phone, payload.email, payload.location] if part and part.strip()]
        has_content = False

        for index, part in enumerate(plain_parts):
            if index > 0:
                paragraph.add_run(" | ")
            paragraph.add_run(part)
            has_content = True

        link_items = [
            ("linkedin", payload.linkedin),
            ("github", payload.github),
        ]
        for kind, value in link_items:
            label = contact_link_label(kind, value)
            url = normalize_contact_url(value)
            if not label or not url:
                continue
            if has_content:
                paragraph.add_run(" | ")
            self._append_hyperlink(paragraph, url, label)
            has_content = True

    def _append_hyperlink(self, paragraph: Paragraph, url: str, text: str) -> None:
        part = paragraph.part
        relationship_id = part.relate_to(
            url,
            "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
            is_external=True,
        )

        hyperlink = OxmlElement("w:hyperlink")
        hyperlink.set(qn("r:id"), relationship_id)

        run = OxmlElement("w:r")
        run_properties = OxmlElement("w:rPr")

        color = OxmlElement("w:color")
        color.set(qn("w:val"), "1d4ed8")
        run_properties.append(color)

        underline = OxmlElement("w:u")
        underline.set(qn("w:val"), "single")
        run_properties.append(underline)

        run.append(run_properties)
        text_element = OxmlElement("w:t")
        text_element.text = text
        run.append(text_element)
        hyperlink.append(run)
        paragraph._p.append(hyperlink)

    def _replace_text_placeholder(self, document: Document, placeholder: str, value: str) -> None:
        paragraph = self._find_placeholder_paragraph(document, placeholder)
        if paragraph is None:
            return
        paragraph.text = value.strip()
        if placeholder == "{{summary}}":
            self._apply_body_format(paragraph)
            self._tighten_paragraph(paragraph, space_before=0, space_after=4)

    def _fill_skill_groups(
        self,
        document: Document,
        placeholder: Paragraph | None,
        payload: ResumeRequest,
        optimized: OptimizedResume,
    ) -> Paragraph | None:
        if placeholder is None:
            return None

        groups = payload.skill_groups
        if not groups:
            skills = optimized.skills or payload.skills
            if skills:
                placeholder.text = ", ".join(skills)
                self._apply_body_format(placeholder)
                return placeholder
            placeholder.text = ""
            return placeholder

        cursor = self._reset_paragraph(placeholder, "ResumeBody")
        for index, group in enumerate(groups):
            if index > 0:
                cursor = insert_paragraph_after(cursor, style="ResumeBody")
            self._tighten_paragraph(cursor, space_before=0, space_after=0)
            category_run = cursor.add_run(f"{group.category}: ")
            category_run.font.name = "Times New Roman"
            category_run.font.size = Pt(11)
            category_run.font.bold = True
            category_run.font.color.rgb = RGBColor(0, 0, 0)
            items_run = cursor.add_run(", ".join(group.items))
            items_run.font.name = "Times New Roman"
            items_run.font.size = Pt(11)
            items_run.font.color.rgb = RGBColor(0, 0, 0)
        return cursor

    def _set_bottom_border(self, paragraph: Paragraph | None, color: str = "2F5FAE", size: int = 10) -> None:
        if paragraph is None:
            return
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
        bottom.set(qn("w:space"), "3")
        bottom.set(qn("w:color"), color)

    def _apply_name_format(self, paragraph: Paragraph) -> None:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in paragraph.runs:
            run.font.name = "Times New Roman"
            run.font.size = Pt(24)
            run.font.bold = True
            run.font.color.rgb = RGBColor(0, 0, 0)

    def _apply_headline_format(self, paragraph: Paragraph) -> None:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in paragraph.runs:
            run.font.name = "Times New Roman"
            run.font.size = Pt(12)
            run.font.italic = True
            run.font.color.rgb = RGBColor(0, 0, 0)

    def _apply_contact_format(self, paragraph: Paragraph) -> None:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in paragraph.runs:
            run.font.name = "Times New Roman"
            run.font.size = Pt(10)
            run.font.color.rgb = RGBColor(0, 0, 0)

    def _apply_body_format(self, paragraph: Paragraph) -> None:
        for run in paragraph.runs:
            run.font.name = "Times New Roman"
            run.font.size = Pt(11)
            run.font.color.rgb = RGBColor(0, 0, 0)

    def _apply_section_heading_format(self, paragraph: Paragraph) -> None:
        for run in paragraph.runs:
            run.font.name = "Times New Roman"
            run.font.size = Pt(11.5)
            run.font.bold = True
            run.font.all_caps = True
            run.font.color.rgb = RGBColor(0, 0, 0)

    def _set_no_bottom_border(self, paragraph: Paragraph | None) -> None:
        if paragraph is None:
            return
        p_pr = paragraph._p.get_or_add_pPr()
        p_bdr = p_pr.find(qn("w:pBdr"))
        if p_bdr is None:
            p_bdr = OxmlElement("w:pBdr")
            p_pr.append(p_bdr)
        bottom = p_bdr.find(qn("w:bottom"))
        if bottom is None:
            bottom = OxmlElement("w:bottom")
            p_bdr.append(bottom)
        # 'nil' removes bottom border even when paragraph style defines one.
        bottom.set(qn("w:val"), "nil")
        bottom.set(qn("w:sz"), "0")
        bottom.set(qn("w:space"), "0")

    def _clear_paragraph_borders(self, paragraph: Paragraph | None) -> None:
        if paragraph is None:
            return
        p_pr = paragraph._p.get_or_add_pPr()
        p_bdr = p_pr.find(qn("w:pBdr"))
        if p_bdr is None:
            return
        # Remove all paragraph border elements so only explicitly-set borders remain.
        for side in list(p_bdr):
            p_bdr.remove(side)
        p_pr.remove(p_bdr)

    def _fill_experience(self, document: Document, items) -> Paragraph | None:
        placeholder = self._find_placeholder_paragraph(document, "{{experience}}")
        if placeholder is None:
            return None
        if not items:
            self._remove_section_placeholder(placeholder)
            return None

        cursor = self._reset_paragraph(placeholder, "ResumeEntryHeading")
        for index, item in enumerate(items):
            if index > 0:
                cursor = insert_paragraph_after(cursor, style="ResumeEntryHeading")
            _write_entry_heading(cursor, f"{item.role} | {item.company}", item.dates, item.location)
            for bullet in item.bullets:
                cursor = insert_paragraph_after(cursor, style="ResumeBullet")
                cursor.add_run(bullet)
        return cursor

    def _fill_projects(self, document: Document, items) -> Paragraph | None:
        placeholder = self._find_placeholder_paragraph(document, "{{projects}}")
        if placeholder is None:
            return None
        if not items:
            self._remove_section_placeholder(placeholder)
            return None

        cursor = self._reset_paragraph(placeholder, "ResumeEntryHeading")
        for index, item in enumerate(items):
            if index > 0:
                cursor = insert_paragraph_after(cursor, style="ResumeEntryHeading")
            suffix = ", ".join(item.technologies)
            heading = item.name if not suffix else f"{item.name} | {suffix}"
            _write_entry_heading(cursor, heading, item.dates, "")
            for bullet in item.bullets:
                cursor = insert_paragraph_after(cursor, style="ResumeBullet")
                cursor.add_run(bullet)
        return cursor

    def _fill_education(self, document: Document, items) -> Paragraph | None:
        placeholder = self._find_placeholder_paragraph(document, "{{education}}")
        if placeholder is None:
            return None
        if not items:
            self._remove_section_placeholder(placeholder)
            return None

        cursor = self._reset_paragraph(placeholder, "ResumeEntryHeading")
        for index, item in enumerate(items):
            if index > 0:
                cursor = insert_paragraph_after(cursor, style="ResumeEntryHeading")
            _write_entry_heading(cursor, f"{item.degree} | {item.university}", item.dates, item.location)
        return cursor

    def _fill_certifications(self, document: Document, items) -> Paragraph | None:
        placeholder = self._find_placeholder_paragraph(document, "{{certifications}}")
        if placeholder is None:
            return None
        if not items:
            self._remove_section_placeholder(placeholder)
            return None

        cursor = self._reset_paragraph(placeholder, "ResumeBody")
        for index, item in enumerate(items):
            if index > 0:
                cursor = insert_paragraph_after(cursor, style="ResumeBody")
            text = item.name
            details = [detail for detail in [item.issuer, item.dates] if detail]
            if details:
                text = f"{text} | {' | '.join(details)}"
            cursor.add_run(text)
        return cursor

    def _fill_custom_sections(
        self,
        document: Document,
        payload: ResumeRequest,
        section_anchor_map: dict[str, Paragraph | None],
        fallback_anchor: Paragraph | None,
    ) -> None:
        custom_section_map = {section.id: section for section in payload.custom_sections}
        anchor_map = {**section_anchor_map}
        order = []
        for section_id in payload.section_order or ["experience", "projects", "education", "certifications"]:
            if section_id not in order:
                order.append(section_id)
        for section_id in ["experience", "projects", "education", "certifications"]:
            if section_id not in order:
                order.append(section_id)
        for section in payload.custom_sections:
            if section.id not in order:
                order.append(section.id)

        for section_id in order:
            custom_section = custom_section_map.get(section_id)
            if custom_section is None:
                continue
            bullets = _custom_section_to_bullets(custom_section)
            if not custom_section.title.strip() or not bullets:
                continue

            anchor = _find_previous_anchor(order, section_id, anchor_map) or fallback_anchor
            if anchor is None:
                continue

            heading = insert_paragraph_after(anchor, style="ResumeSectionHeading")
            heading.add_run(custom_section.title.strip())
            self._apply_section_heading_format(heading)
            self._set_bottom_border(heading, color="000000", size=8)
            cursor = heading
            for bullet in bullets:
                cursor = insert_paragraph_after(cursor, style="ResumeBullet")
                cursor.add_run(bullet)
            anchor_map[section_id] = cursor

    def _find_placeholder_paragraph(self, document: Document, placeholder: str) -> Paragraph | None:
        for paragraph in document.paragraphs:
            if paragraph.text.strip() == placeholder:
                return paragraph
        return None

    def _reset_paragraph(self, paragraph: Paragraph, style_name: str) -> Paragraph:
        paragraph.text = ""
        paragraph.style = style_name
        return paragraph

    def _remove_section_placeholder(self, placeholder: Paragraph) -> None:
        parent = placeholder._parent
        heading = placeholder._p.getprevious()
        heading_paragraph = Paragraph(heading, parent) if heading is not None else None
        remove_paragraph(placeholder)
        if heading_paragraph is not None and heading_paragraph.style and heading_paragraph.style.name == "ResumeSectionHeading":
            remove_paragraph(heading_paragraph)

    def _tighten_paragraph(self, paragraph: Paragraph, space_before: int = 0, space_after: int = 0, line_spacing: float = 1.0) -> None:
        paragraph.paragraph_format.space_before = Pt(space_before)
        paragraph.paragraph_format.space_after = Pt(space_after)
        paragraph.paragraph_format.line_spacing = line_spacing



def _write_entry_heading(paragraph: Paragraph, heading: str, dates: str, location: str) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.line_spacing = 1.0
    lead = paragraph.add_run(heading)
    lead.bold = True
    extras = [item for item in [dates, location] if item]
    if extras:
        paragraph.add_run(f" | {' | '.join(extras)}")



def insert_paragraph_after(paragraph: Paragraph, text: str = "", style: str | None = None) -> Paragraph:
    new_p = OxmlElement("w:p")
    paragraph._p.addnext(new_p)
    new_paragraph = Paragraph(new_p, paragraph._parent)
    if style:
        new_paragraph.style = style
    new_paragraph.paragraph_format.space_before = Pt(0)
    new_paragraph.paragraph_format.space_after = Pt(0)
    new_paragraph.paragraph_format.line_spacing = 1.0
    if text:
        new_paragraph.add_run(text)
    return new_paragraph



def remove_paragraph(paragraph: Paragraph) -> None:
    p = paragraph._element
    parent = p.getparent()
    if parent is not None:
        parent.remove(p)
        paragraph._p = paragraph._element = None


def _custom_section_to_bullets(section: CustomSectionItem) -> list[str]:
    lines = [line.strip(" -\t\r") for line in section.content.splitlines() if line.strip()]
    if lines:
        return lines
    return [section.content.strip()] if section.content.strip() else []


def _find_previous_anchor(order: list[str], target_id: str, anchor_map: dict[str, Paragraph | None]) -> Paragraph | None:
    try:
        target_index = order.index(target_id)
    except ValueError:
        return None

    for previous_id in reversed(order[:target_index]):
        anchor = anchor_map.get(previous_id)
        if anchor is not None:
            return anchor
    return None
