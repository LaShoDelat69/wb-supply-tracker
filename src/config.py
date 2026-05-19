import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "output"
DATA_DIR = ROOT / "data"

load_dotenv(ROOT / ".env")

WB_API_TOKEN = os.getenv("WB_API_TOKEN", "")
DATE_FROM = os.getenv("DATE_FROM", "2024-01-01")
STALE_DAYS_THRESHOLD = int(os.getenv("STALE_DAYS_THRESHOLD", "30"))

WB_STATS_BASE = "https://statistics-api.wildberries.ru"
