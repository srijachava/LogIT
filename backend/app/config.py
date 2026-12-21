import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://localhost:55432/incidentiq")
REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:56379/0")
DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() == "true"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
FRONTEND_ORIGINS = os.getenv("FRONTEND_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000,http://localhost:3001,http://127.0.0.1:3001").split(",")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
AI_MODEL = os.getenv("AI_MODEL", "gpt-4.1-mini")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
POSTMORTEM_MODEL = AI_MODEL
NAVIGATOR_ENABLED = os.getenv("AI_PROVIDER") == "navigator"
if NAVIGATOR_ENABLED:
    OPENAI_BASE_URL = "https://api.navigator.ai.ufl.edu/v1"
    OPENAI_API_KEY = os.getenv("NAVIGATOR_API_KEY", "")
    AI_MODEL = os.getenv("NAVIGATOR_INVESTIGATION_MODEL", "nemotron-3-super-120b-a12b")
    POSTMORTEM_MODEL = os.getenv("NAVIGATOR_REPORT_MODEL", "llama-3.3-70b-instruct")
    EMBEDDING_MODEL = os.getenv("NAVIGATOR_EMBEDDING_MODEL", "nomic-embed-text-v1.5")

AI_DAILY_CALLS = max(0,int(os.getenv("AI_DAILY_CALLS","50")))
if COOKIE_SECURE and DEMO_MODE:
    raise RuntimeError("Public deployments must disable legacy demo accounts.")

PUBLIC_WORKSPACES = os.getenv("PUBLIC_WORKSPACES") == "true"
if PUBLIC_WORKSPACES:
    if not COOKIE_SECURE or DEMO_MODE or not os.getenv("MFA_KEY") or not all(o.startswith("https://") for o in FRONTEND_ORIGINS):
        raise RuntimeError("Public workspaces require HTTPS-only origins, MFA encryption and secure cookies.")
    AI_DAILY_CALLS = 0
    OPENAI_API_KEY = ""
    NAVIGATOR_ENABLED = False
SESSION_COOKIE = "__Host-logit" if PUBLIC_WORKSPACES else "logit_session"
