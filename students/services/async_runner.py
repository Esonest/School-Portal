
import threading
from django.db import close_old_connections


def _run_task(func, *args, **kwargs):
    """
    Run a background task with safe Django database connection handling.
    """
    close_old_connections()

    try:
        func(*args, **kwargs)
    finally:
        close_old_connections()


def run_async(func, *args, **kwargs):
    """
    Lightweight background task runner for Render free tier.
    """

    thread = threading.Thread(
        target=_run_task,
        args=(func, *args),
        kwargs=kwargs,
        daemon=True
    )

    thread.start()
