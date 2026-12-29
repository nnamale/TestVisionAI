"""TestVision AI — система автоматической проверки результатов тестирования.

Запуск:  python main.py
"""
import logging
import sys
from logging.handlers import RotatingFileHandler

import config


def setup_logging() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(config.LOG_PATH, maxBytes=500_000, backupCount=1, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler],
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def main() -> int:
    from tkinter import Tk, messagebox

    from database.db import Database, DatabaseError
    from database.init_db import init_database
    try:
        setup_logging()
        db = Database()
        init_database(db)
    except (DatabaseError, OSError) as exc:
        root = Tk()
        root.withdraw()
        messagebox.showerror(config.APP_NAME, f"Не удалось открыть базу данных.\n\n{exc}\n\n"
                                              f"Проверьте доступ к папке:\n{config.DATA_DIR}")
        return 1
    try:
        from ui.app import App
        App(db).mainloop()
    except Exception:
        # start.bat запускает программу без консоли, поэтому причину сбоя нужно записать в журнал
        logging.exception("Не удалось запустить окно")
        messagebox.showerror(config.APP_NAME, f"Программа не запустилась. Подробности в файле:\n{config.LOG_PATH}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
