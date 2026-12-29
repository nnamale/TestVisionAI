"""Общие элементы интерфейса: карточки, кнопки, таблица, диалоги."""
import tkinter as tk
from tkinter import ttk

import customtkinter as ctk

from ui import theme as t


class Card(ctk.CTkFrame):
    def __init__(self, master, title: str = "", **kw):
        super().__init__(master, fg_color=t.CARD, corner_radius=t.RADIUS, border_width=1,
                         border_color=t.BORDER, **kw)
        if title:
            label(self, title, 14, bold=True).pack(anchor="w", padx=t.INNER, pady=(14, 8))


class Page(ctk.CTkFrame):
    """Основа раздела: заголовок, пояснение и место для кнопок справа."""

    def __init__(self, master, app, title: str, subtitle: str = ""):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.header = ctk.CTkFrame(self, fg_color="transparent")
        self.header.pack(fill="x", padx=t.PAD, pady=(20, 14))
        self.actions = ctk.CTkFrame(self.header, fg_color="transparent", width=1, height=1)
        self.actions.pack(side="right")
        self.title_label = label(self.header, title, 22, bold=True)
        self.title_label.pack(anchor="w")
        self.subtitle_label = label(self.header, subtitle, 13, t.MUTED)
        self.subtitle_label.pack(anchor="w")
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=t.PAD, pady=(0, t.PAD))

    def on_show(self, **kwargs) -> None:
        """Вызывается при каждом открытии раздела."""

    def on_theme(self) -> None:
        """Вызывается при смене темы."""


class StatTile(ctk.CTkFrame):
    """Показатель: подпись, крупное значение, пояснение."""

    def __init__(self, master, caption: str):
        super().__init__(master, fg_color=t.CARD, corner_radius=t.RADIUS, border_width=1,
                         border_color=t.BORDER)
        label(self, caption, 12, t.MUTED).pack(anchor="w", padx=t.INNER, pady=(12, 0))
        self.value = label(self, "—", 26, bold=True)
        self.value.pack(anchor="w", padx=t.INNER)
        self.note = label(self, "", 12, t.MUTED)
        self.note.pack(anchor="w", padx=t.INNER, pady=(0, 12))

    def set(self, value: str, note: str = "", color=t.TEXT) -> None:
        self.value.configure(text=value, text_color=color)
        self.note.configure(text=note)


def label(master, text: str, size: int = 13, color=t.TEXT, bold: bool = False, wrap: int = 0,
          **kw) -> ctk.CTkLabel:
    kw.setdefault("height", round(size * 1.65))
    return ctk.CTkLabel(master, text=text, font=t.font(size, bold), text_color=color,
                        justify="left", anchor="w", wraplength=wrap, **kw)


def auto_wrap(lbl: ctk.CTkLabel, container, margin: int = 0) -> ctk.CTkLabel:
    """Подгоняет перенос строк под ширину контейнера."""
    def update(event):
        if not lbl.winfo_exists():
            return
        width = int(event.width / lbl._get_widget_scaling()) - margin
        if width > 60 and abs(width - (lbl.cget("wraplength") or 0)) > 4:
            lbl.configure(wraplength=width)
    container.bind("<Configure>", update, add="+")
    return lbl


def button(master, text: str, command, kind: str = "primary", icon: str = "", width: int = 0,
           height: int = 36) -> ctk.CTkButton:
    styles = {
        "primary": dict(fg_color=t.BLUE, hover_color=t.BLUE_HOVER, text_color="#FFFFFF"),
        "ai": dict(fg_color=t.VIOLET, hover_color=t.VIOLET_HOVER, text_color="#FFFFFF"),
        "danger": dict(fg_color=t.RED_BUTTON, hover_color=t.RED_HOVER, text_color="#FFFFFF"),
        "ghost": dict(fg_color="transparent", hover_color=t.HOVER, text_color=t.TEXT,
                      border_width=1, border_color=t.BORDER),
    }
    color = t.TEXT if kind == "ghost" else "#FFFFFF"
    face = t.font(13)
    width = width or face.measure(text) + (54 if icon else 32)      # одинаковые поля по бокам
    btn = ctk.CTkButton(master, text=text, command=command, height=height, width=width,
                        corner_radius=6, font=face, image=t.icon(icon, 14, color) if icon else None,
                        text_color_disabled=t.MUTED, **styles[kind])
    btn.icons = (t.icon(icon, 14, color), t.icon(icon, 14, t.MUTED)) if icon else None      # обычный и серый
    return btn


def set_enabled(btn, enabled: bool) -> None:
    """Включает или выключает кнопку. Цветная выключенная кнопка становится серой."""
    if not hasattr(btn, "active_color"):
        btn.active_color = btn.cget("fg_color")
    color = btn.active_color if enabled or btn.active_color == "transparent" else t.CONTROL
    btn.configure(state="normal" if enabled else "disabled", fg_color=color)
    if getattr(btn, "icons", None):
        btn.configure(image=btn.icons[0 if enabled else 1])


def entry(master, placeholder: str = "", width: int = 200, **kw) -> ctk.CTkEntry:
    return ctk.CTkEntry(master, placeholder_text=placeholder, width=width, height=36, corner_radius=6,
                        border_width=1, border_color=t.BORDER, fg_color=t.FIELD, text_color=t.TEXT,
                        placeholder_text_color=t.MUTED, font=t.font(13), **kw)


def set_text(field: ctk.CTkEntry, text: str) -> None:
    """Меняет текст поля. Повторный delete() в пустом поле сбивает подсказку и маску пароля CTkEntry."""
    if field.get():
        field.delete(0, "end")
    if text:
        field.insert(0, text)


# Коды клавиш Windows не зависят от раскладки: 86 — это клавиша V, она же русская М.
EDIT_KEYS = {86: "<<Paste>>", 67: "<<Copy>>", 88: "<<Cut>>", 65: "<<SelectAll>>", 90: "<<Undo>>"}


def enable_editing_shortcuts(root) -> None:
    """Включает Ctrl+V, C, X, A, Z при русской раскладке и меню по правой кнопке мыши во всех полях.

    Сам Tkinter узнаёт эти сочетания только по латинским буквам.
    """
    def on_key(event):
        alt = event.state & 0x20000
        if event.keycode in EDIT_KEYS and not alt and event.keysym.lower() not in ("v", "c", "x", "a", "z"):
            event.widget.event_generate(EDIT_KEYS[event.keycode])
            return "break"

    def on_right_click(event):
        field = event.widget
        if str(field.cget("state")) == "disabled":
            return
        field.focus_set()
        menu = tk.Menu(field, tearoff=False)
        for title, action in (("Вырезать", "<<Cut>>"), ("Копировать", "<<Copy>>"),
                              ("Вставить", "<<Paste>>"), ("Выделить всё", "<<SelectAll>>")):
            menu.add_command(label=title, command=lambda a=action: field.event_generate(a))
        menu.tk_popup(event.x_root, event.y_root)

    for kind in ("Entry", "Text"):
        root.bind_class(kind, "<Control-KeyPress>", on_key)
        root.bind_class(kind, "<Button-3>", on_right_click)


def textbox(master, height: int = 70) -> ctk.CTkTextbox:
    return ctk.CTkTextbox(master, height=height, corner_radius=6, border_width=1, border_color=t.BORDER,
                          fg_color=t.FIELD, text_color=t.TEXT, font=t.font(13), wrap="word",
                          border_spacing=5)


def option_menu(master, values: list[str], command=None, width: int = 220) -> ctk.CTkOptionMenu:
    return ctk.CTkOptionMenu(master, values=values or ["—"], command=command, width=width, height=36,
                             corner_radius=6, fg_color=t.CONTROL, button_color=t.CONTROL,
                             button_hover_color=t.BORDER, text_color=t.TEXT, font=t.font(13),
                             dropdown_font=t.font(13), dropdown_fg_color=t.CARD,
                             dropdown_text_color=t.TEXT, dropdown_hover_color=t.HOVER,
                             dynamic_resizing=False)


def segmented(master, values: list[str], command) -> ctk.CTkSegmentedButton:
    return ctk.CTkSegmentedButton(master, values=values, command=command, font=t.font(12), height=30,
                                  fg_color=t.FIELD, unselected_color=t.FIELD, selected_color=t.SELECTED,
                                  selected_hover_color=t.SELECTED_HOVER, unselected_hover_color=t.HOVER,
                                  text_color=t.TEXT, corner_radius=6)


def scroll_area(master, **kw) -> ctk.CTkScrollableFrame:
    frame = ctk.CTkScrollableFrame(master, fg_color="transparent", corner_radius=0,
                                   scrollbar_button_color=t.BORDER, scrollbar_button_hover_color=t.MUTED, **kw)
    bar = frame._scrollbar

    def on_scroll(first, last):
        """Прячет ползунок, когда всё содержимое помещается на экране."""
        bar.set(first, last)
        fits = float(last) - float(first) > 0.995
        color = bar.cget("bg_color") if fits else t.BORDER
        if bar.cget("button_color") != color:
            bar.configure(button_color=color, button_hover_color=color if fits else t.MUTED)
    frame._parent_canvas.configure(yscrollcommand=on_scroll)
    on_scroll(0, 1)                     # пустая область: ползунок не нужен
    return frame


def clear(frame) -> None:
    for child in frame.winfo_children():
        child.destroy()


class Table(ctk.CTkFrame):
    """Таблица на основе ttk.Treeview, перекрашенная под тему приложения."""

    def __init__(self, master, columns: list[tuple[str, int, str]], on_open=None, on_select=None):
        super().__init__(master, fg_color=t.CARD, corner_radius=t.RADIUS, border_width=1,
                         border_color=t.BORDER)
        self.tree = ttk.Treeview(self, columns=[c[0] for c in columns], show="headings",
                                 selectmode="browse", style="App.Treeview")
        scale = self._get_widget_scaling()
        for name, width, anchor in columns:
            self.tree.heading(name, text=name, anchor=anchor)
            self.tree.column(name, width=int(width * scale), minwidth=int(50 * scale), anchor=anchor)
        bar = ctk.CTkScrollbar(self, command=self.tree.yview, button_color=t.BORDER,
                               button_hover_color=t.MUTED)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y", padx=(0, 4), pady=8)
        self.tree.pack(fill="both", expand=True, padx=(8, 0), pady=8)
        if on_open:
            self.tree.bind("<Double-1>", lambda e: self.tree.identify_row(e.y) and on_open())
            self.tree.bind("<Return>", lambda e: self.selected() and on_open())
        if on_select:
            self.tree.bind("<<TreeviewSelect>>", lambda e: on_select())
        self.restyle()

    def restyle(self) -> None:
        scale = self._get_widget_scaling()
        style = ttk.Style(self)
        style.theme_use("clam")
        bg, head = t.pick(t.CARD), t.pick(t.MUTED)
        style.configure("App.Treeview", background=bg, fieldbackground=bg, foreground=t.pick(t.TEXT),
                        borderwidth=0, relief="flat", rowheight=int(36 * scale),
                        font=(t.FAMILY, -int(13 * scale)))
        style.layout("App.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        style.map("App.Treeview", background=[("selected", t.pick(t.HOVER))],
                  foreground=[("selected", t.pick(t.TEXT))])
        style.configure("App.Treeview.Heading", background=bg, foreground=head, relief="flat",
                        borderwidth=0, font=(t.FAMILY, -int(12 * scale)), padding=(4, int(6 * scale)))
        style.map("App.Treeview.Heading", background=[("active", bg)])
        for name in ("GREEN", "AMBER", "RED", "VIOLET_TEXT"):
            self.tree.tag_configure(name, foreground=t.pick(getattr(t, name)))

    def fill(self, rows: list[tuple[str, tuple, str]]) -> None:
        """rows: (идентификатор, значения, тег цвета)"""
        self.tree.delete(*self.tree.get_children())
        for iid, values, tag in rows:
            self.tree.insert("", "end", iid=iid, values=values, tags=(tag,) if tag else ())

    def selected(self) -> str | None:
        chosen = self.tree.selection()
        return chosen[0] if chosen else None


# ---------- диалоги ----------
class Dialog(ctk.CTkToplevel):
    """Модальное окно в стиле приложения. Результат остаётся в self.result."""

    def __init__(self, master, title: str, width: int = 460, height: int = 0):
        super().__init__(master, fg_color=t.BG)
        self.withdraw()
        self.title(title)
        self.result = None
        self._size = (width, height)
        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.pack(fill="both", expand=True, padx=22, pady=(18, 0))
        self.error = label(self, "", 13, t.RED, wrap=width - 50)
        self.error.pack(fill="x", padx=22)
        self.footer = ctk.CTkFrame(self, fg_color="transparent")
        self.footer.pack(fill="x", padx=22, pady=(8, 18))
        self.bind("<Escape>", lambda e: self.destroy())

    def add_buttons(self, ok_text: str, command, kind: str = "primary", cancel: str = "Отмена") -> None:
        button(self.footer, ok_text, command, kind).pack(side="right")
        if cancel:
            button(self.footer, cancel, self.destroy, "ghost").pack(side="right", padx=(0, 8))

    def place_window(self) -> None:
        self.update_idletasks()
        scale = self._get_window_scaling()
        parent = self.master.winfo_toplevel()
        width, height = self._size
        height = height or int(self.winfo_reqheight() / scale)
        x = parent.winfo_rootx() + (parent.winfo_width() - int(width * scale)) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - int(height * scale)) // 2
        self.geometry(f"{width}x{height}+{max(0, x)}+{max(0, y)}")
        self.resizable(False, bool(self._size[1]))
        self.transient(parent)
        self.deiconify()
        self.lift()
        self.focus_force()

    def run(self):
        """Показывает окно и ждёт закрытия."""
        self.place_window()
        self.grab_set()
        self.wait_window()
        return self.result

    def fail(self, message: str) -> None:
        self.error.configure(text=message)


def confirm(master, title: str, text: str, ok_text: str = "Удалить") -> bool:
    dialog = Dialog(master, title)
    label(dialog.content, title, 16, bold=True).pack(anchor="w")
    label(dialog.content, text, wrap=410).pack(anchor="w", pady=(6, 0))

    def accept():
        dialog.result = True
        dialog.destroy()
    dialog.add_buttons(ok_text, accept, "danger")
    return bool(dialog.run())


def show_error(master, text: str, title: str = "Не получилось") -> None:
    dialog = Dialog(master, title)
    label(dialog.content, title, 16, bold=True).pack(anchor="w")
    label(dialog.content, text, wrap=410).pack(anchor="w", pady=(6, 0))
    dialog.add_buttons("Понятно", dialog.destroy, cancel="")
    dialog.run()
