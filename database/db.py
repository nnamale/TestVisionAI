"""Подключение к SQLite. Все запросы приложения проходят через этот модуль."""
import logging
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import config

log = logging.getLogger(__name__)


class DatabaseError(Exception):
    """Ошибка базы данных с понятным пользователю текстом."""


class Database:
    """Открывает отдельное соединение на каждую операцию.

    Соединение SQLite нельзя передавать между потоками, а проверка работ идёт
    в фоновом потоке. Поэтому короткое соединение «открыл — выполнил — закрыл»
    здесь проще и надёжнее одного общего.
    """

    def __init__(self, path: Path | str | None = None):
        self.path = Path(path or config.DB_PATH)

    @contextmanager
    def connect(self):
        """Транзакция: при успехе commit, при любой ошибке rollback."""
        conn = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.path, timeout=10)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            yield conn
            conn.commit()
        except (sqlite3.Error, OSError) as exc:
            if conn is not None:
                conn.rollback()
            log.exception("Ошибка базы данных")
            raise DatabaseError(f"Ошибка базы данных: {exc}") from exc
        except BaseException:
            if conn is not None:
                conn.rollback()
            raise
        finally:
            if conn is not None:
                conn.close()

    def query(self, sql: str, params=()) -> list[sqlite3.Row]:
        with self.connect() as conn:
            return conn.execute(sql, params).fetchall()

    def query_one(self, sql: str, params=()) -> sqlite3.Row | None:
        with self.connect() as conn:
            return conn.execute(sql, params).fetchone()

    def execute(self, sql: str, params=()) -> int:
        """Выполняет INSERT/UPDATE/DELETE и возвращает id вставленной строки."""
        with self.connect() as conn:
            return conn.execute(sql, params).lastrowid
