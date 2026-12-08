"""Checks that the experiment uses stocked prices and counts tied KS distances."""
import unittest

from benchmark.coverage_drift import coverage_budgets, ks_distance
from core.data import INITIAL_REQUEST


class ExperimentTests(unittest.TestCase):
    def test_budget_extremes_use_stocked_items_and_the_requested_shirt_size(self):
        catalog = {
            "sacos": [
                {"price": 10, "stock": {"50": 1}},
                {"price": 20, "stock": {"52": 1}},
                {"price": 1000, "stock": {"50": 0}},
            ],
            "camisas": [
                {"price": 3, "stock": {"M": 1}},
                {"price": 1, "stock": {"XL": 2}},
            ],
        }
        self.assertEqual(coverage_budgets(catalog), [13, 23, INITIAL_REQUEST["presupuesto"]])

    def test_ks_ties_are_equal_at_different_positions_in_the_distribution(self):
        # Both maximum gaps are one observation out of ten.
        early = ks_distance([0] + [2] * 9, [1] + [2] * 9)
        late = ks_distance([0] * 8 + [1, 3], [0] * 8 + [2, 3])
        self.assertEqual(early, 0.1)
        self.assertEqual(late, early)
