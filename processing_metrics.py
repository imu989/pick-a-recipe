"""Thread/context-local timing. Records only stage names and elapsed seconds."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from time import perf_counter

current_metrics = ContextVar('recipe_processing_metrics', default=None)


@contextmanager
def measure(stage):
    started = perf_counter()
    try:
        yield
    finally:
        metrics = current_metrics.get()
        if metrics is not None:
            metrics[stage] = round(metrics.get(stage, 0) + perf_counter() - started, 3)


def timed(stage):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            with measure(stage):
                return fn(*args, **kwargs)
        return wrapped
    return decorate
