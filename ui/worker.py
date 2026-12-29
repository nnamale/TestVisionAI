"""Запуск долгих операций в фоновом потоке без зависания окна."""
import logging
import queue
import threading

log = logging.getLogger(__name__)


def run_in_background(widget, func, on_done, on_error, on_progress=None) -> None:
    """Выполняет func(progress) в отдельном потоке.

    Tkinter нельзя трогать из чужого потока, поэтому поток складывает сообщения
    в очередь, а окно само забирает их из неё каждые 80 мс.
    """
    messages: queue.Queue = queue.Queue()

    def work():
        try:
            messages.put(("done", func(lambda text: messages.put(("progress", text)))))
        except Exception as exc:      # любая ошибка покажется пользователю
            log.exception("Ошибка в фоновой операции")
            messages.put(("error", exc))

    def poll():
        if not widget.winfo_exists():
            return
        while True:
            try:
                kind, value = messages.get_nowait()
            except queue.Empty:
                break
            if kind == "progress":
                if on_progress:
                    on_progress(value)
                continue
            (on_done if kind == "done" else on_error)(value)
            return
        widget.after(80, poll)

    threading.Thread(target=work, daemon=True).start()
    poll()
