"""Проверка ответов и расчёт баллов.

Вопросы с вариантами сравниваются с ключом без участия ИИ. Открытые ответы
оценивает ИИ по критериям преподавателя, но баллы всегда считает этот модуль.
"""
import re
import unicodedata

from database.models import (BY_AI, BY_KEY, CORRECT, EMPTY, EXTENDED, MULTIPLE, NOT_CHECKED,
                             OPTION_LETTERS, PARTIAL, REVIEW, SHORT, SINGLE, WRONG, CheckedAnswer,
                             Question, RecognizedAnswer, ResultSummary)
from modules.ai_service import AIError
from modules.test_manager import ValidationError

# Латинские буквы, которые выглядят как русские
LOOKALIKES = str.maketrans("ABE", "АВЕ")
VERDICT_SHARE = {"met": 1.0, "partial": 0.5, "not_met": 0.0}
VERDICT_TITLE = {"met": "выполнен", "partial": "выполнен частично", "not_met": "не выполнен"}


# ---------- вспомогательные функции ----------
def normalize(text: str) -> str:
    """Убирает различия, не влияющие на смысл: регистр, ё/е, пробелы, кавычки, точку в конце."""
    text = unicodedata.normalize("NFKC", text).lower().replace("ё", "е")
    text = re.sub(r"[«»\"'`“”„]", "", text)
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)         # 3,14 и 3.14 — одно число
    return re.sub(r"\s+", " ", text).strip(" .;,!")


def round_points(share: float, max_points: float) -> float:
    """Переводит долю (0–1) в баллы с шагом 0,5. Полный балл — только за полный ответ."""
    if share >= 1:
        return max_points
    points = int(share * max_points * 2 + 0.5) / 2
    if points >= max_points:
        points = max_points - 0.5
    return max(0.0, points)


def parse_letters(text: str, q: Question) -> set[str] | None:
    """Извлекает буквы вариантов из текста. None — запись непонятна."""
    allowed = OPTION_LETTERS[:len(q.options)]
    # Сначала — точное совпадение с текстом варианта (студент написал сам ответ).
    by_text = {OPTION_LETTERS[i] for i, o in enumerate(q.options) if normalize(o.text) == normalize(text)}
    upper = text.strip().upper().translate(LOOKALIKES)
    tokens = [t for t in re.split(r"[\s,;./)(+]+", upper) if t and t != "И"]
    if tokens and all(t in allowed for t in tokens):
        return set(tokens)
    if tokens and len(tokens) == 1 and all(ch in allowed for ch in tokens[0]):
        return set(tokens[0])                           # «АВГ» без разделителей
    if len(by_text) == 1:
        return by_text
    labelled = re.match(r"^([А-Я])\s*[).:]\s*\S", upper)     # «Б) float»
    if labelled and labelled[1] in allowed:
        rest = normalize(re.sub(r"^\s*\S\s*[).:]\s*", "", text))
        if rest == normalize(q.options[allowed.index(labelled[1])].text):
            return {labelled[1]}
    return None


def parse_criteria(q: Question) -> list[tuple[str, float]]:
    """Разбирает критерии «текст | вес». Без веса критерий весит 1."""
    result = []
    for line in q.criteria.splitlines():
        if not line.strip():
            continue
        text, sep, weight = line.rpartition("|")
        if not sep:
            text, weight = line, "1"
        try:
            value = float(weight.strip().replace(",", "."))
        except ValueError:
            value = 0.0
        if not text.strip() or not 0 < value <= 100:
            raise ValidationError(f"Критерий «{line.strip()}» записан неверно. "
                                  "Формат: текст критерия | вес, например «Назван термин | 2».")
        result.append((text.strip(), value))
    return result or [("Ответ по смыслу соответствует эталону", 1.0)]


def fmt(value: float) -> str:
    """2.0 -> «2», 1.5 -> «1,5»."""
    return f"{value:g}".replace(".", ",")


class AnswerChecker:
    def __init__(self, settings: dict[str, str]):
        self.threshold = float(settings["confidence_threshold"])
        self.partial_credit = settings["partial_credit"] == "1"
        self.grades = [(5, float(settings["grade5"])), (4, float(settings["grade4"])),
                       (3, float(settings["grade3"]))]

    # ---------- вся работа ----------
    def check_work(self, questions: list[Question], answers: list[RecognizedAnswer],
                   ai=None) -> list[CheckedAnswer]:
        """Проверяет работу. ai — объект AIService или None, если ИИ не настроен."""
        given = {a.question_id: a for a in answers}
        checked, for_ai = [], []
        for q in questions:
            answer = given.get(q.id) or RecognizedAnswer(q.id, confidence=1.0)
            item = self._blank(q, answer)
            checked.append(item)
            if not answer.text.strip() and (answer.legible or answer.edited):
                item.status, item.explanation = EMPTY, "Ответ не дан — 0 баллов."
            elif not answer.legible and not answer.edited:
                self._to_review(item, "Ответ неразборчив: нейросеть не смогла его прочитать. "
                                      "Исправьте текст или выставьте балл вручную.")
            elif q.type in (SINGLE, MULTIPLE):
                self._check_options(q, item)
            elif q.type == SHORT and self._matches_key(q, item):
                pass
            else:
                for_ai.append((q, item))
        if for_ai:
            self._check_open(for_ai, ai)
        for item in checked:
            self._flag_low_confidence(item)
        return checked

    @staticmethod
    def _blank(q: Question, a: RecognizedAnswer) -> CheckedAnswer:
        return CheckedAnswer(
            question_id=q.id, position=q.position, question_type=q.type, question_text=q.text,
            correct_answer=q.key_text(), recognized_text=a.original if a.edited else a.text,
            answer_text=a.text.strip(),
            max_points=q.points, confidence=a.confidence, legible=a.legible, edited=a.edited)

    @staticmethod
    def _to_review(item: CheckedAnswer, reason: str) -> None:
        item.points, item.status, item.method = 0.0, REVIEW, NOT_CHECKED
        item.needs_review, item.explanation = True, reason

    def _flag_low_confidence(self, item: CheckedAnswer) -> None:
        """Спорное распознавание: балл посчитан, но преподавателя просят проверить."""
        if item.status == REVIEW or item.edited or item.confidence >= self.threshold:
            return
        item.needs_review = True
        item.explanation += (f" Текст распознан неуверенно ({item.confidence:.0%}) — "
                             "сверьте его с фотографией.")

    # ---------- вопросы с вариантами: точное сравнение с ключом ----------
    def _check_options(self, q: Question, item: CheckedAnswer) -> None:
        chosen = parse_letters(item.answer_text, q)
        if chosen is None:
            self._to_review(item, f"Не удалось сопоставить запись «{item.answer_text}» "
                                  "с вариантами ответа.")
            return
        right = set(q.correct_letters)
        item.answer_text = ", ".join(sorted(chosen))
        key = ", ".join(sorted(right))
        if chosen == right:
            item.points, item.status = q.points, CORRECT
            item.explanation = f"Выбрано {item.answer_text} — совпадает с ключом."
            return
        item.status = WRONG
        if q.type == SINGLE:
            item.explanation = f"Выбрано {item.answer_text}, по ключу верно {key}."
            return
        hits, extra = len(chosen & right), len(chosen - right)
        item.explanation = (f"Верно отмечено {hits} из {len(right)}, лишних — {extra}. "
                            f"По ключу: {key}.")
        if self.partial_credit:
            item.points = round_points(max(0, hits - extra) / len(right), q.points)
            if item.points > 0:
                item.status = PARTIAL
            item.explanation += (f" Балл: ({hits} − {extra}) / {len(right)} × {fmt(q.points)}, "
                                 f"с округлением до 0,5 — {fmt(item.points)}.")

    # ---------- краткий ответ ----------
    @staticmethod
    def _matches_key(q: Question, item: CheckedAnswer) -> bool:
        if normalize(item.answer_text) not in {normalize(v) for v in q.accepted_answers}:
            return False
        item.points, item.status = q.points, CORRECT
        item.explanation = "Ответ совпадает с допустимым вариантом из ключа."
        return True

    # ---------- открытые ответы: ИИ по критериям ----------
    def _check_open(self, pairs: list[tuple[Question, CheckedAnswer]], ai) -> None:
        requests = [{
            "number": q.position, "question": q.text, "reference": item.correct_answer,
            "criteria": [text for text, _ in self._criteria(q)], "student_answer": item.answer_text,
        } for q, item in pairs]
        problem, verdicts = "", {}
        if ai is None or not ai.has_key:
            problem = "ИИ не настроен (нет API-ключа)."
        else:
            try:
                verdicts = ai.evaluate(requests)
            except AIError as exc:
                problem = f"ИИ не смог оценить ответ: {exc}"
        for q, item in pairs:
            verdict = verdicts.get(q.position)
            if verdict is None:
                reason = problem or "ИИ вернул неполную оценку."
                self._to_review(item, f"{reason} Балл не выставлен — нужна ручная проверка.")
            else:
                self._apply_verdict(q, item, verdict)

    @staticmethod
    def _criteria(q: Question) -> list[tuple[str, float]]:
        if q.type == SHORT:
            return [("Ответ по смыслу совпадает с одним из допустимых вариантов", 1.0)]
        return parse_criteria(q)

    def _apply_verdict(self, q: Question, item: CheckedAnswer, verdict: dict) -> None:
        """Переводит вердикты по критериям в баллы: доля выполненного веса × балл вопроса."""
        criteria = self._criteria(q)
        total = sum(weight for _, weight in criteria)
        earned, lines = 0.0, []
        for (text, weight), v in zip(criteria, verdict["criteria"]):
            earned += weight * VERDICT_SHARE[v["verdict"]]
            comment = f" {v['comment']}" if v["comment"] else ""
            lines.append(f"• {text} — {VERDICT_TITLE[v['verdict']]}.{comment}")
        item.method = BY_AI
        item.points = round_points(earned / total, q.points)
        item.status = (CORRECT if item.points >= q.points else
                       PARTIAL if item.points > 0 else WRONG)
        lines.append(f"Балл: {fmt(earned)} из {fmt(total)} по критериям × {fmt(q.points)}, "
                     f"с округлением до 0,5 — {fmt(item.points)}.")
        if verdict["confidence"] < self.threshold:
            item.needs_review = True
            lines.append(f"ИИ не уверен в оценке ({verdict['confidence']:.0%}) — проверьте ответ сами.")
        item.explanation = "\n".join(lines)

    # ---------- итог ----------
    def grade_for(self, percent: float) -> int:
        return next((grade for grade, limit in self.grades if percent >= limit), 2)

    def summarize(self, answers: list[CheckedAnswer]) -> ResultSummary:
        score = sum(a.points for a in answers)
        max_score = sum(a.max_points for a in answers)
        percent = round(100 * score / max_score, 1) if max_score else 0.0
        count = lambda *statuses: sum(a.status in statuses for a in answers)  # noqa: E731
        return ResultSummary(
            total=len(answers), correct=count(CORRECT), partial=count(PARTIAL),
            wrong=count(WRONG, EMPTY), review=sum(a.needs_review for a in answers),
            score=score, max_score=max_score, percent=percent, grade=self.grade_for(percent))
