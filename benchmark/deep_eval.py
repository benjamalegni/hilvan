"""Adaptation of the rubric to DeepEval cases and native metrics."""
import json

from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase

from benchmark.rubric import METRICS


class WardrobeMetric(BaseMetric):
    def __init__(self, name):
        self.name = name
        self.threshold = 1.0

    @property
    def __name__(self):
        return self.name

    def measure(self, test_case, *args, **kwargs):
        input_data = json.loads(test_case.input)
        actual = json.loads(test_case.actual_output)
        expected = json.loads(test_case.expected_output)
        self.success = METRICS[self.name](actual, expected, input_data["pedido_esperado"])
        self.score = float(self.success)
        self.reason = f"{self.name}: {'cumple' if self.success else 'revisar el turno'}"
        return self.score

    async def a_measure(self, test_case, *args, **kwargs):
        return self.measure(test_case)

    def is_successful(self):
        return self.error is None and self.success


def evaluate(entry, request, output, expected):
    evidence = output.get("evidencia", {})
    case = LLMTestCase(input=json.dumps(dict(entrada=entry, pedido_esperado=request)),
                       actual_output=json.dumps(output), expected_output=json.dumps(expected),
                       retrieval_context=[doc["texto"] for doc in
                                          evidence.get("guias", []) + evidence.get("fichas", [])])
    results = {}
    for name in METRICS:
        metric = WardrobeMetric(name)
        metric.measure(case)
        results[name] = metric.is_successful()
    return results
