"""Read DOCX and PDF order forms into numbered text lines.

Every later step points back into these lines ("contract value came from line 18"),
which is what makes each extracted value traceable to the document.

Nothing here knows about specific templates. The rules are generic:
- DOCX: paragraphs and table rows, in the order they appear in the document.
- PDF with a text layer: tables are read row by row (a cell that wraps over two
  lines stays in one piece); all other text is read line by line.
- PDF page without a text layer: straightened, table borders removed, then OCR.

In a table row, cells are joined with " | ".
"""

import json

import hashlib
import statistics
from pathlib import Path

import numpy as np
import pdfplumber
import pytesseract
from docx import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph
from pdf2image import convert_from_path
from PIL import Image
from pytesseract import Output

from .config import (
    DOCUMENTS_DIR,
    MIN_CHARS_FOR_TEXT_PAGE,
    OCR_DPI,
    OCR_LOW_CONFIDENCE,
    OCR_MAX_SKEW_DEGREES,
    POPPLER_PATH,
    SUPPORTED_EXTENSIONS,
    TESSERACT_CMD,
    TEXT_CACHE_DIR,
)

CELL_SEPARATOR = " | "

# Configure Tesseract if its executable is not on PATH.
if TESSERACT_CMD:
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD


# ---------------------------------------------------------------------------
# Public functions
# ---------------------------------------------------------------------------
def list_documents(folder: str | Path = DOCUMENTS_DIR) -> list[Path]:
    """All order forms in the input folder.

    Top level only: subfolders such as documents/docx/ hold editable sources,
    not pipeline input.
    """
    return sorted(
        path for path in Path(folder).iterdir()
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def read_document(file_path: str | Path, use_cache: bool = True) -> dict:
    """
    Read a DOCX or PDF document.

    The result is cached in cache/text/<sha256>.json. OCR output differs between
    Tesseract versions, so the cache makes every machine (and every re-run) see
    exactly the same numbered lines, which the cached LLM answers refer to.
    Use use_cache=False to force a fresh read.

    Returns:
        {
          "doc_id": "DOC006",               # file name without extension
          "file_name": "DOC006.pdf",
          "file_path": "...",
          "sha256": "...",                  # exact file hash, used for duplicate uploads
          "readers": ["pdf_text"],          # readers used: docx, pdf_text, ocr
          "lines": [{"line_number": 1, "page_number": 1, "text": "...",
                     "source": "pdf_text", "ocr_confidence": None}, ...],
          "ocr_mean_confidence": None,      # mean over OCR lines (0-100), if any
          "warnings": [...],
          "from_text_cache": False,
        }
    """
    file_path = Path(file_path)

    if not file_path.exists():
        raise FileNotFoundError(
            f"Document not found: {file_path}"
        )

    extension = file_path.suffix.lower()

    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type: {extension} (expected .pdf or .docx)"
        )

    sha256 = file_sha256(file_path)
    identity = {
        "doc_id": file_path.stem,
        "file_name": file_path.name,
        "file_path": str(file_path),
        "sha256": sha256,
    }

    cache_file = TEXT_CACHE_DIR / f"{sha256}.json"
    if use_cache and cache_file.exists():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        return {**identity, **cached, "from_text_cache": True}

    warnings = []
    if extension == ".docx":
        raw_lines = read_docx(file_path)
    else:
        raw_lines, warnings = read_pdf(file_path)

    lines = _number_lines(raw_lines)

    if not lines:
        warnings.append("No text could be read from this document.")

    ocr_confidences = [
        line["ocr_confidence"] for line in lines
        if line["source"] == "ocr"
    ]

    content = {
        "readers": sorted({line["source"] for line in lines}),
        "lines": lines,
        "ocr_mean_confidence": (
            round(statistics.mean(ocr_confidences), 1) if ocr_confidences else None
        ),
        "warnings": warnings,
    }

    if use_cache:
        TEXT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(content, indent=2, ensure_ascii=False), encoding="utf-8")

    return {**identity, **content, "from_text_cache": False}


def numbered_text(document: dict) -> str:
    """The document as '[n] text' lines: what the LLM sees and what quotes refer to."""
    return "\n".join(
        f"[{line['line_number']}] {line['text']}"
        for line in document["lines"]
    )


def file_sha256(file_path: str | Path) -> str:
    """Exact hash of the file bytes. Identical uploads have identical hashes."""
    return hashlib.sha256(Path(file_path).read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------
def _clean(text) -> str:
    """Collapse runs of whitespace (including line breaks inside a cell) to single spaces."""
    return " ".join(str(text or "").split())


def _line(text: str, page_number, source: str, ocr_confidence=None) -> dict:
    return {
        "page_number": page_number,
        "text": text,
        "source": source,
        "ocr_confidence": ocr_confidence,
    }


def _number_lines(raw_lines: list[dict]) -> list[dict]:
    """Add consistent line numbers (1, 2, 3, ...) across the whole document."""
    return [
        {"line_number": number, **item}
        for number, item in enumerate(raw_lines, start=1)
    ]


# ---------------------------------------------------------------------------
# DOCX
# ---------------------------------------------------------------------------
def read_docx(file_path: Path) -> list[dict]:
    """Extract paragraphs and table rows from a DOCX file, in document order.

    python-docx's document.paragraphs and document.tables are separate lists, so
    reading them one after the other loses the order. Walking the document body
    keeps headings next to the tables they introduce.
    """
    document = Document(str(file_path))
    raw_lines = []

    def add(text):
        text = _clean(text)
        if text:
            raw_lines.append(_line(text, None, "docx"))

    for paragraph in document.sections[0].header.paragraphs:   # page header
        add(paragraph.text)

    for block in document.element.body.iterchildren():         # body, in order
        if block.tag == qn("w:p"):
            add(Paragraph(block, document).text)
        elif block.tag == qn("w:tbl"):
            for row in Table(block, document).rows:
                add(CELL_SEPARATOR.join(_docx_row_cells(row)))

    for paragraph in document.sections[0].footer.paragraphs:   # page footer
        add(paragraph.text)

    return raw_lines


def _docx_row_cells(row) -> list[str]:
    """Text of each cell in a row.

    A merged cell is returned once, not once for every column it spans.
    Paragraphs inside one cell are joined with ' / '.
    """
    seen, cells = set(), []

    for cell in row.cells:
        if id(cell._tc) in seen:
            continue
        seen.add(id(cell._tc))

        text = _clean(" / ".join(p.text for p in cell.paragraphs if p.text.strip()))
        if text:
            cells.append(text)

    return cells


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------
def read_pdf(file_path: Path) -> tuple[list[dict], list[str]]:
    """Extract text from each PDF page, using OCR for pages without a text layer."""
    raw_lines, warnings = [], []

    with pdfplumber.open(str(file_path)) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):

            if len(page.chars) >= MIN_CHARS_FOR_TEXT_PAGE:
                raw_lines.extend(_read_pdf_text_page(page, page_number))
                continue

            # Use OCR if the page has (almost) no extractable text.
            page_lines = read_scanned_pdf(file_path, page_number)
            raw_lines.extend(page_lines)

            confidences = [line["ocr_confidence"] for line in page_lines]
            mean = statistics.mean(confidences) if confidences else 0
            low = sum(c < OCR_LOW_CONFIDENCE for c in confidences)
            warnings.append(
                f"Page {page_number} has no text layer; read with OCR "
                f"(mean confidence {mean:.0f}, {low} low-confidence lines)."
            )

    return raw_lines, warnings


def _read_pdf_text_page(page, page_number: int) -> list[dict]:
    """Tables row by row, everything else line by line, merged top to bottom.

    Plain page.extract_text() interleaves the columns of a table, so a cell that
    wraps (e.g. a long company name) is split across lines with other columns in
    between. Reading tables separately keeps each cell whole.
    """
    items = []   # (top, left, text)

    tables = page.find_tables()
    for table in tables:
        for row, cells in zip(table.rows, table.extract()):
            text = CELL_SEPARATOR.join(_clean(c) for c in cells if _clean(c))
            if text:
                items.append((row.bbox[1], row.bbox[0], text))

    table_boxes = [table.bbox for table in tables]
    outside_tables = page.filter(lambda obj: not _inside_any(obj, table_boxes))

    for line in outside_tables.extract_text_lines():
        text = _clean(line["text"])
        if text:
            items.append((line["top"], line["x0"], text))

    items.sort(key=lambda item: (round(item[0]), item[1]))
    return [_line(text, page_number, "pdf_text") for _, _, text in items]


def _inside_any(obj, boxes) -> bool:
    """True if the centre of a PDF object (character, line, rectangle) lies inside one of the boxes."""
    if "x0" not in obj or "top" not in obj:
        return False
    cx = (obj["x0"] + obj["x1"]) / 2
    cy = (obj["top"] + obj["bottom"]) / 2
    return any(x0 <= cx <= x1 and top <= cy <= bottom for x0, top, x1, bottom in boxes)


# ---------------------------------------------------------------------------
# OCR (PDF pages without a text layer)
# ---------------------------------------------------------------------------
def read_scanned_pdf(file_path: Path, page_number: int) -> list[dict]:
    """Convert one PDF page to an image, clean it up, and extract text with OCR.

    Clean-up matters: on a tilted, boxed form Tesseract's default mode skips the
    row of typed values (e.g. the contract value). Straightening the page and
    removing the box lines fixes that.
    """
    images = convert_from_path(
        str(file_path),
        dpi=OCR_DPI,
        first_page=page_number,
        last_page=page_number,
        poppler_path=POPPLER_PATH,
    )

    if not images:
        return []

    image = images[0].convert("L")   # greyscale
    image = image.rotate(_skew_angle(image), resample=Image.BICUBIC, fillcolor=255)
    image = _remove_table_borders(image)

    return [
        _line(text, page_number, "ocr", confidence)
        for text, confidence in _ocr_page(image)
    ]


def _skew_angle(image: Image.Image) -> float:
    """Angle that makes the text rows horizontal.

    Tries rotations in 0.1 degree steps on a reduced image and keeps the one whose
    rows of dark pixels are most sharply separated (highest variance of row sums).
    """
    small = image.resize((image.width // 4, image.height // 4))
    dark = Image.fromarray(((np.asarray(small) < 128) * 255).astype(np.uint8))

    best_angle, best_score = 0.0, -1.0
    step = 0.1
    for angle in np.arange(-OCR_MAX_SKEW_DEGREES, OCR_MAX_SKEW_DEGREES + step / 2, step):
        rows = (np.asarray(dark.rotate(angle, resample=Image.NEAREST)) > 0).sum(axis=1)
        score = float(np.var(rows))
        if score > best_score:
            best_angle, best_score = float(angle), score

    return round(best_angle, 1)


def _remove_table_borders(image: Image.Image) -> Image.Image:
    """Paint long horizontal and vertical dark lines (form boxes, table borders) white."""
    pixels = np.asarray(image).copy()
    dark = pixels < 140
    height, width = pixels.shape

    horizontal = _long_runs(dark, min_length=int(width * 0.15))
    vertical = _long_runs(dark.T, min_length=int(height * 0.03)).T
    pixels[horizontal | vertical] = 255

    return Image.fromarray(pixels)


def _long_runs(mask: np.ndarray, min_length: int) -> np.ndarray:
    """Mark every run of True values along each row that is at least min_length long."""
    out = np.zeros_like(mask)
    for i, row in enumerate(mask):
        edges = np.flatnonzero(np.diff(np.concatenate(([0], row.astype(np.int8), [0]))))
        for start, end in zip(edges[::2], edges[1::2]):
            if end - start >= min_length:
                out[i, start:end] = True
    return out


def _ocr_page(image: Image.Image) -> list[tuple[str, float]]:
    """OCR one page and return (line text, mean confidence) pairs.

    Uses sparse-text mode (--psm 11), which finds text anywhere on a form, then
    groups the words back into lines by vertical position, left to right.
    A large horizontal gap between words becomes ' | ' (separate fields).
    """
    data = pytesseract.image_to_data(image, config="--psm 11", output_type=Output.DICT)

    words = []
    for i, word in enumerate(data["text"]):
        word = word.strip()
        try:
            confidence = float(data["conf"][i])
        except (ValueError, TypeError):
            continue
        if not word or confidence < 0:
            continue
        words.append({
            "text": word,
            "confidence": confidence,
            "left": data["left"][i],
            "width": data["width"][i],
            "middle": data["top"][i] + data["height"][i] / 2,
            "height": data["height"][i],
        })

    if not words:
        return []

    word_height = statistics.median(word["height"] for word in words)

    # Group words whose vertical centres are close into the same line.
    rows = []
    for word in sorted(words, key=lambda w: w["middle"]):
        if rows and abs(word["middle"] - rows[-1]["middle"]) <= 0.6 * word_height:
            rows[-1]["words"].append(word)
            rows[-1]["middle"] = statistics.mean(w["middle"] for w in rows[-1]["words"])
        else:
            rows.append({"middle": word["middle"], "words": [word]})

    lines = []
    for row in rows:
        row_words = sorted(row["words"], key=lambda w: w["left"])
        text = row_words[0]["text"]
        for previous, current in zip(row_words, row_words[1:]):
            gap = current["left"] - (previous["left"] + previous["width"])
            text += (CELL_SEPARATOR if gap > 3 * word_height else " ") + current["text"]

        confidence = statistics.mean(w["confidence"] for w in row_words)
        if _clean(text):
            lines.append((_clean(text), round(confidence, 1)))

    return lines