"""Статистика по проверенным работам (Pandas)."""
import pandas as pd

from database.db import Database


class Statistics:
    def __init__(self, db: Database):
        self.db = db

    def _frame(self, test_title: str = "") -> pd.DataFrame:
        rows = self.db.query("""
            SELECT s.test_title, s.student_name, r.percent, r.grade, r.checked_at
            FROM results r JOIN student_submissions s ON s.id = r.submission_id""")
        frame = pd.DataFrame([dict(r) for r in rows],
                             columns=["test_title", "student_name", "percent", "grade", "checked_at"])
        frame["checked_at"] = pd.to_datetime(frame["checked_at"])
        return frame[frame["test_title"] == test_title] if test_title else frame

    def summary(self, test_title: str = "") -> dict:
        """Главные показатели. Для пустой базы средние значения равны None."""
        frame = self._frame(test_title)
        review = self.db.query_one("SELECT COUNT(*) AS n FROM results WHERE review > 0")["n"]
        if frame.empty:
            return {"works": 0, "average": None, "average_grade": None,
                    "passed": None, "review": review}
        return {"works": len(frame),
                "average": round(float(frame["percent"].mean()), 1),
                "average_grade": round(float(frame["grade"].mean()), 2),
                "passed": round(100 * float((frame["grade"] >= 3).mean()), 1),
                "review": review}

    def dynamics(self, test_title: str = "") -> list[tuple[pd.Timestamp, float]]:
        """Средний процент за каждый день, в который проверялись работы."""
        frame = self._frame(test_title)
        if frame.empty:
            return []
        daily = frame.groupby(frame["checked_at"].dt.normalize())["percent"].mean().round(1)
        return [(day, float(value)) for day, value in daily.items()]

    def grade_distribution(self, test_title: str = "") -> dict[int, int]:
        counts = self._frame(test_title)["grade"].value_counts()
        return {grade: int(counts.get(grade, 0)) for grade in (2, 3, 4, 5)}

    def by_test(self) -> list[tuple[str, float, int]]:
        """(название теста, средний процент, количество работ), от лучшего к худшему."""
        frame = self._frame()
        if frame.empty:
            return []
        grouped = frame.groupby("test_title")["percent"].agg(["mean", "count"]).sort_values(
            "mean", ascending=False)
        return [(title, round(float(r["mean"]), 1), int(r["count"])) for title, r in grouped.iterrows()]

    def test_titles(self) -> list[str]:
        return [r["test_title"] for r in self.db.query(
            "SELECT DISTINCT test_title FROM student_submissions ORDER BY test_title")]
