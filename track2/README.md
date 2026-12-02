# Track 2 · Work IQ

**한국어** · [English](README.en.md)

Work IQ는 위임 Graph 토큰으로 Microsoft 365에 접근합니다. [원본 워크숍 패키지](data/workshop/README.md)는 SharePoint DOCX 15개, OneDrive DOCX 12개, Outlook EML 15개, Teams 스레드 18개(메시지 55개)로 총 업무 항목 60개를 담고 있습니다.

[통합 README](../README.md)에 게시자 한정 설정과 게시물 조회 검증 순서가 있습니다. 아래 독립 명령은 선택적인 두 계정 확인도 설명합니다.

<a name="word-document-languages"></a>

## Word 샘플 언어

| 원천 | 한국어 원본 | 영어판 |
| --- | --- | --- |
| SharePoint (15개) | [한국어 DOCX](data/workshop/generated/sharepoint/) | [English DOCX](data/documents/en/sharepoint/) |
| OneDrive (12개) | [한국어 DOCX](data/workshop/generated/onedrive/) | [English DOCX](data/documents/en/onedrive/) |

영어판은 원본과 같은 상대 폴더에 대응하며 확장자 앞에 `.en`을 붙입니다. 열람용 번역본으로만 제공하며 원본 워크숍 패키지, 매니페스트, M365 게시 대상 또는 60개 항목 수에는 포함되지 않습니다. Outlook·Teams 샘플은 원본 데이터로 보존합니다.

<a name="prerequisites"></a>

## 사전 조건

격리된 Microsoft 365 데모 테넌트를 사용합니다. 프로비저닝 전에 다음을 확인하세요.

- **Entra 관리자:** 대상 테넌트의 계정으로 요청된 Microsoft Graph 위임 권한을 부여할 수 있어야 합니다. 검증에서는 `Global Administrator`를 사용했습니다. 관리자와 게시자가 다르면 게시자에게 해당 역할이 필요하지 않습니다.
- **라이선스가 있는 게시자:** `publisherUpn`으로 지정한 계정에 활성 **Teams, SharePoint Online, Exchange Online** 서비스 플랜이 있어야 합니다. Teams를 사용하고 SharePoint 문서 라이브러리 및 자신의 OneDrive에 접근하며 Outlook 샘플을 위한 Exchange Online 사서함을 열 수 있는지 확인합니다. 테넌트 구독만으로 사용자 서비스가 활성화되지는 않습니다.
- **앱 등록 및 동의:** Microsoft Entra ID에 `IQ Workshop Provisioner`를 단일 테넌트 공개 클라이언트로 등록합니다. 권한 있는 관리자가 테넌트 전체가 아닌 **`publisherUpn`에만 Microsoft Graph 위임 권한**을 승인합니다(`Principal` 동의). 등록만으로 동의가 생기지는 않습니다. 승인 후 게시자로 앱에 로그인해 위임 Graph 토큰을 받습니다.

두 계정 접근 제어를 확인할 때만 라이선스를 갖춘 별도의 제한 테스트 계정이 필요합니다. [게시자 한정 옵션](#publisher-only-option)을 쓰면 생략합니다. 스크립트는 계정 생성, 라이선스 할당, 테넌트 전체 정책 변경을 하지 않습니다.

검증된 게시자 한정 실행에서는 `track2/provision-config.local.json`의 계정이 관리자 겸 게시자였습니다. `Global Administrator` 역할과 서비스 플랜 세 개를 확인했고 위임 동의가 해당 계정에만 적용됨을 검증했습니다.

Python 패키지를 설치합니다(`python3 -m pip install -r requirements.txt`). 앱 등록과 관리자 동의에는 Azure CLI도 필요합니다. 프로비저닝, 게시, 검증 명령은 `--interactive`로 등록 앱에 로그인할 수 있으며 토큰은 메모리에만 보관합니다. 테넌트 ID, 자격 증명, 생성 구성, 게시 기록은 데모에 포함하지 않습니다.

## 1. 격리된 M365 대상 준비

[루트 README](../README.md#2-환경-설정-및-로그인)에 따라 `.env`와 `track2/provision-config.local.json`을 준비합니다. JSON의 `tenantId`와 `publisherUpn`은 `.env`와 일치시킵니다. 팀 이름을 지정하고, 두 계정 검사를 할 때만 `restrictedUpn`을 설정합니다.

### 게시자 한정 설정용 위임 Graph 앱 등록

구성한 게시자로 로그인하고 로컬 계획을 검토한 뒤 표시된 M365 테넌트를 확인해 적용합니다. 스크립트는 Microsoft Graph를 통해 단일 테넌트 공개 클라이언트와 서비스 주체를 등록합니다.

```bash
python3 -m tools.run_demo login m365-publisher
python3 -m tools.run_demo setup m365-app
python3 -m tools.run_demo setup m365-app --apply
```

통합 실행기는 `--full-demo`로 게시자 한정 프로비저닝 범위에 게시·검색 범위를 추가하고 대화형 브라우저 로그인에 `http://localhost` 리디렉션을 등록합니다. ID는 Git에서 제외되는 `track2/entra-app-state.local.json`에 저장합니다. 등록은 **동의를 부여하거나 클라이언트 암호를 만들지 않습니다**. 같은 이름의 앱이 있으면 임의로 연결하지 않고 중단합니다. 명시한 앱을 재사용하려면 독립 실행기 `tools.register_m365_app`의 `--existing-app-object-id`를 사용합니다. 설정과 권한이 정확히 일치해야 합니다. 쓰기 시간이 초과되면 재시도 전에 실제 테넌트 상태를 확인하세요.

게시자 동의를 새로 부여할 때만 다음 명령을 사용합니다. `IQ_M365_ADMIN_ACCOUNT`가 비어 있으면 터미널에서 권한 있는 관리자의 UPN을 입력합니다. 로그인한 테넌트와 계정이 일치할 때만 `.env`에 저장됩니다. 테넌트 전체에 적용되는 Entra 포털의 **Grant admin consent for [tenant]** 작업을 사용하지 않습니다.

```bash
python3 -m tools.run_demo login m365-admin
python3 -m tools.run_demo setup m365-consent
python3 -m tools.run_demo setup m365-consent --apply
```

독립 실행기로 `--full-demo` 없이 앱을 등록했다면 동의에도 같은 범위를 지정해야 합니다(`python3 -m tools.grant_m365_consent --help`). 관리자 토큰에는 위임 `DelegatedPermissionGrant.ReadWrite.All` 또는 `Directory.ReadWrite.All`이 필요하고, 로그인 관리자는 지원되는 Entra 역할을 보유해야 합니다. 이후 게시자는 등록된 클라이언트 ID로 대화형 공개 클라이언트 인증을 사용해 필요한 작업의 단기 토큰을 받습니다. 테넌트를 바꾼다면 이전의 로컬 구성과 앱·프로비저닝·게시 상태 및 생성된 게시 구성을 별도로 보존합니다. 다른 테넌트의 상태나 리소스 ID를 새 구성에 재사용하지 않습니다.

두 계정 구성에서는 승인된 앱에서 가져온 단기 위임 `GRAPH_ACCESS_TOKEN`을 사용하고 제한 사용자 검색을 따로 승인합니다. 프로비저닝에 `User.Read`, `User.ReadBasic.All`, `Team.Create`, `Team.ReadBasic.All`(Teams 비동기 작업 상태 확인용), `TeamMember.Read.All`, `Channel.Create`, `Channel.ReadBasic.All`, `ChannelMember.ReadWrite.All`, `Files.ReadWrite.All`, `Sites.ReadWrite.All`이 필요합니다. 애플리케이션 토큰이나 운영 테넌트는 사용하지 않습니다.

먼저 계획을 검토합니다. `--apply`를 붙이지 않으면 Graph를 호출하지 않습니다. 적용할 때는 `.env`에서 읽은 테넌트가 승인한 대상인지 확인합니다.

```bash
python3 -m tools.run_demo setup m365-targets --with-restricted-user
python3 -m tools.run_demo setup m365-targets --with-restricted-user --apply
```

스크립트는 게시자만 있는 비공개 팀과 팀의 기본 SharePoint Documents 라이브러리를 사용하고 해당 라이브러리 및 게시자의 OneDrive에 ACL 폴더 세 개를 만듭니다. 공유 채널 7개 중 제한 사용자는 `cs-tier2`, `logistics`, `inventory`, `payments`, `campaign-ops`에만 추가합니다. 제한 사용자는 `Participants` 폴더에만 읽기 권한을 받고 `Leaders`와 `Data-Stewards`에는 받지 않습니다. 재개 가능한 진행 상태는 로컬에 저장하고 게시자용 `track2/publish-config.provisioned.local.json`을 씁니다. 생성된 구성을 의도적으로 교체하려면 독립 실행기 `tools.provision_m365`의 `--overwrite-output` 옵션을 사용합니다.

팀/SharePoint 프로비저닝이 아직 진행 중이면 몇 분 기다렸다가 같은 명령을 다시 실행하세요. 상태 파일을 지우지 않습니다. 두 계정 검사에서는 게시 전에 각각 로그인해 폴더 직접 접근 및 채널 표시를 확인합니다. SharePoint 권한 상속 또는 테넌트 공유 정책이 실제 접근에 영향을 줄 수 있으므로 스크립트 쓰기 성공만으로 격리를 입증하지 않습니다.

<a name="publisher-only-option"></a>

### 게시자 한정 옵션

제한 계정이 없고 접근 거부 검증을 의도적으로 생략한다면 통합 실행기의 기본 게시자 한정 모드를 사용하세요. `restrictedUpn`은 무시하며 제한 사용자를 추가하거나 공유하거나 접근 거부를 검사하지 않습니다. 팀과 채널은 게시자만 사용합니다. 폴더 이름이 접근 제어를 적용하는 것은 아닙니다. 업로드 전에 실제 권한과 상속을 확인하고 격리를 검증했다고 설명하지 않습니다. 이 모드에서 생긴 상태는 두 계정 모드에서 재개할 수 없습니다.

게시자 한정 모드에는 `User.ReadBasic.All`이 필요하지 않고 다른 위임 프로비저닝 범위는 그대로 필요합니다.

```bash
python3 -m tools.run_demo setup m365-targets
python3 -m tools.run_demo setup m365-targets --interactive --apply
```

## 2. 워크숍 콘텐츠 게시

`--full-demo` 앱으로 `--interactive`를 사용하거나 `publisherUpn`의 단기 위임 `GRAPH_ACCESS_TOKEN`을 제공합니다. 게시에 `User.Read`, `Files.ReadWrite.All`, `Sites.ReadWrite.All`, `Mail.Send`, `ChannelMessage.Send`가 필요합니다.

```bash
python3 -m tools.run_demo setup m365-publish
```

`--apply`가 없으면 로컬 패키지를 검증하고 Microsoft 365에 접속하지 않고 쓰기 계획을 표시합니다. 대상, 폴더 권한, 건수를 검토하고 표시된 테넌트를 확인해 게시를 승인합니다.

```bash
python3 -m tools.run_demo setup m365-publish --interactive --apply
```

게시 도구는 사전 승인된 ACL 폴더에 문서를 올리고 샘플 메일 15개를 로그인한 게시자의 사서함으로만 보내며 매핑된 채널마다 해당 사용자로 Teams 스레드를 게시합니다. 샘플 역할을 사칭하거나 샘플의 수신자에게 보내지 않습니다. 중간 실패 후 이어갈 수 있도록 정확한 테넌트, 게시자, 대상의 게시 기록을 로컬 상태 파일에 저장합니다. 대상 맥락이 없는 이전 기록도 보존합니다. 읽기 전용 검증에는 쓸 수 있지만 해당 기록에서 쓰기를 재개하지 않습니다. 명시적 HTTP `429`에서는 대기 후 재시도합니다. 결과가 불명확하면 중복 게시나 메일 발송을 피하기 위해 재시도 전에 서비스의 실제 항목을 확인합니다. 이메일 `202 Accepted`는 발송 요청을 수락했다는 뜻이며 배달이나 인덱싱 완료가 아닙니다.

## 3. 게시 및 검색 검증

인덱싱 후 기본 브라우저에서 해당 테넌트의 게시자로 로그인한 상태에서 저장된 게시 기록을 읽기 전용으로 검증합니다. `--interactive`는 기존 세션과 동의만 사용하며, 없으면 새 권한을 요청하지 않고 중단합니다.

```bash
python3 -m tools.verify_m365 --interactive
```

검증기는 비공개 팀과 공유 채널을 확인하고 지정 경로의 SharePoint·OneDrive 파일, 게시자 Outlook 받은 편지함의 정확한 샘플 제목, 저장된 Teams 스레드와 답글을 읽습니다. SharePoint, OneDrive, Outlook Microsoft Search 인덱스에서 Q1–Q5를 실행하고 검증된 샘플과 일치하는 결과만 셉니다. Teams 키워드 일치는 **Teams Microsoft Search 인덱스가 아니라** 채널 직접 조회 결과에서 계산합니다. 읽기 확인 실패, 검색 요청 실패 또는 검사한 인덱스 세 곳 모두에서 게시 샘플을 찾지 못한 시나리오가 있으면 0이 아닌 코드로 종료합니다. 개별 원천에는 결과가 없을 수 있습니다. 제한 사용자 검사는 실행하지 않습니다.

별도의 Graph Search 데모에서 Teams `chatMessage` 검색은 `ChannelMessage.Read.All`만 사용하면 HTTP `403`을 반환했습니다. 어댑터에는 그 범위와 `Chat.Read` 또는 `Chat.ReadWrite`가 필요합니다. Teams Microsoft Search가 필요하다면 추가 위임 `Chat.Read` 승인을 따로 검토합니다. 게시 도구와 읽기 검증기는 그 권한을 요청하지 않습니다. 다음 값을 설정합니다.

- `TRACK2_SHAREPOINT_SCOPE`, `TRACK2_ONEDRIVE_SCOPE`: 승인된 데모 라이브러리·폴더의 KQL 범위.
- `TRACK2_OUTLOOK_SCOPE`: 데모 메일의 KQL 범위.
- `TRACK2_TEAMS_SCOPE`: 승인된 데모 채널의 KQL 범위.

테스트 사용자의 위임 토큰으로 원천 검색을 실행합니다.

```bash
python3 -m tools.live_demo --track work --scenario Q1
```

Graph Search API는 토큰의 사용자로 실행됩니다. 게시자로 기대한 원본 URL을 열 수 있는지 확인하세요. 두 계정 검사에서만 제한 사용자의 검색과 직접 접근 모두에서 제한 항목이 제외되는지 검증합니다. 쿼리 범위는 추가 검색 필터이지 ACL이 아닙니다.

## 4. 통합 데모에서 실제 콘텐츠 찾기

[Track 4 시나리오](../track4/scenarios.json)의 Q1–Q5 Graph Search 키워드는 Track 1 지표에 대응합니다. 이전 `--track all`은 별도 테넌트 모드에서 Graph Search를 생략합니다. 동일 사용자 모드에서는 사용자 및 권한 검사를 거쳐 Fabric, Graph Search, 공개 웹 근거를 모을 수 있습니다. 독립 Track 4는 별도로 인증한 Track 2 사용자의 [네이티브 Work IQ 검색](../track4/README.md#cross-tenant-native-work-iq)을 사용합니다. 대상 환경에서 테넌트 간 검색과 통합 답변은 아직 검증하지 않았습니다. 원천 장애를 보고하며 로컬 자료로 서비스 응답을 대체하지 않습니다.

M365 서술을 측정값이나 인과관계 증거로 해석하지 않습니다. 원본 링크를 보존하고 Track 1 지표와 함께 한계를 설명합니다.

## 현재 상태

읽기 전용 검사에서 게시물 60개를 확인했습니다. 공유 채널 7개의 Teams 스레드 18개와 메시지 55개도 포함됩니다. Q1–Q5는 SharePoint, OneDrive, Outlook 게시물을 찾았으며 각 시나리오에 일치하는 Teams 채널 메시지가 있었습니다. Teams Microsoft Search 인덱스는 검증하지 않았고 두 번째 사용자 거부 검사도 의도적으로 생략했습니다. [시나리오별 조회 결과](../docs/VALIDATION.md#track2-publisher-only-read-back-2026-11-23-kst)를 참고하세요.
