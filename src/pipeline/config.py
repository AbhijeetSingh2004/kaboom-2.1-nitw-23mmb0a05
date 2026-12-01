"""Pipeline settings: paths, the reference date and every threshold, in one place.

The ground truth is deliberately NOT referenced here: the pipeline must never
read the answer key. Only the eval script does.
"""
import json
import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv


# Project root directory (src/pipeline/config.py -> two folders up)
PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")   # API keys and optional tool paths; .env is never committed

# Main directories
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"
CACHE_DIR = PROJECT_ROOT / "cache"

# Input documents: the pipeline reads only the top level of this folder
DOCUMENTS_DIR = DATA_DIR / "documents"
SUPPORTED_EXTENSIONS = (".pdf", ".docx")

# Configuration file
CONFIG_PATH = DATA_DIR / "config.json"


def load_config() -> dict:
    """
    Load project configuration from data/config.json.
    """

    if not CONFIG_PATH.exists():
        raise FileNotFoundError(
            f"Configuration file not found: {CONFIG_PATH}"
        )

    with open(CONFIG_PATH, "r", encoding="utf-8") as file:
        return json.load(file)


# Load configuration once when this module is imported
CONFIG = load_config()


# Fixed reference date used for date-related calculations
REFERENCE_DATE = date.fromisoformat(
    CONFIG["reference_date"]
)


# --- Reading documents -------------------------------------------------------
# A PDF page with fewer extractable characters than this has no usable text
# layer, so it is read with OCR instead.
MIN_CHARS_FOR_TEXT_PAGE = 25

OCR_DPI = 300                 # resolution a scanned page is rendered at before OCR
OCR_MAX_SKEW_DEGREES = 3.0    # how far a scan may be tilted and still be straightened
OCR_LOW_CONFIDENCE = 60       # OCR lines below this confidence (0-100) count as unreliable

# Optional tool locations, only needed if the tools are not on PATH (e.g. Windows).
# Set them in .env, never in code.
TESSERACT_CMD = os.getenv("TESSERACT_CMD") or None
POPPLER_PATH = os.getenv("POPPLER_PATH") or None
MAX_QUOTE_LINES = 4           # a quote spanning more lines than this is too vague to count as evidence


# Text that was read, cached by file hash. OCR output differs between Tesseract
# versions, so the cache makes every machine see exactly the same lines.
TEXT_CACHE_DIR = CACHE_DIR / "text"


# --- LLM extraction ----------------------------------------------------------
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY") or None   # set in .env, never in code
GEMINI_MODEL = os.getenv("GEMINI_MODEL") or None       # exact model name, set in .env
LLM_TEMPERATURE = 0           # always the same answer for the same input
LLM_MAX_RETRIES = 3           # retries on rate limits / temporary errors (free tier)

# Bump this whenever the prompt or schema changes: it is part of the cache key,
# so old answers are not reused for a new prompt.
PROMPT_VERSION = "extraction-v1"
EXTRACTION_CACHE_DIR = CACHE_DIR / "extractions"


# --- Account matching --------------------------------------------------------
# Legal suffixes dropped from the END of company names before comparing them.
LEGAL_SUFFIXES = {
    "inc", "incorporated", "llc", "ltd", "limited", "gmbh", "ag", "as", "sa",
    "plc", "corp", "corporation", "co", "company", "pty", "bv", "nv",
}
FUZZY_MATCH_MIN_SCORE = 85    # name similarity (0-100) needed to match on the name alone...
FUZZY_MIN_MARGIN = 10         # ...and it must be this far ahead of the next account
FUZZY_REVIEW_MIN_SCORE = 60   # below this, an account is not even a candidate


# --- CRM checks ----------------------------------------------------------------
CRM_VALUE_TOLERANCE = 0.01    # contract total may differ from the opportunity by up to 1% (rounding)

# --- Decision ------------------------------------------------------------------
# Key fields: if any of these is flagged or missing, a linked document becomes
# 'link_with_flags' (a human checks those fields). Extra fields such as emails or
# the printed end date are used as evidence but do not change the action.
ACTION_FIELDS = (
    "customer_name", "provider_name", "contract_value", "currency", "start_date",
    "term_months", "renewal", "notice_period_days", "payment_terms",
)