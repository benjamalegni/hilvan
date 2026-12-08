"""Regression tests for the CLI and preference changes, without an Ollama server."""
import io
import json
import sys
import unittest
from contextlib import closing, redirect_stdout
from tempfile import TemporaryDirectory
from unittest.mock import patch

from core.assistant import main, recommend
from core.data import INITIAL_REQUEST, open_catalog, update_request
from core.interpreter import explicit_purchase, interpret


def extraction(fields):
    """Stand in for the model only. The interpreter still merges the actual changes."""
    def respond(system, message, schema):
        if schema["type"] == "boolean":
            return False
        return {"quitar": [], **fields}
    return respond


class InteractionTests(unittest.TestCase):
    def test_cli_restores_pending_budget_for_text_reply(self):
        def send(directory, args, message):
            output = io.StringIO()
            with (patch.object(sys, "argv", ["hilvan", "--directorio", directory, "--sesion", "ana", *args]),
                  patch.object(sys, "stdin", io.StringIO(message)), redirect_stdout(output)):
                main()
            return json.loads(output.getvalue())

        request = INITIAL_REQUEST | dict(compra="saco", talle=56, presupuesto=120000)
        with TemporaryDirectory() as directory:
            first = send(directory, ["--campos"], json.dumps(request))
            self.assertEqual(first["minimo"], 134000)
            with patch("core.assistant.chat", return_value={"fuente": "GUIA-07"}):
                next_turn = send(directory, ["--modelo", "prueba"], "Sí")
            self.assertEqual(next_turn["catalogo"][0]["id"], "SAC-0233")
            self.assertEqual(next_turn["total"], first["minimo"])

    def test_negation_and_ownership_do_not_request_a_purchase(self):
        cases = {"No quiero pantalones": None, "Ya tengo solo un saco": None,
                 "No quiero pantalones, quiero solo una camisa": "camisa",
                 "Busco un saco que combine con mi pantalón": "saco",
                 "Quiero un saco y zapatos": "otra"}
        for message, expected in cases.items():
            with self.subTest(message=message):
                self.assertEqual(explicit_purchase(message), expected)

    def test_no_owned_clothing_is_different_from_missing_information(self):
        for message in ("Sin ropa propia", "No llevo ropa propia. Uso saco 52.", "No uso ninguna prenda propia"):
            with self.subTest(message=message):
                self.assertEqual(interpret(extraction({}), {}, message)["propias"], "ninguna")
        self.assertNotIn("propias", interpret(extraction({}), {}, "Uso saco 52"))
        self.assertEqual(interpret(None, {}, "Ninguna", {"campo": "propias"})["propias"], "ninguna")

    def test_reversing_a_color_keeps_other_exclusions(self):
        state = INITIAL_REQUEST | {"sin_color": "verde ni azul"}
        changes = interpret(extraction({"color": "azul marino"}), state, "Ahora quiero azul marino")
        changes.pop("alternativa")
        state = update_request(state, changes)
        self.assertEqual(state["color"], "azul marino")
        self.assertEqual(state["sin_color"], "verde")
        reset = interpret(None, state, "Me da igual el color")
        self.assertEqual(reset, {"color": None, "sin_color": None, "alternativa": False})

    def test_exclusions_accumulate_and_cancel_a_conflicting_color(self):
        state = INITIAL_REQUEST | {"color": "azul marino", "sin_color": "verde"}
        changes = interpret(extraction({}), state, "No quiero azul")
        self.assertEqual(changes["sin_color"], "verde azul")
        self.assertIsNone(changes["color"])

    def test_adding_a_shirt_keeps_the_requested_jacket(self):
        state = INITIAL_REQUEST | {"compra": "saco"}
        changes = interpret(extraction({"camisa": "M"}), state, "Sumame una camisa talle M")
        self.assertEqual(changes["compra"], "conjunto")

    def test_color_of_a_shirt_matches_spanish_gender(self):
        purchase = INITIAL_REQUEST | dict(compra="camisa")
        with closing(open_catalog()) as db:
            allowed = recommend(db, purchase | {"color": "blanca"})
            excluded = recommend(db, purchase | {"sin_color": "blancas"})
        self.assertEqual(allowed["catalogo"][0]["id"], "CAM-1102")
        self.assertEqual(excluded["campo"], "sin_color")

    def test_budget_reply_uses_argentine_peso_notation(self):
        for message in ("Subo mi presupuesto a $134.000", "134 mil pesos", "134000"):
            with self.subTest(message=message):
                changes = interpret(None, INITIAL_REQUEST, message, previous={"campo": "presupuesto"})
                self.assertEqual(changes, {"presupuesto": 134000, "alternativa": False})

    def test_ambiguous_wedding_asks_for_time_of_day(self):
        with closing(open_catalog()) as db:
            output = recommend(db, INITIAL_REQUEST | {"evento": "para mi boda"})
        self.assertEqual(output["campo"], "evento")
        self.assertIn("casamiento de día", output["detalle"])
        self.assertIn("casamiento de noche", output["detalle"])
