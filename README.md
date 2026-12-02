# Microsoft IQ 데모

**한국어** · [English](README.en.md)

저장소 루트에서 `python3 -m tools.run_demo`의 하위 명령으로 로그인하고 네 트랙을 설정·검증합니다. 데모는 원본 워크숍 데이터를 사용하고 Microsoft 서비스에 직접 요청합니다. 로컬 검사 결과를 데모 응답으로 사용하지 않습니다.

| 트랙 | 데모에서 확인할 내용 |
| --- | --- |
| [1 · Fabric IQ](track1/README.md) | 원본 CSV 테이블 14개, 엔터티 14개와 관계 18개로 구성한 Ontology, 구체화된 GraphModel. 고정 SQL Q1–Q5는 지표를 계산하고 GQL은 집계가 아닌 관계의 예를 보여줍니다. |
| [2 · Work IQ](track2/README.md) | SharePoint 문서 15개, OneDrive 문서 12개, Outlook 메일 15개, Teams 스레드 18개(메시지 55개). 위임된 Graph 검색과 Teams 채널 직접 조회로 확인합니다. |
| [3 · Web IQ](track3/README.md) | Foundry Responses API의 `web_search`로 공개 정보만 검색합니다. 워크숍 시나리오 3개와 데모 시나리오 5개를 제공합니다. |
| [4 · Foundry IQ](track4/README.md) | Fabric SQL, 네이티브 Foundry IQ Ontology 검색, 직접 GraphModel GQL, 테넌트 간 네이티브 Work IQ 검색, 공개 웹 인용을 한 답변에 결합합니다. 실행기는 지식 베이스를 직접 호출하며 원격 에이전트를 배포하지 않습니다. |

기본 문서 파일은 한국어판이고, 확장자 앞에 `.en`이 들어간 파일은 영어판입니다. 각 가이드 상단에서 언어를 바꿀 수 있습니다. [Fabric Notebook](track1/README.md#notebook-languages)과 [Track 2 Word 샘플](track2/README.md#word-document-languages)도 두 언어로 볼 수 있습니다.

## 1. 저장소 확인

```bash
python3 -m tools.run_demo check
python3 -m unittest discover -s tests
```

위 검사는 Azure 로그인이나 `requirements.txt` 설치 없이 실행합니다. `check`는 원본 CSV 14개의 해시와 23,009행, 로컬 Q1–Q5 기준값, 한·영 Fabric Notebook, Microsoft 365 원본 파일 53개와 매니페스트, 영문 Word 사본 27개, 시나리오 카탈로그, `.env` 템플릿, Markdown 내부 링크를 검사합니다. 함께 제공되는 워크숍 자료에는 [원본 리비전 및 재배포 주의 사항](SOURCES.md)이 적용됩니다.

## 2. 환경 설정 및 로그인

- **실행 환경:** Python 3.10 이상과 Azure CLI가 필요합니다. `.env`를 파일 잠금으로 안전하게 갱신하려면 macOS 또는 Linux에서 설정을 실행하세요.
- **Azure 및 Fabric:** 활성 Azure 구독과 승인된 Fabric 작업 영역이 필요합니다. 작업 영역에는 지원되는 용량이 할당되어 있고 IQ Preview가 활성화되어 있어야 합니다.
- **Microsoft 365:** **별도의 격리된 Microsoft 365 데모 테넌트**를 사용하세요. 게시자 계정에는 Teams, SharePoint/OneDrive, Exchange Online 라이선스가 필요합니다.
- **활성화 전 검토:** Search나 Work IQ를 켜기 전에 Preview 사용 조건, 접근 권한, 사용 비용을 검토하세요.
- **데모 범위:** 워크숍 데이터와 전용 데모 계정만 사용하세요.

```bash
python3 -m pip install -r requirements.txt
(
  set -e
  umask 077
  test -e .env || cp -n .env.example .env
  test -e track2/provision-config.local.json ||
    cp -n track2/provision-config.example.json track2/provision-config.local.json
)
```

`.env`를 삭제해도 기존 Microsoft 서비스 리소스나 Track 2의 로컬 게시 상태는 삭제되지 않습니다. 승인된 기존 대상을 재사용할 때는 필요한 값만 새 `.env`에 입력하세요.

Git에서 제외되는 `.env`에 값을 입력하되 셸 코드로 실행하지 마세요. 프로세스 환경 변수는 빈 값이더라도 우선합니다. CLI 인증 캐시는 저장소 밖의 절대 경로에 두고 기본 `~/.azure` 경로와 분리합니다. `.env`에서는 `$HOME`을 확장하지 않습니다. 액세스 토큰, API 키, 암호, 클라이언트 암호를 `.env`, JSON 파일, 보고서 또는 Git에 넣지 않습니다.

[`.env.example`](.env.example)의 키 이름을 그대로 사용하고, 예시 이름·경로는 승인된 데모 환경의 값으로 바꾸세요. 새로 만드는 리소스의 **자동 입력값**은 `.env`에서 비워 두고 셸에 빈 값으로 내보내지 않습니다. 계획 단계는 값을 저장하지 않으며, 아래에 표시한 적용 단계가 채웁니다.

### Azure/Fabric 로그인 및 구독

| 설정 | 입력할 값 |
| --- | --- |
| `IQ_AZURE_TENANT_ID` | Fabric 작업 영역과 Azure 구독이 속한 Microsoft Entra 디렉터리의 **테넌트 ID(UUID)**. Entra ID 개요에서 확인합니다. 아래 M365 테넌트와 달라야 합니다. |
| `IQ_AZURE_ACCOUNT` | Track 1·3·4에 사용할 Azure 데모 사용자의 로그인 UPN(예: `azure-demo@contoso.example`). 표시 이름이나 개체 ID가 아니라 이 계정으로 Azure CLI에 로그인합니다. |
| `AZURE_CONFIG_DIR` | 위 계정용 Azure CLI 로그인 캐시의 로컬 절대 경로(예: `/Users/demo/.azure-iq-demo`). 기본 캐시 및 M365 캐시와 분리된 저장소 밖 경로를 지정합니다. |
| `AZURE_OPENAI_SUBSCRIPTION` | Azure Portal의 **구독**에서 확인한 활성 **구독 ID(UUID)**. 이름과 달리 Foundry 모델뿐 아니라 `search` 단계에서 만드는 Search 서비스의 구독도 지정합니다. 테넌트 ID나 Fabric 작업 영역 ID가 아닙니다. |

### Track 2 · Microsoft 365 게시자 및 관리자

| 설정 | 입력할 값 |
| --- | --- |
| `IQ_M365_TENANT_ID` | Microsoft 365 데모 테넌트의 Entra **테넌트 ID(UUID)**. `track2/provision-config.local.json`의 `tenantId`에도 같은 값을 넣습니다. |
| `IQ_M365_ACCOUNT` | Teams, SharePoint/OneDrive, Exchange Online 라이선스를 갖춘 게시자 로그인 UPN. 같은 값을 로컬 JSON의 `publisherUpn`에 넣습니다. |
| `IQ_M365_AZURE_CONFIG_DIR` (선택) | `m365-app`용 게시자 캐시. 비워 두면 홈 폴더의 `.azure-iq-m365-publisher`를 사용합니다. 바꾸려면 `AZURE_CONFIG_DIR`과 분리된 절대 경로를 지정합니다. |
| `IQ_M365_ADMIN_ACCOUNT` | 새 게시자 한정 Graph 동의를 부여할 권한이 있는 M365 관리자 UPN. 설정이 비어 있으면 터미널에서 `login m365-admin`이 UPN을 묻고, 로그인 확인 후 `.env`에 저장합니다. |
| `IQ_M365_ADMIN_AZURE_CONFIG_DIR` (선택) | `m365-consent`용 관리자 캐시. 비워 두면 홈 폴더의 `.azure-iq-m365-admin`을 사용합니다. 바꾸려면 Azure 데모 및 M365 게시자 캐시와 분리된 절대 경로를 지정합니다. |

`track2/provision-config.local.json`의 `teamDisplayName`에는 샘플을 게시할 비공개 팀 이름을 넣습니다. `restrictedUpn`은 [별도 두 계정 접근 제어 검사](track2/README.md#publisher-only-option)를 할 때만 필요합니다.

### Track 1 · Fabric 작업 영역 및 항목

| 설정 | 입력할 값 |
| --- | --- |
| `FABRIC_WORKSPACE_ID` | 사용할 기존 Fabric 작업 영역의 **ID(UUID)**. 예를 들어 작업 영역 URL에서 `/groups/` 바로 뒤의 UUID를 확인합니다. 작업 영역 이름이나 용량 ID가 아닙니다. |
| `FABRIC_LAKEHOUSE_NAME` | `fabric` 단계에서 사용할 Lakehouse 이름. 비워 두면 `IQ_Workshop_Lakehouse`를 사용합니다. |
| `FABRIC_LAKEHOUSE_ID` | 원본 CSV 14개를 담은 대상 **Lakehouse 항목 ID**. SQL 분석 엔드포인트의 ID와 구분합니다. |
| `FABRIC_ONTOLOGY_ID` | 위 Lakehouse에 연결된 **Ontology 항목 ID**. |
| `FABRIC_GRAPH_MODEL_ID` | 위 Ontology에서 구체화한 **GraphModel 항목 ID**. Ontology ID와 별개입니다. |
| `FABRIC_SQL_SERVER`, `FABRIC_SQL_DATABASE` (선택) | [단일 SQL 쿼리 실행](track1/README.md#fabric-sql-조회)에만 사용하는 SQL 분석 엔드포인트 호스트명과 데이터베이스 이름. 통합 검증이나 Track 4에는 필요하지 않습니다. |

기존 환경을 재사용하면 같은 작업 영역에 있는 실제 항목 ID를 입력합니다. 처음 만들 때는 위 세 항목 ID를 비워 두면 `fabric` 단계 적용 시 채워집니다. 구성 권한은 [Fabric 설정 안내](track1/FABRIC_SETUP.md), 조회 권한은 [Track 4 원천 구성](track4/README.md#configure-the-sources)을 참고하세요.

### Track 3·4 · Foundry 모델 배포

| 설정 | 입력할 값 |
| --- | --- |
| `IQ_TRACK3_RESOURCE_GROUP` | `track3-model`로 새 전용 배포를 만들 때 사용할 리소스 그룹 이름(예: `rg-iq-web-demo`). Track 4 그룹과 달라야 합니다. |
| `IQ_TRACK3_ACCOUNT` | 위 그룹에 만들 Track 3 Foundry 리소스 이름. 프로젝트 이름이나 URL이 아닙니다. |
| `AZURE_RESOURCE_GROUP` | Track 4 **답변 모델**의 리소스 그룹 이름. `track4-model`로 새로 만들 때는 별도 전용 그룹을 지정합니다. |
| `AZURE_AI_ACCOUNT_NAME` | 해당 그룹의 Foundry 리소스 이름. 재사용할 때는 Azure 리소스 개요의 이름을 사용합니다. |
| `AZURE_OPENAI_MODEL` | Responses 및 Web Search를 지원하는 **배포 이름**. 재사용할 때는 Foundry의 배포 목록에서 이름을 복사합니다. 모델 제품 이름이나 버전만으로는 배포를 지정할 수 없습니다. |
| `AZURE_OPENAI_ENDPOINT` (선택) | 위와 같은 계정의 HTTPS Responses 엔드포인트(예: `https://iq-answer-example.openai.azure.com/openai/v1`). 재사용할 때 비워 두면 지정된 Azure 리소스에서 기본 엔드포인트를 확인합니다. |

Track 3의 기존 배포는 `track3/foundry.provisioned.local.json`으로 재사용할 수 있으므로 `IQ_TRACK3_*` 값을 다시 넣을 필요가 없습니다. 새 Track 4 배포는 그룹과 계정 이름을 정하고 `AZURE_OPENAI_MODEL`과 `AZURE_OPENAI_ENDPOINT`를 비워 두면 `track4-model` 단계 적용 시 채워집니다.

### Track 4 · Azure AI Search와 지식 베이스

Search는 Fabric과 **같은 Azure/Entra 테넌트**에 두고, Ontology와 Work IQ 각각에 지식 원천 하나만 연결된 별도의 지식 베이스를 구성합니다. 검색 계획 모델과 답변 모델은 별개로 지정합니다.

| 설정 | 입력할 값 |
| --- | --- |
| `IQ_SEARCH_RESOURCE_GROUP` | Search 전용 리소스 그룹 이름(예: `rg-iq-search-demo`). Track 3·4 및 검색 계획 모델의 그룹과 달라야 합니다. |
| `IQ_SEARCH_NAME` | 전역 고유한 Search 서비스 이름(예: `iq-search-example`). 소문자, 숫자, 하이픈을 사용하고 URL은 넣지 않습니다. |
| `IQ_SEARCH_LOCATION` | 자동화가 지원하는 지역은 `eastus`입니다. 비워 두면 `eastus`를 사용합니다. |
| `IQ_KB_MODEL_DEPLOYMENT` | 준비된 [지원 검색 계획 모델](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-create-knowledge-base#supported-models)의 **배포 이름**. 예를 들어 `gpt-5.6-sol`이라는 이름으로 배포된 Track 3 모델을 지정할 수 있습니다. |
| `IQ_KB_MODEL_SUBSCRIPTION`, `IQ_KB_MODEL_RESOURCE_GROUP`, `IQ_KB_MODEL_ACCOUNT` | 계획 배포가 실제로 속한 구독 ID, 그룹 이름, Foundry 리소스 이름. 각 항목을 비워 두면 각각 `AZURE_OPENAI_SUBSCRIPTION`, `AZURE_RESOURCE_GROUP`, `AZURE_AI_ACCOUNT_NAME`을 사용합니다. 별도 Track 3 배포를 쓴다면 대상 파일의 `subscription`, `resourceGroup`, `account`, `deployment`를 확인합니다. |
| `FOUNDRY_IQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_ONTOLOGY_SOURCE` | **Fabric Ontology** 지식 베이스와 원천 이름(예: `fabric-ontology-kb`, `fabric-ontology-source`). |
| `FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_WORKIQ_SOURCE` | 같은 Search 서비스 안의 **Work IQ** 지식 베이스와 원천 이름(예: `work-iq-kb`, `work-iq-source`). Ontology 쪽과 다른 이름을 사용합니다. |
| `FOUNDRY_IQ_SEARCH_ENDPOINT` | Search 리소스 개요의 HTTPS 엔드포인트(예: `https://iq-search-example.search.windows.net`). 지식 베이스 경로나 API 키를 넣지 않습니다. |
| `IQ_SEARCH_PRINCIPAL_ID` | Search 리소스의 **ID → 시스템 할당**에서 확인한 관리 ID의 **주체(개체) ID**. Work IQ 페더레이션에 사용하며 Foundry 앱 ID가 아닙니다. |

지식 베이스와 원천 이름 네 개는 `search` 계획 전에 정합니다. 재사용할 때는 기존 Search의 지식 베이스·원천 목록에서 실제 이름을 확인하세요. 새 서비스의 엔드포인트와 주체 ID는 비워 두면 `search` 단계 적용 시 채워집니다. 기존 서비스는 아래 단계에서 요구하는 구성과 일치해야 재사용할 수 있습니다.

### Track 4 · 테넌트 간 네이티브 Work IQ

아래 사용자와 앱은 **별도 M365 데모 테넌트**에 속합니다. Search 관리 ID를 준비한 뒤 [네이티브 Work IQ 설정](track4/README.md#cross-tenant-native-work-iq)에 따라 활성화, 과금, 사용자 할당, 앱 동의를 각각 확인합니다. Track 2 Graph 앱 동의로 대체할 수 없습니다.

| 설정 | 입력할 값 |
| --- | --- |
| `IQ_WORKIQ_ACCOUNT` | Work IQ에 할당되어 샘플을 읽을 수 있는 **관리자가 아닌 데모 조회 사용자**의 로그인 UPN. 로그인 후 통합 설정에는 명시해야 합니다. |
| `IQ_WORKIQ_ADMIN_ACCOUNT`, `IQ_WORKIQ_AZURE_CONFIG_DIR` (선택) | Work IQ에 다른 M365 관리자나 캐시를 지정할 때의 UPN과 로컬 절대 경로. 비워 두면 기존 `m365-admin` 설정을 사용합니다. |
| `IQ_WORKIQ_PROVISIONING_CLIENT_ID` | Work IQ 설정에 필요한 Graph 위임 범위가 이미 승인된 **프로비저닝 앱의 클라이언트 ID**. 적용 시 이 앱과 기존 관리자 브라우저 세션을 이용하거나 이미 승인된 `WORKIQ_ADMIN_GRAPH_TOKEN`을 프로세스 환경에만 제공합니다. Track 2 앱이나 아래 조회용 클라이언트와 다릅니다. |
| `IQ_WORKIQ_USER_OID` | M365 테넌트의 Entra 사용자 목록에서 확인한 조회 사용자의 **개체 ID**. Azure 사용자의 개체 ID나 UPN이 아닙니다. |
| `IQ_WORKIQ_BILLING_GROUP_ID`, `IQ_WORKIQ_BILLING_POLICY_ID` | [과금 자동화](track4/README.md#work-iq-billing)의 승인된 조회 사용자 전용 보안 그룹 ID 및 재사용할 정책 ID. `setup workiq-billing --discover-ids`로 확인된 기존 ID를 저장할 수 있으며, 새 정책의 ID도 자동 기록됩니다. |
| `IQ_WORKIQ_BILLING_SUBSCRIPTION_ID`, `IQ_WORKIQ_BILLING_RESOURCE_GROUP`, `IQ_WORKIQ_BILLING_REGION`, `IQ_WORKIQ_MONTHLY_CREDITS` | 새 과금 정책에 필요한 승인된 구독·리소스 그룹·청구 지역 키·월간 Copilot Credits 한도. Foundry나 Search 구성에서 값을 가져오지 않습니다. |
| `IQ_WORKIQ_APP_ID`, `IQ_WORKIQ_CLIENT_ID` | 각각 `access_as_user`를 노출하는 Work IQ API 앱과 사용자가 로그인할 공개 클라이언트 앱의 **애플리케이션(클라이언트) ID**. |
| `IQ_WORKIQ_API_OBJECT_ID`, `IQ_WORKIQ_CLIENT_OBJECT_ID` | 같은 두 앱의 **앱 등록 개체 ID**. 위 클라이언트 ID나 엔터프라이즈 애플리케이션의 서비스 주체 ID와 다릅니다. |
| `IQ_WORKIQ_FEDERATED_CREDENTIAL_ID` | Work IQ API 앱에 Search 시스템 관리 ID를 연결한 페더레이션 자격 증명의 **ID**. 자격 증명 이름이나 Search 주체 ID가 아닙니다. |
| `IQ_WORKIQ_PREVIEW_ACK` | Preview의 과금, 거버넌스, 데이터 처리 및 작업 실행 위험을 검토한 뒤에만 `acknowledged`를 입력합니다. 이 값이 Work IQ를 켜거나 동의를 부여하지는 않습니다. |

처음 `demo` 계정을 만들 때는 사용자 UPN·개체 ID를 비워 둡니다. [`workiq-user`](track4/README.md#work-iq-demo-user)가 확인한 두 값을 기록합니다. 기존 조회 사용자를 쓰려면 격리 M365 테넌트에서 확인한 UPN·개체 ID를 함께 지정합니다. 사용자 암호는 `.env`에 넣지 않습니다. 앱과 페더레이션 값은 후속 `workiq-auth` 단계에서 기록합니다. 기존 앱을 재사용하면 같은 M365 테넌트의 **Entra ID → 앱 등록 → 해당 앱의 개요**에서 클라이언트·개체 ID를 확인하세요.

### 전용 캐시로 로그인

아래 명령은 `.env` 설정을 사용합니다. 캐시 폴더가 없으면 만들고, 로그인 후 실제 테넌트와 계정이 일치하는지 확인합니다. ID와 경로를 명령에 다시 입력하거나 `.env`를 셸에서 불러올 필요가 없습니다.

```bash
python3 -m tools.run_demo login azure
```

Track 2 앱을 새로 등록하거나, 게시자 동의 또는 Track 4 데모 계정 설정에 쓸 관리자 캐시가 필요할 때 해당 M365 로그인을 실행하세요.

```bash
# 새 앱을 등록할 때
python3 -m tools.run_demo login m365-publisher

# 게시자 동의 또는 Work IQ 데모 계정을 준비할 때
python3 -m tools.run_demo login m365-admin
```

두 M365 프로필은 같은 격리된 데모 테넌트를 사용하지만 계정과 로그인 캐시는 분리합니다.

- **`m365-publisher` (`IQ_M365_ACCOUNT`)**: Teams, SharePoint/OneDrive, Exchange Online 라이선스를 갖춘 게시자입니다. `setup m365-app`에서 앱을 등록할 때 이 CLI 로그인을 사용합니다. 샘플 콘텐츠도 이 게시자의 권한으로 게시하고 검증합니다.
- **`m365-admin` (`IQ_M365_ADMIN_ACCOUNT`)**: `setup m365-consent`에서 Microsoft Graph 위임 권한을 **게시자 한 명에게만** 승인하는 관리자입니다. 콘텐츠를 게시하지 않으며, 이 동의는 테넌트 전체나 Track 4 네이티브 Work IQ에 적용되지 않습니다.

`login` 자체는 앱을 등록하거나 권한을 부여하지 않습니다. 비대화형 관리자 로그인에는 `IQ_M365_ADMIN_ACCOUNT`를 미리 설정합니다. 기존 앱과 게시자 동의를 재사용한다면 두 M365 CLI 로그인은 생략합니다. 대신 기본 브라우저에서 **해당 데모 테넌트의 게시자**로 먼저 로그인하거나, 이미 승인된 단기 위임 `GRAPH_ACCESS_TOKEN`을 프로세스 환경에만 제공합니다. Track 4도 승인된 조회 사용자의 별도 브라우저 세션을 사용합니다. Azure CLI 로그인만으로는 두 M365 앱의 위임 토큰이 생기지 않습니다.

시나리오는 검증된 계정만 사용하며 다른 구독으로 전환하거나 다른 사용자로 대체하지 않습니다. macOS OpenSSL과 신뢰할 수 있는 CA 번들은 [런타임 문제 해결](docs/SETUP.md#runtime)을 참고하세요.

<a name="post-login-run"></a>

## 3. 로그인 후 통합 설정 및 실행

`.env`와 Track 2 로컬 구성의 대상·폴더·채널 접근 범위와 사용 비용을 검토한 뒤 저장소 루트에서 실행하세요.

```bash
python3 -m tools.run_demo run --apply --m365-sso
```

`--apply`는 검토한 대상으로 쓰기를 허용하며 추가 테넌트 확인을 묻지 않습니다. `--m365-sso`는 이미 로그인한 게시자의 브라우저 세션으로 토큰을 받습니다. 이미 승인된 `GRAPH_ACCESS_TOKEN`을 환경으로 제공한 경우 이 옵션을 생략합니다. Track 4는 기존 Work IQ 사용자 세션을 사용합니다. 두 앱 모두 `prompt=none`으로 인증하며 로그인 세션이나 동의가 없으면 중단합니다. 추가 권한이나 동의를 요청하는 인증으로 전환하지 않습니다.

| 트랙 | 로그인 후 자동으로 수행 | 실행 전에 준비할 사항 |
| --- | --- | --- |
| 1 · Fabric IQ | 항목 ID가 없으면 승인된 작업 영역에 14개 CSV와 Notebook을 배포·실행하고 Ontology/GraphModel을 구성합니다. ID가 있으면 재배포하지 않고 실데이터를 검증합니다. | 기존 Fabric 용량·작업 영역, IQ 기능 활성화 및 해당 계정의 접근 권한 |
| 2 · Work IQ | 이미 승인된 앱으로 게시자 전용 팀·저장 위치를 준비하고, 아직 완료 기록이 없는 워크숍 샘플만 게시합니다. 기존 60개 게시 기록이 있으면 재게시 없이 조회·검색합니다. 새 게시 후에는 검색 인덱싱을 최대 세 차례 더 확인합니다. | 게시자 라이선스, 등록된 앱과 사전 승인된 위임 범위, 이미 검토한 대상 접근 권한. 제한 사용자나 외부 사용자에게 공유하지 않습니다. |
| 3 · Web IQ | 전용 Foundry 배포를 재사용해 워크숍 3개와 데모 5개의 공개 웹 검색·인용을 실행합니다. | 이미 배포한 모델과 승인된 추론 권한 |
| 4 · Foundry IQ | 기존 Search와 계획 모델을 확인하고 Ontology 지식 원천/베이스를 생성 또는 재사용합니다. 별도 Work IQ 앱·페더레이션과 기존 조회 사용자 동의가 있으면 Work IQ용 정의도 준비하고 Q1–Q5의 다섯 원천을 실행합니다. Work IQ가 막히면 Ontology만 진단하며 Track 4는 통과로 표시하지 않습니다. | 이미 승인된 Search Basic 및 기존 역할, 계획·답변 모델, 격리 M365 테넌트의 [Work IQ 활성화 및 사용자·과금 설정](https://learn.microsoft.com/microsoft-365/copilot/extensibility/work-iq/enable-work-iq), 별도 앱 동의 |

`run`은 Azure 역할·Entra 동의·사용자 라이선스를 변경하지 않고, Search나 Foundry 계정 또는 모델 배포를 새로 구매·생성하지 않습니다. Search Basic은 유휴 상태에도 과금되며 기존 Fabric, 모델, Work IQ 사용량에는 요금이 발생할 수 있습니다. 비어 있는 테넌트에서 로그인만으로 과금과 테넌트 권한이 승인되지는 않습니다.

기본 `run`은 과금 설정을 변경하지 않습니다. [과금 자동화 사전 조건](track4/README.md#work-iq-billing)을 검토하고 승인한 경우에만 아래처럼 명시적으로 적용합니다. 변수에는 승인된 격리 M365 테넌트 UUID와 고정된 조회 사용자 UPN을 지정합니다.

```bash
python3 -m tools.run_demo run --apply --m365-sso --apply-workiq-billing \
  --confirm-tenant "$APPROVED_M365_TENANT_ID" --confirm-user "$APPROVED_WORKIQ_QUERY_UPN" \
  --ack-preview-and-billing
```

Track 1–3 실행 후 `workiq-billing.json`에 과금 결과를 따로 기록합니다. 조회 사용자의 실제 과금이 확인되지 않으면 Track 4는 메타데이터만 점검하고 통합 결과는 `incomplete`가 됩니다. 이 옵션은 Work IQ Preview 활성화나 앱 동의를 부여하지 않습니다.

<a name="3-set-up-one-stage-at-a-time"></a>

### 최초 승인 및 단계별 설정

`python3 -m tools.run_demo setup --help`로 사용 가능한 단계와 옵션을 확인하세요. 이 명령에는 로그인이나 `.env` 설정이 필요하지 않습니다. 아래 표에서 필요한 단계를 하나씩 선택하고, 이미 승인된 리소스와 로컬 상태가 있는 단계는 건너뜁니다.

| 순서 | 단계 | 결과 및 사전 조건 |
| --- | --- | --- |
| 1 | `fabric` | 기존의 승인된 작업 영역을 사용합니다. 원본 입력 14개와 런타임 파일을 올리고 Notebook을 배포·실행합니다. Ontology를 검증하고 GraphModel을 구체화한 뒤 항목 ID를 `.env`에 채웁니다. |
| 2 | `m365-app` → `m365-consent` → `m365-targets` → `m365-publish` | 공개 클라이언트를 등록하고 승인된 **게시자 한정** Graph 위임 권한에 동의합니다. 비공개 팀과 저장 위치를 만든 뒤 샘플 60개를 게시합니다. 대상 준비와 게시에는 게시자로 `--interactive`를 사용하거나 승인된 단기 `GRAPH_ACCESS_TOKEN`을 프로세스 환경에 지정합니다. 게시 전에 실제 폴더·채널 접근 권한을 확인하세요. |
| 3 | `track3-model` / `track4-model` | 배포를 재사용한다면 선택 사항입니다. 할당량을 확인하고 범위가 제한된 추론 권한과 함께 키 인증을 사용하지 않는 Foundry 스택을 만듭니다. Track 3은 Git에서 제외되는 대상 파일을 저장하고 Track 4는 `.env` 값을 채웁니다. 각 전용 배포에는 별도 리소스 그룹이 필요합니다. |
| 4 | `search` | Fabric Ontology와 준비된 검색 계획 모델이 필요합니다. 전용 Search 그룹과 Basic 서비스를 만들거나 재사용하고 범위가 제한된 역할을 구성합니다. 엔드포인트와 시스템 관리 ID를 `.env`에 채웁니다. |
| 5 | `workiq-user` | 격리 M365 테넌트의 비관리자 `demo`를 만들거나 고정된 계정을 재사용합니다. 선택 적용으로 게시된 SharePoint 샘플 5개에 읽기 권한을 부여하거나 이미 보유한 승인 좌석을 할당합니다. |
| 6 | `workiq-billing` | 조회 사용자의 유효 과금을 확인합니다. `--discover-ids`는 기존 그룹·정책 ID를 조회해 로컬에만 저장합니다. 별도 적용 승인 시 정책을 만들거나 재사용하고, 승인된 단일 사용자 그룹을 연결합니다. |
| 7 | `workiq-auth` | `--check-existing`으로 **M365**의 과금 정책, 조회 사용자, 활성화와 앱 동의를 읽기 전용으로 확인합니다. 적용 시 조회 사용자의 유효한 과금을 확인한 뒤 Work IQ 앱과 Search 페더레이션을 준비합니다. 활성화·정책 그룹 연결·동의 부여는 각각 명시적으로 승인한 경우에만 실행합니다. |
| 8 | `knowledge` | Work IQ 활성화, 과금, 사용자 할당, 동의를 확인한 뒤, Search 서비스에 Ontology용과 Work IQ용 단일 원천 지식 베이스를 각각 생성하거나 검증합니다. |

환경 설정과 로그인을 마친 뒤, 예를 들어 `fabric` 단계의 계획을 확인합니다. `--apply`가 없으면 서비스에 쓰지 않습니다. Fabric 계획은 선택한 작업 영역을 읽습니다.

```bash
python3 -m tools.run_demo setup fabric
```

대상, 수신자, 권한, 요금을 검토한 뒤 아래에서 필요한 단계만 하나씩 적용하세요. `--apply`는 `.env`에서 해당 단계의 테넌트를 읽고 화면에 표시합니다. 승인한 테넌트인지 확인한 뒤 `y`를 입력해야 진행합니다. 비대화형 환경에서는 독립적으로 확인한 실제 UUID를 `--confirm-tenant`로 지정해야 합니다.

```bash
python3 -m tools.run_demo setup fabric --apply
python3 -m tools.run_demo setup m365-app --apply
python3 -m tools.run_demo setup m365-consent --apply
python3 -m tools.run_demo setup m365-targets --apply --interactive
python3 -m tools.run_demo setup m365-publish --apply --interactive
python3 -m tools.run_demo setup track3-model --apply
python3 -m tools.run_demo setup track4-model --apply
python3 -m tools.run_demo setup search --apply
python3 -m tools.run_demo setup workiq-user
python3 -m tools.run_demo setup workiq-billing
python3 -m tools.run_demo setup workiq-billing --discover-ids
python3 -m tools.run_demo setup workiq-auth --check-existing
python3 -m tools.run_demo setup workiq-auth --apply --ack-preview-and-billing
python3 -m tools.run_demo setup knowledge --apply
```

`workiq-user` 계획이 표시한 테넌트와 UPN을 확인한 뒤 [데모 계정 적용 명령](track4/README.md#work-iq-demo-user)을 실행합니다. `--share-samples`를 붙이면 Q1–Q5에 해당하는 파일 5개에만 읽기 권한을 부여하고, `--apply` 없이 실행하면 그 권한을 조회만 합니다. 파일 권한은 SharePoint 라이선스나 Work IQ 과금 배정을 대신하지 않습니다.

`workiq-billing`과 `workiq-auth --check-existing`의 읽기 전용 점검은 격리 M365 관리자 세션을 사용하며 Azure 구독 조회 권한을 요구하지 않습니다. 과금 조회가 `403`이면 정책이 **없다**고 판단하지 않습니다. 정책 생성·배정은 [과금 적용 명령](track4/README.md#work-iq-billing)을, 누락된 Preview 활성화나 별도 앱 동의는 [Work IQ 인증 설정](track4/README.md#automatic-search-and-knowledge-base-setup)을 사용하세요. `workiq-auth` 자체는 새 과금 정책을 만들지 않습니다.

Track 2 게시자 동의는 `WorkIQAgent.Ask` 및 `access_as_user`를 대체하지 **않습니다**. 활성화·과금·할당·동의와 Preview 위험을 검토한 후에만 `IQ_WORKIQ_PREVIEW_ACK=acknowledged`를 설정합니다. 이 설정 자체가 자격을 검증하지는 않습니다. Work IQ Preview는 작업을 실행하거나 Azure 규정 준수 경계 밖에서 데이터를 처리할 수 있습니다. 조회 프롬프트로 읽기 전용을 강제하거나 워크숍 폴더로 범위를 제한할 수는 없습니다.

Git에서 제외되는 Track 2 구성, 앱·프로비저닝 상태, 게시 기록은 테넌트별로 보존합니다. 설정 절차는 기존 게시 구성을 덮어쓰거나 대상이 기록되지 않은 예전 게시 기록에서 쓰기를 재개하지 않습니다. 클라우드 작업이 실패하거나 시간 초과되면 같은 승인 대상에서 재시도하기 전에 상태를 확인하세요. 기존 콘텐츠를 검증하기 위해 다시 게시하지 않습니다.

<a name="4-verify-live-and-review-the-evidence"></a>
<a name="4-verify-and-review-the-evidence"></a>

## 4. 실행 검증 및 근거 확인

```bash
# Track 1–3을 검증하고 Track 4는 메타데이터만 확인합니다.
python3 -m tools.run_demo verify --m365-sso

# 네이티브 Work IQ Preview 승인 및 지식 베이스 설정 후 Q1–Q5의 다섯 가지 근거를 모두 검증합니다.
python3 -m tools.run_demo verify --m365-sso --include-native-workiq
```

`verify`는 리소스 생성, 게시, 권한 변경을 하지 않습니다. Track 1은 원본 CSV와 SQL 테이블의 모든 행(중복 및 null 포함), 지표 쿼리 5개의 값, GQL 쿼리 5개를 확인합니다. Track 2는 지정된 게시자의 기존 게시물과 Q1–Q5 검색을 검증합니다. Teams 검색 인덱스와 제한 사용자 접근 차단은 별도 검사입니다. Track 3은 기본적으로 전용 대상 파일을 사용합니다. 다른 승인 파일은 `--track3-config PATH`, `.env`의 배포는 `--shared-foundry`로 명시해 선택합니다. Track 4의 `ready`는 메타데이터가 준비됐다는 뜻입니다. `--include-native-workiq`는 기존 Work IQ 브라우저 세션을 사용하며 모든 시나리오에서 다섯 원천을 직접 조회한 근거와 유효한 인용을 요구합니다. 공개 웹 질의에는 Fabric 행, M365 콘텐츠, 내부 식별자를 전달하지 않습니다.

두 명령 모두 `outputs/verification/<UTC-run-id>/`에 트랙별 보고서와 `verification.json`을 저장합니다. `run`은 설정 상태도 기록합니다. `track4.json`의 `report` 참조를 따라가면 Search 지식 베이스와 Work IQ 차단 원인을 볼 수 있습니다. 한 트랙이 차단돼도 독립된 나머지 트랙은 실행하며, 차단·미완료·메타데이터 전용이면 0이 아닌 코드로 종료합니다. 보고서는 비공개로 보관하고 발표 전에 원문 인용과 권한을 확인하세요.

**최신 전체 검증(2026-11-30 UTC):** 기존 승인 환경에서 `run --apply --m365-sso`를 실행해 **Track 1–3을 통과**했습니다. Track 4는 승인된 Search Basic을 재사용해 Ontology 지식 원천과 베이스를 만들었고, Q1에서 원본 행을 포함한 네이티브 Ontology 참조 1건과 답변 모델의 추론 응답을 확인했습니다. 격리 M365 테넌트의 Work IQ 사전 조건을 확인할 수 없어 다섯 원천을 사용하는 Q1–Q5는 실행하지 못했습니다. 권한을 새로 요청하거나 부여하지 않았으며, 전체 결과는 `incomplete`(종료 코드 `1`)입니다.

비공개 보고서는 `outputs/verification/20261130T165343747867Z/verification.json`에 있습니다. 이번 실행은 이미 승인된 환경을 검증했으며 빈 테넌트 재구축은 검증하지 않았습니다. [트랙별 검증 결과](docs/VALIDATION.md#post-login-verification), [시연 절차](docs/DEMO.md), [통합 설계](docs/FOUR_IQ_INTEGRATION.md)를 참고하세요.

**Work IQ 설정 재점검(2026-12-01 KST):** `--check-existing`은 `blocked`(종료 코드 `2`)를 반환했습니다. 기존 관리자 세션으로는 과금 정책 조회가 `403`이어서 정책의 존재 여부를 확인하지 못했습니다. Work IQ 서비스 주체와 지정된 이름의 데모 앱 두 개는 조회되지 않았고, 조회 사용자도 지정되지 않았습니다. 테넌트와 `.env`는 변경하지 않았습니다.

**AlexW 과금 자동화 점검(2026-12-01 KST):** 새 `workiq-billing` 단계에서 고정된 AlexW 계정을 확인했지만, 기존 관리자 세션의 사용자 과금 조회가 `403`으로 차단됐습니다(종료 코드 `2`). 승인된 단일 사용자 그룹과 기존 정책 ID 또는 새 정책의 청구 대상·월간 한도도 구성되지 않았습니다. 정책 생성·배정, 추가 동의, Preview 활성화는 하지 않았습니다. 비공개 보고서: `outputs/verification/20261201T043047282173Z/workiq-billing-audit.json`.

같은 세션으로 `workiq-billing --discover-ids`를 실행했지만 과금 조회가 `403`으로 차단돼 그룹·정책 ID를 저장하지 않았습니다. `.env`와 테넌트는 변경되지 않았습니다. 비공개 보고서: `outputs/verification/20261201T045807158574Z/workiq-billing-discovery.json`.
