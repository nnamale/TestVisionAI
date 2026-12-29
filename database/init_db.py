"""Создание таблиц и первичное заполнение базы при первом запуске."""
import config
from database.db import Database

SCHEMA = """
CREATE TABLE IF NOT EXISTS tests (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT    NOT NULL CHECK (length(trim(title)) > 0),
    subject     TEXT    NOT NULL DEFAULT '',
    description TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS questions (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    test_id          INTEGER NOT NULL REFERENCES tests(id) ON DELETE CASCADE,
    position         INTEGER NOT NULL,
    type             TEXT    NOT NULL CHECK (type IN ('single','multiple','short','extended')),
    text             TEXT    NOT NULL,
    points           REAL    NOT NULL CHECK (points > 0),
    reference_answer TEXT    NOT NULL DEFAULT '',
    criteria         TEXT    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS answer_options (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    position    INTEGER NOT NULL,
    text        TEXT    NOT NULL,
    is_correct  INTEGER NOT NULL DEFAULT 0 CHECK (is_correct IN (0, 1))
);

-- Удаление теста не удаляет проверенные работы: ссылка обнуляется,
-- а название теста и тексты вопросов сохранены копией.
CREATE TABLE IF NOT EXISTS student_submissions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    test_id      INTEGER REFERENCES tests(id) ON DELETE SET NULL,
    test_title   TEXT    NOT NULL,
    student_name TEXT    NOT NULL,
    group_name   TEXT    NOT NULL DEFAULT '',
    image_path   TEXT    NOT NULL DEFAULT '',
    ai_model     TEXT    NOT NULL DEFAULT '',
    is_demo      INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1)),
    created_at   TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS submission_answers (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    submission_id   INTEGER NOT NULL REFERENCES student_submissions(id) ON DELETE CASCADE,
    question_id     INTEGER REFERENCES questions(id) ON DELETE SET NULL,
    position        INTEGER NOT NULL,
    question_type   TEXT    NOT NULL,
    question_text   TEXT    NOT NULL,
    correct_answer  TEXT    NOT NULL DEFAULT '',
    recognized_text TEXT    NOT NULL DEFAULT '',
    answer_text     TEXT    NOT NULL DEFAULT '',
    confidence      REAL    NOT NULL DEFAULT 1,
    legible         INTEGER NOT NULL DEFAULT 1,
    edited          INTEGER NOT NULL DEFAULT 0,
    points          REAL    NOT NULL DEFAULT 0,
    max_points      REAL    NOT NULL,
    status          TEXT    NOT NULL,
    method          TEXT    NOT NULL,
    explanation     TEXT    NOT NULL DEFAULT '',
    needs_review    INTEGER NOT NULL DEFAULT 0,
    CHECK (points >= 0 AND points <= max_points)
);

CREATE TABLE IF NOT EXISTS results (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    submission_id INTEGER NOT NULL UNIQUE REFERENCES student_submissions(id) ON DELETE CASCADE,
    total         INTEGER NOT NULL,
    correct       INTEGER NOT NULL,
    partial       INTEGER NOT NULL,
    wrong         INTEGER NOT NULL,
    review        INTEGER NOT NULL,
    score         REAL    NOT NULL,
    max_score     REAL    NOT NULL,
    percent       REAL    NOT NULL,
    grade         INTEGER NOT NULL CHECK (grade BETWEEN 2 AND 5),
    checked_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_questions_test   ON questions(test_id, position);
CREATE INDEX IF NOT EXISTS idx_options_question ON answer_options(question_id, position);
CREATE INDEX IF NOT EXISTS idx_answers_sub      ON submission_answers(submission_id, position);
CREATE INDEX IF NOT EXISTS idx_results_date     ON results(checked_at);
"""


def init_database(db: Database, with_demo: bool = True) -> bool:
    """Готовит базу к работе. Возвращает True, если это первый запуск.

    CREATE TABLE IF NOT EXISTS не трогает существующие таблицы, поэтому
    при повторных запусках сохранённые результаты остаются на месте.
    """
    with db.connect() as conn:
        conn.executescript(SCHEMA)
        first_run = conn.execute(
            "SELECT 1 FROM settings WHERE key = 'initialized'").fetchone() is None
        conn.executemany("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
                         config.DEFAULT_SETTINGS.items())
    if first_run:
        if with_demo:
            from database.demo_data import add_demo_data
            add_demo_data(db)
        db.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('initialized', '1')")
    return first_run
