"""Создание, изменение и удаление тестов и вопросов."""
from database.db import Database
from database.models import (EXTENDED, MULTIPLE, OPTION_LETTERS, QUESTION_TYPES, SHORT, SINGLE,
                             AnswerOption, Question, Test)


class ValidationError(ValueError):
    """Пользователь заполнил форму неправильно."""


def validate_question(q: Question) -> None:
    """Проверяет вопрос перед сохранением: без ключа проверка работ невозможна."""
    if q.type not in QUESTION_TYPES:
        raise ValidationError("Неизвестный тип вопроса.")
    if not q.text.strip():
        raise ValidationError("Введите текст вопроса.")
    if not 0 < q.points <= 100:
        raise ValidationError("Балл должен быть больше 0 и не больше 100.")
    if q.type in (SINGLE, MULTIPLE):
        if not 2 <= len(q.options) <= len(OPTION_LETTERS):
            raise ValidationError(f"Нужно от 2 до {len(OPTION_LETTERS)} вариантов ответа.")
        if any(not o.text.strip() for o in q.options):
            raise ValidationError("Заполните текст каждого варианта ответа.")
        correct = sum(o.is_correct for o in q.options)
        if q.type == SINGLE and correct != 1:
            raise ValidationError("Отметьте ровно один правильный вариант.")
        if q.type == MULTIPLE and correct < 1:
            raise ValidationError("Отметьте хотя бы один правильный вариант.")
    elif not q.reference_answer.strip():
        raise ValidationError("Укажите эталонный ответ: без него ответ не с чем сравнивать.")
    if q.type == EXTENDED:
        from modules.answer_checker import parse_criteria
        parse_criteria(q)           # выбросит ValidationError, если вес записан неверно


class TestManager:
    __test__ = False

    def __init__(self, db: Database):
        self.db = db

    # ---------- тесты ----------
    def list_tests(self) -> list[Test]:
        rows = self.db.query("""
            SELECT t.*,
                   (SELECT COUNT(*) FROM questions q WHERE q.test_id = t.id) AS question_count,
                   (SELECT COALESCE(SUM(points), 0) FROM questions q WHERE q.test_id = t.id) AS max_score,
                   (SELECT COUNT(*) FROM student_submissions s WHERE s.test_id = t.id) AS works_count
            FROM tests t ORDER BY t.updated_at DESC, t.id DESC""")
        return [Test(**dict(r)) for r in rows]

    def get_test(self, test_id: int) -> Test:
        row = self.db.query_one("SELECT * FROM tests WHERE id = ?", (test_id,))
        if row is None:
            raise ValidationError("Тест не найден: возможно, он был удалён.")
        test = Test(**dict(row))
        test.questions = self.get_questions(test_id)
        test.question_count = len(test.questions)
        test.max_score = sum(q.points for q in test.questions)
        return test

    def save_test(self, title: str, subject: str = "", description: str = "",
                  test_id: int | None = None) -> int:
        title = title.strip()
        if not title:
            raise ValidationError("Введите название теста.")
        if test_id is None:
            return self.db.execute(
                "INSERT INTO tests(title, subject, description) VALUES (?, ?, ?)",
                (title, subject.strip(), description.strip()))
        self.db.execute(
            "UPDATE tests SET title = ?, subject = ?, description = ?, "
            "updated_at = datetime('now', 'localtime') WHERE id = ?",
            (title, subject.strip(), description.strip(), test_id))
        return test_id

    def import_test(self, test: Test) -> int:
        """Сохраняет готовый тест с вопросами одной транзакцией: либо весь, либо ничего."""
        if not test.title.strip():
            raise ValidationError("Введите название теста.")
        if not test.questions:
            raise ValidationError("В тесте нет вопросов.")
        for q in test.questions:
            validate_question(q)
        with self.db.connect() as conn:
            test_id = conn.execute("INSERT INTO tests(title, subject, description) VALUES (?, ?, ?)",
                                   (test.title.strip(), test.subject.strip(), test.description.strip())).lastrowid
            for q in test.questions:
                self._write_question(conn, test_id, q)
        return test_id

    def delete_test(self, test_id: int) -> None:
        """Вопросы удалятся каскадно, проверенные работы останутся в истории."""
        self.db.execute("DELETE FROM tests WHERE id = ?", (test_id,))

    # ---------- вопросы ----------
    def get_questions(self, test_id: int) -> list[Question]:
        with self.db.connect() as conn:
            questions = [Question(**dict(r)) for r in conn.execute(
                "SELECT * FROM questions WHERE test_id = ? ORDER BY position, id", (test_id,))]
            for q in questions:
                q.options = [AnswerOption(r["text"], bool(r["is_correct"]), r["id"])
                             for r in conn.execute("SELECT * FROM answer_options "
                                                   "WHERE question_id = ? ORDER BY position", (q.id,))]
        return questions

    def save_question(self, test_id: int, q: Question) -> int:
        """Добавляет новый вопрос или обновляет существующий (если у него есть id)."""
        validate_question(q)
        with self.db.connect() as conn:
            self._write_question(conn, test_id, q)
            self._touch(conn, test_id)
        return q.id

    @staticmethod
    def _write_question(conn, test_id: int, q: Question) -> None:
        reference = q.reference_answer.strip() if q.type in (SHORT, EXTENDED) else ""
        criteria = q.criteria.strip() if q.type == EXTENDED else ""
        if q.id is None:
            pos = conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM questions "
                               "WHERE test_id = ?", (test_id,)).fetchone()[0]
            q.id = conn.execute(
                "INSERT INTO questions(test_id, position, type, text, points, reference_answer, criteria)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (test_id, pos, q.type, q.text.strip(), q.points, reference, criteria)).lastrowid
            q.position = pos
        else:
            conn.execute("UPDATE questions SET type = ?, text = ?, points = ?, "
                         "reference_answer = ?, criteria = ? WHERE id = ?",
                         (q.type, q.text.strip(), q.points, reference, criteria, q.id))
            conn.execute("DELETE FROM answer_options WHERE question_id = ?", (q.id,))
        if q.type in (SINGLE, MULTIPLE):
            conn.executemany(
                "INSERT INTO answer_options(question_id, position, text, is_correct) VALUES (?, ?, ?, ?)",
                [(q.id, i, o.text.strip(), int(o.is_correct)) for i, o in enumerate(q.options)])

    def delete_question(self, question_id: int) -> None:
        with self.db.connect() as conn:
            row = conn.execute("SELECT test_id, position FROM questions WHERE id = ?",
                               (question_id,)).fetchone()
            if row is None:
                return
            conn.execute("DELETE FROM questions WHERE id = ?", (question_id,))
            conn.execute("UPDATE questions SET position = position - 1 "
                         "WHERE test_id = ? AND position > ?", (row["test_id"], row["position"]))
            self._touch(conn, row["test_id"])

    @staticmethod
    def _touch(conn, test_id: int) -> None:
        conn.execute("UPDATE tests SET updated_at = datetime('now', 'localtime') WHERE id = ?", (test_id,))
