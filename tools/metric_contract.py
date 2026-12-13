"""Compare service metrics with the immutable workshop contract."""

import math
from decimal import Decimal
from functools import lru_cache

from track1 import workshop

METRIC_KEYS = {
    "Q1": ("campaign_id",), "Q2": ("delayed",), "Q3": ("promotion_type",),
    "Q4": ("has_stockout_product",), "Q5": ("channel_name", "customer_tier", "return_reason"),
}


@lru_cache(maxsize=1)
def expected_metrics():
    return workshop.analyze()


def metrics_match(scenario, expected, actual):
    def key(row):
        return tuple(row[name] for name in METRIC_KEYS[scenario])

    if not isinstance(actual, list) or not expected or len(expected) != len(actual):
        return False
    if any(not isinstance(row, dict) or row.keys() != expected[0].keys() for row in actual):
        return False
    try:
        index = {key(row): row for row in actual}
        if len(index) != len(actual) or set(index) != {key(row) for row in expected}:
            return False
    except TypeError:
        return False

    def equal(value, received):
        if isinstance(received, bool):
            return False
        return value == received or (
            isinstance(value, float) and isinstance(received, (int, float, Decimal))
            and math.isclose(value, received, rel_tol=0, abs_tol=1e-8)
        )

    return all(
        equal(value, index[key(row)][column])
        for row in expected for column, value in row.items()
    )


def validate(scenario, result):
    if (
        not isinstance(result, dict) or result.get("status") != "succeeded"
        or result.get("queryId") != scenario
        or not metrics_match(scenario, expected_metrics()[scenario], result.get("rows"))
    ):
        raise ValueError(f"{scenario}: SQL columns, keys, row counts or values differ from the workshop contract.")
    return result
