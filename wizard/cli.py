"""Guide real sign-in, configuration, approved deployment, and live verification."""

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlencode
from uuid import UUID, uuid4

from tools import azure_demo_auth as auth, browser_auth, demo_environment, env_config, live_demo
from tools import provision_workiq_auth as workiq_auth, provision_workiq_billing as billing, run_demo, setup_demo
from tools import sql_runtime, workiq_billing
from tools import provision_fabric_capacity, single_tenant
from wizard.state import Journal, STEPS

ROOT = Path(__file__).resolve().parents[1]
LABELS = {
    "login": "Reuse pinned administrator and query-user sessions or sign in initially",
    "topology": "Verify the single-tenant default or an explicitly configured legacy topology",
    "workspace": "Select the administrator's subscription, resource group, Fabric F2 and workspace targets",
    "workiq": "Review provisioning-app consent and approved billing inputs",
    "providers": "Check and explicitly register required Azure providers",
    "deploy": "Review all targets, approve setup, and verify all four live tracks",
}
BOOTSTRAP = """Manual administrator prerequisite (no client secret):
  Initial Work IQ activation requires an authorized Global Administrator.
  Entra admin center -> App registrations -> New registration -> single tenant.
  Add a Mobile and desktop platform with http://localhost for browser sign-in.
  Review and grant Microsoft Graph delegated permissions for directory/apps/users:
    User.Read, Directory.Read.All, Application.ReadWrite.All,
    CopilotCostManagement-Policy.Read.All,
    CopilotCostManagement-UserData.Read.All.
  Only for managed billing creation/linking:
    CopilotCostManagement-Policy.ReadWrite.All,
    CopilotCostManagement-Assignment.ReadWrite.All.
  Also approve Group.ReadWrite.All for new groups, and
  DelegatedPermissionGrant.ReadWrite.All for explicit consent writes.
  Add LicenseAssignment.ReadWrite.All only for approved purchased-license assignment.
  User.ReadWrite.All is required only for creating a user or setting usageLocation;
  pinned existing AdilE reuse requests directory/user reads, not user-write access.
  If a separate authorized admin CLI session already has consent-management access:
    python3 -m wizard.consent --client-id <client-uuid>  (read-only review)
    python3 -m wizard.backup --resume --review-consent         (explicit approval and resume)
  Initial trust, directory roles, MFA and Conditional Access remain administrator gates.
  Copy the APPLICATION (client) ID, not an object ID or a Track 2 app ID.
  This bootstrap app is separate from the Work IQ API/query apps created later.
  https://entra.microsoft.com/
  New managed billing requires an approved enabled Azure subscription in the M365
  tenant. Approved setup can create a missing billing resource group in eastus;
  the B Search subscription is not substituted.
  Existing-effective reuse only reads the actual policy and never changes billing.
  It requests Policy.Read.All and UserData.Read.All, not billing/group write scopes.
  No monthly credits limit is assumed. A credits limit is not an Azure spending cap.
"""

TRACK_PLAN = """Four-track setup and verification scope:

Track 1 - Fabric IQ
  Setup: approved Azure Fabric F2/workspace, Lakehouse tables, Ontology
         and a materialized GraphModel.
  Verify: 14 CSV-backed tables, fixed SQL Q1-Q5, native Ontology retrieval
          and direct relationship GQL.

Track 2 - Work IQ
  Setup: publisher app/consent and SharePoint, OneDrive, Outlook and Teams
         content; reviewed consent/sharing for the pinned non-admin query user.
  Verify: published content and Microsoft Search functionality, including
          Teams, using the configured publisher/query identities.
  Access-control implementation and validation are outside this demo.

Track 3 - Web IQ
  Setup: approved Foundry model and Responses API web_search configuration.
  Verify: public-web evidence and citations for workshop and demo scenarios;
          enterprise content is not intentionally sent to public-web search.

Track 4 - Foundry IQ
  Setup: a pinned remote Foundry Prompt Agent and a five-source Knowledge Base:
         SQL/Graph Data Agents plus Work/Fabric/Web Knowledge Sources.
         Approved setup prepares the answer-account project/system identity,
         minimum roles and native KB MCP connection; no App Service.
  Verify: Q1-Q5 grounded answer synthesis by the same remote agent;
          source/metric evidence and Work IQ assertion forwarding remain
          unverified without returned records. Direct SQL/GQL is diagnostic-only.

All four tracks must pass live verification; local CSV checks, sign-in or
partial evidence alone do not complete the demo.
"""

PLAN_TEXT = {
    "en": {
        "labels": LABELS,
        "tracks": TRACK_PLAN,
        "bootstrap": BOOTSTRAP,
        "notes": (
            "M365-only mode: --m365 prepares and verifies Track 2 only, using IQ_WORKIQ_ACCOUNT.",
            "Full wizard deployment also guides Track 2 preparation before final verification.",
            "No files, logins or cloud changes. Start with python3 -m wizard.backup in an interactive terminal;",
            "use python3 -m wizard.backup --resume when saved progress already exists.",
        ),
    },
    "ko": {
        "labels": {
            "login": "저장된 관리자·조회 사용자 세션 재사용 또는 최초 로그인",
            "topology": "단일 테넌트 기본 구성 또는 명시적으로 지정한 기존 구성 확인",
            "workspace": "관리자 구독·리소스 그룹·Fabric F2·작업 영역 대상 선택",
            "workiq": "프로비저닝 앱 동의와 승인된 Work IQ 과금 설정 검토",
            "providers": "필요한 Azure 리소스 공급자 확인 및 승인 후 등록",
            "deploy": "모든 대상 검토·구성 승인 후 네 트랙 실제 검증",
        },
        "tracks": """네 트랙의 구성·검증 범위:

트랙 1 - Fabric IQ
  구성: 승인된 Azure Fabric F2·작업 영역, Lakehouse 테이블, Ontology,
        구체화된 GraphModel을 준비합니다.
  검증: CSV 기반 테이블 14개, 고정 SQL Q1-Q5, 네이티브 Ontology 검색,
        직접 GQL 관계 조회를 확인합니다.

트랙 2 - Work IQ
  구성: 게시자 앱·동의와 SharePoint·OneDrive·Outlook·Teams 콘텐츠를 준비하고,
        고정된 일반 조회 사용자의 동의·공유를 검토합니다.
  검증: 설정된 게시자·조회 사용자로 게시 내용과 Teams를 포함한
        Microsoft Search 기능을 확인합니다.
  접근 제어 기능의 구현·검증은 이 데모의 범위에 포함하지 않습니다.

트랙 3 - Web IQ
  구성: 승인된 Foundry 모델과 Responses API의 web_search를 준비합니다.
  검증: 워크숍·데모 시나리오의 공개 웹 근거와 인용을 확인합니다.
        기업 콘텐츠를 공개 웹 검색에 의도적으로 보내지 않습니다.

트랙 4 - Foundry IQ
  구성: 원격 Foundry Prompt Agent와 5원천 KB에 SQL/Graph Data Agent,
        Work/Fabric/Web 원천을 연결하고 기존 Search·인증을 사용합니다.
        승인 후 기존 답변 계정 아래 프로젝트/시스템 ID·최소 역할·
        네이티브 KB MCP 연결을 준비하며 App Service는 만들지 않습니다.
  검증: 같은 원격 에이전트가 Q1-Q5에 답변합니다. 원천/지표 기록이 없으면
        엄격한 검증은 미검증이며 Work IQ assertion 전달도 별도 확인합니다.
        직접 SQL/GQL 경로는 진단 전용이며 전체 완료에서 제외합니다.

네 트랙 모두 실제 검증을 통과해야 합니다. 로컬 CSV 검사·로그인 성공·
일부 근거만으로 전체 데모를 완료 처리하지 않습니다.
""",
        "bootstrap": """관리자 사전 준비 (클라이언트 비밀 불필요):
  최초 Work IQ 활성화에는 권한이 있는 전역 관리자가 필요합니다.
  Entra 관리 센터 -> 앱 등록 -> 새 등록 -> 단일 테넌트를 선택합니다.
  브라우저 로그인을 위해 모바일 및 데스크톱 플랫폼에 http://localhost를 추가합니다.
  디렉터리·앱·사용자용 Microsoft Graph 위임 권한을 검토하고 동의합니다:
    User.Read, Directory.Read.All, Application.ReadWrite.All,
    CopilotCostManagement-Policy.Read.All,
    CopilotCostManagement-UserData.Read.All.
  관리형 과금 정책을 생성·연결할 때만 다음 권한이 필요합니다:
    CopilotCostManagement-Policy.ReadWrite.All,
    CopilotCostManagement-Assignment.ReadWrite.All.
  새 그룹 생성에는 Group.ReadWrite.All,
  명시적인 동의 쓰기에는 DelegatedPermissionGrant.ReadWrite.All을 승인합니다.
  승인된 구매 라이선스 할당에만 LicenseAssignment.ReadWrite.All을 추가합니다.
  User.ReadWrite.All은 사용자 생성 또는 usageLocation 설정에만 필요합니다.
  고정된 기존 AdilE 재사용은 디렉터리·사용자 읽기를 요청하며 사용자 쓰기를 요청하지 않습니다.
  별도로 승인된 관리자 CLI 세션에 동의 관리 권한이 있다면 다음을 실행합니다:
    python3 -m wizard.consent --client-id <client-uuid>  (읽기 전용 검토)
    python3 -m wizard.backup --resume --review-consent         (명시적 승인 후 재개)
  최초 앱 신뢰·디렉터리 역할·MFA·조건부 액세스는 관리자가 충족해야 합니다.
  개체 ID나 트랙 2 앱 ID가 아닌 애플리케이션(클라이언트) ID를 복사합니다.
  이 초기 프로비저닝 앱은 이후 생성하는 Work IQ API·조회 앱과 별개입니다.
  https://entra.microsoft.com/
  새 관리형 과금에는 M365 테넌트의 승인된 활성 Azure 구독이 필요합니다.
  승인된 구성은 없는 과금 리소스 그룹을 eastus에 생성할 수 있습니다.
  기존 분리 구성의 B Search 구독으로 대신하지 않습니다.
  기존 유효 정책 재사용은 실제 정책을 읽기만 하며 과금을 변경하지 않습니다.
  과금·그룹 쓰기가 아닌 Policy.Read.All과 UserData.Read.All을 요청합니다.
  월 크레딧 한도를 임의로 가정하지 않습니다. 크레딧 한도는 Azure 전체 지출 상한이 아닙니다.
""",
        "notes": (
            "M365 전용 모드: --m365는 IQ_WORKIQ_ACCOUNT로 트랙 2만 준비·검증합니다.",
            "전체 위저드도 최종 검증 전에 트랙 2의 사용자 동의·공유를 준비합니다.",
            "파일 저장·로그인·클라우드 변경 없이 계획만 표시합니다. 새 환경은 대화형 터미널에서",
            "python3 -m wizard.backup으로 시작하고, 진행 기록이 있으면 python3 -m wizard.backup --resume을 사용하세요.",
        ),
    },
}


class Paused(ValueError):
    """The operator deliberately stopped before the next operation."""


def _input(label, default=None):
    answer = input(label + (f" [{default}]" if default else "") + ": ").strip()
    if answer.casefold() in ("q", "quit"):
        raise Paused("Paused at the operator's request.")
    return answer or default or ""


def _yes(label):
    return _input(label + " [y/N]").casefold() in ("y", "yes")


def _uuid(label, default=None):
    return str(UUID(_input(label, default)))


def _choose(items, label):
    for index, (_, description) in enumerate(items, 1):
        print(f"  {index}. {description}")
    answer = _input(label + " (number; q to pause)")
    if not answer.isascii() or not answer.isdigit() or not 1 <= int(answer) <= len(items):
        raise ValueError("Choose one of the displayed numbers; nothing was selected automatically.")
    return items[int(answer) - 1][0]


def _values():
    result = {}
    env_config.load_env(ROOT / ".env", environ=result)
    return result


def _digest():
    values = _values()
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode("utf-8")).hexdigest()


@contextmanager
def _configuration(values, original):
    before = dict(os.environ)
    os.environ.clear()
    os.environ.update(original)
    os.environ.update(values)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(before)


def _save_settings(before, settings, original):
    snapshot = {key: before.get(key, "") for key in env_config.CONFIG_KEYS}
    env_config.write_env_defaults(
        snapshot | settings, ROOT / ".env", environ=original, fill_empty=True,
        replace_existing=snapshot,
    )


def _fabric_list(collection, token):
    return auth.fabric_collection(collection, token)


class Wizard:
    def __init__(self, journal, original):
        self.journal = journal
        self.original = original | {
            workiq_auth.WIZARD_ADMIN_SIGNIN: "1", browser_auth.WIZARD_USER_SIGNIN: "1",
        }
        self.python = sys.executable
        self.consent_options = None

    @property
    def preferences(self):
        return self.journal.data["preferences"]

    def _run(self, *command):
        print("\n$ " + shlex.join(command), flush=True)
        return subprocess.run(command, cwd=ROOT, env=self.original, check=False).returncode

    def module(self, name, *arguments):
        code = self._run(self.python, "-m", name, *arguments)
        if code:
            raise ValueError(f"{name} exited with code {code}. Fix the reported prerequisite, then use --resume.")

    def _configure_sql_runtime(self):
        self.original = sql_runtime.environment(self.original, output=sys.stdout)

    def preflight(self):
        if sys.version_info < (3, 10) or env_config.fcntl is None:
            raise ValueError("Use Python 3.10+ on macOS/Linux.")
        if not shutil.which("az"):
            raise ValueError("Install Azure CLI first: https://learn.microsoft.com/cli/azure/install-azure-cli")
        self._configure_sql_runtime()
        candidates = [
            Path(sys.executable), ROOT / ".venv/bin/python",
            self.journal.directory / "runtime/bin/python",
        ]
        probe = "import azure.identity, certifi, msal, msal_extensions, mssql_python"
        for candidate in candidates:
            if candidate.is_file() and subprocess.run(
                [str(candidate), "-c", probe], cwd=ROOT, env=self.original,
                capture_output=True, check=False,
            ).returncode == 0:
                self.python = str(candidate)
                break
        else:
            print("Runtime dependency imports failed. The wizard can install requirements.txt in its own virtualenv.")
            if not _yes("Create/use wizard/.state/runtime and install the declared runtime dependencies"):
                raise Paused("Install requirements.txt in your virtualenv, then use --resume.")
            runtime = self.journal.directory / "runtime"
            if runtime.is_symlink():
                raise ValueError("The wizard runtime must not be a symbolic link.")
            if self._run(sys.executable, "-m", "venv", str(runtime)):
                raise ValueError("Virtualenv creation failed; no system Python packages were changed.")
            self.python = str(runtime / "bin/python")
            if self._run(self.python, "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")):
                raise ValueError("Dependency installation failed. Inspect its output before resuming.")
            if self._run(self.python, "-c", probe):
                raise ValueError("Runtime imports still fail; check native SQL driver requirements in docs/SETUP.md.")
        self.module("tools.run_demo", "check")

    def login(self):
        values = _values()
        if not any(values.get(key) for key in ("IQ_AZURE_TENANT_ID", "IQ_M365_TENANT_ID")):
            print("Sign in as the administrator, then the existing non-admin query user in the same tenant.")
            name = _input("New environment name (lowercase, 3-31 characters)", "iq-demo")
            admin = _input("Administrator UPN")
            query = _input("Existing non-admin query user UPN")
            self.module("tools.demo_environment", "init", "--login", "--single-tenant", "--name", name,
                        "--admin-upn", admin, "--query-upn", query)
        else:
            print(json.dumps(demo_environment._context(values), indent=2))
            print("Existing local settings and publication receipts are preserved; no account reset is performed.")
            if not _yes("Continue with these saved identities"):
                raise Paused("For entirely new accounts, use a fresh checkout/worktree instead of deleting .env.")
            if not auth.single_tenant(values) and all(
                values.get(key, "").casefold() == values.get("IQ_M365_ADMIN_ACCOUNT", "").casefold()
                for key in ("IQ_AZURE_ACCOUNT", "IQ_M365_ACCOUNT")
            ) and values.get("IQ_AZURE_TENANT_ID") == values.get("IQ_M365_TENANT_ID"):
                if _yes("Replace legacy resource bindings with a reviewed single-tenant Work/Fabric/Web KB target"):
                    self.migrate_single_tenant(values)
            if not auth.single_tenant(values) and _yes("Refresh the existing isolated browser logins"):
                self.relogin()
        values = _values()
        demo_environment._context(values)
        if not values.get("IQ_WORKIQ_ACCOUNT") or not values.get("IQ_WORKIQ_USER_OID"):
            raise ValueError("Pin the existing separate Work IQ query user's UPN/object ID before continuing.")
        if auth.single_tenant(values):
            print("Reusing pinned CLI sessions and preparing available preapproved app sessions now.")
            self.module("tools.run_demo", "login", "all")

    def migrate_single_tenant(self, values):
        desired = single_tenant.settings(
            values, subscription=values["AZURE_OPENAI_SUBSCRIPTION"],
            admin=values["IQ_M365_ADMIN_ACCOUNT"], query=values["IQ_WORKIQ_ACCOUNT"],
            name=_input("New A resource naming prefix", "iq-demo"),
        )
        print(json.dumps({
            "cloudChanges": False,
            "changes": {key: {"before": values.get(key, ""), "after": value}
                        for key, value in desired.items() if values.get(key, "") != value},
            "preserved": ["B resources", "M365 publications", "authentication caches", "previous wizard receipts"],
        }, indent=2))
        tenant = values["IQ_M365_TENANT_ID"]
        if _input(f"Type MIGRATE {tenant} to back up and replace only these local bindings") != f"MIGRATE {tenant}":
            raise Paused("Local migration was not approved; resource bindings were preserved.")
        result = single_tenant.migrate(
            values, desired, self.original, confirm_tenant=tenant,
            backup_root=Path.home() / ".cache/microsoft-iq-demo/backups", journal=self.journal,
        )
        self.journal.data.update(report=None, resumeFrom="azure-providers", preferences={})
        print(json.dumps(result, indent=2))
        print("Local bindings migrated. New resources still require final deployment approval.")

    def relogin(self):
        if auth.single_tenant(_values()):
            self.module("tools.run_demo", "login", "all")
            return
        for profile in ("azure", "m365-publisher", "m365-admin"):
            self.module("tools.run_demo", "login", profile)
        if _values().get("IQ_FABRIC_TENANT_ID"):
            self.module("tools.run_demo", "login", "fabric")

    def m365(self):
        from wizard import m365

        self.preflight()
        path = self.journal.directory / ("m365-" + uuid4().hex + ".json")
        result = {"status": "blocked", "fullDemoVerified": False}
        try:
            with _configuration(_values(), self.original):
                result = m365.run(_values(), prompt=lambda label: _input(label.rstrip(": ")))
            return 0 if result["status"] == "succeeded" else 1
        except (Paused, EOFError, KeyboardInterrupt):
            result["status"] = "paused"
            raise
        except (ValueError, OSError, live_demo.LiveServiceError) as error:
            result["error"] = str(error)
            raise
        finally:
            run_demo._write_private_json(path, result)
            print(json.dumps({"m365": result, "report": str(path)}, ensure_ascii=False, indent=2))
            print("The full wizard's saved progress was not changed. Continue it separately with --resume.")

    def topology(self):
        values = _values()
        if auth.single_tenant(values):
            auth.validate_topology(values)
            with _configuration(values, self.original):
                identity = auth.require_separate_identity()
                identity.verify_cli(values["AZURE_OPENAI_SUBSCRIPTION"])
            print(f"Single tenant: {identity.tenant}; administrator: {identity.account}. "
                  "Fabric, Search, planning and M365 stay in this tenant.")
            return
        if not values.get("IQ_FABRIC_TENANT_ID"):
            choice = _choose([
                ("shared", "Use the Azure operator for Fabric and Search (same tenant)"),
                ("fabric", "Sign in separately for Fabric; keep A/M365 unchanged"),
            ], "Fabric account")
            if choice == "fabric":
                self.module("tools.demo_environment", "login-fabric")
                values = _values()
        fabric_tenant = values.get("IQ_FABRIC_TENANT_ID") or values["IQ_AZURE_TENANT_ID"]
        split = auth.search_uses_fabric(values)
        needs_split = fabric_tenant != values["IQ_AZURE_TENANT_ID"] or split
        if needs_split and (not split or any(not values.get(key) for key in (
            "IQ_SEARCH_SUBSCRIPTION", "IQ_KB_MODEL_RESOURCE_GROUP", "IQ_KB_MODEL_ACCOUNT",
        ))):
            if not split and any(values.get(key) for key in (
                "FOUNDRY_IQ_SEARCH_ENDPOINT", "IQ_SEARCH_PRINCIPAL_ID", "IQ_WORKIQ_FEDERATED_CREDENTIAL_ID",
            )):
                raise ValueError("Existing Search resources need explicit reconciliation before changing tenants.")
            print("Native Ontology requires Search and Fabric in the same tenant.")
            if not _yes("Keep A web/answer models and M365, and route Search/planning to Fabric B"):
                raise Paused("A cross-tenant Fabric/Search pair cannot complete native Ontology.")
            with _configuration(values, self.original):
                identity = auth.require_fabric_identity()
                subscription = values.get("IQ_SEARCH_SUBSCRIPTION") if split else None
                subscription = subscription or demo_environment._select_search_subscription(identity)
            if not subscription:
                raise ValueError("Fabric B has no accessible enabled Azure subscription. No A fallback is used.")
            suffix = hashlib.sha256((fabric_tenant + subscription).encode()).hexdigest()[:10]
            _save_settings(values, {
                "IQ_SEARCH_USE_FABRIC_IDENTITY": "true", "IQ_SEARCH_SUBSCRIPTION": subscription,
                "IQ_KB_MODEL_RESOURCE_GROUP": (values.get("IQ_KB_MODEL_RESOURCE_GROUP") if split else None)
                or _input("B planning resource group", "rg-iq-demo-planner"),
                "IQ_KB_MODEL_ACCOUNT": (values.get("IQ_KB_MODEL_ACCOUNT") if split else None)
                or _input("B planning Foundry account", "iq-planner-" + suffix),
            }, self.original)
        values = _values()
        with _configuration(values, self.original):
            fabric = auth.require_fabric_identity()
            search = auth.require_search_identity()
            auth.ontology_identity(auth.require_separate_identity())
            subscription = auth.search_subscription(values)
            search.verify_cli(subscription)
        print(f"Fabric tenant: {fabric.tenant}; Search tenant: {search.tenant}; Search subscription: {subscription}")

    def fabric_target(self, values):
        if self.journal.data["workspaceRequest"]:
            raise ValueError("Reconcile the legacy pending workspace request before Azure F2 provisioning.")
        auth.validate_topology(values)
        pinned = any(values.get(key) for key in (
            "IQ_FABRIC_CAPACITY_ID", "FABRIC_WORKSPACE_ID", provision_fabric_capacity.PENDING,
        )) or self.journal.data["report"] is not None
        if not pinned:
            with _configuration(values, self.original):
                identity = auth.require_separate_identity()
                subscriptions = demo_environment.enabled_subscriptions(identity)
            if not subscriptions:
                raise ValueError("No enabled Azure subscription is accessible in the administrator's tenant.")
            subscription = _choose([
                (key, f"{item.get('displayName', '')} | {key}"
                 + (" | saved Fabric target" if key == values.get("IQ_FABRIC_SUBSCRIPTION") else ""))
                for key, item in subscriptions.items()
            ], "Administrator's Azure subscription for the new F2 capacity")
            with _configuration(values, self.original):
                identity.verify_cli(subscription)
            settings = {
                "IQ_FABRIC_SUBSCRIPTION": subscription,
                "IQ_FABRIC_RESOURCE_GROUP": _input(
                    "Dedicated Fabric resource group (created automatically if absent)",
                    values.get("IQ_FABRIC_RESOURCE_GROUP") or "rg-iq-demo-fabric",
                ),
                "IQ_FABRIC_CAPACITY_NAME": _input(
                    "New Azure Fabric F2 capacity name",
                    values.get("IQ_FABRIC_CAPACITY_NAME") or "iqfabric" + uuid4().hex[:10],
                ),
                "IQ_FABRIC_LOCATION": _input(
                    "Fabric Azure region (F2 availability checked before creation)",
                    values.get("IQ_FABRIC_LOCATION") or "eastus",
                ),
                "IQ_FABRIC_WORKSPACE_NAME": _input(
                    "New dedicated Fabric workspace display name",
                    values.get("IQ_FABRIC_WORKSPACE_NAME") or "IQ Demo",
                ),
            }
            target = provision_fabric_capacity.Target.from_environment(values | settings)
        else:
            settings = {}
            target = provision_fabric_capacity.Target.from_environment(values)
            print("Saved capacity/workspace IDs or a pending request pin this target; no retargeting is allowed.")
        print(json.dumps({
            "tenant": values["IQ_M365_TENANT_ID"], "administrator": values["IQ_M365_ADMIN_ACCOUNT"],
            **target.plan(values | settings),
        }, indent=2))
        print("Final approved setup registers Microsoft.Fabric in this subscription, creates the dedicated "
              "resource group and F2, waits for Active readiness, then creates/assigns the workspace before Fabric items.")
        print("Existing shared capacities/workspaces are never overwritten. F2 incurs charges while active; "
              "SKU availability is not CU quota or Preview eligibility. No cloud write occurs in this step.")
        if not _yes("Save/review this Azure F2 target for the final paid deployment approval"):
            raise Paused("Fabric F2 target review was not approved.")
        with provision_fabric_capacity.configuration_lock():
            if _values() != values:
                raise ValueError("Configuration changed during Fabric target review; no target was saved.")
            if settings:
                _save_settings(values, settings, self.original)

    def workspace(self):
        values = _values()
        if provision_fabric_capacity.configured(values) or (
            auth.single_tenant(values) and not values.get("FABRIC_WORKSPACE_ID")
        ):
            self.fabric_target(values)
            return
        with _configuration(values, self.original):
            identity = auth.require_fabric_identity()
            token = identity.token(resource="https://api.fabric.microsoft.com")
        workspaces = _fabric_list("workspaces", token)
        available = [item for item in workspaces if item.get("type") == "Workspace" and item.get("capacityId")]
        pending = self.journal.data["workspaceRequest"]
        if pending:
            if pending.get("tenant") != identity.tenant:
                raise ValueError("Reconcile the pending workspace creation in its original Fabric tenant first.")
            available = [item for item in available if (
                item.get("displayName") == pending.get("displayName")
                and item.get("capacityId") == pending.get("capacityId")
            )]
            print("A workspace creation was started earlier. Only its matching workspace can be reconciled; no POST is retried.")
        pinned = values.get("FABRIC_WORKSPACE_ID")
        if pinned:
            selected = next((item for item in available if item["id"] == str(UUID(pinned))), None)
            if selected is None:
                raise ValueError("The saved workspace is not an accessible capacity-backed shared workspace.")
        else:
            choices = [(item["id"], f"{item.get('displayName', '')} | {item['id']} | capacity={item['capacityId']}")
                       for item in available]
            if not self.journal.data["workspaceRequest"]:
                choices.append(("create", "Create a dedicated workspace on an existing approved active capacity"))
            if not choices:
                raise ValueError("An earlier workspace creation is unconfirmed. Inspect Fabric; no POST will be repeated.")
            selected_id = _choose(choices, "Fabric workspace (never My workspace)")
            if selected_id == "create":
                capacities = [item for item in _fabric_list("capacities", token) if item.get("state") == "Active"]
                if not capacities:
                    raise ValueError("No accessible active capacity. Ask a Fabric admin to assign one; no capacity is purchased.")
                capacity = _choose([
                    (item["id"], f"{item.get('displayName', '')} | {item.get('sku', '')} | "
                     f"{item.get('region', '')} | {item['id']}") for item in capacities
                ], "Approved capacity")
                name = _input("New dedicated workspace display name", "IQ Demo")
                if (not 1 <= len(name) <= 256 or not env_config._safe_value(name)
                        or name.casefold() == "admin monitoring"):
                    raise ValueError("Use a non-secret workspace display name of 1-256 characters.")
                if any(str(item.get("displayName", "")).casefold() == name.casefold() for item in workspaces):
                    raise ValueError("That workspace name already exists; inspect/reuse it instead of creating a duplicate.")
                print(json.dumps({"tenant": identity.tenant, "displayName": name, "capacityId": capacity}, indent=2))
                if not _yes("Create only this workspace on the selected existing capacity"):
                    raise Paused("Workspace creation was not approved.")
                if _digest() != self.journal.data["configurationDigest"]:
                    raise ValueError("Configuration changed during workspace review; resume to re-review it.")
                self.journal.data["workspaceRequest"] = {
                    "tenant": identity.tenant, "displayName": name, "capacityId": capacity,
                }
                self.journal.save()
                result = live_demo._json_request(
                    "https://api.fabric.microsoft.com/v1/workspaces", method="POST", token=token,
                    body={"displayName": name, "capacityId": capacity}, no_redirect=True, expected_status=201,
                )
                created_id = str(UUID(str(result.get("id", "")))) if isinstance(result, dict) else ""
                selected = live_demo._json_request(
                    f"https://api.fabric.microsoft.com/v1/workspaces/{created_id}", token=token,
                    no_redirect=True, expected_status=200,
                )
                if not isinstance(selected, dict) or selected.get("capacityId") != capacity or selected.get("id") != created_id:
                    raise ValueError("Created workspace/capacity is unconfirmed. Inspect Fabric before resuming.")
            else:
                selected = next(item for item in available if item["id"] == selected_id)
            print(json.dumps(selected, indent=2))
            if not _yes("Save this existing capacity-backed workspace for all Fabric demo items"):
                raise Paused("Workspace save was not approved; any created workspace is preserved.")
            _save_settings(values, {"FABRIC_WORKSPACE_ID": selected["id"]}, self.original)
        self.journal.data["workspaceRequest"] = None
        print("Workspace selected. Fabric IQ Preview eligibility and item permissions are checked during setup.")

    def workiq(self):
        values = _values()
        print(BOOTSTRAP)
        print("Safety notice, not an HTTP error: a missing policy ID does not mean no policy exists. HTTP 403 means unverified.")
        pending = any(values.get(key) for key in (billing.CREATE_ID, billing.LINK_ID, billing.GROUP_CREATE_ID))
        if workiq_billing.reuses_effective_policy(values):
            self.existing_billing(values)
            return
        saved_managed = not values.get(billing.POLICY) and not pending and all(values.get(key) for key in (
            "IQ_WORKIQ_PROVISIONING_CLIENT_ID", *billing.COORDINATES,
        )) and (
            values.get(billing.GROUP) or self.preferences.get("billingGroupName")
        )
        mode = _choose([
            ("new", "Configure a reviewed new policy (only after inspecting existing tenant policies)"),
            ("reuse", "Pin approved existing single-user-group/limited Work IQ-only policy IDs; reconcile pending writes"),
            ("effective", "Reuse the query user's actual effective policy unchanged (read-only; all-users/unlimited allowed after review)"),
        ], "Work IQ billing")
        if mode == "effective":
            self.existing_billing(values)
            return
        if pending and mode == "new":
            raise ValueError("Reconcile pending billing/group writes before configuring new billing.")
        if mode == "new" and saved_managed:
            print("Reusing saved managed-policy inputs; permissions and effective billing are still verified during setup.")
            return
        if mode == "reuse":
            settings = {}
            for key, label in (
                ("IQ_WORKIQ_PROVISIONING_CLIENT_ID", "Already admin-consented provisioning client UUID"),
                (billing.GROUP, "Reviewed existing single-query-user security group UUID"),
                (billing.POLICY, "Reviewed existing Work IQ billing policy UUID"),
            ):
                if not values.get(key):
                    settings[key] = _uuid(label)
            print(json.dumps(settings or {"billingPolicy": values[billing.POLICY]}, indent=2))
            if settings:
                if not _yes("Save these reviewed IDs only; their authorization is NOT yet verified"):
                    raise Paused("Existing billing inputs were not approved.")
                _save_settings(values, settings, self.original)
            return
        print("Select an existing or new billing group in the M365 tenant. Missing groups are created only after DEPLOY approval.")
        if not _yes("The provisioning app has reviewed admin consent and the M365 billing subscription is approved"):
            raise Paused("Complete the manual prerequisites above, then use --resume.")
        with _configuration(values, self.original):
            cache = (values.get("IQ_WORKIQ_AZURE_CONFIG_DIR") or str(
                run_demo._cache_path("IQ_M365_ADMIN_AZURE_CONFIG_DIR", values)
            ))
            result = billing.configure_inputs(
                values["IQ_M365_TENANT_ID"],
                values.get("IQ_WORKIQ_ADMIN_ACCOUNT") or values["IQ_M365_ADMIN_ACCOUNT"],
                cache, self.original, allow_missing_resource_group=True,
            )
        command = result["reviewBeforeRunning"]
        if "--create-billing-group" in command:
            self.preferences["billingGroupName"] = command[command.index("--create-billing-group") + 1]

    def existing_billing(self, values):
        settings = {}
        if not values.get("IQ_WORKIQ_PROVISIONING_CLIENT_ID"):
            settings["IQ_WORKIQ_PROVISIONING_CLIENT_ID"] = _uuid("Already admin-consented provisioning client UUID")
        selected = values | settings
        with _configuration(selected, self.original):
            review = billing.review_existing(selected, require_pin=False)
        print(json.dumps(review, indent=2))
        print("READ-ONLY REUSE: no policy, group, membership, assignment, limit or Azure billing resource is changed.")
        print("The policy may cover all users/multiple services or have NO LIMIT. Existing usage can incur charges.")
        print("Overlapping policies can give the user a higher limit; this approval does not create an Azure spending cap.")
        if _input(
            "Approve this exact effective policy, audience, limits and billing target (Enter keeps the displayed policy UUID)",
            review["policyId"],
        ) != review["policyId"]:
            raise Paused("Existing effective billing policy was not approved.")
        with _configuration(selected, self.original):
            current = billing.review_existing(selected, require_pin=False)
        if workiq_billing.review_digest(current) != workiq_billing.review_digest(review):
            raise ValueError("The effective policy changed during approval. Re-review before saving.")
        settings.update({
            workiq_billing.MODE: "existing-effective", billing.POLICY: review["policyId"],
            workiq_billing.REVIEW: workiq_billing.review_digest(review),
        })
        _save_settings(values, settings, self.original)
        self.preferences.pop("billingGroupName", None)
        if any(values.get(key, "") != value for key, value in settings.items()):
            self.journal.data.update(report=None, resumeFrom="azure-providers")
        print("Saved the reviewed policy/context. Setup rechecks the live decision without billing/group writes.")

    def confirmations(self, values):
        result = []
        targets = [("azure", values["IQ_AZURE_TENANT_ID"]), ("m365", values["IQ_M365_TENANT_ID"])]
        if auth.search_uses_fabric(values):
            targets.append(("search", values["IQ_FABRIC_TENANT_ID"]))
        for role, tenant in targets:
            if _input(f"Confirm the approved {role} tenant UUID (Enter to keep)", tenant) != tenant:
                raise Paused("Tenant confirmation did not match; the operation was not approved.")
            result += ["--confirm-" + role + "-tenant", tenant]
        return result

    def providers(self):
        values = _values()
        args = SimpleNamespace(apply=False)
        result = setup_demo.azure_prerequisites(args, values)
        print(json.dumps(result, indent=2))
        if result["status"] != "ready":
            if not _yes("Register only the listed required providers (this does not allocate model quota)"):
                raise Paused("Provider registration is still required.")
            confirmations = self.confirmations(values)
            if _values() != values:
                raise ValueError("Configuration changed during provider review; no registration was started.")
            self.module("tools.setup_demo", "--azure-prereqs", "--apply", "--register-providers", *confirmations)

    def options(self):
        existing_team = _input("Optional existing approved private Team UUID (blank to use/create the saved demo Team)")
        sku = _input("Optional already-purchased SharePoint license SKU UUID to assign to the query user (blank: no assignment)")
        location = _input("Two-letter uppercase usage location") if sku else ""
        if location and not re.fullmatch(r"[A-Z]{2}", location):
            raise ValueError("Usage location must be a two-letter uppercase country code.")
        print("Setup will activate Work IQ Preview if missing after approved billing is verified; existing activation is reused.")
        print("Native Work IQ consent automatically allowed for the configured tenant/query user:")
        print("  WorkIQAgent.Ask: tenant-wide admin consent for the demo API app.")
        print("  access_as_user: consent for the pinned query user only.")
        print("  No consent has been granted by this notice. Setup reports created/verified after deployment approval and tenant confirmation.")
        return SimpleNamespace(
            create_billing_group=(None if workiq_billing.reuses_effective_policy(_values())
                                  else self.preferences.get("billingGroupName")),
            existing_team_id=str(UUID(existing_team)) if existing_team else None,
            license_sku=str(UUID(sku)) if sku else None, usage_location=location or None,
            register_providers=True,
            enable_workiq=True,
            grant_workiq_consent=True,
            prepare_m365=True,
        )

    def review_consent(self):
        from wizard import consent

        values = _values()
        if not values.get("IQ_WORKIQ_PROVISIONING_CLIENT_ID"):
            raise ValueError(
                "Pin the provisioning client first, or use python3 -m wizard.consent --client-id <UUID> "
                "for the initial read-only review."
            )
        print("Review provisioning-client permissions for the following setup options.")
        args = self.options()

        def approve(label):
            answer = _input(label.rstrip(": "))
            if _values() != values:
                raise ValueError("Configuration changed during consent review; no consent write was started.")
            return answer

        with _configuration(values, self.original):
            result = consent.prepare(
                values, apply=True, prompt=approve, grant_native=args.grant_workiq_consent,
                assign_license=bool(args.license_sku), create_group=bool(args.create_billing_group),
            )
        if result["status"] != "ready":
            raise ValueError("Provisioning-client consent remains unverified; setup was not resumed.")
        self.consent_options = args
        print("Provisioning consent verified. Existing deployment receipts and the failed-stage cursor are preserved.")

    def reconcile(self, plan, returncode):
        report_path = ROOT / self.journal.data["report"]
        if not report_path.is_file():
            raise ValueError("Setup produced no report. Inspect its error; the recorded stage is preserved.")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if not isinstance(report, dict) or report.get("mode") != "live-setup":
            raise ValueError("Expected a live setup receipt; no progress was advanced.")
        expected = [step["stage"] for step in plan["steps"]]
        start = report.get("fromStage")
        if start not in expected:
            raise ValueError("Setup receipt has no valid reviewed starting stage.")
        index = expected.index(start)
        rows = report.get("steps")
        if not isinstance(rows, list) or len(rows) > len(expected):
            raise ValueError("Invalid setup receipt; no progress was advanced.")
        for position, row in enumerate(rows):
            if not isinstance(row, dict) or row.get("stage") != expected[position]:
                raise ValueError("Setup receipt order differs from the reviewed plan.")
            valid = ("not-run",) if position < index else ("succeeded", "blocked")
            if position >= index and row["stage"] == "m365-targets":
                valid += ("reused",)
            if row.get("status") not in valid:
                raise ValueError("Setup receipt status differs from the reviewed resume range.")
        for stage in expected[index:]:
            row = next((item for item in rows if item["stage"] == stage), None)
            if row is None or row["status"] not in ("succeeded", "reused"):
                self.journal.data["resumeFrom"] = stage
                return False
        return returncode == 0 and report.get("status") == "succeeded"

    def deploy(self):
        values = _values()
        args = self.consent_options or self.options()
        result = setup_demo.plan(args, values)
        if result["missingSettings"]:
            raise ValueError("Missing reviewed inputs: " + ", ".join(result["missingSettings"]))
        previous = self.journal.data["report"]
        if previous and (ROOT / previous).is_file():
            if self.reconcile(result, 0):
                print("Recovered the prior successful setup/live-verification receipt; no new live check was run.")
                return
            print("Reconciled the interrupted setup receipt; completed stages will not be repeated.")
        start = self.journal.data["resumeFrom"]
        if start not in [step["stage"] for step in result["steps"]]:
            raise ValueError("The recorded setup stage does not belong to the current topology.")
        targets = [{
            "tenant": identity.tenant, "account": identity.account, "subscription": subscription,
            "providers": namespaces,
        } for (identity, subscription), namespaces in setup_demo.provider_targets(values).items()]
        print(json.dumps({
            "context": result["context"], "azureTargets": targets, "location": result["location"],
            "fabricTarget": result["fabricTarget"],
            "knowledgeTarget": result["knowledgeTarget"],
            "billingResourceGroupCreation": result["billingResourceGroupCreation"],
            "workiqBillingMode": result["workiqBillingMode"],
            "settings": {key: values.get(key, "") for key in (
                "FABRIC_WORKSPACE_ID", "IQ_TRACK3_RESOURCE_GROUP", "IQ_TRACK3_ACCOUNT",
                "IQ_FABRIC_SUBSCRIPTION", "IQ_FABRIC_RESOURCE_GROUP", "IQ_FABRIC_CAPACITY_NAME",
                "IQ_FABRIC_LOCATION", "IQ_FABRIC_WORKSPACE_NAME",
                "AZURE_RESOURCE_GROUP", "AZURE_AI_ACCOUNT_NAME", "IQ_SEARCH_RESOURCE_GROUP",
                "IQ_SEARCH_NAME", "IQ_KB_MODEL_RESOURCE_GROUP", "IQ_KB_MODEL_ACCOUNT",
                "IQ_WORKIQ_ACCOUNT", *billing.COORDINATES, billing.GROUP, billing.POLICY,
            )}, "options": vars(args), "resumeFrom": start, "costs": result["costs"],
        }, indent=2))
        print(billing.wi.RISK)
        print("Setup publishes only synthetic workshop content and may share samples with the pinned query user.")
        print("Registration is not quota approval. Exact model/version/SKU/capacity checks remain mandatory.")
        if _input(
            "Approve these targets, costs, Preview risks and the selected setup options "
            "(Enter to approve; q to pause)", "DEPLOY",
        ) != "DEPLOY":
            raise Paused("Deployment was not approved.")
        confirmations = self.confirmations(values)
        if _values() != values:
            raise ValueError("Configuration changed during deployment review; no setup was started.")
        directory = self.journal.directory / ("setup-" + uuid4().hex)
        self.journal.data["report"] = str((directory / "setup.json").relative_to(ROOT))
        self.journal.save()
        command = [
            self.python, "-m", "tools.setup_demo", "--apply", "--register-providers",
            "--ack-costs", "--ack-preview-and-billing", *confirmations,
            "--from-stage", start, "--report-dir", str(directory),
        ]
        for key in ("create_billing_group", "existing_team_id", "license_sku", "usage_location"):
            value = getattr(args, key)
            if value:
                command += ["--" + key.replace("_", "-"), value]
        for key in ("enable_workiq", "grant_workiq_consent", "prepare_m365"):
            if getattr(args, key, key == "prepare_m365"):
                command.append("--" + key.replace("_", "-"))
        try:
            code = self._run(*command)
        except KeyboardInterrupt:
            if directory.joinpath("setup.json").is_file():
                try:
                    self.reconcile(result, 130)
                except ValueError as error:
                    print(f"Receipt reconciliation blocked: {error}", file=sys.stderr)
            raise
        if not self.reconcile(result, code):
            raise ValueError("Setup is incomplete at " + self.journal.data["resumeFrom"]
                             + ". Inspect the report, fix the cause, then use --resume.")
        print("All four live tracks, including native Work IQ, succeeded. Review the saved evidence before presenting.")

    def run(self, resume=False, relogin=False, review_billing=False, review_consent=False):
        exists = self.journal.load()
        if exists and not resume:
            raise ValueError("Wizard progress already exists. Use --status or --resume; no state was reset.")
        if resume and not exists:
            raise ValueError("No wizard progress exists. Start with python3 -m wizard.backup.")
        configuration_changed = exists and self.journal.data["configurationDigest"] != _digest()
        if configuration_changed:
            print("Saved .env settings changed. Prior wizard progress is not current-environment proof.")
            if _input("Type REVIEW to re-review from login without deleting resources or receipts") != "REVIEW":
                raise Paused("Changed configuration requires a fresh review.")
            self.journal.data.update(
                nextStep="login", status="incomplete", resumeFrom="azure-providers",
                report=None, preferences={},
            )
        if review_billing and not configuration_changed:
            if self.journal.data["workspaceRequest"]:
                raise ValueError("Reconcile pending workspace creation before jumping to billing review.")
            self.journal.data.update(nextStep="workiq", status="incomplete", report=None, resumeFrom="azure-providers")
        if self.journal.data["nextStep"] == "done":
            if review_consent:
                raise ValueError("This run already finished. Use python3 -m wizard.consent for a separate consent review.")
            print("This wizard run previously succeeded; this is historical evidence, not a new live check.")
            return
        self.journal.data["configurationDigest"] = _digest()
        self.journal.active = True
        self.journal.save()
        self.preflight()
        if relogin:
            self.relogin()
        if review_consent:
            self.review_consent()
        start = STEPS.index(self.journal.data["nextStep"])
        for index in range(start, len(STEPS)):
            step = STEPS[index]
            print(f"\n[{index + 1}/{len(STEPS)}] {LABELS[step]}", flush=True)
            self.journal.data.update(nextStep=step, status="running")
            self.journal.save()
            try:
                getattr(self, step)()
            finally:
                self.journal.data["configurationDigest"] = _digest()
                self.journal.save()
            self.journal.data["nextStep"] = STEPS[index + 1] if index + 1 < len(STEPS) else "done"
            self.journal.data["status"] = "succeeded" if step == "deploy" else "incomplete"
            self.journal.save()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m wizard.backup", description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--plan", action="store_true", help="List the flow and manual gates offline; write nothing.")
    mode.add_argument("--status", action="store_true", help="Read private progress only; no service calls or writes.")
    mode.add_argument("--resume", action="store_true", help="Resume at the saved wizard/setup stage after review.")
    mode.add_argument("--m365", action="store_true",
                      help="Prepare the configured demo user's consent/sharing and verify Track 2 functionality only.")
    parser.add_argument("--lang", choices=tuple(PLAN_TEXT),
                        help="With --plan, select English (en, default) or Korean (ko) output.")
    parser.add_argument("--relogin", action="store_true", help="With --resume, refresh saved isolated login sessions.")
    parser.add_argument("--review-billing", action="store_true",
                        help="With --resume, revisit step 4 and invalidate prior setup proof without deleting resources.")
    parser.add_argument("--review-consent", action="store_true",
                        help="With --resume, explicitly review provisioning-client consent, then keep the saved setup stage.")
    args = parser.parse_args(argv)
    if args.lang and not args.plan:
        parser.error("--lang requires --plan.")
    if args.relogin and not args.resume:
        parser.error("--relogin requires --resume.")
    if args.review_billing and not args.resume:
        parser.error("--review-billing requires --resume.")
    if args.review_consent and not args.resume:
        parser.error("--review-consent requires --resume.")
    if args.review_consent and args.review_billing:
        parser.error("Review billing and consent separately so the intended resume stage is unambiguous.")
    journal = Journal(ROOT / "wizard/.state")
    try:
        if args.plan:
            text = PLAN_TEXT[args.lang or "en"]
            for index, step in enumerate(STEPS, 1):
                print(f"{index}. {text['labels'][step]}")
            for section in ("tracks", "bootstrap"):
                print("\n" + text[section])
            for line in text["notes"]:
                print(line)
            return 0
        if args.status:
            if journal.directory.is_symlink():
                raise ValueError("The private wizard directory must not be a symbolic link.")
            print(json.dumps(journal.data if journal.load() else {"status": "not-started"}, indent=2))
            return 0
        if not sys.stdin.isatty():
            raise ValueError("Run in an interactive terminal; unattended/piped approvals are not accepted. Use --plan offline.")
        _values()
        original = dict(os.environ)
        overrides = sorted(env_config.CONFIG_KEYS.intersection(original))
        if overrides:
            raise ValueError("Unset demo process overrides so .env remains authoritative: " + ", ".join(overrides))
        with journal.lock():
            try:
                if args.m365:
                    return Wizard(journal, original).m365()
                Wizard(journal, original).run(args.resume, args.relogin, args.review_billing, args.review_consent)
            except (Paused, EOFError, KeyboardInterrupt) as error:
                if journal.active:
                    journal.data.update(status="paused", configurationDigest=_digest())
                    journal.save()
                print(str(error) or "Interrupted by the operator.", file=sys.stderr)
                print("Paused. Resources/caches are preserved. Continue with: python3 -m wizard.backup --resume", file=sys.stderr)
                return 130
            except (ValueError, OSError, live_demo.LiveServiceError):
                if journal.active:
                    journal.data.update(status="blocked", configurationDigest=_digest())
                    journal.save()
                raise
        return 0
    except (ValueError, OSError, live_demo.LiveServiceError) as error:
        print(f"Demo wizard blocked: {error}", file=sys.stderr)
        print("Read wizard/README.md and inspect --status before retrying --resume.", file=sys.stderr)
        return 1
