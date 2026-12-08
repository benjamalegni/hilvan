"""Persist one completed Streamlit turn at a time."""
from pathlib import Path

from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError

from .memory import session


class ConcurrentTurn(Exception):
    """Another tab already saved the next turn of this conversation."""


class ChatMemory:
    def __init__(self, uri, directory=Path(".hilvan/chat")):
        self.directory = directory
        self.collection = None
        if uri:
            client = MongoClient(uri, serverSelectionTimeoutMS=5000, timeoutMS=10000)
            self.collection = client["hilvan"]["turnos"]
            self.collection.create_index([("chat", 1), ("numero", 1)], unique=True)

    def read(self, chat):
        if self.collection is not None:
            return list(self.collection.find({"chat": chat}, {"_id": 0}).sort("numero", 1))
        with session(chat, self.directory) as state:
            return state.get("turnos", [])

    def append(self, chat, number, message, turn):
        record = dict(chat=chat, numero=number, mensaje=message, pedido=turn["pedido"],
                      vistos=turn["vistos"], salida=turn["salida"])
        if self.collection is not None:
            try:
                self.collection.insert_one(record)
            except DuplicateKeyError as exc:
                raise ConcurrentTurn from exc
        else:
            with session(chat, self.directory) as state:
                records = state.setdefault("turnos", [])
                if number != len(records) + 1:
                    raise ConcurrentTurn
                records.append(record)
