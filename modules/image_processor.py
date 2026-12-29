"""Подготовка фотографии работы: проверка файла, выравнивание листа, очистка фона.

Обработка выполняется на компьютере пользователя средствами OpenCV и Pillow,
до отправки в нейросеть.
"""
import io
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

import config

MAX_SIDE = 2000            # такого размера хватает для чтения рукописного текста
JPEG_QUALITY = 88
BLUR_LIMIT = 60.0          # дисперсия лапласиана ниже — снимок смазан
DARK_LIMIT, BRIGHT_LIMIT = 70, 245


class ImageError(Exception):
    """Файл нельзя использовать как фотографию работы."""


@dataclass
class ProcessedImage:
    original: Image.Image
    processed: Image.Image
    jpeg: bytes                             # то, что уйдёт в нейросеть
    sheet_found: bool = False               # удалось ли найти и выровнять лист
    sharpness: float = 0.0
    brightness: float = 0.0
    warnings: list[str] = field(default_factory=list)


def validate_file(path: str | Path) -> Path:
    """Проверяет расширение, размер и то, что внутри действительно PNG или JPEG."""
    path = Path(path)
    if not path.is_file():
        raise ImageError("Файл не найден.")
    if path.suffix.lower() not in config.ALLOWED_EXTENSIONS:
        raise ImageError("Поддерживаются только файлы PNG, JPG и JPEG.")
    size = path.stat().st_size
    if size == 0:
        raise ImageError("Файл пустой.")
    if size > config.MAX_FILE_SIZE:
        raise ImageError(f"Файл слишком большой: {size / 1048576:.1f} МБ. "
                         f"Допустимо до {config.MAX_FILE_SIZE // 1048576} МБ.")
    try:
        with Image.open(path) as img:
            kind, (w, h) = img.format, img.size
            if kind not in ("PNG", "JPEG", "MPO"):      # MPO — JPEG с некоторых телефонов
                raise ImageError("Содержимое файла не является изображением PNG или JPEG.")
            if w * h > config.MAX_PIXELS:
                raise ImageError("Слишком большое разрешение изображения.")
            if min(w, h) < config.MIN_SIDE:
                raise ImageError(f"Изображение слишком маленькое ({w}×{h}). "
                                 f"Меньшая сторона должна быть не короче {config.MIN_SIDE} точек.")
            img.verify()
    except ImageError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError) as exc:
        raise ImageError("Файл повреждён или не является изображением.") from exc
    return path


def process_image(path: str | Path) -> ProcessedImage:
    """Полный цикл подготовки фотографии."""
    path = validate_file(path)
    try:
        with Image.open(path) as img:
            # Телефон хранит поворот снимка в метаданных EXIF — применяем его.
            original = ImageOps.exif_transpose(img).convert("RGB")
    except OSError as exc:
        raise ImageError("Не удалось прочитать изображение: файл повреждён.") from exc

    # Файл открывает Pillow, а не cv2.imread: imread в Windows не понимает
    # пути с русскими буквами.
    frame = cv2.cvtColor(np.asarray(original), cv2.COLOR_RGB2BGR)
    frame = _limit_size(frame)

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(gray.mean())

    corners = find_sheet(frame)
    if corners is not None:
        frame = straighten(frame, corners)
    frame = clean_background(frame)

    warnings = []
    if sharpness < BLUR_LIMIT:
        warnings.append("Снимок нечёткий — возможны ошибки распознавания.")
    if brightness < DARK_LIMIT:
        warnings.append("Снимок тёмный — лучше переснять при хорошем освещении.")
    elif brightness > BRIGHT_LIMIT:
        warnings.append("Снимок пересвечен — часть текста может быть не видна.")

    ok, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if not ok:
        raise ImageError("Не удалось сохранить обработанное изображение.")
    processed = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    return ProcessedImage(original, processed, buffer.tobytes(), corners is not None,
                          sharpness, brightness, warnings)


def _limit_size(frame: np.ndarray) -> np.ndarray:
    h, w = frame.shape[:2]
    scale = MAX_SIDE / max(h, w)
    if scale >= 1:
        return frame
    return cv2.resize(frame, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)


def find_sheet(frame: np.ndarray) -> np.ndarray | None:
    """Ищет на снимке лист бумаги — самый большой светлый четырёхугольник."""
    h, w = frame.shape[:2]
    scale = 700 / max(h, w)
    small = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (7, 7), 0)
    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    sheet = max(contours, key=cv2.contourArea)
    share = cv2.contourArea(sheet) / (small.shape[0] * small.shape[1])
    if not 0.25 < share < 0.97:             # мелкое пятно или лист во весь кадр
        return None
    hull = cv2.convexHull(sheet)
    quad = cv2.approxPolyDP(hull, 0.03 * cv2.arcLength(hull, True), True)
    if len(quad) != 4:
        return None
    return quad.reshape(4, 2).astype(np.float32) / scale


def straighten(frame: np.ndarray, corners: np.ndarray) -> np.ndarray:
    """Исправляет перспективу: превращает снятый под углом лист в прямоугольник."""
    total, diff = corners.sum(axis=1), np.diff(corners, axis=1).ravel()
    tl, br = corners[total.argmin()], corners[total.argmax()]
    tr, bl = corners[diff.argmin()], corners[diff.argmax()]
    width = int(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl)))
    height = int(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr)))
    target = np.array([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]], np.float32)
    matrix = cv2.getPerspectiveTransform(np.array([tl, tr, br, bl], np.float32), target)
    return cv2.warpPerspective(frame, matrix, (width, height), flags=cv2.INTER_CUBIC,
                               borderMode=cv2.BORDER_REPLICATE)


def clean_background(frame: np.ndarray) -> np.ndarray:
    """Убирает тени и неравномерный свет.

    Сильное размытие оставляет от снимка только фон. Деление яркости на этот
    фон делает бумагу равномерно белой, а чернила остаются тёмными.
    """
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    light = lab[:, :, 0]
    size = max(31, max(light.shape) // 20 | 1)
    background = cv2.medianBlur(cv2.dilate(light, np.ones((9, 9), np.uint8)), min(size, 255))
    lab[:, :, 0] = cv2.divide(light, background, scale=245)
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


def store_copy(path: str | Path) -> str:
    """Копирует фото в папку данных, чтобы работу можно было открыть позже."""
    path = Path(path)
    try:
        config.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        name = f"{uuid.uuid4().hex}{path.suffix.lower()}"
        shutil.copyfile(path, config.UPLOADS_DIR / name)
    except OSError as exc:
        raise ImageError(f"Не удалось сохранить копию фотографии: {exc}") from exc
    return name


def open_stored(name: str) -> Image.Image | None:
    """Открывает сохранённую фотографию. None — файла нет или он повреждён."""
    if not name:
        return None
    try:
        data = (config.UPLOADS_DIR / Path(name).name).read_bytes()
        return ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    except (OSError, ValueError):
        return None
