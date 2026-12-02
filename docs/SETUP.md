# 데모 환경 설정

**한국어** · [English](SETUP.en.md)

설정과 검증 명령의 실행 순서는 [루트 README](../README.md)를 참고하세요. 이 문서는 접근 요구 사항과 문제 해결 방법을 설명합니다. 오프라인 시뮬레이션 모드는 없습니다. 현재 Fabric, Microsoft 365 또는 Foundry 호출로 얻은 결과만 시연합니다.

<a name="runtime"></a>

## 런타임

```bash
python3 -m pip install -r requirements.txt
```

SQL 엔드포인트 계정에 Lakehouse 테이블 읽기 권한이 필요합니다. 기존 독립 실행은 `Authentication=ActiveDirectoryDefault`를 사용할 수 있습니다. 아래의 분리된 데모 구성은 선택한 Azure CLI 계정으로 SQL 인증을 고정합니다. 로컬 CSV 테스트에는 `requirements.txt` 설치가 필요하지 않습니다.

macOS에서 OpenSSL이 설치된 상태인데도 `mssql-python`이 라이브러리를 불러오지 못하면 Python 프로세스에 라이브러리 디렉터리를 지정합니다. 최근 검증에서는 Homebrew의 `openssl@3`을 사용했습니다.

```bash
DYLD_LIBRARY_PATH="$(brew --prefix openssl@3)/lib" python3 -m tools.verify_fabric
```

`DYLD_LIBRARY_PATH`는 필요한 명령에만 적용합니다.

Fabric API, OneLake, Track 2의 Microsoft Graph에 연결할 때는 Python의 기본 신뢰 저장소에 `certifi` 공개 CA를 추가합니다. Python에 기본 CA 파일이 없더라도 데모를 실행하는 같은 `python3`에 위 패키지를 설치하면 공개 인증서를 검증할 수 있습니다. 조직 프록시 등에서 별도 CA를 사용하는 경우에는 승인된 PEM CA 번들 경로를 `SSL_CERT_FILE`에 지정하세요. 이 명시적 설정이 우선하며 TLS 검증을 끄지 않습니다.

<a name="separate-azure-identity-for-tracks-1-3-and-4"></a>

## Track 1·3·4의 별도 Azure 계정

Track 2는 자체 Microsoft 365 테넌트를 사용합니다. Fabric IQ, Web IQ, Foundry IQ에는 다른 Azure 계정 및 Entra 테넌트를 사용하세요. `IQ_AZURE_TENANT_ID`에는 해당 테넌트 UUID를, `IQ_AZURE_ACCOUNT`에는 로그인 UPN 또는 CI용 페더레이션 앱 클라이언트 ID를 지정합니다. `AZURE_CONFIG_DIR`은 저장소 밖의 전용 디렉터리로 지정하고 일반 Azure CLI 캐시 및 Track 2 캐시와 분리합니다.

통합 실행기와 Track 1·3·4 실행기는 Git에서 제외되는 루트 `.env`에서 비밀이 아닌 설정을 읽습니다. README의 비공개 파일 설정으로 `.env.example`을 복사합니다. 프로세스 환경 변수는 빈 값도 우선합니다. `.env`에는 `$HOME` 대신 실제 절대 경로를 적습니다. 프로비저닝 스크립트는 생성된 설정 중 누락되거나 빈 값만 채우며 액세스 토큰, API 키, 암호 또는 클라이언트 암호를 저장하지 않습니다. 명시적 과금 리소스 준비와 별도 M365 동의는 [Track 4 설정](../track4/README.md#automatic-search-and-knowledge-base-setup)을 참고하세요.

Track 4는 명시적으로 구성한 네이티브 Work IQ 원천과 별도로 인증한 Track 2 사용자를 통해서만 Track 2에 접근합니다. [`workiq-user`](../track4/README.md#work-iq-demo-user)는 격리된 비관리자 계정을 준비하고 승인된 샘플 파일의 읽기 권한을 선택적으로 부여합니다. 임시 암호 인계 파일은 저장소 밖의 개인 파일로만 유지합니다. [후속 설정](../track4/README.md#automatic-search-and-knowledge-base-setup)은 기존 설정을 확인하고 승인된 정책 연결·활성화·동의만 적용하며 과금 정책을 새로 만들지 않습니다. 테넌트 간 검색은 아직 검증하지 않았습니다.

```bash
python3 -m tools.run_demo login azure
```

스크립트는 대상을 `track2/provision-config.local.json`과 비교합니다. 해당 파일이 없으면 `IQ_M365_TENANT_ID`를 Track 2 테넌트 UUID로 지정하고, 사용자 로그인인 경우 `IQ_M365_ACCOUNT`를 게시자 UPN으로 지정합니다. 이 값들은 Git에 넣지 않습니다. 동일 테넌트 또는 게시자, 일치하지 않는 Azure 로그인 또는 토큰, 비활성 Foundry 구독은 거부합니다.

선택한 Azure 데모 테넌트의 Lakehouse로 Fabric 대상 변수를 설정합니다. 기존 Foundry 배포를 사용한다면 `AZURE_OPENAI_SUBSCRIPTION`, `AZURE_RESOURCE_GROUP`, `AZURE_AI_ACCOUNT_NAME`을 설정합니다. 구성한 Azure OpenAI 엔드포인트는 활성 구독에 있는 해당 리소스와 일치해야 합니다. 이 모드에서 Foundry API 키나 Bearer 토큰 재정의를 사용하지 않습니다. 독립 Track 4는 Fabric SQL, Ontology, GQL, 테넌트 간 네이티브 Work IQ, 공개 웹 근거를 요구합니다. 기존 Microsoft Graph Search 어댑터는 사용하지 않습니다.

<a name="track-3-and-track-4-settings"></a>

### Track 3·4 설정

통합 실행기의 `setup track3-model` 단계는 Web IQ 전용 리소스 그룹과 배포를 만듭니다. 통합 검증기는 기본적으로 해당 로컬 대상 파일을 사용합니다. 독립 Track 3 브리핑에서 이 파일을 고르려면 `--provisioned-config`를 지정합니다. Track 4 대상은 변경하지 않습니다.

별도 계정으로 로그인한 뒤 `.env` 또는 프로세스 환경에서 다음 값을 설정합니다.

| 설정 | 대상과 접근 권한 |
| --- | --- |
| `AZURE_OPENAI_SUBSCRIPTION`, `AZURE_RESOURCE_GROUP`, `AZURE_AI_ACCOUNT_NAME` | 명시적으로 선택한 활성 Azure 구독과 승인된 Foundry 계정. 실행 계정에는 계정 및 배포 메타데이터에 대한 Azure 읽기 권한이 필요합니다. |
| `AZURE_OPENAI_MODEL`, 선택 사항 `AZURE_OPENAI_ENDPOINT` | Responses 및 Web Search를 지원하는 준비된 배포. 엔드포인트를 생략하면 Track 3·4 독립 실행기가 구성된 계정에서 결정합니다. 명시적으로 지정한 URL은 그 계정과 일치해야 합니다. 실행 계정에 Entra 추론 권한이 필요합니다. |
| `FABRIC_WORKSPACE_ID`, `FABRIC_LAKEHOUSE_ID` (Track 1·4) | Track 1 원본 CSV 14개를 적재한 Lakehouse의 작업 영역·항목 ID. Lakehouse에 대한 Fabric REST 읽기 권한과 SQL 분석 엔드포인트의 `SELECT` 권한이 필요합니다. |
| `FABRIC_ONTOLOGY_ID`, `FABRIC_GRAPH_MODEL_ID` (Track 1·4) | 기존 Track 1 Ontology와 구체화된 GraphModel. 사전 점검은 Lakehouse 바인딩과 그래프 프로젝션을 검사합니다. 실제 실행에서 고정된 읽기 전용 GQL을 실행합니다. |
| `FOUNDRY_IQ_SEARCH_ENDPOINT`, `FOUNDRY_IQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_ONTOLOGY_SOURCE` (Track 4만) | 기존 Search 서비스와 Ontology 전용 지식 베이스 및 원천. [Track 4 설정](../track4/README.md#configure-the-sources)을 참고하세요. Search는 Fabric 작업 영역과 같은 테넌트에 있어야 합니다. Azure 사용자에게 Fabric 접근 권한과 Search 정의 읽기·검색 권한이 필요합니다. |
| `FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_WORKIQ_SOURCE` (Track 4만) | 같은 Search 서비스에 만든 하나의 Work IQ 원천 전용 지식 베이스. |
| `IQ_WORKIQ_APP_ID`, `IQ_WORKIQ_CLIENT_ID`, `IQ_WORKIQ_USER_OID`, `IQ_WORKIQ_PREVIEW_ACK` (Track 4만) | Work IQ API·공개 클라이언트 앱 ID, 대상 M365 사용자 개체 ID, Preview 검토를 명시하는 `acknowledged` 값. 자동 설정에는 `IQ_WORKIQ_ACCOUNT`에 승인된 조회 사용자 UPN을 지정합니다. [테넌트 간 설정](../track4/README.md#cross-tenant-native-work-iq)을 참고하세요. |

Track 3은 Foundry 설정만 필요하고 Fabric에 연결하지 않습니다. Track 4는 선택한 Lakehouse 메타데이터에서 SQL 대상을 확인합니다. `FABRIC_SQL_SERVER`와 `FABRIC_SQL_DATABASE`는 별도 SQL CLI의 입력이며 Track 4 실행기의 입력은 아닙니다. [새 Track 4 답변 모델 배포](../track4/README.md#run-q1q5)는 `.env`의 구독과 전용 그룹·계정을 사용하는 `setup track4-model` 단계로 준비합니다. 이 단계에는 프로비저닝 및 계정 범위 역할 할당 권한이 필요합니다. 일반 시나리오 실행은 배포를 만들거나 역할을 변경하지 않습니다. 어떤 모드도 대체 구독을 고르지 않습니다. 소유자가 [비활성 구독을 다시 활성화](https://learn.microsoft.com/azure/cost-management-billing/manage/subscription-disabled)하거나 대체 구독을 승인해야 합니다.

## 서비스 설정

| 트랙 | 환경 변수 또는 구성 | 필요한 접근 권한 |
| --- | --- | --- |
| Fabric IQ | `FABRIC_SQL_SERVER`, `FABRIC_SQL_DATABASE` | SQL 엔드포인트 읽기 권한이 있는 Entra 계정 |
| Work IQ 검색 | `GRAPH_ACCESS_TOKEN`, `TRACK2_SHAREPOINT_SCOPE`, `TRACK2_ONEDRIVE_SCOPE`, `TRACK2_OUTLOOK_SCOPE`, `TRACK2_TEAMS_SCOPE` | 단기 위임 토큰, 원천별 Graph 읽기 권한 및 접근 제어 목록(ACL) |
| Track 4 네이티브 Work IQ | Search 지식 베이스·원천 및 위의 `IQ_WORKIQ_*` 설정 | 별도 Track 2 사용자, Work IQ 활성화·과금, 앱 동의 및 관리 ID 페더레이션. Graph 토큰으로 대체하지 않음 |
| Work IQ 프로비저닝 | `--interactive`(게시자 한정) 또는 `GRAPH_ACCESS_TOKEN`, 로컬 `track2/provision-config.local.json` | 위임 권한 `User.Read`, `Team.Create`, `Team.ReadBasic.All`, `TeamMember.Read.All`, `Channel.Create`, `Channel.ReadBasic.All`, `ChannelMember.ReadWrite.All`, `Files.ReadWrite.All`, `Sites.ReadWrite.All`. 두 계정 설정에는 `User.ReadBasic.All`도 필요 |
| Work IQ 게시 | `--interactive` 또는 `GRAPH_ACCESS_TOKEN`, 생성된 `track2/publish-config.provisioned.local.json` | 위임 권한 `User.Read`, `Files.ReadWrite.All`, `Sites.ReadWrite.All`, `Mail.Send`, `ChannelMessage.Send`, 게시자 한정 동의 |
| Work IQ 검증 | `--interactive` 또는 `GRAPH_ACCESS_TOKEN`, 생성된 게시 구성과 게시 기록 | 위임 권한 `User.Read`, `Team.ReadBasic.All`, `Channel.ReadBasic.All`, `ChannelMessage.Read.All`, `Sites.Read.All`, `Files.Read.All`, `Mail.Read` |
| Web IQ / Foundry IQ | 승인된 배포 대상과 격리된 Azure CLI 로그인. 통합 검증기는 키 또는 Bearer 토큰 재정의를 허용하지 않음 | 승인 배포에 대한 접근, Responses API, Web Search 도구 |

Graph 검색에는 최소 권한을 사용합니다. SharePoint는 `Sites.Read.All`, OneDrive는 `Files.Read.All`, Outlook은 `Mail.Read`가 필요합니다. Teams의 `chatMessage` 검색에는 `ChannelMessage.Read.All`과 `Chat.Read`(또는 `Chat.ReadWrite`)가 필요합니다. Track 2 검증기의 채널 직접 조회에는 `ChannelMessage.Read.All`이 필요하며 채팅 읽기 권한은 필요하지 않습니다. 검색 어댑터는 위임 권한이나 질의 범위가 없으면 그 원천을 사용 불가로 표시합니다. 사용자 토큰을 애플리케이션 권한으로 승격하지 않습니다.

## Track 2 사전 조건

격리된 데모 테넌트에서 `publisherUpn`에 활성 Teams, SharePoint Online(OneDrive 접근 포함), Exchange Online 서비스 플랜과 사용할 수 있는 사서함이 있는지 확인합니다. 단일 테넌트 `IQ Workshop Provisioner` 공개 클라이언트를 등록합니다. 권한 있는 Entra 관리자는 테넌트 전체가 아니라 **`publisherUpn`에만** Microsoft Graph 위임 권한에 동의합니다. 검증에서는 동의에 `Global Administrator`를 사용했습니다. 별도 관리자가 동의를 부여하면 게시자에게 해당 역할이 필요하지 않습니다. [Track 2 사전 조건](../track2/README.md#prerequisites)과 Track 2 가이드의 등록·동의 명령을 참고하세요.

## M365 대상 안전 수칙

Git에서 제외되는 로컬 상태는 테넌트별로 보존합니다. 기존 앱 개체 ID를 명시적으로 재사용하기 전에 내용을 확인합니다. 두 계정 검사를 할 때만 라이선스를 갖춘 제한 테스트 계정을 준비합니다. 계정 생성과 라이선스 할당은 스크립트 범위가 아닙니다. 두 계정용 `python3 -m tools.run_demo setup m365-targets --with-restricted-user`는 네트워크 호출 없이 계획을 출력합니다. 적용하려면 `--apply`를 추가하고 표시된 테넌트를 승인합니다. 스크립트는 게시자만 있는 비공개 팀을 만들고 기본 SharePoint Documents 라이브러리와 게시자의 OneDrive를 준비합니다. ACL 폴더를 만든 뒤 제한 사용자에게는 `Participants` 폴더 읽기 접근만 부여합니다. 공유 채널 7개를 만들며 제한 사용자는 리더십·데이터 품질에 해당하지 않는 5개 채널에만 추가합니다. 비동기 팀·채널 생성을 이어갈 수 있도록 진행 상황을 로컬에 저장합니다.

프로비저닝 도구는 테넌트 전체 공유 정책을 변경하거나 기존 권한을 제거하거나 계정을 만들고 라이선스를 할당하지 않습니다. 실제 접근 권한을 증명하지도 않습니다. 두 계정으로 직접 폴더 접근 및 채널 표시를 확인한 후 게시하세요. 상속된 SharePoint 권한과 테넌트 정책은 해당 서비스에서 확인해야 합니다. 생성된 게시 구성은 `track2/publish-config.provisioned.local.json`이며 게시자는 그 대상에 콘텐츠를 올립니다.

`setup m365-targets`는 기본적으로 게시자만 구성하며 제한 계정, 공유, 접근 차단 검사를 생략합니다. 두 계정 모드(`--with-restricted-user`)를 적용할 때만 승인된 단기 위임 `GRAPH_ACCESS_TOKEN`을 프로세스 환경으로 제공하세요. 업로드 전 실제 권한을 검토하세요. 게시자 모드로 제한 사용자 격리를 검증했다고 주장할 수 없으며, 이 모드에서 저장한 프로비저닝 상태를 두 계정 모드에서 재개할 수도 없습니다.

게시 도구는 워크숍 메일 15개를 로그인한 게시자의 사서함으로만 보내며 샘플 역할명은 텍스트로만 표시합니다. 팀 스레드는 로그인 사용자로 구성된 채널에 게시합니다. `python3 -m tools.run_demo setup m365-publish`로 쓰기 계획을 확인한 뒤 `--apply`를 추가해 표시된 테넌트를 승인합니다. 운영 사서함이나 공유 사서함은 사용하지 않습니다.

## 운영 통제

- 테넌트 소유자, 데모 운영자, 예산 담당자, 정리 담당자를 지정합니다.
- 합성 워크숍 콘텐츠만 사용하고 고객 데이터나 내부 레코드를 추가하지 않습니다.
- 게시자의 `.local.json` 구성과 `publish_state.local.json` 상태 파일을 Git이나 팀 외부로 공유하는 백업에 넣지 않습니다.
- 두 계정 접근 제어를 시연한다면 Foundry에 연결하기 전에 양쪽 계정으로 라이브러리·폴더·채널 ACL을 확인합니다.
- 지원되지 않는 원천이거나 접근을 확인할 수 없으면 중단합니다. 기존 Graph Search 흐름은 토큰 사용자가 Fabric 사용자와 일치해야 합니다. 독립 Track 4는 별도로 인증한 M365 사용자의 테넌트 및 개체 ID를 고정하며 두 계정을 같은 사람으로 가정하지 않습니다.
- 시연 후 단기 토큰을 폐기합니다. 이메일 보존 기간을 확인하고 이 데모를 위해 만든 리소스만 제거합니다.

## 공식 참고 자료

- [Fabric Lakehouse SQL 분석 엔드포인트](https://learn.microsoft.com/fabric/data-warehouse/sql/overview)
- [Microsoft Graph Search API](https://learn.microsoft.com/graph/search-concept-overview)
- [Microsoft Graph 권한 참조](https://learn.microsoft.com/graph/permissions-reference)
- [Microsoft Graph 팀 만들기](https://learn.microsoft.com/graph/api/team-post?view=graph-rest-1.0)
- [Microsoft Graph 앱 등록](https://learn.microsoft.com/graph/api/application-post-applications?view=graph-rest-1.0)
- [Microsoft Graph 특정 사용자 위임 권한 동의](https://learn.microsoft.com/graph/api/oauth2permissiongrant-post?view=graph-rest-1.0)
- [Microsoft Graph 채널 만들기](https://learn.microsoft.com/graph/api/channel-post?view=graph-rest-1.0)
- [Microsoft Graph 채널 filesFolder 조회](https://learn.microsoft.com/graph/api/channel-get-filesfolder?view=graph-rest-1.0)
- [Microsoft Graph 폴더 만들기](https://learn.microsoft.com/graph/api/driveitem-post-children?view=graph-rest-1.0)
- [Microsoft Graph 드라이브 항목 공유](https://learn.microsoft.com/graph/api/driveitem-invite?view=graph-rest-1.0)
- [mssql-python Entra 인증](https://learn.microsoft.com/sql/connect/python/mssql-python/entra-authentication?view=sql-server-ver17)
- [Foundry Responses API Web Search](https://learn.microsoft.com/azure/foundry/openai/how-to/web-search)
