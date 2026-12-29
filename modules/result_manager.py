"""Сохранение проверенных работ и работа с историей."""
from dataclasses import asdict

from database.db import Database
from database.models import (BY_TEACHER, CORRECT, EXTENDED, PARTIAL, REVIEW, SHORT, WRONG,
                             CheckedAnswer, RecognizedAnswer, Test)
from modules.answer_checker import AnswerChecker, fmt
from modules.settings_manager import SettingsManager

ANSWER_FIELDS = ("question_id", "position", "question_type", "question_text", "correct_answer",
                 "recognized_text", "answer_text", "confidence", "legible", "edited", "points",
                 "max_points", "status", "method", "explanation", "needs_review")


class ResultManager:
    def __init__(self, db: Database, settings: SettingsManager):
        self.db = db
        self.settings = settings

    def _checker(self) -> AnswerChecker:
        return AnswerChecker(self.settings.all())

    # ---------- сохранение ----------
    def save(self, test: Test, student: str, group: str, answers: list[CheckedAnswer],
             image_path: str = "", ai_model: str = "", is_demo: bool = False,
             checked_at: str | None = None) -> int:
        """Сохраняет работу, ответы и итог одной транзакцией. Возвращает id работы."""
        if not student.strip():
            raise ValueError("Укажите ФИО студента.")
        if not answers:
            raise ValueError("В работе нет ответов.")
        with self.db.connect() as conn:
            sub_id = conn.execute(
                "INSERT INTO student_submissions(test_id, test_title, student_name, group_name, "
                "image_path, ai_model, is_demo, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, COALESCE(?, datetime('now', 'localtime')))",
                (test.id, test.title, student.strip(), group.strip(), image_path, ai_model,
                 int(is_demo), checked_at)).lastrowid
            marks = ", ".join("?" * (len(ANSWER_FIELDS) + 1))
            conn.executemany(
                f"INSERT INTO submission_answers(submission_id, {', '.join(ANSWER_FIELDS)}) VALUES ({marks})",
                [(sub_id, *(asdict(a)[f] for f in ANSWER_FIELDS)) for a in answers])
            self._write_result(conn, sub_id, answers, checked_at)
        return sub_id

    def _write_result(self, conn, sub_id: int, answers: list[CheckedAnswer], checked_at=None) -> None:
        s = self._checker().summarize(answers)
        conn.execute("""
            INSERT INTO results(submission_id, total, correct, partial, wrong, review,
                                score, max_score, percent, grade, checked_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, datetime('now', 'localtime')))
            ON CONFLICT(submission_id) DO UPDATE SET
                correct = excluded.correct, partial = excluded.partial, wrong = excluded.wrong,
                review = excluded.review, score = excluded.score, percent = excluded.percent,
                grade = excluded.grade""",
                     (sub_id, s.total, s.correct, s.partial, s.wrong, s.review,
                      s.score, s.max_score, s.percent, s.grade, checked_at))

    # ---------- чтение ----------
    def list_results(self, search: str = "", test_title: str = "", only_review: bool = False,
                     limit: int | None = None) -> list[dict]:
        rows = [dict(r) for r in self.db.query("""
            SELECT s.id, s.test_id, s.test_title, s.student_name, s.group_name, s.is_demo, s.ai_model,
                   s.image_path, r.total, r.correct, r.partial, r.wrong, r.review, r.score,
                   r.max_score, r.percent, r.grade, r.checked_at
            FROM results r JOIN student_submissions s ON s.id = r.submission_id
            ORDER BY r.checked_at DESC, s.id DESC""")]
        # Поиск делаем в Python: LIKE и LOWER в SQLite не понимают регистр русских букв.
        needle = search.strip().lower()
        if needle:
            rows = [r for r in rows if needle in f"{r['student_name']} {r['group_name']}".lower()]
        if test_title:
            rows = [r for r in rows if r["test_title"] == test_title]
        if only_review:
            rows = [r for r in rows if r["review"]]
        return rows[:limit] if limit else rows

    def get_result(self, submission_id: int) -> tuple[dict, list[CheckedAnswer]]:
        row = next((r for r in self.list_results() if r["id"] == submission_id), None)
        if row is None:
            raise ValueError("Работа не найдена: возможно, она была удалена.")
        with self.db.connect() as conn:
            return row, self._load_answers(conn, submission_id)

    @staticmethod
    def _load_answers(conn, submission_id: int) -> list[CheckedAnswer]:
        answers = []
        for r in conn.execute("SELECT * FROM submission_answers WHERE submission_id = ? "
                              "ORDER BY position", (submission_id,)):
            data = dict(r)
            for flag in ("legible", "edited", "needs_review"):
                data[flag] = bool(data[flag])
            answers.append(CheckedAnswer(**data))
        return answers

    # ---------- ручная проверка ----------
    def set_points(self, answer_id: int, points: float, comment: str = "") -> int:
        """Преподаватель выставляет балл сам. Итог работы пересчитывается."""
        with self.db.connect() as conn:
            row = conn.execute("SELECT submission_id, max_points FROM submission_answers WHERE id = ?",
                               (answer_id,)).fetchone()
            if row is None:
                raise ValueError("Ответ не найден.")
            if not 0 <= points <= row["max_points"]:
                raise ValueError(f"Балл должен быть от 0 до {fmt(row['max_points'])}.")
            status = CORRECT if points >= row["max_points"] else PARTIAL if points > 0 else WRONG
            text = f"Балл выставлен преподавателем: {fmt(points)} из {fmt(row['max_points'])}."
            if comment.strip():
                text += f" Комментарий: {comment.strip()}"
            conn.execute("UPDATE submission_answers SET points = ?, status = ?, method = ?, "
                         "explanation = ?, needs_review = 0 WHERE id = ?",
                         (points, status, BY_TEACHER, text, answer_id))
            self._write_result(conn, row["submission_id"],
                               self._load_answers(conn, row["submission_id"]))
        return row["submission_id"]

    def confirm_points(self, answer_id: int) -> int:
        """Преподаватель согласен с баллом: снимает отметку «проверить»."""
        with self.db.connect() as conn:
            row = conn.execute("SELECT submission_id, status FROM submission_answers WHERE id = ?",
                               (answer_id,)).fetchone()
            if row is None:
                raise ValueError("Ответ не найден.")
            if row["status"] == REVIEW:
                raise ValueError("Балл ещё не выставлен — подтверждать нечего.")
            conn.execute("UPDATE submission_answers SET needs_review = 0 WHERE id = ?", (answer_id,))
            self._write_result(conn, row["submission_id"],
                               self._load_answers(conn, row["submission_id"]))
        return row["submission_id"]

    def retry_ai(self, submission_id: int, questions: list, ai) -> int:
        """Повторно отправляет ИИ открытые ответы, которые он не смог оценить.

        Возвращает количество ответов, получивших балл.
        """
        by_id = {q.id: q for q in questions}
        with self.db.connect() as conn:
            pending = [a for a in self._load_answers(conn, submission_id)
                       if a.status == REVIEW and a.question_type in (SHORT, EXTENDED)
                       and a.answer_text and (a.legible or a.edited) and a.question_id in by_id]
        if not pending:
            return 0
        rechecked = self._checker().check_work(
            [by_id[a.question_id] for a in pending],
            [RecognizedAnswer(a.question_id, a.answer_text, a.confidence, a.legible, edited=a.edited)
             for a in pending], ai)
        with self.db.connect() as conn:
            for old, new in zip(pending, rechecked):
                conn.execute("UPDATE submission_answers SET points = ?, status = ?, method = ?, "
                             "explanation = ?, needs_review = ? WHERE id = ?",
                             (min(new.points, old.max_points), new.status, new.method,
                              new.explanation, int(new.needs_review), old.id))
            self._write_result(conn, submission_id, self._load_answers(conn, submission_id))
        return sum(a.status != REVIEW for a in rechecked)

    def delete(self, submission_id: int) -> None:
        self.db.execute("DELETE FROM student_submissions WHERE id = ?", (submission_id,))
