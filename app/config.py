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
ENABLE_AGENT_WORKER_TICK = os.getenv("ENABLE_AGENT_WORKER_TICK", "false").lower() == "true"
ENABLE_AGENT_WORKER = os.getenv("ENABLE_AGENT_WORKER", "false").lower() == "true"
DB_INIT_ON_STARTUP = os.getenv("DB_INIT_ON_STARTUP", "true").lower() == "true"
PUBLIC_DATA_PROVIDER = os.getenv("PUBLIC_DATA_PROVIDER", "database").strip().lower()
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_PUBLISHABLE_KEY = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
WHATSAPP_CHANNEL_URL = os.getenv("WHATSAPP_CHANNEL_URL", "").strip()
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

# Self-hosted presenter rendering services; leave unset until workers are installed.
PRESENTER_TTS_URL = os.getenv("PRESENTER_TTS_URL", "").rstrip("/")
PRESENTER_TTS_TOKEN = os.getenv("PRESENTER_TTS_TOKEN", "")
PRESENTER_AVATAR_URL = os.getenv("PRESENTER_AVATAR_URL", "").rstrip("/")
PRESENTER_AVATAR_TOKEN = os.getenv("PRESENTER_AVATAR_TOKEN", "")
PRESENTER_MEDIA_DIR = os.getenv("PRESENTER_MEDIA_DIR", "/var/lib/234-newsroom/presenters")
PRESENTER_FFMPEG_PATH = os.getenv("PRESENTER_FFMPEG_PATH", "/usr/bin/ffmpeg")

# Public media and live broadcast configuration.
PUBLIC_MEDIA_DIR = os.getenv("PUBLIC_MEDIA_DIR", "/var/lib/234-newsroom/public-media")
PUBLIC_HLS_BASE_URL = os.getenv("PUBLIC_HLS_BASE_URL", "").rstrip("/")
PLAYOUT_SERVICE_URL = os.getenv("PLAYOUT_SERVICE_URL", "").rstrip("/")
PLAYOUT_API_TOKEN = os.getenv("PLAYOUT_API_TOKEN", "")
MEDIAMTX_PUBLISH_URL = os.getenv("MEDIAMTX_PUBLISH_URL", "rtmp://mediamtx:1935/234-news/live")
MEDIAMTX_HEALTH_URL = os.getenv("MEDIAMTX_HEALTH_URL", "http://mediamtx:9997/v3/paths/list").rstrip("/")
BROADCAST_SECRETS_KEY = os.getenv("BROADCAST_SECRETS_KEY", "")

# Google OAuth refresh token belongs to the authorised 234 News YouTube owner account.
YOUTUBE_CLIENT_ID = os.getenv("YOUTUBE_CLIENT_ID", "")
YOUTUBE_CLIENT_SECRET = os.getenv("YOUTUBE_CLIENT_SECRET", "")
YOUTUBE_REFRESH_TOKEN = os.getenv("YOUTUBE_REFRESH_TOKEN", "")
YOUTUBE_CHANNEL_ID = os.getenv("YOUTUBE_CHANNEL_ID", "")
YOUTUBE_NOTIFY_SUBSCRIBERS = os.getenv("YOUTUBE_NOTIFY_SUBSCRIBERS", "false").strip().lower() == "true"

# Shared secret between the private operations watchdog and newsroom incident API.
OPS_WATCHDOG_TOKEN = os.getenv("OPS_WATCHDOG_TOKEN", "")

# Local conversation model for the synthetic interview presenter. It is never pulled automatically.
INTERVIEW_LLM_MODEL = os.getenv("INTERVIEW_LLM_MODEL", "qwen3.5:4b")
INTERVIEW_LLM_TIMEOUT_SECONDS = int(os.getenv("INTERVIEW_LLM_TIMEOUT_SECONDS", "90"))
INTERVIEW_LLM_CONTEXT_TURNS = int(os.getenv("INTERVIEW_LLM_CONTEXT_TURNS", "12"))
