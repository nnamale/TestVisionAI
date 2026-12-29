"""Проверка файлов и обработка фотографий."""
import numpy as np
import pytest
from PIL import Image

import config
from modules.image_processor import ImageError, open_stored, process_image, store_copy, validate_file


def save(path, size=(600, 800), color=(200, 200, 200), **kw):
    Image.new("RGB", size, color).save(path, **kw)
    return path


@pytest.mark.parametrize("name", ["фото.png", "фото.jpg", "ФОТО.JPEG"])
def test_supported_formats_with_russian_names(tmp_path, name):
    folder = tmp_path / "папка с пробелом"
    folder.mkdir()
    result = process_image(save(folder / name))
    assert result.jpeg[:2] == b"\xff\xd8" and result.processed.size == (600, 800)


def test_bad_files_are_rejected(tmp_path):
    (tmp_path / "text.jpg").write_text("это не картинка", encoding="utf-8")
    (tmp_path / "empty.png").write_bytes(b"")
    save(tmp_path / "photo.bmp")
    save(tmp_path / "small.png", (100, 100))
    save(tmp_path / "gif.png", format="GIF")
    good = save(tmp_path / "good.jpg").read_bytes()
    (tmp_path / "cut.jpg").write_bytes(good[:len(good) // 3])
    for name, text in {"text.jpg": "не является", "empty.png": "пустой", "photo.bmp": "PNG, JPG",
                       "small.png": "маленькое", "gif.png": "PNG или JPEG", "нет.png": "не найден",
                       "cut.jpg": "повреждён"}.items():
        with pytest.raises(ImageError, match=text):
            process_image(tmp_path / name)


def test_size_limit(tmp_path, monkeypatch):
    path = save(tmp_path / "a.png")
    monkeypatch.setattr(config, "MAX_FILE_SIZE", 10)
    with pytest.raises(ImageError, match="слишком большой"):
        validate_file(path)


def test_exif_rotation_is_applied(tmp_path):
    exif = Image.Exif()
    exif[0x0112] = 6
    path = save(tmp_path / "r.jpg", (800, 600), exif=exif)
    assert process_image(path).original.size == (600, 800)


@pytest.mark.parametrize("sample", sorted(config.SAMPLES_DIR.glob("*.jpg")), ids=lambda p: p.stem)
def test_sheet_is_found_and_shadow_removed(sample):
    result = process_image(sample)
    assert result.sheet_found
    ratio = result.processed.height / result.processed.width
    assert ratio == pytest.approx(1754 / 1240, abs=0.12)          # пропорции листа А4
    gray = np.asarray(result.processed.convert("L"))
    h, w = gray.shape
    corners = [np.median(gray[y:y + 60, x:x + 60]) for y in (40, h - 100) for x in (20, w - 80)]
    assert min(corners) > 215 and max(corners) - min(corners) < 20


def test_photo_copy_is_stored(tmp_path):
    name = store_copy(save(tmp_path / "работа.png"))
    assert open_stored(name).size == (600, 800)
    assert open_stored("нет_такого.png") is None
