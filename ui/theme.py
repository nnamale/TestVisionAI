"""Единый стиль: цвета (светлая, тёмная тема), шрифты, отступы, значки."""
from functools import lru_cache

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont

# Каждый цвет — пара (светлая тема, тёмная тема): так устроен CustomTkinter.
BG = ("#F3F4F7", "#14171E")
SIDEBAR = ("#E9EBF0", "#0F1217")
CARD = ("#FFFFFF", "#1C2029")
FIELD = ("#F6F7F9", "#14171E")
CONTROL = ("#E9ECF2", "#272D3A")      # выпадающие списки, заблокированные кнопки
HOVER = ("#E3E6ED", "#262B37")
BORDER = ("#DCDFE6", "#2B313E")
TEXT = ("#1B1F29", "#E7E9EE")
MUTED = ("#626A7C", "#959DAF")

# Синий — действия пользователя, фиолетовый — всё, что делает ИИ.
BLUE = ("#2F62D0", "#3E6FE0")
BLUE_HOVER = ("#2754B5", "#3462CC")
SELECTED = ("#C7D6F6", "#3E6FE0")      # выбранная часть переключателя: текст на ней цвета TEXT
SELECTED_HOVER = ("#B7CAF3", "#3462CC")
VIOLET = ("#6B4FBF", "#7558C8")
VIOLET_HOVER = ("#5C42A8", "#674BB6")
VIOLET_TEXT = ("#6B4FBF", "#A892EA")
GREEN = ("#247A4B", "#55B583")
AMBER = ("#96610A", "#DDA94B")
RED = ("#B93A37", "#E57770")
RED_BUTTON = ("#B93A37", "#A8403D")
RED_HOVER = ("#9E302E", "#8F3533")

RADIUS = 8
PAD = 24            # отступ страницы
GAP = 16            # между карточками
INNER = 18          # внутри карточки

FAMILY = "Segoe UI"


def font(size: int = 13, bold: bool = False) -> ctk.CTkFont:
    return ctk.CTkFont(family=FAMILY, size=size, weight="bold" if bold else "normal")


def pick(color) -> str:
    """Цвет для текущей темы — для виджетов, не знающих о парах (Treeview, Matplotlib)."""
    if isinstance(color, str):
        return color
    return color[1] if ctk.get_appearance_mode() == "Dark" else color[0]


# Коды символов системного шрифта Segoe MDL2 Assets (есть в Windows 10 и 11)
ICONS = {
    "home": 0xE80F, "tests": 0xE9D5, "check": 0xE722, "results": 0xE81C, "stats": 0xE9D2,
    "settings": 0xE713, "add": 0xE710, "edit": 0xE70F, "delete": 0xE74D, "back": 0xE72B,
    "image": 0xEB9F, "refresh": 0xE72C, "accept": 0xE73E, "open": 0xE8A7, "file": 0xE8E5, "print": 0xE749, "code": 0xE943,
}


@lru_cache(maxsize=None)
def icon(name: str, size: int = 16, color=TEXT) -> ctk.CTkImage | None:
    try:
        glyphs = ImageFont.truetype("C:/Windows/Fonts/segmdl2.ttf", size * 4)
    except OSError:
        return None                         # нет шрифта — кнопка останется с текстом
    pair = (color, color) if isinstance(color, str) else color
    images = []
    for value in pair:
        img = Image.new("RGBA", (size * 4, size * 4), (0, 0, 0, 0))
        ImageDraw.Draw(img).text((size * 2, size * 2), chr(ICONS[name]), font=glyphs, fill=value, anchor="mm")
        images.append(img)
    return ctk.CTkImage(images[0], images[1], size=(size, size))


def status_color(status: str):
    return {"correct": GREEN, "partial": AMBER, "wrong": RED, "empty": MUTED, "review": VIOLET_TEXT}[status]


def grade_color(grade: int):
    return {5: GREEN, 4: GREEN, 3: AMBER, 2: RED}[grade]
