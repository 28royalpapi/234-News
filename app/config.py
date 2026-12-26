from __future__ import annotations

import os
from zoneinfo import ZoneInfo

APP_NAME = "234 Newsroom"
TIMEZONE_NAME = os.getenv("TIMEZONE", "Africa/Lagos")
NEWSROOM_TZ = ZoneInfo(TIMEZONE_NAME)
_database_url = os.getenv("DATABASE_URL", "sqlite:///./234_newsroom.db")
if _database_url.startswith("postgres://"):
    _database_url = "postgresql+psycopg://" + _database_url[len("postgres://"):]
elif _database_url.startswith("postgresql://"):
    _database_url = "postgresql+psycopg://" + _database_url[len("postgresql://"):]
DATABASE_URL = _database_url
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
APP_ENV = os.getenv("APP_ENV", "development")
NEWSROOM_API_KEY = os.getenv("NEWSROOM_API_KEY", "")
ENABLE_SCHEDULER = os.getenv("ENABLE_SCHEDULER", "true").lower() == "true"
ENABLE_BROWSER_CRAWLER = os.getenv("ENABLE_BROWSER_CRAWLER", "true").lower() == "true"
CRAWL_USER_AGENT = os.getenv(
    "CRAWL_USER_AGENT",
    "234NewsResearchBot/0.1 (+https://github.com/28royalpapi/234-News)",
)
CRAWL_TIMEOUT_SECONDS = float(os.getenv("CRAWL_TIMEOUT_SECONDS", "20"))
CRAWL_MAX_ARTICLES_PER_SOURCE = int(os.getenv("CRAWL_MAX_ARTICLES_PER_SOURCE", "8"))
SCHEDULER_INTERVAL_SECONDS = int(os.getenv("SCHEDULER_INTERVAL_SECONDS", "30"))
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://ollama:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "").strip()
OLLAMA_TIMEOUT_SECONDS = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "120"))
SPEAKING_RATE_WPM = int(os.getenv("SPEAKING_RATE_WPM", "135"))

# Self-hosted LiveKit: API endpoint is HTTPS; browser media endpoint is WSS in production.
LIVEKIT_API_URL = os.getenv("LIVEKIT_API_URL", "").rstrip("/")
LIVEKIT_PUBLIC_URL = os.getenv("LIVEKIT_PUBLIC_URL", "").rstrip("/")
LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY", "")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET", "")
MEETING_PROVIDER = os.getenv("MEETING_PROVIDER", "none").strip().lower()
APP_PUBLIC_URL = os.getenv("APP_PUBLIC_URL", "").rstrip("/")

# Self-hosted presenter rendering services; leave unset until workers are installed.\nPRESENTER_TTS_URL = os.getenv("PRESENTER_TTS_URL", "").rstrip("/")\nPRESENTER_TTS_TOKEN = os.getenv("PRESENTER_TTS_TOKEN", "")\nPRESENTER_AVATAR_URL = os.getenv("PRESENTER_AVATAR_URL", "").rstrip("/")\nPRESENTER_AVATAR_TOKEN = os.getenv("PRESENTER_AVATAR_TOKEN", "")\nPRESENTER_MEDIA_DIR = os.getenv("PRESENTER_MEDIA_DIR", "/var/lib/234-newsroom/presenters")\nPRESENTER_FFMPEG_PATH = os.getenv("PRESENTER_FFMPEG_PATH", "/usr/bin/ffmpeg")\n