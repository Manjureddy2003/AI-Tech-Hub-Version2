from __future__ import annotations

import logging
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE
from pptx.util import Inches, Pt
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from backend.app.core.config import Settings
from backend.app.models.resume import (
    CustomSectionItem,
    OptimizedCertification,
    OptimizedEducation,
    OptimizedExperience,
    OptimizedProject,
    OptimizedResume,
    ResumeRequest,
)
from backend.app.services.ai_optimizer import HybridResumeOptimizer
from backend.app.services.contact_links import contact_link_label, normalize_contact_url
from backend.app.services.template_renderer import ResumeDocxRenderer

logger = logging.getLogger(__name__)


def _approved_bullets(description: str) -> list[str]:
    """Convert approved text to renderer bullets without adding or rewriting facts."""
    clean = description.strip()
    if not clean:
        return []
    chunks = re.split(r"[\n\u2022]+", clean)
    bullets = [re.sub(r"\s+", " ", item).strip(" -\t") for item in chunks]
    return [item for item in bullets if item][:6]


def _preserve_approved_content(payload: ResumeRequest) -> OptimizedResume:
    return OptimizedResume(
        headline=payload.title,
        summary=payload.summary,
        skills=payload.skills,
        experience=[
            OptimizedExperience(
                company=item.company,
                role=item.role,
                location=item.location,
                dates=item.dates,
                bullets=_approved_bullets(item.description),
            )
            for item in payload.experience
        ],
        projects=[
            OptimizedProject(
                name=item.name,
                technologies=item.technologies,
                dates=item.dates,
                bullets=_approved_bullets(item.description),
            )
            for item in payload.projects
        ],
        education=[
            OptimizedEducation(
                degree=item.degree,
                university=item.university,
                location=item.location,
                dates=item.dates,
            )
            for item in payload.education
        ],
        certifications=[
            OptimizedCertification(name=item.name, issuer=item.issuer, dates=item.dates)
            for item in payload.certifications
        ],
    )


@dataclass(slots=True)
class GeneratedArtifacts:
    used_ai: bool
    pdf_generation_mode: str
    filename_stem: str
    pdf_bytes: bytes
    docx_bytes: bytes = b""
    pptx_bytes: bytes = b""
    tex_bytes: bytes = b""


class ResumeGenerationService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.optimizer = HybridResumeOptimizer(settings)
        self.docx_renderer = ResumeDocxRenderer(settings.template_path)

    def prepare_resume(self, payload: ResumeRequest) -> tuple[OptimizedResume, bool, str]:
        if payload.content_locked:
            optimized, used_ai = _preserve_approved_content(payload), False
        else:
            optimized, used_ai = self.optimizer.optimize(payload)
        filename_stem = f"{_slugify(payload.name)}_ats_resume"
        return optimized, used_ai, filename_stem

    def generate(self, payload: ResumeRequest, template_path: Path | None = None) -> GeneratedArtifacts:
        return self.generate_docx(payload, template_path)

    def generate_docx(self, payload: ResumeRequest, template_path: Path | None = None) -> GeneratedArtifacts:
        optimized, used_ai, filename_stem = self.prepare_resume(payload)
        renderer = self.docx_renderer if template_path is None else ResumeDocxRenderer(template_path)

        with tempfile.TemporaryDirectory(prefix="resume_builder_") as temp_dir:
            temp_path = Path(temp_dir)
            docx_path = temp_path / f"{filename_stem}.docx"
            pdf_path = temp_path / f"{filename_stem}.pdf"
            pptx_path = temp_path / f"{filename_stem}.pptx"

            renderer.render(payload, optimized, docx_path)
            pdf_generation_mode = self._build_pdf(docx_path, pdf_path, payload, optimized)
            self._build_pptx(pptx_path, payload, optimized)

            return GeneratedArtifacts(
                used_ai=used_ai,
                pdf_generation_mode=pdf_generation_mode,
                filename_stem=filename_stem,
                pdf_bytes=pdf_path.read_bytes(),
                docx_bytes=docx_path.read_bytes(),
                pptx_bytes=pptx_path.read_bytes(),
            )

    def _build_pdf(
        self,
        docx_path: Path,
        pdf_path: Path,
        payload: ResumeRequest,
        optimized: OptimizedResume,
    ) -> str:
        # Word automation used by docx2pdf can block indefinitely when Word
        # displays a first-run, recovery or permissions dialog. The API must
        # always complete, so PDF generation uses the deterministic renderer;
        # users still receive the separately rendered DOCX file.
        self._build_pdf_fallback(pdf_path, payload, optimized)
        return "reportlab_fallback"

    def _build_pdf_fallback(
        self,
        pdf_path: Path,
        payload: ResumeRequest,
        optimized: OptimizedResume,
    ) -> None:
        doc = SimpleDocTemplate(
            str(pdf_path),
            pagesize=A4,
            rightMargin=40,
            leftMargin=40,
            topMargin=34,
            bottomMargin=34,
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "ResumeTitle",
            parent=styles["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=18,
            leading=22,
            textColor=colors.HexColor("#0f172a"),
            alignment=TA_LEFT,
            spaceAfter=4,
        )
        subtitle_style = ParagraphStyle(
            "ResumeSubtitle",
            parent=styles["BodyText"],
            fontName="Helvetica",
            fontSize=10,
            leading=13,
            textColor=colors.HexColor("#475569"),
            spaceAfter=8,
        )
        section_style = ParagraphStyle(
            "ResumeSection",
            parent=styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=10.5,
            leading=12,
            textColor=colors.HexColor("#1d4ed8"),
            spaceBefore=9,
            spaceAfter=6,
        )
        body_style = ParagraphStyle(
            "ResumeBody",
            parent=styles["BodyText"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=12,
            textColor=colors.HexColor("#1f2937"),
            spaceAfter=4,
        )
        bullet_style = ParagraphStyle(
            "ResumeBullet",
            parent=body_style,
            leftIndent=12,
            bulletIndent=0,
            firstLineIndent=0,
            spaceAfter=2,
        )

        story = [
            Paragraph(payload.name, title_style),
            Paragraph(payload.title or optimized.headline or "Technology Professional", subtitle_style),
            Paragraph(self._contact_line_markup(payload), subtitle_style),
        ]

        if optimized.summary:
            story.extend([Paragraph("Summary", section_style), Paragraph(_escape(optimized.summary), body_style)])

        skill_groups = _resolve_skill_groups(payload, optimized)
        if skill_groups:
            story.append(Paragraph("Technical Skills", section_style))
            for group in skill_groups:
                story.append(
                    Paragraph(
                        f"<b>{_escape(group['category'])}:</b> {_escape(', '.join(group['items']))}",
                        body_style,
                    )
                )

        for block in _build_section_blocks(payload, optimized):
            story.append(Paragraph(str(block["title"]), section_style))
            for item in block["items"]:
                heading = str(item["heading"])
                if heading:
                    story.append(Paragraph(_escape(heading), body_style))
                for bullet in item["bullets"]:
                    story.append(Paragraph(_escape(str(bullet)), bullet_style, bulletText="•"))
                story.append(Spacer(1, 4))

        doc.build(story)

    def _build_pptx(self, pptx_path: Path, payload: ResumeRequest, optimized: OptimizedResume) -> None:
        prs = Presentation()
        prs.slide_width = Inches(13.333)
        prs.slide_height = Inches(7.5)

        self._build_intro_slide(prs, payload, optimized)
        for block in _build_section_blocks(payload, optimized):
            self._build_section_slides(prs, str(block["title"]), list(block["items"]))
        prs.save(str(pptx_path))

    def _build_intro_slide(self, prs: Presentation, payload: ResumeRequest, optimized: OptimizedResume) -> None:
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        self._decorate_slide(slide, "ATS Resume Snapshot")

        name_box = slide.shapes.add_textbox(Inches(0.7), Inches(0.95), Inches(6.4), Inches(0.6))
        name_frame = name_box.text_frame
        name_frame.word_wrap = True
        paragraph = name_frame.paragraphs[0]
        paragraph.text = payload.name
        paragraph.font.size = Pt(24)
        paragraph.font.bold = True
        paragraph.font.color.rgb = RGBColor(15, 23, 42)

        subtitle = slide.shapes.add_textbox(Inches(0.7), Inches(1.55), Inches(10.8), Inches(0.45))
        subtitle_frame = subtitle.text_frame
        subtitle_frame.word_wrap = True
        paragraph = subtitle_frame.paragraphs[0]
        paragraph.text = payload.title or optimized.headline or "Technology Professional"
        paragraph.font.size = Pt(12)
        paragraph.font.color.rgb = RGBColor(71, 85, 105)

        contact = slide.shapes.add_textbox(Inches(0.7), Inches(1.95), Inches(11.3), Inches(0.45))
        contact_frame = contact.text_frame
        contact_frame.word_wrap = True
        paragraph = contact_frame.paragraphs[0]
        paragraph.text = self._contact_line(payload)
        paragraph.font.size = Pt(10)
        paragraph.font.color.rgb = RGBColor(100, 116, 139)

        summary_card = slide.shapes.add_shape(
            MSO_AUTO_SHAPE_TYPE.ROUNDED_RECTANGLE,
            Inches(0.7),
            Inches(2.45),
            Inches(6.1),
            Inches(2.15),
        )
        summary_card.fill.solid()
        summary_card.fill.fore_color.rgb = RGBColor(248, 250, 252)
        summary_card.line.color.rgb = RGBColor(226, 232, 240)

        summary_text = slide.shapes.add_textbox(Inches(0.95), Inches(2.7), Inches(5.55), Inches(1.7))
        frame = summary_text.text_frame
        frame.word_wrap = True
        p = frame.paragraphs[0]
        p.text = "Summary"
        p.font.size = Pt(12)
        p.font.bold = True
        p.font.color.rgb = RGBColor(29, 78, 216)
        p = frame.add_paragraph()
        p.text = optimized.summary or payload.summary
        p.font.size = Pt(11)
        p.font.color.rgb = RGBColor(31, 41, 55)
        p.space_before = Pt(6)

        skills_card = slide.shapes.add_shape(
            MSO_AUTO_SHAPE_TYPE.ROUNDED_RECTANGLE,
            Inches(7.05),
            Inches(2.45),
            Inches(5.2),
            Inches(2.15),
        )
        skills_card.fill.solid()
        skills_card.fill.fore_color.rgb = RGBColor(255, 255, 255)
        skills_card.line.color.rgb = RGBColor(226, 232, 240)

        skills_text = slide.shapes.add_textbox(Inches(7.3), Inches(2.7), Inches(4.7), Inches(1.7))
        frame = skills_text.text_frame
        frame.word_wrap = True
        p = frame.paragraphs[0]
        p.text = "Technical Skills"
        p.font.size = Pt(12)
        p.font.bold = True
        p.font.color.rgb = RGBColor(29, 78, 216)
        for index, group in enumerate(_resolve_skill_groups(payload, optimized)):
            p = frame.add_paragraph() if index > 0 else frame.add_paragraph()
            if index == 0:
                p.space_before = Pt(6)
            p.text = f"{group['category']}: {', '.join(group['items'])}"
            p.font.size = Pt(9.5)
            p.font.color.rgb = RGBColor(31, 41, 55)
            p.font.bold = False

    def _build_section_slides(self, prs: Presentation, title: str, blocks: list[dict[str, list[str] | str]]) -> None:
        if not blocks:
            return

        slide = None
        y = 1.1
        for block in blocks:
            estimated_height = 0.45 + (0.24 * max(len(block["bullets"]), 1)) + 0.22
            if slide is None or y + estimated_height > 6.85:
                slide = prs.slides.add_slide(prs.slide_layouts[6])
                self._decorate_slide(slide, title)
                y = 1.1

            heading_box = slide.shapes.add_textbox(Inches(0.8), Inches(y), Inches(11.6), Inches(0.35))
            frame = heading_box.text_frame
            frame.word_wrap = True
            p = frame.paragraphs[0]
            p.text = str(block["heading"])
            p.font.size = Pt(13)
            p.font.bold = True
            p.font.color.rgb = RGBColor(15, 23, 42)
            y += 0.36

            for bullet in block["bullets"]:
                bullet_box = slide.shapes.add_textbox(Inches(1.05), Inches(y), Inches(11.0), Inches(0.28))
                bullet_frame = bullet_box.text_frame
                bullet_frame.word_wrap = True
                p = bullet_frame.paragraphs[0]
                p.text = bullet
                p.level = 0
                p.font.size = Pt(10.5)
                p.font.color.rgb = RGBColor(51, 65, 85)
                y += 0.24

            y += 0.22

    def _decorate_slide(self, slide, title: str) -> None:
        banner = slide.shapes.add_shape(
            MSO_AUTO_SHAPE_TYPE.RECTANGLE,
            Inches(0),
            Inches(0),
            Inches(13.333),
            Inches(0.65),
        )
        banner.fill.solid()
        banner.fill.fore_color.rgb = RGBColor(15, 23, 42)
        banner.line.fill.background()

        title_box = slide.shapes.add_textbox(Inches(0.6), Inches(0.16), Inches(5.8), Inches(0.3))
        text_frame = title_box.text_frame
        paragraph = text_frame.paragraphs[0]
        paragraph.text = title
        paragraph.font.size = Pt(22)
        paragraph.font.bold = True
        paragraph.font.color.rgb = RGBColor(255, 255, 255)

    def _contact_line(self, payload: ResumeRequest) -> str:
        return " | ".join(
            part
            for part in [
                payload.phone,
                payload.email,
                payload.location,
                contact_link_label("linkedin", payload.linkedin),
                contact_link_label("github", payload.github),
            ]
            if part
        )

    def _contact_line_markup(self, payload: ResumeRequest) -> str:
        parts = [_escape(part) for part in [payload.phone, payload.email, payload.location] if part]

        linkedin_label = contact_link_label("linkedin", payload.linkedin)
        linkedin_url = normalize_contact_url(payload.linkedin)
        if linkedin_label and linkedin_url:
            parts.append(f'<link href="{_escape(linkedin_url)}">{_escape(linkedin_label)}</link>')

        github_label = contact_link_label("github", payload.github)
        github_url = normalize_contact_url(payload.github)
        if github_label and github_url:
            parts.append(f'<link href="{_escape(github_url)}">{_escape(github_label)}</link>')

        return " | ".join(parts)



def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_") or "resume"



def _escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _build_section_blocks(payload: ResumeRequest, optimized: OptimizedResume) -> list[dict[str, object]]:
    custom_section_map = {section.id: section for section in payload.custom_sections}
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

    blocks: list[dict[str, object]] = []
    for section_id in order:
        if section_id == "experience" and optimized.experience:
            blocks.append({
                "title": "Experience",
                "items": [
                    {
                        "heading": " | ".join(part for part in [f"{item.role} - {item.company}", item.dates, item.location] if part),
                        "bullets": item.bullets,
                    }
                    for item in optimized.experience
                ],
            })
            continue

        if section_id == "projects" and optimized.projects:
            blocks.append({
                "title": "Projects",
                "items": [
                    {
                        "heading": " | ".join(part for part in [item.name, ", ".join(item.technologies), item.dates] if part),
                        "bullets": item.bullets,
                    }
                    for item in optimized.projects
                ],
            })
            continue

        if section_id == "education" and optimized.education:
            blocks.append({
                "title": "Education",
                "items": [
                    {
                        "heading": " | ".join(part for part in [f"{item.degree} - {item.university}", item.dates, item.location] if part),
                        "bullets": [],
                    }
                    for item in optimized.education
                ],
            })
            continue

        if section_id == "certifications" and optimized.certifications:
            blocks.append({
                "title": "Certifications",
                "items": [
                    {
                        "heading": " | ".join(part for part in [item.name, item.issuer, item.dates] if part),
                        "bullets": [],
                    }
                    for item in optimized.certifications
                ],
            })
            continue

        custom_section = custom_section_map.get(section_id)
        if custom_section is None:
            continue
        bullets = _custom_section_to_bullets(custom_section)
        if custom_section.title.strip() and bullets:
            blocks.append({
                "title": custom_section.title.strip(),
                "items": [{"heading": "", "bullets": bullets}],
            })

    return blocks


def _resolve_skill_groups(payload: ResumeRequest, optimized: OptimizedResume) -> list[dict[str, list[str] | str]]:
    if payload.skill_groups:
        return [{"category": group.category, "items": group.items} for group in payload.skill_groups if group.items]
    skills = optimized.skills or payload.skills
    if not skills:
        return []
    return [{"category": "Technical Skills", "items": skills}]


def _custom_section_to_bullets(section: CustomSectionItem) -> list[str]:
    lines = [line.strip(" -\t\r") for line in section.content.splitlines() if line.strip()]
    if lines:
        return lines

    sentences = [item.strip(" -\t\r.") for item in re.split(r"(?<=[.!?])\s+", section.content.strip()) if item.strip()]
    return sentences
