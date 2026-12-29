"""Раздел «Проверка работ»: фото → распознавание ИИ → исправление → баллы."""
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk
from PIL import Image

import config
from database.models import EXTENDED, MULTIPLE, OPTION_LETTERS, QUESTION_TYPES, SINGLE, RecognizedAnswer
from modules.answer_checker import AnswerChecker
from modules.image_processor import process_image, store_copy
from ui import theme as t
from ui.widgets import (Card, Page, auto_wrap, button, clear, confirm, entry, label, option_menu, scroll_area,
                        segmented, set_enabled, set_text, show_error,
                        textbox)
from ui.worker import run_in_background


class CheckingPage(Page):
    def __init__(self, master, app):
        super().__init__(master, app, "Проверка работ",
                         "Загрузите фотографию, проверьте распознанный текст и получите результат")
        button(self.actions, "Начать заново", self.reset, "ghost", "refresh").pack()
        self.tests, self.test = {}, None
        self.image = self.image_path = None
        self.rows: list[tuple] = []         # (вопрос, исходный ответ, функция чтения поля)
        self.ai_model = ""
        self.busy = False

        self.body.columnconfigure(1, weight=1)
        self.body.rowconfigure(0, weight=1)
        left = ctk.CTkFrame(self.body, fg_color="transparent", width=370)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, t.GAP))
        left.pack_propagate(False)
        self._build_work_card(left)
        self._build_photo_card(left)
        self._build_answers_card()
        self._clear_answers()

    # ---------- построение ----------
    def _build_work_card(self, master) -> None:
        card = Card(master, "Работа")
        card.pack(fill="x")
        self.test_menu = option_menu(card, [], self._select_test)
        self.test_menu.pack(fill="x", padx=t.INNER)
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=t.INNER, pady=(8, t.INNER))
        self.student = entry(row, "ФИО студента")
        self.student.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.group = entry(row, "Группа", 86)
        self.group.pack(side="right")

    def _build_photo_card(self, master) -> None:
        card = Card(master)
        card.pack(fill="both", expand=True, pady=(t.GAP, 0))
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=t.INNER, pady=(12, 8))
        label(head, "Фотография", 14, bold=True).pack(side="left")
        self.view = segmented(head, ["После обработки", "Оригинал"], lambda _: self._draw_preview())
        self.view.set("После обработки")

        # Нижние элементы закрепляются первыми, превью занимает остаток.
        self.manual_btn = button(card, "Ввести ответы вручную", self.enter_manually, "ghost", "edit")
        self.manual_btn.pack(side="bottom", fill="x", padx=t.INNER, pady=(8, t.INNER))
        self.ai_btn = button(card, "Распознать ответы с помощью ИИ", self.recognize, "ai", height=40)
        self.ai_btn.pack(side="bottom", fill="x", padx=t.INNER)
        self.file_btn = button(card, "Выбрать фотографию", self.choose_file, "ghost", "image")
        self.file_btn.pack(side="bottom", fill="x", padx=t.INNER, pady=(0, 8))
        self.photo_note = label(card, "", 12, t.MUTED, wrap=330)
        self.photo_note.pack(side="bottom", fill="x", padx=t.INNER, pady=(6, 8))
        self.preview = ctk.CTkLabel(card, text="", fg_color=t.FIELD, corner_radius=6, text_color=t.MUTED,
                                    font=t.font(13))
        self.preview.pack(fill="both", expand=True, padx=t.INNER)
        # CTkLabel не умеет убирать картинку через image=None, поэтому нужна пустая.
        self.no_image = ctk.CTkImage(Image.new("RGBA", (1, 1)), size=(1, 1))
        self.preview.bind("<Configure>", lambda e: self._draw_preview())
        self.preview.bind("<Button-1>", lambda e: self.enlarge() if self.image else self.choose_file())

    def _build_answers_card(self) -> None:
        card = Card(self.body)
        card.grid(row=0, column=1, sticky="nsew")
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=t.INNER, pady=(14, 6))
        label(head, "Ответы студента", 14, bold=True).pack(side="left")
        self.source = label(head, "", 12, t.VIOLET_TEXT)
        self.source.pack(side="right")
        footer = ctk.CTkFrame(card, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=t.INNER, pady=(8, t.INNER))
        self.check_btn = button(footer, "Проверить работу", self.check, icon="accept", height=40)
        self.check_btn.pack(side="right")
        state = ctk.CTkFrame(footer, fg_color="transparent")
        state.pack(side="left", fill="x", expand=True, padx=(0, 16))
        self.status = auto_wrap(label(state, "", 13, t.MUTED), state, 4)
        self.status.pack(anchor="w")
        self.progress = ctk.CTkProgressBar(state, height=4, mode="indeterminate", fg_color=t.HOVER,
                                           progress_color=t.VIOLET)
        self.answers = scroll_area(card)
        self.answers.pack(fill="both", expand=True, padx=(8, 4))

    # ---------- выбор теста и фото ----------
    def on_show(self) -> None:
        tests = [x for x in self.app.tests.list_tests() if x.question_count]
        names = [x.title for x in tests]
        self.tests = {(x.title if names.count(x.title) == 1 else f"{x.title} (№ {x.id})"): x.id for x in tests}
        self.test_menu.configure(values=list(self.tests) or ["Сначала создайте тест"])
        current = next((n for n, i in self.tests.items() if self.test and i == self.test.id), None)
        if self.rows and current:
            self.test_menu.set(current)         # не сбрасываем незаконченную проверку
        elif not self.busy:
            self._select_test(current or next(iter(self.tests), ""))
        self._update_buttons()

    def _select_test(self, name: str) -> None:
        test_id = self.tests.get(name)
        if self.rows and self.test and test_id != self.test.id and not self.busy:
            if not confirm(self, "Сменить тест?", "Распознанные ответы относятся к другому тесту и "
                                                  "будут очищены.", "Сменить"):
                return self.on_show()
        self.test_menu.set(name or "Сначала создайте тест")
        self.test = self.app.tests.get_test(test_id) if test_id else None
        self._clear_answers()
        self._update_buttons()

    def choose_file(self) -> None:
        if self.busy:
            return
        folder = config.SAMPLES_DIR if config.SAMPLES_DIR.exists() else Path.home()
        path = filedialog.askopenfilename(
            parent=self, title="Фотография выполненной работы", initialdir=folder,
            filetypes=[("Изображения", "*.png *.jpg *.jpeg"), ("Все файлы", "*.*")])
        if path:
            self.load_photo(path)

    def load_photo(self, path) -> None:
        """Проверяет и обрабатывает снимок. В сеть на этом шаге ничего не уходит."""
        def done(image):
            self.image, self.image_path = image, path
            self._set_busy(False)
            self._clear_answers()
            sheet = "Лист найден и выровнен." if image.sheet_found else "Границы листа не найдены, взят весь кадр."
            self.photo_note.configure(text=" ".join([f"{Path(path).name}. {sheet}", *image.warnings]),
                                      text_color=t.AMBER if image.warnings else t.MUTED)
            self.view.pack(side="right")
            self._draw_preview()
            self._update_buttons()

        self._set_busy(True, "Обрабатываю изображение…")
        run_in_background(self, lambda progress: process_image(path), done, self._failed)

    def _draw_preview(self) -> None:
        if not self.image:
            self.preview.configure(image=self.no_image, text="PNG, JPG или JPEG до 15 МБ\nНажмите, чтобы выбрать")
            return
        source = self.image.original if self.view.get() == "Оригинал" else self.image.processed
        scale = self.preview._get_widget_scaling()
        room_w, room_h = self.preview.winfo_width() / scale - 12, self.preview.winfo_height() / scale - 12
        if room_w < 40 or room_h < 40:
            return
        ratio = min(room_w / source.width, room_h / source.height)
        size = (max(1, int(source.width * ratio)), max(1, int(source.height * ratio)))
        self.preview.configure(text="", image=ctk.CTkImage(source, size=size))

    def enlarge(self) -> None:
        PhotoWindow(self, self.image.original if self.view.get() == "Оригинал" else self.image.processed)

    # ---------- распознавание ----------
    def recognize(self) -> None:
        if not self._ready(need_photo=True):
            return
        ai, test, jpeg = self.app.ai(), self.test, self.image.jpeg
        if not ai.has_key:
            return show_error(self, "API-ключ не задан, поэтому распознать фотографию нельзя. Добавьте "
                                    "бесплатный ключ в разделе «Настройки» или введите ответы вручную.",
                              "ИИ не настроен")

        def work(progress):
            progress(f"Отправляю фотографию: {ai.title}. Обычно это занимает до минуты…")
            return ai.recognize(jpeg, test.questions)

        def done(answers):
            self._set_busy(False)
            self.ai_model = ai.title
            self.source.configure(text=f"Распознано: {ai.title}", text_color=t.VIOLET_TEXT)
            self._fill_answers(answers)
            doubtful = sum(self._is_doubtful(a) for a in answers)
            self._say(f"Готово. Сомнительных ответов: {doubtful}. Сверьте их с фотографией."
                      if doubtful else "Готово. Сверьте ответы и нажмите «Проверить работу».",
                      t.AMBER if doubtful else t.GREEN)

        self._set_busy(True, "Подготавливаю запрос…")
        run_in_background(self, work, done, self._failed, self._say)

    def enter_manually(self) -> None:
        if not self._ready():
            return
        if self.ai_model and not confirm(self, "Очистить распознанные ответы?",
                                         "Ответы, которые прочитал ИИ, будут стёрты.", "Очистить"):
            return
        self.ai_model = ""
        self.source.configure(text="Ручной ввод", text_color=t.MUTED)
        self._fill_answers([RecognizedAnswer(q.id, "", 1.0, edited=True) for q in self.test.questions])
        self._say("Впишите ответы студента и нажмите «Проверить работу».")

    def _is_doubtful(self, a: RecognizedAnswer) -> bool:
        return not a.legible or a.confidence < float(self.app.settings.get("confidence_threshold"))

    def _fill_answers(self, answers: list[RecognizedAnswer]) -> None:
        clear(self.answers)
        by_id = {a.question_id: a for a in answers}
        self.rows = [self._answer_row(q, by_id[q.id]) for q in self.test.questions]
        self._update_buttons()

    def _answer_row(self, q, a: RecognizedAnswer) -> tuple:
        doubtful = self._is_doubtful(a)
        box = ctk.CTkFrame(self.answers, fg_color=t.FIELD, corner_radius=t.RADIUS, border_width=1,
                           border_color=t.AMBER if doubtful else t.FIELD)
        box.pack(fill="x", pady=(0, 8), padx=(0, 6))
        inner = ctk.CTkFrame(box, fg_color="transparent")
        inner.pack(fill="x", padx=14, pady=10)
        auto_wrap(label(inner, f"{q.position}. {q.text}", 13, bold=True), inner, 6).pack(anchor="w")
        hint = QUESTION_TYPES[q.type]
        if q.options:
            hint = "    ".join(f"{OPTION_LETTERS[i]}) {o.text}" for i, o in enumerate(q.options))
        auto_wrap(label(inner, hint, 12, t.MUTED), inner, 6).pack(anchor="w")
        if q.type == EXTENDED:
            field = textbox(inner, 62)
            field.insert("1.0", a.text)
            read = lambda: field.get("1.0", "end").strip()      # noqa: E731
        else:
            tips = {SINGLE: "Буква, например Б", MULTIPLE: "Буквы через запятую, например А, В"}
            field = entry(inner, tips.get(q.type, "Ответ студента"))
            if a.text:
                field.insert(0, a.text)
            read = lambda: field.get().strip()                  # noqa: E731
        field.pack(fill="x", pady=(6, 0))
        if not a.edited:
            text, color = f"Уверенность распознавания: {a.confidence:.0%}", t.MUTED
            if not a.legible:
                text, color = "Неразборчиво — впишите ответ или оставьте на ручную проверку", t.RED
            elif doubtful:
                text, color = f"{text} — сверьте с фотографией", t.AMBER
            if a.note:
                text += f". {a.note}"
            auto_wrap(label(inner, text, 12, color), inner, 6).pack(anchor="w", pady=(4, 0))
        return q, a, read

    def _collect(self) -> list[RecognizedAnswer]:
        """Собирает ответы из полей и отмечает те, что исправил преподаватель."""
        result = []
        for q, a, read in self.rows:
            text = read()
            changed = text != a.text.strip()
            result.append(RecognizedAnswer(
                q.id, text, a.confidence, a.legible, a.note, edited=a.edited or changed,
                original="" if a.edited else a.text))
        return result

    # ---------- проверка ----------
    def check(self) -> None:
        if not self._ready():
            return
        student = self.student.get().strip()
        if not student:
            self.student.focus_set()
            return self._say("Укажите ФИО студента.", t.RED)
        answers = self._collect()
        if not any(a.text for a in answers) and all(a.legible for a in answers):
            return self._say("Все ответы пустые — проверять нечего.", t.RED)
        test, group, path, model = self.test, self.group.get(), self.image_path, self.ai_model
        ai, checker = self.app.ai(), AnswerChecker(self.app.settings.all())

        def work(progress):
            progress("Сравниваю ответы с ключом и критериями…")
            checked = checker.check_work(test.questions, answers, ai)
            progress("Сохраняю результат…")
            photo = store_copy(path) if path else ""
            return self.app.results.save(test, student, group, checked, photo, model)

        def done(submission_id):
            self._set_busy(False)
            self.reset()
            self.app.show("results", open_id=submission_id)

        self._set_busy(True, "Проверяю…")
        run_in_background(self, work, done, self._failed, self._say)

    # ---------- состояние ----------
    def _ready(self, need_photo: bool = False) -> bool:
        if self.busy:
            return False
        if self.test is None:
            self._say("Сначала создайте тест с вопросами в разделе «Тесты».", t.RED)
            return False
        if need_photo and not self.image:
            self._say("Сначала выберите фотографию.", t.RED)
            return False
        return True

    def _failed(self, exc) -> None:
        self._set_busy(False)
        self._say(str(exc), t.RED)

    def _say(self, text: str, color=t.MUTED) -> None:
        self.status.configure(text=text, text_color=color)

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self.busy = busy
        if busy:
            self._say(text)
            self.progress.pack(fill="x", pady=(6, 0))
            self.progress.start()
        else:
            self.progress.stop()
            self.progress.pack_forget()
        self._update_buttons()

    def _update_buttons(self) -> None:
        free = not self.busy and self.test is not None
        for widget, enabled in ((self.ai_btn, free and self.image is not None), (self.manual_btn, free),
                                (self.file_btn, not self.busy), (self.check_btn, free and bool(self.rows)),
                                (self.test_menu, not self.busy and bool(self.tests))):
            set_enabled(widget, enabled)

    def _clear_answers(self) -> None:
        clear(self.answers)
        self.rows, self.ai_model = [], ""
        self.source.configure(text="")
        text = ("Нажмите «Распознать ответы с помощью ИИ». Только после этого фотография будет "
                "отправлена на сервер нейросети." if self.image else
                "Выберите тест и загрузите фотографию работы. Здесь появятся ответы студента, "
                "которые можно исправить до проверки.")
        box = ctk.CTkFrame(self.answers, fg_color="transparent")
        box.pack(fill="x", padx=10, pady=6)
        auto_wrap(label(box, text, 13, t.MUTED), box, 6).pack(anchor="w")
        self._say("")

    def reset(self) -> None:
        if self.busy:
            return
        self.image = self.image_path = None
        set_text(self.student, "")
        self.view.pack_forget()
        self.photo_note.configure(text="")
        self._draw_preview()
        self._clear_answers()
        self._update_buttons()


class PhotoWindow(ctk.CTkToplevel):
    """Просмотр фотографии в отдельном окне: колесо — прокрутка, + и − — масштаб."""

    def __init__(self, master, image):
        super().__init__(master, fg_color=t.BG)
        self.title("Фотография работы")
        scale = self._get_window_scaling()
        height = min(820, int(self.winfo_screenheight() / scale) - 120)
        self.geometry(f"760x{height}")
        self.image, self.zoom = image, 700 / image.width
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=12, pady=8)
        button(bar, "Крупнее", lambda: self._scale(1.25), "ghost").pack(side="left")
        button(bar, "Мельче", lambda: self._scale(0.8), "ghost").pack(side="left", padx=8)
        self.area = scroll_area(self)
        self.area.pack(fill="both", expand=True)
        self.picture = ctk.CTkLabel(self.area, text="")
        self.picture.pack()
        self._scale(1)
        self.bind("<Escape>", lambda e: self.destroy())
        self.after(150, lambda: (self.lift(), self.focus_force()))

    def _scale(self, factor: float) -> None:
        self.zoom = min(2.0, max(0.15, self.zoom * factor))
        size = (int(self.image.width * self.zoom), int(self.image.height * self.zoom))
        self.picture.configure(image=ctk.CTkImage(self.image, size=size))
