
import os
from pathlib import Path

from dotenv import load_dotenv


# Locate the backend directory.
BASE_DIR = Path(__file__).resolve().parents[1]

# Load backend/.env.
load_dotenv(BASE_DIR / ".env")

# Gemini is optional: Ollama must work without a Gemini API key.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip() or None
