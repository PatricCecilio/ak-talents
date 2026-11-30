"""Text of a résumé for the AI summary, without contact data or documents.

Only PDFs with a text layer and Word (.docx) files are read. Photos and scanned PDFs are not sent to the AI (they
would carry the phone, e-mail and address inside the image); the summary then uses only the opinion and the profile.
"""

import io
import logging
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from xml.etree import ElementTree

logger = logging.getLogger(__name__)

# Below this many letters the PDF is treated as a scan (image only).
MIN_TEXT_LETTERS = 200
MAX_TEXT_CHARS = 12_000
MAX_PDF_PAGES = 10

WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


@dataclass(frozen=True)
class ResumeText:
    # text: read and cleaned; image: photo, not sent; scanned: PDF without text, not sent;
    # unsupported: old .doc; unreadable: damaged file; none: no file.
    status: str
    text: str = ""


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages[:MAX_PDF_PAGES])


def _docx_text(data: bytes) -> str:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        info = archive.getinfo("word/document.xml")
        if info.file_size > 5 * 1024 * 1024:  # a zip bomb would be far larger than any résumé
            raise ValueError("document.xml too large")
        root = ElementTree.fromstring(archive.read(info))
    paragraphs = []
    for paragraph in root.iter(f"{WORD_NS}p"):
        parts = [node.text or "" for node in paragraph.iter() if node.tag in (f"{WORD_NS}t", f"{WORD_NS}tab")]
        paragraphs.append("".join(parts))
    return "\n".join(paragraphs)


def extract_resume_text(data: bytes | None, file_type: str | None) -> ResumeText:
    if not data or not file_type:
        return ResumeText("none")
    if file_type in ("jpg", "png"):
        return ResumeText("image")
    if file_type == "doc":
        return ResumeText("unsupported")
    try:
        text = _pdf_text(data) if file_type == "pdf" else _docx_text(data) if file_type == "docx" else ""
    except Exception:  # noqa: BLE001 - any damaged file just means "not used"
        logger.warning("Could not read the résumé text (%s)", file_type)
        return ResumeText("unreadable")
    if sum(char.isalpha() for char in text) < MIN_TEXT_LETTERS:
        return ResumeText("scanned" if file_type == "pdf" else "unreadable")
    return ResumeText("text", text)


# --- removing what must not reach the AI -----------------------------------------------------------------------------

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
URL = re.compile(r"(https?://\S+|www\.\S+|\b[\w-]+\.(com|com\.br|br|net|org|io|me)(/\S*)?\b)", re.IGNORECASE)
CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")
CNPJ = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b")
CEP = re.compile(r"\b\d{5}-?\d{3}\b")
# (19) 98888-7777, 19 98888 7777, +55 19 988887777, 98888-7777, 988887777. Year ranges are kept (see below).
PHONE = re.compile(r"(\+?55[\s.-]?)?\(?\b\d{2}\)?[\s.-]?9?\d{4}[\s.-]?\d{4}\b|\b9\d{4}[\s.-]?\d{4}\b")
HANDLE = re.compile(r"(?<![\w.])@[\w.]{2,}")
# Digit runs left over (RG, PIS, CNH and the like): 8 digits or more, except year ranges ("2016 - 2018").
DIGITS = re.compile(r"\b\d[\d.\s/-]{6,}\d\b")
YEAR_RANGE = re.compile(r"^(19|20)\d{2}(\s*[-/]\s*(19|20)\d{2})*$")
DATE = re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b")

# Whole lines that carry personal data rather than professional facts.
PERSONAL_LINE = re.compile(
    r"\b(endere[cç]o|bairro|cep|apto|apartamento|"
    r"cpf|rg|cnh|pis|pasep|ctps|carteira de trabalho|t[ií]tulo de eleitor|reservista|"
    r"nascimento|nasc\.|data de nasc|idade|anos de idade|estado civil|casad[oa]|solteir[oa]|divorciad[oa]|vi[uú]v[oa]|"
    r"naturalidade|nacionalidade|filhos?|sexo|g[eê]nero|religi[aã]o|defici[eê]ncia|pcd)\b",
    re.IGNORECASE,
)
# A street address: "Rua das Flores, 123", "Av. Brasil nº 50" (not "Supermercado Avenida", a company name).
STREET = r"(rua|r\.|av\.?|avenida|travessa|tv\.|alameda|al\.|rodovia|estrada|pra[cç]a)"
ADDRESS_LINE = re.compile(rf"^{STREET}\s|\b{STREET}\s[^\n,()]{{1,60}}(,\s*|\s+n[ºo°]\.?\s*)\d+", re.IGNORECASE)
NAME_PARTICLES = {"de", "da", "do", "das", "dos", "e"}


def _plain(value: str) -> str:
    return unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()


def _keep_digits(value: str) -> bool:
    return sum(char.isdigit() for char in value) < 8 or bool(YEAR_RANGE.match(value.strip()))


def redact(text: str, full_name: str | None = None, extra: tuple[str | None, ...] = ()) -> str:
    """Removes contact data, documents, addresses and personal details; the person's name becomes [NOME]."""
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        # Short lines with a personal-data keyword are dropped whole (an address line, "Estado civil: casada").
        if (PERSONAL_LINE.search(line) or ADDRESS_LINE.search(line)) and len(line) <= 160:
            continue
        lines.append(line)
    cleaned = "\n".join(lines)
    for value in extra:
        if value and value.strip():
            cleaned = cleaned.replace(value.strip(), "")
    for pattern in (EMAIL, URL, HANDLE, CNPJ, CPF, CEP, DATE):
        cleaned = pattern.sub("", cleaned)
    cleaned = PHONE.sub(lambda match: match.group(0) if YEAR_RANGE.match(match.group(0).strip()) else "", cleaned)
    cleaned = DIGITS.sub(lambda match: match.group(0) if _keep_digits(match.group(0)) else "", cleaned)
    if full_name:
        parts = [part for part in re.split(r"\s+", full_name.strip()) if len(part) >= 3 and part.lower() not in NAME_PARTICLES]
        if full_name.strip():
            cleaned = re.sub(re.escape(full_name.strip()), "[NOME]", cleaned, flags=re.IGNORECASE)
        for part in parts:
            cleaned = re.sub(rf"\b{re.escape(part)}\b", "[NOME]", cleaned, flags=re.IGNORECASE)
            plain = _plain(part)
            if plain != part.lower():
                cleaned = re.sub(rf"\b{re.escape(plain)}\b", "[NOME]", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\[NOME\](?:[ \t]*\[NOME\])+", "[NOME]", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()[:MAX_TEXT_CHARS]


# --- checking a file before the client sees it ------------------------------------------------------------------------

ADDRESS_WORD = re.compile(r"\b(endere[cç]o|bairro|cep)\b\s*:?", re.IGNORECASE)


def find_contacts(text: str, known: tuple[str | None, ...] = ()) -> list[str]:
    """Kinds of contact data in a résumé text (same patterns used to clean it for the AI), in a fixed order:
    telefone, e-mail, CPF, endereço. `known`: the candidate's own phone and e-mail, also looked for as written."""
    found: set[str] = set()
    digits_only = re.sub(r"\D", "", text)
    lowered = text.lower()
    if EMAIL.search(text):
        found.add("e-mail")
    if any(not YEAR_RANGE.match(match.group(0).strip()) for match in PHONE.finditer(text)):
        found.add("telefone")
    if CPF.search(text):
        found.add("CPF")
    if CEP.search(text) or ADDRESS_WORD.search(text) or any(ADDRESS_LINE.search(line.strip()) for line in text.splitlines()):
        found.add("endereço")
    for value in known:
        value = (value or "").strip()
        if not value:
            continue
        if "@" in value and value.lower() in lowered:
            found.add("e-mail")
        phone_digits = re.sub(r"\D", "", value)
        if "@" not in value and len(phone_digits) >= 8 and phone_digits[-8:] in digits_only:
            found.add("telefone")
    return [kind for kind in ("telefone", "e-mail", "CPF", "endereço") if kind in found]
