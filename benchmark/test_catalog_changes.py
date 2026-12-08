"""Regression tests using isolated, changed inventory and RAG sources."""
import unittest

from benchmark.cases import TYPICAL
from benchmark.rubric import check_fidelity
from core.assistant import recommend
from core.data import INITIAL_REQUEST, open_catalog


class CatalogChanges(unittest.TestCase):
    def setUp(self):
        self.db = open_catalog()
        self.addCleanup(self.db.close)

    def test_restocked_first_candidate_becomes_buyable(self):
        self.db.execute("UPDATE stock SET unidades=2 WHERE id='SAC-0417' AND talle='50'")
        output = recommend(self.db, INITIAL_REQUEST)
        self.assertEqual(output["catalogo"][0]["id"], "SAC-0417")
        self.assertEqual(output["catalogo"][0]["unidades"], 2)

    def test_price_change_can_make_a_request_impossible(self):
        self.db.execute("UPDATE producto SET precio=precio+300000 WHERE id LIKE 'SAC-%'")
        output = recommend(self.db, INITIAL_REQUEST)
        self.assertEqual(output["campo"], "presupuesto")
        self.assertEqual(output["minimo"], 448800)
        self.assertNotIn("catalogo", output)

    def test_missing_cards_asks_for_change(self):
        self.db.execute("DELETE FROM fichas WHERE id LIKE 'CAM-%'")
        output = recommend(self.db, INITIAL_REQUEST)
        self.assertEqual(output["accion"], "sin evidencia")
        self.assertEqual(output["campo"], "fichas")
        self.assertIn("camisa", output["detalle"])
        self.assertTrue(output["detalle"].endswith("?"))
        self.assertNotIn("catalogo", output)

    def test_fidelity_rejects_an_altered_inventory_trace(self):
        output = recommend(self.db, INITIAL_REQUEST)
        self.assertTrue(check_fidelity(output, TYPICAL, INITIAL_REQUEST))
        output["evidencia"]["inventario"][0]["unidades"] = 99
        self.assertFalse(check_fidelity(output, TYPICAL, INITIAL_REQUEST))

    def test_card_category_is_independent_of_commercial_name(self):
        self.db.execute("UPDATE fichas SET texto='Blazer tropical azul' WHERE id='SAC-0388'")
        self.db.execute("UPDATE fichas SET texto='Camisa de lino para saco' WHERE id='CAM-1102'")
        output = recommend(self.db, INITIAL_REQUEST | {"compra": "saco"})
        cards = output["evidencia"]["fichas"]
        self.assertIn("SAC-0388", [card["id"] for card in cards])
        self.assertNotIn("CAM-1102", [card["id"] for card in cards])


if __name__ == "__main__":
    unittest.main()
