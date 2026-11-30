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