"""
Configuration settings for the Learning Quiz Platform.
"""

import os


class Config:
    """Base configuration class."""

    # Flask Core Settings
    SECRET_KEY = (
        os.environ.get("SECRET_KEY") or "ican-learning-quiz-platform-secret-key-2024"
    )

    # Database Settings
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL") or "sqlite:///database.db"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,  # Enable connection health checks
        "pool_recycle": 300,  # Recycle connections after 5 minutes
    }

    # CSRF Protection
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600  # 1 hour CSRF token validity

    # Security Settings
    SESSION_COOKIE_SECURE = os.environ.get("FLASK_ENV") == "production"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # File Upload Limits
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB max

    # Ollama API Configuration
    OLLAMA_API_URL = (
        os.environ.get("OLLAMA_API_URL") or "http://localhost:11434/api/generate"
    )
    OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL") or "qwen2.5:14b"
    OLLAMA_TIMEOUT = int(os.environ.get("OLLAMA_TIMEOUT", 180))

    # Notion API Configuration
    NOTION_API_KEY = os.environ.get("NOTION_API_KEY") or ""
    NOTION_TEACHERS_DB_ID = (
        os.environ.get("NOTION_TEACHERS_DB_ID") or "1abd37d6663080ae9307ddbee22c48b1"
    )
    NOTION_STUDENTS_DB_ID = (
        os.environ.get("NOTION_STUDENTS_DB_ID") or "1abd37d666308071bfe1e37d1d155035"
    )

    # Rate Limiting Settings
    RATE_LIMIT_ENABLED = os.environ.get("RATE_LIMIT_ENABLED", "true").lower() == "true"
    RATE_LIMITS = {
        "api": {"max_requests": 60, "window_seconds": 60},
        "login": {"max_requests": 5, "window_seconds": 60},
        "quiz_submit": {"max_requests": 30, "window_seconds": 60},
        "hint": {"max_requests": 20, "window_seconds": 60},
        "ai_generate": {"max_requests": 5, "window_seconds": 60},
        "image_generate": {"max_requests": 10, "window_seconds": 60},
    }

    # Pagination Settings
    DEFAULT_PAGE_SIZE = 20
    MAX_PAGE_SIZE = 100

    # Quiz Settings
    MAX_QUESTIONS_PER_QUIZ = 100
    MAX_HINTS_PER_QUESTION = 5
    ABANDONED_ATTEMPT_HOURS = 24  # Hours before marking attempt as abandoned

    # Feature Flags
    ENABLE_AI_GENERATION = (
        os.environ.get("ENABLE_AI_GENERATION", "true").lower() == "true"
    )
    ENABLE_IMAGE_GENERATION = (
        os.environ.get("ENABLE_IMAGE_GENERATION", "true").lower() == "true"
    )
    ENABLE_BEHAVIOR_TRACKING = (
        os.environ.get("ENABLE_BEHAVIOR_TRACKING", "true").lower() == "true"
    )
    ENABLE_CLASSROOM_INTEGRATION = (
        os.environ.get("ENABLE_CLASSROOM_INTEGRATION", "true").lower() == "true"
    )

    # Classroom Monitoring Integration
    CLASSROOM_MONITORING_URL = os.environ.get(
        "CLASSROOM_MONITORING_URL", "https://localhost:5001"
    )
    CLASSROOM_API_TIMEOUT = int(os.environ.get("CLASSROOM_API_TIMEOUT", 10))

    # Logging Settings
    LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
    LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"


class DevelopmentConfig(Config):
    """Development configuration."""

    DEBUG = True
    TESTING = False
    RATE_LIMIT_ENABLED = False  # Disable rate limiting in development


class TestingConfig(Config):
    """Testing configuration."""

    TESTING = True
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False
    RATE_LIMIT_ENABLED = False
    SERVER_NAME = "localhost"


class ProductionConfig(Config):
    """Production configuration."""

    DEBUG = False
    TESTING = False
    SESSION_COOKIE_SECURE = True

    # Cloudflare Tunnel Configuration
    PREFERRED_URL_SCHEME = "https"
    FORCE_HTTPS = True
    SERVER_NAME = os.environ.get("SERVER_NAME")  # e.g., 'ican-lqp.com'

    # Security Headers for Cloudflare
    SECURITY_HEADERS = {
        "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "X-XSS-Protection": "1; mode=block",
        "Referrer-Policy": "strict-origin-when-cross-origin",
    }

    # Stricter rate limits in production
    RATE_LIMITS = {
        "api": {"max_requests": 30, "window_seconds": 60},
        "login": {"max_requests": 3, "window_seconds": 60},
        "quiz_submit": {"max_requests": 20, "window_seconds": 60},
        "hint": {"max_requests": 15, "window_seconds": 60},
        "ai_generate": {"max_requests": 3, "window_seconds": 60},
        "image_generate": {"max_requests": 5, "window_seconds": 60},
    }


# Configuration dictionary for easy access
config = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}


def get_config():
    """Get the appropriate configuration based on environment."""
    env = os.environ.get("FLASK_ENV", "development")
    return config.get(env, config["default"])
