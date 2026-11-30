"""PDF of the "versão AK Talent" résumé: A4, AK Talent identity, no contact or personal data.

Fonts: Plus Jakarta Sans (titles) and Inter (text), the site's fonts, embedded (static instances, Latin subset, OFL
licence next to them in app/assets/fonts). Colours: the site's tokens (frontend/src/index.css).
"""

from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Image, KeepTogether, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.platypus.flowables import HRFlowable

from app.schemas.ai_resume import ResumeContent

ASSETS = Path(__file__).resolve().parent.parent / "assets"
LOGO = ASSETS / "ak-talent-logo.png"

# frontend/src/index.css (@theme)
INK_950 = HexColor("#061424")
INK_900 = HexColor("#0b1f35")
INK_600 = HexColor("#52637a")
GOLD_600 = HexColor("#b7802a")
GOLD_800 = HexColor("#8a5d17")
GOLD_100 = HexColor("#f4e6cc")

FOOTER = "Currículo apresentado pela AK Talent · aktalent.com.br"
MARGIN = 18 * mm

_fonts_ready = False


def _register_fonts() -> None:
    global _fonts_ready
    if _fonts_ready:
        return
    for name, file in (
        ("Inter", "Inter-Regular.ttf"),
        ("Inter-SemiBold", "Inter-SemiBold.ttf"),
        ("Jakarta-Bold", "PlusJakartaSans-Bold.ttf"),
        ("Jakarta-ExtraBold", "PlusJakartaSans-ExtraBold.ttf"),
    ):
        pdfmetrics.registerFont(TTFont(name, str(ASSETS / "fonts" / file)))
    pdfmetrics.registerFontFamily("Inter", normal="Inter", bold="Inter-SemiBold", italic="Inter", boldItalic="Inter-SemiBold")
    _fonts_ready = True


def _styles() -> dict[str, ParagraphStyle]:
    return {
        "name": ParagraphStyle("name", fontName="Jakarta-ExtraBold", fontSize=22, leading=26, textColor=INK_950),
        "job": ParagraphStyle("job", fontName="Inter-SemiBold", fontSize=10.5, leading=14, textColor=GOLD_800),
        "section": ParagraphStyle("section", fontName="Jakarta-Bold", fontSize=9.5, leading=12, textColor=GOLD_800, spaceBefore=9, spaceAfter=3),
        "body": ParagraphStyle("body", fontName="Inter", fontSize=9.6, leading=13.6, textColor=INK_900, alignment=TA_LEFT),
        "role": ParagraphStyle("role", fontName="Inter-SemiBold", fontSize=10.2, leading=13.4, textColor=INK_950),
        "meta": ParagraphStyle("meta", fontName="Inter", fontSize=8.8, leading=12, textColor=INK_600),
        "bullet": ParagraphStyle("bullet", fontName="Inter", fontSize=9.4, leading=13, textColor=INK_900),
    }


def _text(value: str) -> str:
    return escape(" ".join((value or "").split()))


class _NumberedCanvas(canvas.Canvas):
    """Footer on every page with "Página X de Y" (needs the total, so pages are drawn at the end)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._pages: list[dict] = []

    def showPage(self):  # noqa: N802 - reportlab API
        self._pages.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._pages)
        for state in self._pages:
            self.__dict__.update(state)
            self._footer(total)
            super().showPage()
        super().save()

    def _footer(self, total: int) -> None:
        width, _ = A4
        y = 11 * mm
        left, right = MARGIN + 6, width - MARGIN - 6  # aligned with the text (the frame has 6 pt of padding)
        self.setStrokeColor(GOLD_100)
        self.setLineWidth(0.6)
        self.line(left, y + 5 * mm, right, y + 5 * mm)
        self.setFont("Inter", 7.8)
        self.setFillColor(INK_600)
        self.drawString(left, y, FOOTER)
        self.drawRightString(right, y, f"Página {self._pageNumber} de {total}")


def _section(title: str, styles) -> list:
    return [
        Paragraph(title.upper().replace(" ", "&nbsp;&nbsp;"), styles["section"]),
        HRFlowable(width="100%", thickness=0.5, color=GOLD_100, spaceBefore=0, spaceAfter=4),
    ]


def _bullets(items: list[str], styles) -> ListFlowable:
    return ListFlowable(
        [ListItem(Paragraph(_text(item), styles["bullet"]), leftIndent=11, value="•") for item in items if item.strip()],
        bulletType="bullet",
        bulletColor=GOLD_600,
        bulletFontName="Inter",
        bulletFontSize=9,
        leftIndent=11,
        spaceBefore=1,
    )


def _header(name: str, job_title: str, styles) -> list:
    logo = Image(str(LOGO), width=31 * mm, height=31 * mm * 146 / 306)
    right = [Paragraph(_text(name), styles["name"])]
    if job_title.strip():
        right.append(Spacer(1, 3))
        right.append(Paragraph(f"Candidato à vaga: {_text(job_title)}", styles["job"]))
    table = Table([[right, logo]], colWidths=[None, 34 * mm])
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    return [table, Spacer(1, 7), HRFlowable(width="100%", thickness=1.6, color=GOLD_600, spaceAfter=6)]


def render_resume_pdf(content: ResumeContent, candidate_name: str, job_title: str) -> tuple[bytes, int]:
    """The PDF bytes and its number of pages."""
    _register_fonts()
    styles = _styles()
    story: list = _header(candidate_name, job_title, styles)

    if content.summary.strip():
        story += _section("Resumo profissional", styles)
        story.append(Paragraph(_text(content.summary), styles["body"]))

    experiences = [item for item in content.experiences if item.role.strip() or item.company.strip()]
    if experiences:
        story += _section("Experiência profissional", styles)
        for item in experiences:
            meta = " · ".join(_text(part) for part in (item.company, item.period, item.location) if part.strip())
            block = [Paragraph(_text(item.role or item.company), styles["role"])]
            if meta and (item.role.strip()):
                block.append(Paragraph(meta, styles["meta"]))
            if any(text.strip() for text in item.highlights):
                block.append(_bullets(item.highlights, styles))
            block.append(Spacer(1, 6))
            story.append(KeepTogether(block))

    education = [item for item in content.education if item.course.strip() or item.institution.strip()]
    if education:
        story += _section("Formação", styles)
        for item in education:
            meta = " · ".join(_text(part) for part in (item.institution, item.period) if part.strip())
            story.append(KeepTogether([Paragraph(_text(item.course or item.institution), styles["role"]), Paragraph(meta, styles["meta"]) if meta else Spacer(1, 0), Spacer(1, 5)]))

    courses = [item for item in content.courses if item.strip()]
    if courses:
        story += _section("Cursos e certificações", styles)
        story.append(_bullets(courses, styles))

    skills = [item for item in content.skills if item.strip()]
    if skills:
        story += _section("Habilidades", styles)
        story.append(Paragraph(" &nbsp;·&nbsp; ".join(_text(item) for item in skills), styles["body"]))

    languages = [item for item in content.languages if item.language.strip()]
    if languages:
        story += _section("Idiomas", styles)
        story.append(Paragraph(" &nbsp;·&nbsp; ".join(_text(item.language) + (f" ({_text(item.level)})" if item.level.strip() else "") for item in languages), styles["body"]))

    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=15 * mm,
        bottomMargin=22 * mm,
        title=f"Currículo - {candidate_name}",
        author="AK Talent",
        creator="AK Talent",
        subject="Currículo apresentado pela AK Talent",
    )
    pages: list[int] = []

    def count(canvas_, _doc):
        pages.append(canvas_.getPageNumber())

    document.build(story, onFirstPage=count, onLaterPages=count, canvasmaker=_NumberedCanvas)
    return buffer.getvalue(), len(pages)


def content_text(content: ResumeContent) -> str:
    """Every text of the content, one per line (for the contact detector)."""
    lines = [content.summary]
    for item in content.experiences:
        lines += [item.role, item.company, item.period, item.location, *item.highlights]
    for item in content.education:
        lines += [item.course, item.institution, item.period]
    lines += content.courses + content.skills
    for item in content.languages:
        lines += [item.language, item.level]
    return "\n".join(line for line in lines if line and line.strip())
