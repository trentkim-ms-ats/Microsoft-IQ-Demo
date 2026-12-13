# Track 2 · Work IQ

**한국어** · [English](README.en.md)

Work IQ는 위임 Graph 토큰으로 Microsoft 365에 접근합니다. [원본 워크숍 패키지](data/workshop/README.md)는 SharePoint DOCX 15개, OneDrive DOCX 12개, Outlook EML 15개, Teams 스레드 18개(메시지 55개)로 총 업무 항목 60개를 담고 있습니다.

**게시 기본값은 `csv-reconciled-v1` 정정본입니다.** 보존용 업무 서술에는 CSV와 다른 결제·귀속·반품·프로모션 수치와 상품·캠페인·고객 정보가 있어 게시 시 CSV 재계산 문장으로 교체합니다. 접근 제어 표기·문장만 제거한 보존 패키지의 변경 내역은 [출처](../SOURCES.md)에 명시합니다. 모든 게시 문서·메일·Teams 메시지에는 버전과 가상 시나리오 경계를 표시합니다. 나머지 역할·행사 날짜·추세·인과관계는 관측 사실이 아닙니다. `DailyTee Cotton`과 `ComfyChair Home`은 검색용 별칭이며 실제 CSV 상품명은 각각 `Fashion Item 00002`와 `Home Item 00003`입니다.

[통합 README](../README.md)에 전체 진행 순서가 있습니다. **이 데모에는 접근 제어 기능이나 접근 차단·보안 트리밍 검증이 없습니다.** 설정된 `IQ_WORKIQ_ACCOUNT`(현재 AdilE)로 기능만 확인하며 별도 ACL 계정을 요구하지 않습니다. Microsoft 서비스의 인증·권한과 필요한 동의·샘플 공유는 유지됩니다.

새 계정·새 checkout에서는 [격리 초기화와 상태 백업·복구](../docs/SETUP.md#scripted-new-account-setup)를 따르세요. 기존 게시 영수증 없이 메일·Teams를 다시 게시하지 않습니다. 상태가 없을 때 가입 팀에서 같은 이름을 찾으면 중복 생성을 중단합니다. 명시적 `--existing-team-id`는 이름·비공개 여부·게시자 소유권을 확인한 팀만 채택하며 게시 기록을 재구성하지 않습니다.

<a name="word-document-languages"></a>

## Word 샘플 언어

현재 정정본의 한·영 Word 54개, 메일·Teams 및 정정 사실표를 로컬에서 생성합니다. 로그인이나 서비스 호출 없이 `outputs/m365-content-v1/`에 저장하며 한국어 게시본 경로와 `en/` 열람본을 구분합니다.

한글 정정본은 East Asian 글꼴로 `Nanum Gothic`을 지정합니다. 글꼴 파일은 포함하지 않으므로 해당 글꼴이나 한글을 지원하는 대체 글꼴이 필요합니다. PDF 변환 시에도 렌더러가 설치된 CJK 글꼴을 찾는지 확인하세요.

```bash
python3 -m tools.m365_content
```

아래 링크는 **보존용 원본·번역 기록**이며 최신 수치 근거로 사용하지 않습니다. 원본 파일명을 유지한 정정본은 위 명령으로 확인하세요.

| 원천 | 한국어 원본 | 영어판 |
| --- | --- | --- |
| SharePoint (15개) | [한국어 DOCX](data/workshop/generated/sharepoint/) | [English DOCX](data/documents/en/sharepoint/) |
| OneDrive (12개) | [한국어 DOCX](data/workshop/generated/onedrive/) | [English DOCX](data/documents/en/onedrive/) |

영어판은 원본과 같은 상대 폴더에 대응하며 확장자 앞에 `.en`을 붙입니다. 보존용 번역본과 생성된 정정 영어판은 모두 열람 전용이며 M365 게시 항목 수에 포함되지 않습니다. 게시 도구는 한국어 Word·메일·Teams를 메모리에서 정정하므로 로컬 생성 명령을 생략해도 원본을 그대로 게시하지 않습니다. `tools.run_demo check`가 원본 무결성과 정정본의 잔존 오류·한영 수치 일치를 함께 검사합니다.

<a name="prerequisites"></a>

## 사전 조건

격리된 Microsoft 365 데모 테넌트를 사용합니다. 프로비저닝 전에 다음을 확인하세요.

- **Entra 관리자:** 대상 테넌트의 계정으로 요청된 Microsoft Graph 위임 권한을 부여할 수 있어야 합니다. 검증에서는 `Global Administrator`를 사용했습니다. 관리자와 게시자가 다르면 게시자에게 해당 역할이 필요하지 않습니다.
- **라이선스가 있는 게시자:** `publisherUpn`으로 지정한 계정에 활성 **Teams, SharePoint Online, Exchange Online** 서비스 플랜이 있어야 합니다. Teams를 사용하고 SharePoint 문서 라이브러리 및 자신의 OneDrive에 접근하며 Outlook 샘플을 위한 Exchange Online 사서함을 열 수 있는지 확인합니다. 테넌트 구독만으로 사용자 서비스가 활성화되지는 않습니다.
- **앱 등록 및 동의:** Microsoft Entra ID에 `IQ Workshop Provisioner`를 단일 테넌트 공개 클라이언트로 등록합니다. 권한 있는 관리자가 테넌트 전체가 아닌 **`publisherUpn`에만 Microsoft Graph 위임 권한**을 승인합니다(`Principal` 동의). 등록만으로 동의가 생기지는 않습니다. 승인 후 게시자로 앱에 로그인해 위임 Graph 토큰을 받습니다.

기능 확인에는 기존 데모 사용자의 서비스 사용 자격과 승인된 읽기 동의가 필요합니다. 추가 테스트 계정을 만들지 않습니다. M365 대상 프로비저닝은 사용자 생성·라이선스 할당·테넌트 전체 정책 변경을 하지 않습니다.

검증된 게시자 한정 실행에서는 `track2/provision-config.local.json`의 계정이 관리자 겸 게시자였습니다. `Global Administrator` 역할과 서비스 플랜 세 개를 확인했고 위임 동의가 해당 계정에만 적용됨을 검증했습니다.

Python 패키지를 설치합니다(`python3 -m pip install -r requirements.txt`). 앱 등록과 관리자 동의에는 Azure CLI도 필요합니다. 프로비저닝, 게시, 검증 명령은 `--interactive`로 등록 앱에 로그인할 수 있으며 토큰은 메모리에만 보관합니다. 테넌트 ID, 자격 증명, 생성 구성, 게시 기록은 데모에 포함하지 않습니다.

## 1. 격리된 M365 대상 준비

[루트 README](../README.md#2-환경-설정-및-로그인)에 따라 `.env`와 `track2/provision-config.local.json`을 준비합니다. `tenantId`와 `publisherUpn`은 `.env`와 일치시키고 팀 이름을 지정합니다. `queryUpn`은 `IQ_WORKIQ_ACCOUNT`와 일치시키거나 위저드가 저장하게 합니다.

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

브라우저 인증 대신 승인된 앱의 단기 위임 `GRAPH_ACCESS_TOKEN`을 프로세스 환경에서 사용할 수 있습니다. 프로비저닝에 `User.Read`, `Team.Create`, `Team.ReadBasic.All`(Teams 비동기 작업 확인용), `TeamMember.Read.All`, `Channel.Create`, `Channel.ReadBasic.All`, `ChannelMember.ReadWrite.All`, `Files.ReadWrite.All`, `Sites.ReadWrite.All`이 필요합니다. 애플리케이션 토큰이나 운영 테넌트는 사용하지 않습니다.

먼저 계획을 검토합니다. `--apply`를 붙이지 않으면 Graph를 호출하지 않습니다. 적용할 때는 `.env`에서 읽은 테넌트가 승인한 대상인지 확인합니다.

```bash
python3 -m tools.run_demo setup m365-targets
python3 -m tools.run_demo setup m365-targets --interactive --apply
```

스크립트는 비공개 팀, 기본 SharePoint Documents 라이브러리, 게시자의 OneDrive, 각 드라이브의 세 콘텐츠 폴더와 공유 채널 일곱 개를 준비합니다. 재개 가능한 진행 상태와 `track2/publish-config.provisioned.local.json`을 저장합니다. 생성 구성을 의도적으로 교체하려면 독립 실행기의 `--overwrite-output`을 사용합니다. 폴더별 접근 정책은 만들지 않으며 데모 사용자 공유는 아래 위저드에서 승인 후 준비합니다.

팀/SharePoint 프로비저닝이 진행 중이면 몇 분 기다렸다가 같은 명령을 다시 실행하세요. 상태 파일을 지우지 않습니다. Microsoft 서비스의 기존 공유 정책은 그대로 적용되며 리소스 생성 성공만으로 실제 검색 기능이 확인되지는 않습니다.

### 콘텐츠 분류와 데모 사용자

`General`, `Leadership`, `DataQuality` 컬렉션과 `folders` 설정은 콘텐츠 배치용입니다. 기존 대상·영수증을 보존하기 위해 실제 경로의 `Participants`, `Leaders`, `Data-Stewards` 이름은 유지하지만 모두 같은 데모 사용자에게 공유합니다. 계층별 허용·차단 시나리오는 없습니다.

## 2. 워크숍 콘텐츠 게시

`--full-demo` 앱으로 `--interactive`를 사용하거나 `publisherUpn`의 단기 위임 `GRAPH_ACCESS_TOKEN`을 제공합니다. 게시에 `User.Read`, `Files.ReadWrite.All`, `Sites.ReadWrite.All`, `Mail.Send`, `ChannelMessage.Send`가 필요합니다.

```bash
python3 -m tools.run_demo setup m365-publish
```

`--apply`가 없으면 로컬 패키지를 검증하고 Microsoft 365에 접속하지 않고 쓰기 계획을 표시합니다. 대상, 폴더 권한, 건수를 검토하고 표시된 테넌트를 확인해 게시를 승인합니다.

```bash
python3 -m tools.run_demo setup m365-publish --interactive --apply
```

게시 도구는 설정된 콘텐츠 폴더에 문서를 올리고 샘플 메일 15개를 게시자 사서함으로만 보내며 매핑된 채널에 게시자로 Teams 스레드를 게시합니다. 샘플 역할을 사칭하거나 샘플 수신자에게 보내지 않습니다. 정확한 테넌트·게시자·대상의 게시 영수증으로 재개합니다. 대상 맥락 없는 이전 기록은 읽기 전용으로 보존하며 쓰기를 재개하지 않습니다. 명시적 HTTP `429`는 대기 후 재시도하지만 결과가 불명확한 쓰기는 실제 항목을 먼저 확인합니다. 이메일 `202 Accepted`는 발송 요청 수락이지 배달·인덱싱 완료가 아닙니다.

### 기존 원본 게시물에서 정정본으로 전환

기존 게시물은 저장소 수정만으로 바뀌지 않습니다. 버전이 없는 이전 영수증으로 쓰기를 재개하면 중단하고, 읽기 전용 검증도 정정본 통과로 인정하지 않습니다. **기존 상태 파일을 지워 재발송하지 마세요.** 현재 상태·대상·콘텐츠를 먼저 보존·대조하고 소유자의 승인을 받아 기존 게시물을 별도로 정정하거나, 별도 checkout의 격리 설정과 새 전용 팀·폴더에 정정본을 게시하세요. 새 대상은 기존 게시물과 검색 범위를 분리하고 권한·인덱싱을 다시 검증해야 합니다. 자동 덮어쓰기·삭제·메일 재발송은 지원하지 않습니다.

## 3. 게시 및 검색 검증

**권장: Track 2 위저드.** 이미 게시된 환경에서는 JSON을 직접 편집하거나 재게시하지 않고 다음 명령을 사용합니다.

```bash
python3 -m wizard.backup --m365
```

기존 `IQ_WORKIQ_ACCOUNT`(현재 AdilE) 자동 선택 → 부족한 `Chat.Read` 앱 선언·사용자별 동의 검토/승인 → 여섯 폴더·일곱 공유 채널 전체 공유 검토/승인 → 실제 기능 확인을 이어갑니다. 추가 UPN 입력은 없습니다. 기존 프로비저닝 앱의 승인된 관리자 권한은 필요하며 최초 신뢰·MFA는 우회하지 않습니다. 사용자 생성·권한 회수·재게시는 하지 않습니다. [위저드의 승인·재개·결과 안내](../wizard/README.md#m365-검증만-위저드로-진행)를 참고하세요.

**읽기 전용 검증만 별도로 실행할 때:**

인덱싱 후 저장된 게시 기록을 읽기 전용으로 검증합니다. 독립 명령의 `--interactive`와 [전체 위저드](../wizard/README.md)는 기존 SSO가 없거나 MFA가 필요하면 동일한 앱·테넌트·승인 범위의 계정 선택/MFA 창을 한 번 엽니다. 게시자와 설정된 데모 사용자로 각각 인증하세요. 동의 부족을 로그인 재시도로 우회하거나 토큰을 저장하지 않습니다.

```bash
python3 -m tools.verify_m365 --interactive
python3 -m tools.run_demo verify --interactive --include-native-workiq
```

검증기는 비공개 팀과 공유 채널, 지정 경로의 SharePoint·OneDrive 파일, 게시자 Outlook 받은 편지함, Teams 스레드·답글을 직접 읽습니다. Q1–Q5의 SharePoint·OneDrive·Outlook 검색에 더해 **Teams `chatMessage` Microsoft Search**를 실행하며 게시 기록의 팀·채널·메시지 ID와 일치하는 결과만 셉니다. 채널 직접 조회는 별도 결과로 남기고 인덱스 성공으로 대체하지 않습니다. 각 시나리오에 Teams 인덱스 근거와 나머지 세 인덱스 중 하나 이상의 근거가 필요합니다.

검색 결과의 팀 ID만 현재 원천과 다르면, 이미 검증한 게시 기록의 정확한 채널·메시지 ID가 일치하는 경우에만 조회 사용자로 원래 스레드/답글을 다시 읽습니다. 현재 팀·채널·메시지 ID와 게시 본문이 모두 일치하고 삭제되지 않은 경우만 `identityReconciliations`로 기록해 인정합니다. 접근 오류·본문 불일치·다른 채널은 거부하며, 실제 검색 결과가 없으면 직접 조회로 성공을 만들지 않습니다.

`queryUpn` 또는 `IQ_WORKIQ_ACCOUNT`로 설정된 데모 사용자가 SharePoint·OneDrive·Teams 검색을 수행합니다. Outlook은 샘플이 있는 게시자 사서함으로 검색하며 결과의 `queryUpn`·`mailboxUpn`으로 구분합니다. 각 토큰의 `/me` 계정·테넌트·개체 ID·위임 범위는 실제 로그인 확인을 위해 검사합니다. 비대화형 실행은 게시자 `GRAPH_ACCESS_TOKEN`과 별도 **`GRAPH_M365_QUERY_ACCESS_TOKEN`**을 프로세스 환경에서만 받습니다. 토큰을 `.env`·파일·채팅에 저장하지 마세요.

`teamsMicrosoftSearch`, `graphSearchSmokePassed`, `publicationVerified`, `verificationPassed`가 실제 기능 결과를 나타냅니다. 동의 부족·인덱싱 미완료·서비스 오류는 0이 아닌 종료 코드이며 통합 검증도 미완료입니다. 접근 거부·보안 트리밍이나 교차 사서함 권한을 검증했다고 주장하지 않습니다.

Teams 검색에는 **`Chat.Read`**가 필요합니다. 기존 앱 선언/동의의 추가는 위저드에서 검토·승인하거나 관리자가 준비해야 합니다. 데모 사용자에게는 `User.Read`, `Sites.Read.All`, `Files.Read.All`, `ChannelMessage.Read.All`, `Chat.Read` 위임 동의가 필요하며 게시자 동의는 이를 대신하지 않습니다. 읽기 전용 검증기는 동의·공유·사용자를 생성하지 않습니다.

별도의 Graph Search 데모는 다음 KQL 범위를 사용합니다.

- `TRACK2_SHAREPOINT_SCOPE`, `TRACK2_ONEDRIVE_SCOPE`: 승인된 데모 라이브러리·폴더의 KQL 범위.
- `TRACK2_OUTLOOK_SCOPE`: 데모 메일의 KQL 범위.
- `TRACK2_TEAMS_SCOPE`: 승인된 데모 채널의 KQL 범위.

테스트 사용자의 위임 토큰으로 원천 검색을 실행합니다.

```bash
python3 -m tools.live_demo --track work --scenario Q1
```

Graph Search API는 토큰의 사용자로 실행됩니다. 쿼리 범위는 데모 자료를 찾기 위한 검색 필터이지 접근 제어 기능이 아닙니다.

## 4. 통합 데모에서 실제 콘텐츠 찾기

[Track 4 시나리오](../track4/scenarios.json)의 Q1–Q5 Graph Search 키워드는 Track 1 지표에 대응합니다. 이전 `--track all`은 별도 테넌트 모드에서 Graph Search를 생략합니다. 동일 사용자 모드에서는 사용자 및 권한 검사를 거쳐 Fabric, Graph Search, 공개 웹 근거를 모을 수 있습니다. 독립 Track 4는 별도로 인증한 Track 2 사용자의 [네이티브 Work IQ 검색](../track4/README.md#cross-tenant-native-work-iq)을 사용합니다. 대상 환경에서 테넌트 간 검색과 통합 답변은 아직 검증하지 않았습니다. 원천 장애를 보고하며 로컬 자료로 서비스 응답을 대체하지 않습니다.

M365 서술을 측정값이나 인과관계 증거로 해석하지 않습니다. 원본 링크를 보존하고 Track 1 지표와 함께 한계를 설명합니다.

## 과거 원본 게시 검증(2026-11-23 KST)

읽기 전용 검사에서 원본 게시물 60개를 확인했습니다. 공유 채널 7개의 Teams 스레드 18개와 메시지 55개도 포함됩니다. Q1–Q5는 SharePoint, OneDrive, Outlook 게시물을 찾았으며 각 시나리오에 일치하는 Teams 채널 메시지가 있었습니다. Teams Microsoft Search 인덱스는 검증하지 않았고 두 번째 사용자 거부 검사도 의도적으로 생략했습니다. [시나리오별 조회 결과](../docs/VALIDATION.md#track2-publisher-only-read-back-2026-11-23-kst)를 참고하세요.
