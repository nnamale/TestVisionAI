"""Демонстрационные данные для первого запуска.

ФИО вымышлены, работы помечены признаком is_demo. Вопросы с вариантами и краткие
ответы проверяет настоящий AnswerChecker. Баллы за развёрнутые ответы заданы
здесь вручную и сохраняются как выставленные преподавателем, а не как оценка ИИ.
"""
from datetime import datetime, timedelta

from database.db import Database
from database.models import (BY_TEACHER, CORRECT, EXTENDED, MULTIPLE, PARTIAL, SHORT, SINGLE, WRONG,
                             AnswerOption, Question, RecognizedAnswer)


def _choice(kind, text, points, options, correct):
    return Question(kind, text, points,
                    [AnswerOption(o, i in correct) for i, o in enumerate(options)])


def python_test() -> list[Question]:
    return [
        _choice(SINGLE, "Какой тип данных вернёт выражение 7 / 2 в Python 3?", 1,
                ["int", "float", "str", "bool"], {1}),
        _choice(SINGLE, "Какой оператор досрочно завершает цикл?", 1,
                ["continue", "pass", "break", "return"], {2}),
        _choice(SINGLE, "Что вернёт функция, в которой нет оператора return?", 1,
                ["0", "None", "False", "Пустую строку"], {1}),
        _choice(MULTIPLE, "Какие типы данных являются изменяемыми?", 2,
                ["list", "tuple", "dict", "str"], {0, 2}),
        Question(SHORT, "Каким ключевым словом объявляется функция?", 1, reference_answer="def"),
        Question(SHORT, "Чему равна сумма sum(range(1, 11))?", 1, reference_answer="55"),
        Question(EXTENDED, "Чем список (list) отличается от кортежа (tuple)?", 3,
                 reference_answer="Список изменяемый: его элементы можно добавлять, удалять и заменять. "
                                  "Кортеж неизменяемый: после создания его содержимое изменить нельзя.",
                 criteria="Указано, что список можно изменять | 1\n"
                          "Указано, что кортеж изменить нельзя | 1\n"
                          "Приведён пример операции или применения | 1"),
        Question(EXTENDED, "Для чего в программе нужен блок try / except?", 3,
                 reference_answer="Блок нужен для обработки исключений: если в try возникает ошибка, "
                                  "управление переходит в except, и программа не завершается аварийно.",
                 criteria="Названа обработка ошибок (исключений) | 2\n"
                          "Объяснено, что программа продолжает работу | 1"),
    ]


def sql_test() -> list[Question]:
    return [
        _choice(SINGLE, "Какая команда SQL выбирает данные из таблицы?", 1,
                ["INSERT", "SELECT", "UPDATE", "DROP"], {1}),
        _choice(SINGLE, "Что однозначно определяет запись в таблице?", 1,
                ["Внешний ключ", "Индекс", "Первичный ключ", "Триггер"], {2}),
        _choice(MULTIPLE, "Какие функции SQL являются агрегатными?", 2,
                ["COUNT", "LENGTH", "AVG", "UPPER"], {0, 2}),
        Question(SHORT, "Какое ключевое слово задаёт сортировку результата?", 1,
                 reference_answer="ORDER BY"),
        Question(EXTENDED, "Для чего нужен внешний ключ?", 3,
                 reference_answer="Внешний ключ связывает две таблицы: он ссылается на первичный ключ другой "
                                  "таблицы и не даёт записать ссылку на несуществующую строку.",
                 criteria="Сказано о связи между таблицами | 2\n"
                          "Сказано о целостности данных | 1"),
    ]


# Развёрнутые ответы: код -> (текст, балл преподавателя)
LIST_TUPLE = {
    3: "Список можно менять, например добавить элемент через append, а кортеж после создания изменить нельзя.",
    2: "Список изменяемый, а кортеж неизменяемый.",
    1: "В список можно добавлять элементы.",
    0: "Это одно и то же, только скобки разные.",
}
TRY_EXCEPT = {
    3: "Чтобы ловить ошибки. Если ошибка случилась, выполняется except и программа не падает.",
    2: "Для обработки исключений.",
    1: "Чтобы программа дальше работала.",
    0: "Чтобы повторять код несколько раз.",
}
FOREIGN_KEY = {
    3: "Он связывает таблицы и не даёт сослаться на запись, которой нет.",
    2: "Чтобы связать две таблицы между собой.",
    1: "Чтобы данные не терялись.",
    0: "Чтобы закрыть таблицу паролем.",
}

# (дней назад, студент, группа, ответы на закрытые вопросы, баллы за развёрнутые)
PYTHON_WORKS = [
    (33, "Абрамова Дарья", "П-21", ["Б", "В", "Б", "А, В", "def", "55"], (3, 2)),
    (33, "Белов Артём", "П-21", ["А", "В", "А", "А", "def", "45"], (1, 0)),
    (33, "Гаврилов Илья", "П-21", ["Б", "В", "Г", "А, Б", "function", "55"], (2, 2)),
    (26, "Демидова Алина", "П-21", ["Б", "В", "Б", "А, В", "def", "55"], (3, 3)),
    (26, "Егоров Максим", "П-21", ["Б", "А", "Б", "А, В", "def", "54"], (1, 2)),
    (19, "Жукова Полина", "П-21", ["Б", "В", "Б", "А", "def", "55"], (2, 3)),
    (19, "Зайцев Кирилл", "П-21", ["А", "Г", "Б", "Б, Г", "def", ""], (0, 2)),
    (12, "Ильина Вера", "П-21", ["Б", "В", "Б", "А, В", "def", "55"], (2, 2)),
    (5, "Комаров Денис", "П-21", ["Б", "В", "Б", "А, В, Г", "def", "55"], (3, 3)),
]
SQL_WORKS = [
    (28, "Абрамова Дарья", "П-21", ["Б", "В", "А, В", "ORDER BY"], (2,)),
    (28, "Белов Артём", "П-21", ["Б", "А", "А", "SORT"], (0,)),
    (21, "Гаврилов Илья", "П-21", ["Б", "В", "А", "order by"], (2,)),
    (14, "Демидова Алина", "П-21", ["Б", "В", "А, В", "ORDER BY"], (3,)),
    (8, "Егоров Максим", "П-21", ["Б", "Б", "А, В", "ORDER BY"], (1,)),
    (3, "Жукова Полина", "П-21", ["Б", "В", "А, В", "GROUP BY"], (3,)),
]


def add_demo_data(db: Database) -> None:
    from modules.result_manager import ResultManager
    from modules.settings_manager import SettingsManager
    from modules.test_manager import TestManager

    manager, settings = TestManager(db), SettingsManager(db)
    results = ResultManager(db, settings)
    data = [
        ("Основы баз данных и SQL", "Базы данных",
         "Запросы, ключи и агрегатные функции.", sql_test(), SQL_WORKS, (FOREIGN_KEY,)),
        ("Основы программирования на Python", "Программирование",
         "Типы данных, циклы, функции, коллекции и исключения.",
         python_test(), PYTHON_WORKS, (LIST_TUPLE, TRY_EXCEPT)),
    ]
    for title, subject, description, questions, works, open_texts in data:
        test_id = manager.save_test(title, subject, description)
        for q in questions:
            manager.save_question(test_id, q)
        test = manager.get_test(test_id)
        for days, student, group, closed, open_points in works:
            _add_work(results, test, student, group, closed,
                      [(texts[p], p) for texts, p in zip(open_texts, open_points)], days)


def _add_work(results, test, student, group, closed, opened, days_ago) -> None:
    texts = closed + [text for text, _ in opened]
    answers = [RecognizedAnswer(q.id, text, 1.0) for q, text in zip(test.questions, texts)]
    checked = results._checker().check_work(test.questions, answers, ai=None)
    # Всё, что не сошлось с ключом и требует оценки человека, оценено здесь.
    points = {q.id: p for q, (_, p) in zip(test.questions[len(closed):], opened)}
    for item in checked:
        if item.needs_review:
            value = float(points.get(item.question_id, 0))
            item.points, item.method, item.needs_review = value, BY_TEACHER, False
            item.status = (CORRECT if value >= item.max_points else PARTIAL if value else WRONG)
            item.explanation = "Демонстрационные данные: балл выставлен преподавателем."
    moment = (datetime.now() - timedelta(days=days_ago)).replace(hour=11, minute=20, second=0)
    results.save(test, student, group, checked, is_demo=True,
                 checked_at=moment.strftime("%Y-%m-%d %H:%M:%S"))
