"""Recheck without prompts; cloud changes require an explicit, scoped action."""

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import browser_auth, env_config, provision_workiq_auth, setup_demo, sql_runtime
from wizard.state import Journal

ROOT = Path(__file__).resolve().parents[1]
ACTIONS = ("run", "check", "test", "preflight", "track3", "track4", "track4-direct", "track4-diagnose",
           "track4-reasoning", "track4-replay", "track4-internals", "track4-account",
           "track4-parameters", "track4-completion", "track4-models", "track4-model-trial", "track4-sources",
           "track4-source-trial",
           "capacity-diagnose", "fabric-query-access", "fabric-mcp-permissions", "q1-review", "verify")
LIVE_ACTIONS = {"run", "preflight", "track3", "track4", "track4-diagnose", "track4-reasoning",
                "track4-replay", "track4-internals", "track4-account", "track4-parameters",
                "track4-completion", "track4-models", "track4-model-trial", "track4-sources", "track4-source-trial",
                "capacity-diagnose", "fabric-query-access", "fabric-mcp-permissions", "q1-review", "verify"}
LIVE_ACTIONS.update({"track4-direct", "track4-direct-workiq", "track4-direct-five"})
CONFIG_FILES = (
    ".env", "track2/provision_state.local.json", "track2/publish-config.provisioned.local.json",
    "track3/foundry.provisioned.local.json",
)


def configuration(original):
    values = dict(original)
    env_config.load_env(ROOT / ".env", environ=values)
    snapshot = {
        "settings": {key: values[key] for key in env_config.CONFIG_KEYS if key in values},
        "files": {
            name: hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
            for name in CONFIG_FILES for path in (ROOT / name,)
        },
    }
    digest = hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()
    return values, digest


def commands(args, python, directory):
    steps = []
    if args.action in {"run", "check"}:
        steps.append(("check", [python, "-m", "tools.run_demo", "check"]))
    if args.action in {"run", "test"}:
        if args.test:
            steps.append(("tests", [python, "-m", "unittest", *args.test]))
        else:
            steps += [
                ("tests", [python, "-m", "unittest", "discover", "-s", "tests"]),
                ("wizard-tests", [python, "-m", "unittest", "discover", "-s", "wizard/tests"]),
            ]
    if args.action in {"run", "preflight"}:
        steps.append(("preflight", [
            python, "-m", "tools.run_track4_demo", "--preflight-only",
            "--output-dir", str(directory / "preflight"),
        ]))
    if args.action == "track3":
        command = [
            python, "-m", "tools.run_track3_daily_briefing",
            "--profile", "demo" if args.scenario else "all",
            "--provisioned-config", str(ROOT / "track3/foundry.provisioned.local.json"),
            "--output-dir", str(directory / "track3"),
        ]
        if args.scenario:
            command += ["--scenario", args.scenario]
        steps.append(("track3", command))
    if args.action == "track4":
        command = [
            python, "-m", "tools.run_track4_demo",
            "--output-dir", str(directory / "track4"),
        ]
        if args.scenario:
            command += ["--scenario", args.scenario]
        steps.append(("track4", command))
    if args.action == "track4-direct":
        for scope in ("workiq", "five"):
            steps.append((f"track4-direct-{scope}", [
                python, "-m", "tools.track4_direct_retrieve", "--scope", scope,
                "--scenario", args.scenario or "Q1",
            ]))
    if args.action in {"track4-diagnose", "track4-reasoning", "track4-replay", "track4-completion"}:
        command = [
            python, "-m", "tools.diagnose_track4_agent", "--scenario", args.scenario or "Q1",
            "--output-dir", str(directory / "track4-diagnostic"),
        ]
        if args.action == "track4-reasoning":
            command.append("--reasoning-contexts")
        if args.action == "track4-replay":
            command.append("--stateless-history")
        if args.action == "track4-completion":
            command.append("--agent-completion")
        steps.append((args.action, command))
    if args.action == "track4-account":
        steps.append((args.action, [
            python, "-m", "tools.diagnose_track4_agent", "--account-route",
            "--output-dir", str(directory / "track4-diagnostic"),
        ]))
    if args.action == "track4-parameters":
        steps.append((args.action, [
            python, "-m", "tools.diagnose_track4_agent", "--parameter-alternatives",
            "--output-dir", str(directory / "track4-diagnostic"),
        ]))
    if args.action == "capacity-diagnose":
        steps.append((args.action, [
            python, "-m", "tools.diagnose_foundry_routes", "--capacity-history",
            "--output-dir", str(directory / "capacity-diagnostic"),
        ]))
    if args.action == "fabric-mcp-permissions":
        command = [
            python, "-m", "tools.diagnose_foundry_routes", "--published-sql-permissions",
            "--output-dir", str(directory / "fabric-mcp-permissions"),
        ]
        if args.sql_probe:
            command += ["--sql-probe", args.sql_probe]
        steps.append((args.action, command))
    if args.action == "q1-review":
        steps.append((args.action, [
            python, "-m", "tools.review_q1_diagnostic", "--trial-report", args.trial_report,
            "--output-dir", str(directory / "q1-review"),
        ]))
    if args.action == "track4-models":
        steps.append((args.action, [
            python, "-m", "tools.diagnose_foundry_routes", "--model-inventory", args.model,
            "--output-dir", str(directory / "model-inventory"),
        ]))
    if args.action == "track4-model-trial":
        command = [
            python, "-m", "tools.trial_track4_model", "--model", args.model,
            "--model-version", args.model_version, "--capacity", str(args.capacity),
            "--output-dir", str(directory / "model-trial"),
        ]
        if args.apply:
            command.append("--apply")
        steps.append((args.action, command))
    if args.action == "track4-sources":
        steps.append((args.action, [
            python, "-m", "tools.diagnose_track4_agent", "--source-contract",
            "--model", args.model, "--agent-version", args.agent_version,
            "--scenario", args.scenario or "Q1", "--output-dir", str(directory / "source-diagnostic"),
        ]))
    if args.action == "track4-source-trial":
        command = [
            python, "-m", "tools.trial_track4_sources", "--model", args.model,
            "--agent-version", args.agent_version, "--source-variant", args.source_variant,
            "--scenario", args.scenario or "Q1", "--output-dir", str(directory / "source-trial"),
        ]
        if args.apply:
            command.append("--apply")
        if args.sql_probe:
            command += ["--sql-probe", args.sql_probe]
        steps.append((args.action, command))
    if args.action == "track4-internals":
        command = [
            python, "-m", "tools.diagnose_foundry_routes", "--output-dir", str(directory / "track4-internals"),
        ]
        for identifier in args.request_id:
            command += ["--request-id", identifier]
        steps.append((args.action, command))
    if args.action == "fabric-query-access":
        command = [
            python, "-m", "tools.provision_fabric_query_access",
            "--output-dir", str(directory / "fabric-query-access"),
        ]
        if args.apply:
            command.append("--apply")
        if args.onelake_tables:
            command.append("--onelake-tables")
        if args.refresh_sql_metadata:
            command.append("--refresh-sql-metadata")
        if args.sql_security_check:
            command.append("--sql-security-check")
        steps.append((args.action, command))
    if args.action in {"run", "verify"}:
        steps.append(("verify", [
            python, "-m", "tools.run_demo", "verify", "--include-native-workiq",
            "--output-dir", str(directory / "verification"),
        ]))
    return steps


def runtime(environment):
    if not shutil.which("az", path=environment.get("PATH", os.defpath)):
        raise ValueError("Azure CLI is missing; no installation or login was started.")
    environment = sql_runtime.environment(environment)
    candidates = (
        Path(sys.executable), ROOT / ".venv/bin/python", ROOT / "wizard/.state/runtime/bin/python",
    )
    for candidate in dict.fromkeys(candidates):
        if not candidate.is_file():
            continue
        try:
            probe = subprocess.run(
                [str(candidate), "-c", "import azure.identity, certifi, msal, msal_extensions, mssql_python"],
                cwd=ROOT, env=environment, stdin=subprocess.DEVNULL,
                capture_output=True, check=False, timeout=30,
            )
        except subprocess.TimeoutExpired as error:
            raise ValueError(f"Dependency imports timed out for {candidate}; no installation was started.") from error
        if probe.returncode == 0:
            return str(candidate), environment
        print(f"Dependency imports failed for {candidate}: "
              f"{probe.stderr.decode(errors='replace').strip()}", file=sys.stderr)
    raise ValueError(
        "No existing Python runtime passed the demo dependency imports. "
        "Use an already prepared environment or install requirements.txt separately; "
        "the development wizard never installs packages or asks for input."
    )


def stage(name, command, environment, directory):
    path = directory / (name + ".stdout.log")
    print("\n$ " + shlex.join(command), flush=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as output:
        completed = subprocess.run(
            command, cwd=ROOT, env=environment, stdin=subprocess.DEVNULL,
            stdout=output, check=False,
        )
    row = {
        "stage": name, "exitCode": completed.returncode,
        "status": "succeeded" if completed.returncode == 0 else "incomplete",
        "stdout": str(path.relative_to(ROOT)),
    }
    if completed.returncode == 0 and name in {"check", "preflight", "track3", "track4", "verify", "fabric-query-access",
                                             "track4-direct-workiq", "track4-direct-five"}:
        try:
            result = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise ValueError(f"{name} returned no valid JSON result; inspect {row['stdout']}.") from error
        expected = {"ready"} if name == "preflight" else (
            {"planned", "succeeded"} if name == "fabric-query-access" else {"succeeded"}
        )
        if not isinstance(result, dict) or result.get("status") not in expected:
            raise ValueError(f"{name} did not confirm {'/'.join(sorted(expected))}; inspect {row['stdout']}.")
        if name == "fabric-query-access" and "--apply" in command and result["status"] != "succeeded":
            raise ValueError("Fabric query-user access was not confirmed after --apply.")
        if name == "verify" and (
            result.get("track4Mode") != "live" or not isinstance(result.get("tracks"), dict)
            or set(result["tracks"]) != {"track1", "track2", "track3", "track4"}
            or any(not isinstance(value, dict) or value.get("status") != "succeeded"
                   for value in result["tracks"].values())
        ):
            raise ValueError("Verification did not confirm all four live tracks; no demo success was recorded.")
    print(f"{name}: {row['status']} (exit {row['exitCode']}); output: {row['stdout']}", flush=True)
    return row


def execute(args, original):
    values, digest = configuration(original)
    if args.action in LIVE_ACTIONS and not (ROOT / ".env").is_file():
        raise ValueError("The saved .env is missing; no initialization or account selection was started.")
    automatic_auth = {
        browser_auth.WIZARD_USER_SIGNIN: "0", provision_workiq_auth.WIZARD_ADMIN_SIGNIN: "0",
    }
    environment = values | automatic_auth
    offline = {key: value for key, value in original.items() if key not in env_config.CONFIG_KEYS
               and key not in {"GRAPH_ACCESS_TOKEN", "GRAPH_M365_QUERY_ACCESS_TOKEN",
                               provision_workiq_auth.ADMIN_TOKEN}} | automatic_auth
    parent = ROOT / "outputs/dev-wizard"
    if (ROOT / "outputs").is_symlink() or parent.is_symlink():
        raise ValueError("Development wizard output directories must not be symbolic links.")
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    parent.chmod(0o700)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    directory = parent / stamp
    directory.mkdir(mode=0o700)
    path = directory / "report.json"
    report = {
        "mode": "development-wizard", "action": args.action, "status": "running",
        "startedAt": datetime.now(timezone.utc).isoformat(),
        "configurationDigest": digest, "interactive": False, "provisioning": args.apply,
        "fullDemoVerified": False, "steps": [],
    }
    setup_demo._save_report(path, report)
    active = "runtime"
    try:
        python = sys.executable
        if args.action in LIVE_ACTIONS:
            python, environment = runtime(environment)
        for name, command in commands(args, python, directory):
            active = name
            if configuration(original)[1] != digest:
                raise ValueError("Saved configuration changed during this run; no next stage was started.")
            row = stage(name, command, environment if name in LIVE_ACTIONS else offline, directory)
            report["steps"].append(row)
            setup_demo._save_report(path, report)
            if configuration(original)[1] != digest:
                raise ValueError("Saved configuration changed during execution; results are not current proof.")
            if row["exitCode"]:
                report.update(status="incomplete", failedStage=name)
                return 1
        report.update(status="succeeded", fullDemoVerified=args.action in {"run", "verify"})
        return 0
    except (ValueError, OSError) as error:
        report.update(status="blocked", failedStage=active, error=str(error))
        print(f"Development wizard blocked: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        report.update(status="interrupted", failedStage=active)
        print("Development wizard interrupted; existing configuration and wizard progress are preserved.", file=sys.stderr)
        return 130
    finally:
        report["finishedAt"] = datetime.now(timezone.utc).isoformat()
        setup_demo._save_report(path, report)
        print(json.dumps({
            "status": report["status"], "action": args.action,
            "fullDemoVerified": report["fullDemoVerified"], "report": str(path),
        }), flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "The original interactive setup wizard is available explicitly as python3 -m wizard.backup. "
        "This wizard uses saved configuration and does not initialize or resume deployment."
    ))
    parser.add_argument("action", choices=ACTIONS, nargs="?", default="run")
    parser.add_argument("--plan", action="store_true", help="Display commands without files, login or service calls.")
    parser.add_argument("--test", action="append", metavar="UNITTEST_NAME",
                        help="With run/test, run a focused unittest module, class or case; repeat to combine.")
    parser.add_argument("--scenario", choices=[f"Q{i}" for i in range(1, 6)],
                        help="With track3/track4, select a demo question; Track 4 diagnostics default to Q1.")
    parser.add_argument("--request-id", action="append", default=[],
                        help="With track4-internals, restrict telemetry to a known correlation UUID; repeat up to 20 times.")
    parser.add_argument("--model", help="With track4-models/model-trial, select this model in the saved answer account.")
    parser.add_argument("--agent-version", help="With source diagnostics/trials, pin this verified existing agent version.")
    parser.add_argument("--source-variant", choices=("instructions", "medium", "sql-description", "sql-only", "sql-only-agent-endpoint",
                                                    "sql-only-view-definition",
                                                   "sql-only-operator", "graph-only", "graph-only-operator",
                                                   "ontology-only", "workiq-only", "web-only", "without-workiq", "sql-graph", "ontology-web",
                                                   "five-source-operator",
                                                   "discard-header-trial"),
                        help="With track4-source-trial, select a reversible KB/SQL-metadata comparison or exact abandoned-trial cleanup.")
    parser.add_argument("--sql-probe", choices=("order-count", "sql-permissions", "onelake-role-count", "q1-raw-campaign"),
                        help="With SQL-only Q1 trials or fabric-mcp-permissions, select an allowlisted read-only question.")
    parser.add_argument("--trial-report", help="With q1-review, use a saved raw-campaign SQL-only trial report.")
    parser.add_argument("--onelake-tables", action="store_true",
                        help="With fabric-query-access, also grant read-only Tables access in the existing SQL Lakehouse.")
    parser.add_argument("--refresh-sql-metadata", action="store_true",
                        help="With fabric-query-access, refresh workshop SQL metadata without table recreation.")
    parser.add_argument("--sql-security-check", action="store_true",
                        help="With fabric-query-access, inspect SQL identities/permissions and security/history metadata; no business rows.")
    parser.add_argument("--model-version", help="With track4-model-trial, require this exact catalog version.")
    parser.add_argument("--capacity", type=int, help="With track4-model-trial, preserve this reviewed GlobalStandard capacity.")
    parser.add_argument("--apply", action="store_true",
                        help="Apply an explicit model/source trial or selected Fabric query-user access/metadata action.")
    args = parser.parse_args(argv)
    if (args.action == "q1-review") != (args.trial_report is not None):
        parser.error("--trial-report is required only with q1-review.")
    if (args.action in {"track4-models", "track4-model-trial", "track4-sources", "track4-source-trial"}) != (args.model is not None) or (
        args.model is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", args.model)
    ):
        parser.error("--model requires a model/source diagnostic or trial and a model identifier.")
    if (args.action in {"track4-sources", "track4-source-trial"}) != (args.agent_version is not None) or (
        args.agent_version is not None and not re.fullmatch(r"[0-9]{1,12}", args.agent_version)
    ):
        parser.error("--agent-version requires track4-sources/source-trial and a numeric version.")
    if (args.action == "track4-source-trial") != (args.source_variant is not None):
        parser.error("--source-variant is required only with track4-source-trial.")
    if args.sql_probe:
        source_probe = args.action == "track4-source-trial" and args.source_variant in {
            "sql-only", "sql-only-operator", "sql-only-agent-endpoint", "sql-only-view-definition",
        } and args.scenario in {None, "Q1"}
        mcp_probe = args.action == "fabric-mcp-permissions"
        if not source_probe and not mcp_probe:
            parser.error("--sql-probe requires a SQL-only Q1 source trial or fabric-mcp-permissions.")
    if args.onelake_tables and args.action != "fabric-query-access":
        parser.error("--onelake-tables requires fabric-query-access.")
    if args.refresh_sql_metadata and args.action != "fabric-query-access":
        parser.error("--refresh-sql-metadata requires fabric-query-access.")
    if args.sql_security_check and args.action != "fabric-query-access":
        parser.error("--sql-security-check requires fabric-query-access.")
    if args.action == "track4-model-trial":
        if (not args.model_version or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", args.model_version)
                or args.capacity is None or args.capacity < 1):
            parser.error("track4-model-trial requires --model-version and positive --capacity.")
    elif args.model_version is not None or args.capacity is not None or (
        args.apply and args.action not in {"track4-source-trial", "fabric-query-access"}
    ):
        parser.error("--model-version/--capacity require track4-model-trial; --apply also permits source trials or fabric-query-access.")
    if args.test and (args.action not in {"run", "test"} or any(
        not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", name, flags=re.ASCII) for name in args.test
    )):
        parser.error("--test requires run/test and dotted unittest names, not commands or options.")
    if args.scenario and args.action not in {
        "track3", "track4", "track4-direct", "track4-diagnose", "track4-reasoning", "track4-replay", "track4-completion", "track4-sources",
        "track4-source-trial",
    }:
        parser.error("--scenario requires track3, track4 or a Track 4 diagnostic action.")
    if args.request_id and (args.action != "track4-internals" or len(args.request_id) > 20 or any(
        not re.fullmatch(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", identifier)
        for identifier in args.request_id
    )):
        parser.error("--request-id requires track4-internals and at most 20 correlation UUIDs.")
    if args.plan:
        print(json.dumps({
            "mode": "development-plan", "action": args.action, "interactive": False, "provisioning": False,
            "defaults": "Current .env, process configuration overrides and existing local demo targets.",
            "steps": [{"stage": name, "command": command} for name, command in commands(
                args, sys.executable, Path("outputs/dev-wizard/<run>"),
            )],
        }, indent=2))
        return 0
    try:
        with Journal(ROOT / "wizard/.state").lock():
            return execute(args, dict(os.environ))
    except (ValueError, OSError) as error:
        print(f"Development wizard blocked: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
