"""Persist one completed Streamlit turn at a time."""
import json
from pathlib import Path
from time import time_ns

from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError

from .memory import locked_store, session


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
        with locked_store(self.directory) as store:
            key = chat.encode()
            return json.loads(store[key]).get("turnos", []) if key in store else []

    def conversations(self):
        if self.collection is not None:
            # Existing MongoDB turns also have an ObjectId with an insertion timestamp.
            return list(self.collection.aggregate([
                {"$sort": {"chat": 1, "numero": 1}},
                {"$group": {"_id": "$chat", "titulo": {"$first": "$mensaje"},
                            "ultimo": {"$max": "$_id"}, "turnos": {"$sum": 1}}},
                {"$sort": {"ultimo": -1, "_id": 1}},
                {"$project": {"_id": 0, "chat": "$_id", "titulo": 1, "turnos": 1}},
            ]))
        summaries = []
        with locked_store(self.directory) as store:
            for key in store.keys():
                turns = json.loads(store[key]).get("turnos", [])
                if turns:
                    summaries.append(dict(chat=key.decode(), titulo=turns[0]["mensaje"],
                                          turnos=len(turns), ultimo=turns[-1].get("creado_ns", 0)))
        return sorted(summaries, key=lambda item: (-item["ultimo"], item["chat"]))

    def append(self, chat, number, message, turn):
        record = dict(chat=chat, numero=number, creado_ns=time_ns(), mensaje=message, pedido=turn["pedido"],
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
