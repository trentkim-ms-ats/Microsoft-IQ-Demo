"""Compare the Track 1 Lakehouse and graph with the demo contract (read only)."""

import json
import math
import sqlite3
import sys
from collections import Counter
from decimal import Decimal

from tools import azure_demo_auth as auth, env_config, fabric_graph, live_demo
from tools.run_track4_demo import _fabric_ready
from track1 import workshop

METRIC_KEYS = {
    "Q1": ("campaign_id",), "Q2": ("delayed",), "Q3": ("promotion_type",),
    "Q4": ("has_stockout_product",), "Q5": ("channel_name", "customer_tier", "return_reason"),
}
SERVICE_ERRORS = (ValueError, OSError, live_demo.LiveServiceError)


def _metrics_match(scenario, expected, actual):
    def key(row):
        return tuple(row[name] for name in METRIC_KEYS[scenario])

    if len(expected) != len(actual) or any(row.keys() != expected[0].keys() for row in actual):
        return False
    index = {key(row): row for row in actual}
    if len(index) != len(actual) or set(index) != {key(row) for row in expected}:
        return False

    def equal(value, received):
        return value == received or (
            isinstance(value, float) and isinstance(received, (int, float, Decimal))
            and math.isclose(value, received, rel_tol=0, abs_tol=1e-8)
        )

    return all(
        equal(value, index[key(row)][column])
        for row in expected for column, value in row.items()
    )


def _verify_tables(identity, target, report):
    with live_demo._fabric_connection(azure=identity, target=target, label="raw table verification") as (conn, _):
        for name, (_, count) in workshop.FILES.items():
            path = workshop.DATA / f"{name}.csv"
            headers, *records = workshop.verify(name, path.read_bytes())
            expected = Counter(tuple(value or None for value in row) for row in records)
            # Only fixed workshop table names; fetch at most one row beyond the expected size.
            columns, rows = live_demo._fabric_rows(conn, f"SELECT TOP ({count + 1}) * FROM [workshop_{name}]")
            actual = Counter(map(tuple, rows))
            missing = sum((expected - actual).values())
            extra = sum((actual - expected).values())
            report["tables"][name] = {
                "status": "succeeded" if columns == headers and not (missing or extra) else "mismatch",
                "rowsRead": len(rows), "columnsMatch": columns == headers,
                "missingRows": missing, "unexpectedRows": extra,
            }


def _verify_metrics(identity, target, report):
    for key, expected in workshop.analyze().items():
        try:
            result = live_demo._fabric_query(key, azure=identity, target=target)
            rows = result["rows"]
            status = "succeeded" if result["status"] == "succeeded" and _metrics_match(key, expected, rows) else "mismatch"
            report["sql"][key] = {"status": status, "rowsRead": len(rows)}
        except SERVICE_ERRORS as error:
            report["sql"][key] = {"status": "failed", "error": str(error)}


def verify():
    report = {"mode": "live-read-only", "status": "incomplete", "tables": {}, "sql": {}, "gql": {}, "errors": {}}
    try:
        identity = auth.require_separate_identity()
        identity.verify_cli()
    except SERVICE_ERRORS as error:
        return report | {"status": "blocked", "errors": {"identity": str(error)}}
    try:
        target = _fabric_ready(identity)
    except SERVICE_ERRORS as error:
        report["errors"]["sqlTarget"] = str(error)
    else:
        try:
            _verify_tables(identity, target, report)
        except SERVICE_ERRORS as error:
            report["errors"]["tables"] = str(error)
        try:
            _verify_metrics(identity, target, report)
        except (*SERVICE_ERRORS, sqlite3.Error) as error:
            report["errors"]["metrics"] = str(error)
    try:
        graph = fabric_graph.verify_target(identity, fabric_graph.GraphTarget.from_environment())
    except SERVICE_ERRORS as error:
        report["errors"]["graphDefinition"] = str(error)
    else:
        for key in fabric_graph.QUERIES:
            try:
                result = fabric_graph.retrieve(identity, graph, key)
                count = len(result["rows"])
                report["gql"][key] = {
                    "status": "succeeded" if result["status"] == "succeeded" and count == fabric_graph.ROW_LIMIT else "incomplete",
                    "rowsRead": count,
                }
            except SERVICE_ERRORS as error:
                report["gql"][key] = {"status": "failed", "error": str(error)}
    if not report["errors"] and all(
        block.keys() == expected.keys() and all(row["status"] == "succeeded" for row in block.values())
        for block, expected in (
            (report["tables"], workshop.FILES), (report["sql"], METRIC_KEYS), (report["gql"], fabric_graph.QUERIES),
        )
    ):
        report["status"] = "succeeded"
    return report


def main():
    try:
        env_config.load_env()
    except env_config.EnvConfigError as error:
        print(f"Track 1 verification blocked: {error}", file=sys.stderr)
        return 1
    report = verify()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "succeeded" else 1


if __name__ == "__main__":
    raise SystemExit(main())
