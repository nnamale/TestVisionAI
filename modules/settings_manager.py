"""Настройки: обычные хранятся в таблице settings, API-ключи — только в файле .env."""
import os

from dotenv import dotenv_values, set_key

import config
from database.db import Database


class SettingsManager:
    def __init__(self, db: Database):
        self.db = db

    def all(self) -> dict[str, str]:
        values = dict(config.DEFAULT_SETTINGS)
        values.update({r["key"]: r["value"] for r in self.db.query("SELECT key, value FROM settings")})
        return values

    def get(self, key: str) -> str:
        return self.all().get(key, "")

    def save(self, **values) -> None:
        with self.db.connect() as conn:
            conn.executemany("INSERT INTO settings(key, value) VALUES (?, ?) "
                             "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                             [(k, str(v)) for k, v in values.items()])

    def save_grades(self, grade5: float, grade4: float, grade3: float) -> None:
        if not 100 >= grade5 > grade4 > grade3 > 0:
            raise ValueError("Пороги оценок должны убывать: «5» больше «4», «4» больше «3», "
                             "все в пределах от 1 до 100.")
        self.save(grade5=grade5, grade4=grade4, grade3=grade3)

    # ---------- API-ключи ----------
    @staticmethod
    def get_api_key(provider: str) -> str:
        """Ключ из .env, а если там пусто — из переменных окружения Windows."""
        name = config.PROVIDERS[provider]["env"]
        from_file = dotenv_values(config.ENV_PATH).get(name) if config.ENV_PATH.exists() else ""
        return (from_file or os.environ.get(name, "")).strip()

    @staticmethod
    def save_api_key(provider: str, key: str) -> None:
        config.ENV_PATH.touch(exist_ok=True)
        set_key(str(config.ENV_PATH), config.PROVIDERS[provider]["env"], key.strip())
