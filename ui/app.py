"""Главное окно: боковая панель и переключение разделов."""
import ctypes
import logging
from ctypes import wintypes

import customtkinter as ctk

import config
from database.db import Database
from modules.ai_service import AIService
from modules.result_manager import ResultManager
from modules.settings_manager import SettingsManager
from modules.statistics import Statistics
from modules.test_manager import TestManager
from ui import theme as t
from ui.checking_page import CheckingPage
from ui.dashboard import DashboardPage
from ui.results_page import ResultsPage
from ui.settings_page import SettingsPage
from ui.statistics_page import StatisticsPage
from ui.tests_page import TestsPage
from ui.widgets import enable_editing_shortcuts, label, show_error

log = logging.getLogger(__name__)

PAGES = [
    ("home", "Главная", "home", DashboardPage),
    ("tests", "Тесты", "tests", TestsPage),
    ("check", "Проверка работ", "check", CheckingPage),
    ("results", "Результаты", "results", ResultsPage),
    ("stats", "Статистика", "stats", StatisticsPage),
    ("settings", "Настройки", "settings", SettingsPage),
]


class App(ctk.CTk):
    def __init__(self, db: Database):
        super().__init__(fg_color=t.BG)
        self.settings = SettingsManager(db)
        self.tests = TestManager(db)
        self.results = ResultManager(db, self.settings)
        self.stats = Statistics(db)
        ctk.set_appearance_mode(self.settings.get("theme"))
        enable_editing_shortcuts(self)

        self.title(config.APP_NAME)
        self.geometry(self._start_geometry(1280, 790))
        self.minsize(1080, 640)
        icon = config.ASSETS_DIR / "icon.ico"
        if icon.exists():
            self.after(250, lambda: self.iconbitmap(str(icon)))

        self.pages, self.current = {}, ""
        self._build_sidebar()
        self.container = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        self.container.pack(side="left", fill="both", expand=True)
        self.show("home")

    def _start_geometry(self, width: int, height: int) -> str:
        """Окно по центру; на небольшом экране — уменьшенное."""
        scale = self._get_window_scaling()
        # winfo_screenwidth при масштабе Windows 125% возвращает неверный размер,
        # поэтому рабочую область (экран без панели задач) спрашиваем у системы.
        area = wintypes.RECT()
        ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(area), 0)
        screen_w, screen_h = area.right - area.left, area.bottom - area.top
        width = min(width, int(screen_w / scale) - 20)
        height = min(height, int(screen_h / scale) - 40)
        x = area.left + (screen_w - int(width * scale)) // 2
        y = area.top + max(0, (screen_h - int((height + 32) * scale)) // 2)
        return f"{width}x{height}+{x}+{y}"

    def _build_sidebar(self) -> None:
        bar = ctk.CTkFrame(self, width=216, fg_color=t.SIDEBAR, corner_radius=0)
        bar.pack(side="left", fill="y")
        bar.pack_propagate(False)
        label(bar, config.APP_NAME, 17, bold=True).pack(anchor="w", padx=22, pady=(24, 0))
        label(bar, "Проверка работ по фото", 12, t.MUTED).pack(anchor="w", padx=22, pady=(0, 20))
        self.nav = {}
        for key, title, icon, _ in PAGES:
            item = ctk.CTkButton(bar, text=title, anchor="w", height=38, corner_radius=6, font=t.font(13),
                                 image=t.icon(icon, 16), fg_color="transparent", hover_color=t.HOVER,
                                 text_color=t.TEXT, border_spacing=8, command=lambda k=key: self.show(k))
            item.pack(fill="x", padx=12, pady=1)
            self.nav[key] = item
        self.ai_state = label(bar, "", 12, t.MUTED, wrap=175)
        self.ai_state.pack(side="bottom", anchor="w", padx=22, pady=20)

    # ---------- навигация ----------
    def show(self, key: str, **kwargs) -> None:
        page = self.pages.get(key)
        if page is None:
            page = next(cls for k, _, _, cls in PAGES if k == key)(self.container, self)
            self.pages[key] = page
        if self.current and self.current != key:
            self.pages[self.current].pack_forget()
        self.current = key
        for k, item in self.nav.items():
            item.configure(fg_color=t.HOVER if k == key else "transparent",
                           font=t.font(13, bold=k == key))
        self.refresh_ai_state()
        page.on_show(**kwargs)
        page.pack(fill="both", expand=True)

    def refresh_ai_state(self) -> None:
        ai = self.ai()
        if ai.has_key:
            self.ai_state.configure(text=f"ИИ: {ai.title}", text_color=t.MUTED)
        else:
            self.ai_state.configure(text="ИИ не настроен: добавьте API-ключ в настройках",
                                    text_color=t.AMBER)

    def ai(self) -> AIService:
        """Создаёт клиент нейросети по текущим настройкам."""
        return AIService.from_settings(self.settings)

    def set_theme(self, mode: str) -> None:
        self.settings.save(theme=mode)
        ctk.set_appearance_mode(mode)
        for page in self.pages.values():
            page.on_theme()

    def report_callback_exception(self, exc_type, exc, tb) -> None:
        """Любая непойманная ошибка интерфейса показывается, а не теряется."""
        log.error("Ошибка интерфейса", exc_info=(exc_type, exc, tb))
        show_error(self, str(exc) or exc_type.__name__)
