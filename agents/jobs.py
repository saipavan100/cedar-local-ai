"""Request-scoped progress and cooperative cancellation for the local server."""
import asyncio
import threading
import time
from contextvars import ContextVar

current = ContextVar("cedar_job", default=None)
lock = threading.Lock()
running = {}
early_stops = {}


class Stopped(Exception):
    pass


class Job:
    def __init__(self):
        self.stop = threading.Event()
        self.progress = "Starting"
        self.pending = []
        self.paths = ()


def start(key):
    job = Job()
    with lock:
        if key in running:
            raise ValueError("Request already running.")
        if early_stops.pop(key, 0) > time.monotonic():
            job.stop.set()
        running[key] = job
    return current.set(job)


def finish(key, token):
    with lock:
        running.pop(key, None)
    current.reset(token)


def cancel(key):
    with lock:
        job = running.get(key)
        if job:
            job.stop.set()
        else:
            # A stop can arrive before the message POST on slow connections.
            expired = [k for k,v in early_stops.items() if v < time.monotonic()]
            for k in expired:
                early_stops.pop(k)
            if len(early_stops) < 256:
                early_stops[key] = time.monotonic()+60


def check(progress=None):
    job = current.get()
    if job:
        if job.stop.is_set():
            raise Stopped()
        if progress:
            job.progress = progress


async def interruptible(awaitable):
    task = asyncio.create_task(awaitable)
    try:
        while not task.done():
            check()
            await asyncio.wait({task}, timeout=.15)
        check()
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
