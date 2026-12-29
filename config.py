"""Общие константы приложения: пути к файлам, ограничения, список моделей ИИ."""
import os
from pathlib import Path

APP_NAME = "TestVision AI"
APP_VERSION = "1.0"
APP_THEME = "Система автоматической проверки результатов тестирования"

BASE_DIR = Path(__file__).resolve().parent
# Папку с данными можно переопределить: этим пользуются автотесты,
# чтобы не трогать рабочую базу преподавателя.
DATA_DIR = Path(os.environ.get("TESTVISION_DATA_DIR", BASE_DIR / "data"))
DB_PATH = DATA_DIR / "testvision.db"
UPLOADS_DIR = DATA_DIR / "uploads"
LOG_PATH = DATA_DIR / "testvision.log"
ENV_PATH = Path(os.environ.get("TESTVISION_ENV_FILE", BASE_DIR / ".env"))
ASSETS_DIR = BASE_DIR / "assets"
SAMPLES_DIR = BASE_DIR / "samples"

# Ограничения на загружаемые фотографии
ALLOWED_EXTENSIONS = (".png", ".jpg", ".jpeg")
MAX_FILE_SIZE = 15 * 1024 * 1024      # 15 МБ
MAX_PIXELS = 60_000_000               # защита от «бомб» с огромным разрешением
MIN_SIDE = 300                        # меньше — текст не прочитать

# Поддерживаемые сервисы ИИ. Первая модель в списке используется по умолчанию.
PROVIDERS = {
    "gemini": {
        "title": "Google Gemini",
        "env": "GEMINI_API_KEY",
        "models": ["gemini-helium", "gemini-3.8-flash", "gemini-3.5-flash-lite"],
        "key_url": "https://aistudio.google.com/api-keys",
    },
    "groq": {
        "title": "Groq",
        "env": "GROQ_API_KEY",
        "models": ["qwen/qwen3.8-27b"],
        "key_url": "https://console.groq.com/keys",
    },
}

# Настройки по умолчанию. Хранятся в таблице settings (кроме API-ключей!).
DEFAULT_SETTINGS = {
    "teacher_name": "",
    "theme": "dark",                  # dark | light | system
    "provider": "gemini",
    "model": "gemini-helium",
    "confidence_threshold": "0.7",    # ниже — ответ уходит на ручную проверку
    "partial_credit": "1",            # частичный балл за вопросы с несколькими ответами
    "grade5": "85",
    "grade4": "70",
    "grade3": "50",
}
