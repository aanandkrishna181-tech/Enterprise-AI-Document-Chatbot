
import os
from pathlib import Path
from dotenv import load_dotenv

# Locate the backend folder
BASE_DIR = Path(__file__).resolve().parents[1]

# Load environment variables from backend/.env
load_dotenv(BASE_DIR / ".env")

# Read the Gemini API key
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

if not GEMINI_API_KEY:
    raise RuntimeError(
        "GEMINI_API_KEY is missing. Please check your backend/.env file."
    )
