"""Local key-value memory. One transaction covers reading, resolving, and saving."""
import dbm.dumb
import fcntl
import json
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def locked_store(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "memory.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with dbm.dumb.open(str(directory / "conversations"), "c") as store:
            yield store


@contextmanager
def session(name, directory):
    with locked_store(directory) as store:
        key = name.encode("utf-8")
        context = json.loads(store[key]) if key in store else {}
        yield context
        store[key] = json.dumps(context, ensure_ascii=False).encode()
