"""Compare a Q1 source-trial CSV against the pinned Fabric SQL baseline and recent SQL history."""

import argparse
import csv
import io
import json
import os
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from uuid import UUID

from tools import azure_demo_auth as auth, foundry_data_agent, foundry_knowledge, live_demo, run_track4_demo

ROOT = Path(__file__).resolve().parents[1]
COLUMNS = ("campaign_id", "campaign_name", "order_count", "approved_orders",
           "failed_orders", "unknown_orders", "approval_rate_pct")


def trial_data(path):
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to((ROOT / "outputs/dev-wizard").resolve()) or resolved.name != "trial.json":
        raise ValueError("Q1 review requires a saved unattended source-trial report.")
    data = json.loads(resolved.read_text(encoding="utf-8"))
    if (data.get("variant") != "sql-only" or data.get("diagnosticQuestion") != "q1-raw-campaign"
            or data.get("executionIdentity") != "query-user"
            or data.get("rollbackStatus") != "restored-and-verified" or len(data.get("scenarios", [])) != 1):
        raise ValueError("Q1 review requires the restored raw-campaign SQL-only trial.")
    scenario = data["scenarios"][0]
    documents = scenario.get("nativeGrounding", {}).get("documents", [])
    if len(documents) != 1 or documents[0].get("metadata") != "text/csv":
        raise ValueError("Q1 trial did not return exactly one SQL CSV document.")
    reader = csv.DictReader(io.StringIO(documents[0]["content"]))
    if tuple(reader.fieldnames or ()) != COLUMNS:
        raise ValueError("Q1 trial CSV columns do not match the baseline contract.")
    rows = list(reader)
    requests = scenario["requests"]
    if len(requests) < 2 or requests[-2].get("method") != "POST" or requests[-1].get("method") != "DELETE":
        raise ValueError("Q1 trial does not contain a bounded response/cleanup window.")
    start = datetime.fromisoformat(requests[-2]["startedAt"])
    end = datetime.fromisoformat(requests[-1]["startedAt"])
    if start.tzinfo is None or end.tzinfo is None or not timedelta(0) < end - start < timedelta(minutes=10):
        raise ValueError("Q1 trial request window is invalid.")
    return data, rows, start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def compare(actual, baseline):
    def keyed(rows):
        result = {}
        for row in rows:
            key = row["campaign_id"]
            if not key or key in result:
                raise ValueError("Duplicate or missing campaign ID.")
            result[key] = row
        return result

    a, b = keyed(actual), keyed(baseline)
    differences = []
    for key in sorted(a.keys() | b.keys()):
        if key not in a or key not in b:
            differences.append({"campaign_id": key, "field": "row", "reason": "missing"})
            continue
        for column in COLUMNS[1:]:
            left, right = a[key][column], b[key][column]
            try:
                if column == "approval_rate_pct":
                    equal = Decimal(str(left)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) == Decimal(str(right))
                elif column in COLUMNS[2:-1]:
                    equal = Decimal(str(left)) == Decimal(str(right))
                else:
                    equal = left == right
            except InvalidOperation as error:
                raise ValueError("Non-numeric Q1 metric in CSV or baseline.") from error
            if not equal:
                differences.append({"campaign_id": key, "field": column, "actual": str(left), "baseline": str(right)})
    return {"actualRows": len(a), "baselineRows": len(b), "differences": differences,
            "matches": bool(a) and not differences, "rateComparison": "actual rounded to two decimals"}


def history(cursor, account, start, end):
    cursor.execute(
        "SELECT TOP (21) CONVERT(varchar(33), submit_time, 126), status, row_count, distributed_statement_id, "
        "DATALENGTH(command), CAST(SUBSTRING(command,1,4000) AS varchar(4000)), "
        "CAST(SUBSTRING(command,4001,4000) AS varchar(4000)), "
        "CAST(SUBSTRING(command,8001,4000) AS varchar(4000)), "
        "CAST(SUBSTRING(command,12001,4000) AS varchar(4000)) "
        "FROM queryinsights.exec_requests_history WHERE LOWER(login_name) IN (?, ?) "
        "AND submit_time >= ? AND submit_time <= ? AND command LIKE '%workshop_payments%' "
        "AND command NOT LIKE '%queryinsights.exec_requests_history%' ORDER BY submit_time",
        (account, "azuread\\" + account, start.replace(tzinfo=None), end.replace(tzinfo=None)),
    )
    rows = cursor.fetchall()
    if len(rows) > 20:
        raise ValueError("SQL history has more than 20 candidate statements; refusing an incomplete comparison.")
    result = []
    for submitted, status, count, statement_id, length, *parts in rows:
        if not isinstance(length, int) or length <= 0 or length > 16000:
            raise ValueError("SQL statement is empty or too long for complete bounded retrieval.")
        command = "".join(p if isinstance(p, str) else bytes(p).decode("utf-8") if p is not None else "" for p in parts)
        if not command or re.search(r"\b(?:password|client_secret|access_token|authorization|credential)\b|\S+@\S+\.\S+", command, re.I):
            raise ValueError("SQL statement is empty or may contain sensitive information.")
        result.append({"submittedAt": submitted, "status": status, "rowCount": count,
                       "statementId": str(UUID(str(statement_id))), "sql": command})
    return result


def run(path):
    trial, rows, start, end = trial_data(path)
    knowledge = foundry_knowledge.KnowledgeTarget.from_environment(include_data_agents=True)
    if trial.get("diagnosticSourceSubset") != [knowledge.sql_agent.source]:
        raise ValueError("Q1 trial SQL source differs from the currently configured source.")
    if knowledge.sql_agent.artifact != str(UUID(os.environ.get("FABRIC_LAKEHOUSE_ID", ""))):
        raise auth.AzureContextError("Q1 comparison requires the SQL Data Agent's exact Lakehouse.")
    operator = auth.require_fabric_identity()
    query = run_track4_demo._agent_query_identity(knowledge.workiq)
    foundry_data_agent.verify_target(operator, knowledge.sql_agent)
    server, database = run_track4_demo._fabric_ready(operator)
    with live_demo._fabric_connection(azure=operator, target=(server, database), label="Q1 history") as (connection, _):
        candidates = history(connection.cursor(), query.account, start, end)
    baseline = live_demo._fabric_query("Q1", azure=query, target=(server, database))
    comparison = compare(rows, baseline["rows"])
    return {"status": "collected", "trial": str(path), "comparison": comparison,
            "historyCandidates": candidates, "correlation": "time and query-user only; not request-ID proof",
            "cloudConfigurationChanged": False, "agentModified": False, "fullDemoVerified": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trial-report", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    args.output_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
    try:
        result = run(args.trial_report)
    except run_track4_demo.OPERATION_ERRORS as error:
        result = {"status": "blocked", "error": str(error), "fullDemoVerified": False}
    path = args.output_dir / "review.json"
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
        file.write("\n")
    print(json.dumps({"status": result["status"], "report": str(path)}))
    return 0 if result["status"] == "collected" else 1


if __name__ == "__main__":
    raise SystemExit(main())
