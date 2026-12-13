# Microsoft IQ 데모

**한국어** · [English](README.en.md)

Fabric IQ, Work IQ, Web IQ, Foundry IQ를 실제 Microsoft 서비스로 검증하는 데모입니다. 기본 위저드 `python3 -m wizard`는 저장된 설정으로 입력 없이 검증합니다. 기존 대화형 초기 구성·재개 기능은 `python3 -m wizard.backup`으로 보존합니다. 로컬 검사나 로그인 성공만으로 전체 데모를 완료 처리하지 않습니다.

| 트랙 | 데모에서 확인할 내용 |
| --- | --- |
| [1 · Fabric IQ](track1/README.md) | 원본 CSV 테이블 14개, 엔터티 14개와 관계 18개로 구성한 Ontology, 구체화된 GraphModel. 고정 SQL Q1–Q5는 지표를 계산하고 GQL은 집계가 아닌 관계의 예를 보여줍니다. |
| [2 · Work IQ](track2/README.md) | SharePoint 문서 15개, OneDrive 문서 12개, Outlook 메일 15개, Teams 스레드 18개(메시지 55개). 게시물을 읽고 설정된 데모 사용자로 Teams를 포함한 Microsoft Search 기능을 확인합니다. |
| [3 · Web IQ](track3/README.md) | Foundry Responses API의 `web_search`로 공개 정보만 검색합니다. 워크숍 시나리오 3개와 데모 시나리오 5개를 제공합니다. |
| [4 · Foundry IQ](track4/README.md) | 원격 Foundry Prompt Agent가 5원천 KB 도구를 사용합니다. SQL·GQL도 Fabric Data Agent 원천을 통해 같은 KB를 거쳐 Ontology·Work IQ·Web과 합성합니다. 기본 경로는 승인된 단일 테넌트이며 과거 직접 실행은 진단 전용입니다. |

기본 문서 파일은 한국어판이고, 확장자 앞에 `.en`이 들어간 파일은 영어판입니다. 각 가이드 상단에서 언어를 바꿀 수 있습니다. [Fabric Notebook](track1/README.md#notebook-languages)과 [Track 2 Word 샘플](track2/README.md#word-document-languages)도 두 언어로 볼 수 있습니다.

**데모 범위:** 접근 제어 기능과 접근 차단·보안 트리밍 검증은 구현하지 않습니다. 현재 환경은 `IQ_WORKIQ_ACCOUNT`의 **AdilE**로 기능만 확인하며 별도 ACL 계정은 사용하지 않습니다. Microsoft 서비스의 기본 인증·권한과 필요한 동의·샘플 공유는 그대로 적용됩니다.

**콘텐츠 정정:** M365 게시에는 CSV와 대조한 `csv-reconciled-v1`을 사용합니다. `python3 -m tools.m365_content`로 정정된 한·영 Word와 메일·Teams를 로컬 생성할 수 있습니다. 고정 원본은 보존용이며 잘못된 수치를 사실로 사용하지 않습니다. 기존 게시물은 자동 변경되지 않습니다. [정정본 전환과 영수증 보존](track2/README.md#기존-원본-게시물에서-정정본으로-전환)을 따르세요.

## 기본 위저드 빠른 시작

```bash
python3 -m wizard --plan       # 서비스 호출 없이 실행 순서 확인
python3 -m wizard              # 저장된 설정으로 무입력 전체 검증
python3 -m wizard check        # 오프라인 검사만
```

기본 위저드는 초기 구성·로그인·배포를 수행하거나 기존 배포 단계를 재개하지 않습니다. `.env`와 준비된 인증이 필요하며 누락 시 멈춥니다. `python3 -m wizard.dev`도 같은 무입력 기능의 호환 진입점입니다. 라이브 검증에는 사용료가 발생할 수 있습니다.

## 대화형 백업 위저드: 초기 구성

새 계정으로 구성한다면 **새 checkout/worktree**에서 시작하세요. Python 3.10 이상, Azure CLI, macOS/Linux와 브라우저 로그인이 가능한 대화형 터미널이 필요합니다. 아래 수동 준비 항목을 먼저 확인한 뒤 저장소 루트에서 실행합니다.

```bash
python3 -m wizard.backup --plan    # 4개 트랙의 구성·검증 범위와 수동 전제조건 표시; 로그인·파일 쓰기·서비스 호출 없음
python3 -m wizard.backup --plan --lang ko  # 전체 계획을 한글로 출력
python3 -m wizard.backup           # 실제 로그인부터 구성 시작
```

`--lang`은 `--plan`에서만 사용합니다. 기본 언어는 영어이며 `--lang en`으로도 지정할 수 있습니다.

위저드는 실제 로그인한 계정·테넌트·구독을 확인하고 비공개 `.env`와 Track 2 초기 구성을 저장합니다. 처음부터 JSON이나 토큰을 작성할 필요는 없습니다. 기존 환경이 있으면 대상을 확인하고 재사용하며 자동 초기화하지 않습니다. Python 패키지가 없을 때만 승인 후 전용 가상 환경에 설치할 수 있습니다. macOS의 설치된 Homebrew OpenSSL 경로는 위저드·통합 검증·독립 SQL 실행에서 자동 설정하며, 네이티브 패키지를 설치하거나 시스템 설정을 바꾸지는 않습니다.

**비용·Preview 주의:** 적용 단계는 Azure Fabric F2·Foundry 모델·Search·M365 리소스와 권한을 변경할 수 있으며, F2·모델 추론·웹 검색·Work IQ 및 Search Basic에는 비용이 발생할 수 있습니다. F2와 Search Basic은 유휴 상태에도 과금될 수 있습니다. Work IQ Preview는 작업을 실행하거나 Azure 규정 준수 경계 밖에서 데이터를 처리할 수 있으며, 조회 프롬프트만으로 읽기 전용이나 워크숍 폴더 범위를 강제할 수 없습니다.

## 기본 무입력 위저드: 세부 명령

기본 진입점 **`python3 -m wizard`**는 백업 위저드의 진행 기록·재개 지점을 변경하지 않습니다. 기본 실행은 **무결성 → 저장소/위저드 회귀 테스트 → Track 4 메타데이터 사전점검 → 네 트랙 실제 검증**입니다. `.env`, 현재 프로세스의 설정 재정의, 기존 로컬 대상을 재사용합니다.

```bash
python3 -m wizard                         # 저장된 기본값으로 입력 없이 전체 개발 검증
python3 -m wizard --plan                  # 실행 순서만 표시; 파일 저장·로그인·서비스 호출 없음
python3 -m wizard check                   # 오프라인 무결성만 검사
python3 -m wizard test                    # 클라우드 호출 없이 두 회귀 모음
python3 -m wizard test --test tests.test_foundry_agent --test wizard.tests.test_dev
python3 -m wizard preflight               # 메타데이터만 확인
python3 -m wizard track3 --scenario Q3     # 저장된 Web IQ 대상으로 demo Q3만 반복
python3 -m wizard track3                  # Web IQ workshop·demo 전체
python3 -m wizard track4 --scenario Q1     # 현재 에이전트의 Q1만 반복
python3 -m wizard track4                  # 현재 에이전트의 Q1–Q5
python3 -m wizard track4-diagnose          # Q1 프로토콜 대안·계정/프로젝트 경로 분리 진단
python3 -m wizard track4-reasoning         # 문서화된 reasoning.context 두 모드 비교
python3 -m wizard track4-replay            # 같은 에이전트의 전체 이력을 무상태 방식으로 재전송
python3 -m wizard track4-internals         # 새 추론 없이 기존 모델 메타데이터·로그·메트릭 읽기
python3 -m wizard fabric-query-access      # 기존 조회 사용자의 Fabric workspace Viewer 등록 계획
python3 -m wizard track4-account           # 계정 API의 모델/기존 에이전트 참조를 두 신원으로 비교
python3 -m wizard track4-parameters        # 공식 에이전트 URL 선택 방식·32,768토큰·reasoning 옵션 비교
python3 -m wizard track4-completion        # SDK와 동일한 에이전트 URL에서 Q1 승인·최종 응답 진단
python3 -m wizard track4-models --model gpt-6.1-sol # 기존 답변 계정의 카탈로그·배포·할당량 조회
python3 -m wizard track4-sources --model gpt-6.1-sol --agent-version 4 # 조회 승인 없이 실제 MCP 계약 확인
python3 -m wizard track4-source-trial --model gpt-6.1-sol --agent-version 4 --source-variant medium # 읽기 전용 원천 시험 계획
python3 -m wizard capacity-diagnose        # Fabric 현재 상태·24시간 중지/재개 이력·중지 앱 조회
python3 -m wizard verify                  # 오프라인 검사를 반복하지 않고 네 트랙 실제 검증
```

이후 개발 검증·회귀·시나리오 재실행은 이 진입점을 사용합니다. 라이브 작업에만 저장된 계정 설정을 전달하고 오프라인 검사는 실제 계정 설정·Graph 토큰과 분리해 테스트 fixture를 사용합니다. 일반 작업은 계정·구독·과금 선택, 배포·재게시·동의·용량 변경을 하지 않습니다. 명시적인 모델/원천 시험과 **기존 조회 사용자 한 명의 저장된 Fabric workspace Viewer 등록**만 `--apply` 예외를 사용하며 **모델 배포와 검증에 따른 추론·검색 사용료는 발생할 수 있습니다.** 모든 자식 프로세스의 표준입력은 닫고 브라우저 자동 로그인은 비활성화합니다. 기존 세션의 silent refresh는 재사용하지만 MFA·로그인·새 동의·누락 설정이 필요하면 질문하거나 임의 기본값으로 채우지 않고 실패를 표시합니다. 기존 Python 환경을 재사용하며 의존성을 자동 설치하지 않습니다.

기존 위저드의 오래된 배포 단계를 자동 재개하지 않는 **현재 환경 재검증용**입니다. 아래의 명시적 모델·원천 시험과 Viewer 등록 외 초기 구성이나 승인 변경은 기존 위저드에서 명시적으로 처리하세요. 실행 도중 설정이 바뀌면 다음 단계를 중단하며 매번 새 검사이므로 이전 실패를 성공으로 재사용하지 않습니다. 기존 위저드와 잠금을 공유하므로 그 위저드가 입력 대기 중이면 먼저 `q`로 일시정지하세요.

결과·표준출력은 Git에서 제외되는 `outputs/dev-wizard/<UTC>/`에 비공개로 저장합니다. `report.json`의 `fullDemoVerified`는 네 트랙의 실제 검증이 모두 통과할 때만 `true`입니다. 테스트·사전점검·Q1의 단독 성공이나 Track 4의 답변 누락을 전체 데모 성공으로 표시하지 않습니다.

`track4-diagnose`는 고정된 프로토콜 대안만 비교합니다. 운영자의 `OK` 모델 단독 비교와 실제 조회 사용자의 에이전트 실행을 구분하며 관리자 답변을 데모 근거로 사용하지 않습니다. 배포·권한·운영 경로를 바꾸지 않고 요청 ID·출력 유형·사용량만 기록합니다. 진단 자체를 데모 통과로 기록하지 않으므로 종료 코드는 `1`이며 `acceptanceEligible=false`입니다.

`track4-reasoning`도 같은 경계를 지키며 공식 `reasoning.context=current_turn/all_turns`를 계정·프로젝트 API에서 비교합니다. 프로젝트 대조군이 해당 옵션을 거부하면 그 모드의 MCP 실행은 시작하지 않습니다. 암호화 reasoning을 해독하거나 최종 답변 대신 사용하지 않습니다.

`track4-replay`는 같은 조회 사용자·에이전트 버전으로 `store=false`와 전체 입출력 이력 재전송을 진단합니다. 원래 승인 요청·도구 결과·암호화 reasoning을 그대로 전달하며 본문은 기록하지 않습니다. 검증된 MCP 실행 뒤 답변만 누락됐고 대화 삭제가 확인된 경우에만, 같은 이력을 사용하는 도구 비활성 답변 턴을 한 번 더 시도합니다. 로컬 검색·별도 모델 합성·리소스 변경은 없으며 진단 결과는 데모 통과가 아닙니다.

`track4-internals`는 현재 배포·연결 메타데이터와 이미 설정된 같은 구독의 로그/메트릭, Search의 기존 진단 로그 대상을 읽습니다. Fabric 운영자와 실제 조회 사용자로 기존 workspace·SQL Data Agent·Lakehouse의 메타데이터 접근도 비교합니다. 메타데이터 가시성은 SQL 실행·테이블 유효 권한의 증거가 아니며 토큰·개인 식별자는 내보내지 않습니다. 최근 12시간·해당 계정/배포/프로젝트 범위에서 최대 500행의 콘텐츠 없는 요청 메타데이터를 조회하며 `--request-id <UUID>`를 최대 20번 반복해 알려진 요청만 비교할 수 있습니다. 실행 KQL과 원래 토큰 카운터를 보존합니다. 새 추론·추적 설정·권한 변경은 없으며 비공개 서비스 구성요소까지 확정하지 않습니다. 종료 `1`, `acceptanceEligible=false`입니다.

`fabric-query-access`는 기본 읽기 전용 계획이며 `python3 -m wizard fabric-query-access --apply </dev/null`만 저장된 조회 사용자를 기존 Fabric workspace의 **Viewer**로 등록합니다. 실제 로그인 토큰의 tenant·개체 ID를 확인하고 누락된 직접 역할만 추가·재조회합니다. 기존 역할은 하향/상향 변경하지 않고 재실행은 중복 쓰기 없이 확인만 합니다. Viewer는 워크스페이스 전체의 SQL 읽기 범위이지만 수정·Spark 실행·사용자 관리 권한은 아닙니다. 항목별 공유보다 범위가 넓으며 자동 전체 설정에는 몰래 추가하지 않았습니다. [전제조건·범위·검증 절차](docs/SETUP.md#fabric-query-access)를 확인하세요. 역할 등록 성공과 원천 SQL 실행 성공은 별개이며 `fullDemoVerified=false`입니다.

`track4-account`는 운영자와 기존 조회 사용자를 구분해 계정 Responses API의 고정 `OK` 요청을 모델 단독/고정 에이전트 참조 포함으로 각각 비교합니다. `store=false`이며 대화 생성·MCP 승인·KB 실행·별도 합성·권한 변경을 하지 않습니다. KB를 실행하지 않으므로 Fabric 용량 사전검사와 분리하지만, 기존 에이전트·연결 검증과 신원 확인은 유지합니다. 모델 단독 답변이나 에이전트 참조를 무시한 응답은 에이전트 복구로 인정하지 않으며 종료 `1`, `acceptanceEligible=false`입니다.

`track4-parameters`는 계정 참조의 모델 유무, 32,768토큰 예산, `reasoning.effort=low`, 공식 SDK의 URL 기반 에이전트 선택과 기능 헤더를 제한적으로 비교합니다. URL 선택은 `x-agent-version-override`로 저장 버전을 고정하고 MCP 승인을 전송하지 않습니다. `track4-completion --scenario Q1`은 같은 URL·버전·헤더와 예산을 사용해 검증된 승인 후 최종 응답까지 한 번 실행하고 대화를 삭제합니다. 대화 생성·응답·삭제 모두 같은 에이전트 URL 범위여야 합니다. `reasoning` 항목을 답변이나 실행 중 상태로 오인하지 않고 전체 `status`와 `incomplete_details.reason`을 구분하며, 본문 대신 안전한 오류 필드명·상태·사용량만 기록합니다. 두 진단 모두 데모 통과가 아닙니다.

`capacity-diagnose`는 저장된 Fabric 구독·신원으로 현재 SKU/상태와 Resource Health, 해당 용량의 최근 24시간 Activity Log를 최대 10페이지 읽습니다. 최근 성공한 앱 기반 중지는 해당 앱 하나의 디렉터리 이름·유형만 추가 조회하며 원본 claims·사용자 계정은 기록하지 않습니다. 지원되지 않는 Health나 읽기 권한 오류는 그대로 표시합니다. 용량 중지·재개·크기·정책·과금 설정을 변경하지 않으며 수집만으로 데모 성공을 기록하지 않습니다.

`track4-model-trial`은 정확한 후보 모델·버전·기존 GlobalStandard 용량을 필수로 받습니다. 기본은 읽기 전용 계획이며, **해당 모델 배포/추론 비용을 승인받은 경우에만** 같은 명령에 `--apply`를 추가합니다. 기존 답변 계정·프로젝트에서 해당 배포와 모델 필드만 바꾼 에이전트 버전을 생성/재사용하고, 원래 모델·버전·콘텐츠 필터·KB·연결·역할·용량·과금 정책은 보존합니다. 운영자 `OK` 대조군과 비관리자 Q1을 구분하고 Q1 성공·대화 삭제 확인 후에만 Q2–Q5를 실행합니다. 시험 자체는 기본 `.env`를 바꾸지 않으며 실제 답변/grounding은 비공개 `model-trial/trial.json`에 저장합니다. **2026-12-09 사용자 지시로 저장된 기본값은 `gpt-6.1-sol`/에이전트 v4로 전환했습니다.** 현재 재검증은 `python3 -m wizard track4 </dev/null`을 사용하며 같은 모델을 모델 변경 시험에 지정하면 거부됩니다. Q1–Q5 최종 답변 복구와 별개로 SQL·내부 근거가 없어 데모 통과는 아니며 종료 `1`, `acceptanceEligible=false`를 유지합니다. 상세 결과는 [검증 현황](docs/VALIDATION.md)을 참고하세요.

`track4-sources`는 명시한 기존 모델/버전의 실제 MCP 도구 스키마와 제안 인자를 확인하고 **조회를 승인하지 않은 채 대화를 삭제**합니다. 로컬 KB 조회는 없습니다. `track4-source-trial`은 기본 읽기 전용 계획이며, 승인 후 `--apply`를 붙이면 `instructions`(KB 지침), `medium`(추론 강도), `sql-description`(SQL 원천 설명)을 임시 변경하거나 `sql-only`로 기존 SQL 원천만 남겨 같은 에이전트 Q1을 비교합니다. `sql-only-operator`는 그 SQL-only 시험의 호출 계정만 운영자로 바꾸는 **진단 대조군**이며, `five-source-operator`는 원래 5원천 KB를 쓰기 없이 재확인하여 운영자로 호출합니다. 둘 다 일반 데모·기본 조회 사용자를 대체하지 않습니다. 정확한 원래 정의를 비공개로 보관하고 ETag로 변경·원복·조회 확인하며 동시 변경을 덮어쓰지 않습니다. SQL-only 뒤에는 원래 5원천을 복원합니다. 원천 연결 정의·모델·역할·용량·`.env`는 바꾸지 않습니다. `discard-header-trial`은 지문과 정의가 일치하는 폐기된 비기본 헤더 시험 버전만 삭제합니다. 모든 결과는 종료 `1`·`acceptanceEligible=false`입니다. **SQL-only 조회 사용자 실패 → 운영자 SQL 반환 → 조회 사용자 재실패**로 Fabric 사용자 접근 차단을 분리했으며 [근거와 복구에 필요한 최소 권한](docs/VALIDATION.md)을 기록했습니다. 권한 변경은 적용하지 않았습니다.

## 위저드 진행 순서

| 순서 | 자동 처리하는 내용 | 사용자가 해야 할 일 |
| --- | --- | --- |
| 0 · 실행 환경 | Azure CLI·Python 패키지·OpenSSL 및 오프라인 무결성 확인 | 도구·네이티브 의존성 설치, 필요한 경우 전용 Python 환경 설치 승인 |
| 1 · 로그인 | 새 환경은 관리자와 기존 Work IQ 조회 사용자를 처음 확인하고 세션 재사용 | 관리자·조회 사용자의 초기 로그인/MFA. 관리자 역할끼리만 동일 CLI 캐시 사용 |
| 2 · 테넌트 구성 | 새 기본값은 관리자 M365 테넌트 하나에 Azure·Fabric·Search·모델 배치 | 승인한 같은 테넌트·활성 구독 선택. 기존 분리 설정은 명시적 전환 전까지 보존 |
| 3 · Fabric 작업 영역 | Azure F2 용량·공유 작업 영역 대상을 계획하고 적용 시 생성/재사용 | F2 과금·대상 승인과 Preview 자격. 개인 작업 영역 사용·자동 크기 변경·기존 작업 영역 이동 없음 |
| 4 · Work IQ 과금 | 새 한도 정책·기존 전용 정책·기존 유효 정책의 변경 없는 재사용 중 선택, 입력 검증·저장 | 초기 프로비저닝 앱·동의 준비, 과금 대상·월 한도 또는 기존 정책 승인 |
| 5 · 공급자 | 선택된 구독에서 필요한 Azure 공급자만 확인·승인 후 등록 | 등록 대상 확인. 공급자 등록과 모델 할당량 승인은 별개 |
| 6 · 적용 및 실제 검증 | 아래 전체 파이프라인 및 설정된 M365 데모 사용자 준비 실행, 결과 저장, 실패 단계 기록 | 대상·비용·권한·Preview 검토 후 배포 승인. 데모 사용자의 동의/공유 승인, 필요한 로그인/MFA 완료 |

최종 파이프라인은 **승인된 Azure F2 용량·작업 영역 → Fabric 항목 → M365 앱·게시자 동의·게시 → 모델 → Search → Work IQ 조회 사용자·샘플 공유·과금·동의·페더레이션 → 하나의 KB 아래 Work/Fabric/Web Source → 네 트랙 실제 검증** 순서입니다. 새 초기화·전환이 통합 KB를 선택하며 과거 설정만 두 KB를 유지합니다. 기존 정의·B 자원은 덮어쓰지 않습니다. Track 3 신규 배포는 `Microsoft.Default` 정책을 명시하며 기존 정책이 다르면 중단합니다.

`single-tenant`에서는 동일 관리자 역할의 CLI 캐시를 공유하고 조회 사용자 캐시는 분리합니다. M365 기능 확인과 Work IQ 검색은 같은 `IQ_WORKIQ_ACCOUNT`(현재 AdilE)를 사용합니다. 앱별 세션은 OS 암호화 캐시에 분리 저장하고 자동 갱신하며, 최초 앱 신뢰·MFA·정책 만료는 추가 인증이 필요할 수 있습니다. 기존 A/B 구성을 삭제하지 말고 [안전한 전환 명령](docs/SETUP.md#1-실제-로그인으로-개인-설정-자동-저장)으로 계획·백업·재검토하세요.

## 수동으로 준비하거나 승인해야 하는 부분

| 항목 | 사람이 준비·결정해야 하는 내용 | 자동화 경계 |
| --- | --- | --- |
| 실행 환경 | Python·Azure CLI·OS 네이티브 SQL 의존성 | 설치된 OpenSSL 검색은 자동. OS 패키지·Azure CLI 설치는 하지 않음 |
| Azure 권한·할당량 | 활성 구독, 리소스 생성/역할 할당 권한, 필요 시 PIM, `eastus` 모델·버전·SKU·용량 사용 자격 | 구독 구매·PIM 활성화·할당량 증설·다른 지역/모델로 대체하지 않음 |
| Fabric | F2 제공 지역·CU 쿼터·라이선스·IQ Preview와 용량/작업 영역 생성 권한 | 승인된 Azure F2와 공유 작업 영역만 생성/재사용. Search는 Basic이며 F2 SKU가 없음. Preview 자격은 자동 승인하지 않음 |
| M365 계정·라이선스 | 게시자의 Teams·SharePoint/OneDrive·Exchange Online 및 준비된 사서함/OneDrive, 별도 비관리자 조회 사용자 | 구독·라이선스 구매 없음. 승인한 이미 구매된 SharePoint 좌석의 조회 사용자 할당만 선택 가능 |
| 로그인 | 계정 선택, 초기 암호 변경, MFA·Conditional Access 충족 | 승인 범위 그대로 로그인 창을 한 번 복구할 수 있으나 인증 자체는 사용자가 수행 |
| 최초 프로비저닝 앱 | M365 관리자가 전용 단일 테넌트 앱·`http://localhost` 공개 클라이언트·최초 Graph 동의를 준비 | 별도 승인 관리자 클라이언트가 있으면 부족한 동의를 명시적으로 추가 가능. 자기 권한 승인·최초 신뢰 우회 없음 |
| Work IQ 과금·Preview | Global Administrator 권한, 승인된 과금 구독·지역·한도 또는 기존 유효 정책 검토 | 승인 후 새 정책용 없는 RG 생성·활성화·후속 동의·정책 연결. 기존 유효 정책 재사용은 RG를 만들거나 한도를 바꾸지 않음 |
| M365 기능 확인 | 설정된 데모 사용자(현재 AdilE)의 서비스 사용 자격과 로그인/MFA | 위저드가 `Chat.Read` 및 사용자별 동의와 모든 데모 폴더/채널 공유를 검토 후 준비. 추가 테스트 계정 불필요 |
| 최종 승인·오류 조정 | 표시된 대상·비용·권한 검토, 미확정 클라우드 쓰기의 실제 상태 확인 | 배포·저장된 테넌트 UUID·현재 조회한 유효 과금 정책 UUID는 표시된 기본값을 Enter로 승인. 설정 변경의 `REVIEW`·초기 `CONSENT ...`는 직접 입력. 임의 롤백·삭제 없음 |

프로비저닝 앱의 최초 준비와 권한별 동의 절차는 [위저드 수동 전제조건](wizard/README.md#직접-준비하거나-승인해야-하는-사항), 데모 사용자·추가 `Chat.Read` 준비는 [Track 2 검증](track2/README.md#3-게시-및-검색-검증)을 참고하세요. 게시자 동의는 데모 사용자의 Graph 동의나 네이티브 Work IQ 앱 동의를 대신하지 않습니다.

**M365도 위저드로 진행:** 기존 게시물이 있는 환경에서 `python3 -m wizard.backup --m365`를 실행하면 **설정된 AdilE 확인 → 앱·사용자별 동의 검토/승인 → 전체 데모 폴더·채널 공유 검토/승인 → 실제 게시물·Teams Search 기능 확인**만 진행합니다. `queryUpn`은 게시 구성에 자동 저장하므로 JSON 편집이나 추가 사용자 입력이 필요 없습니다. 기존 앱에 부족한 `Chat.Read` 선언과 지정 사용자 동의만 명시적으로 추가하며 최초 관리자 앱·권한은 여전히 필요합니다. 전체 위저드의 `--resume`도 최종 검증 전에 같은 준비를 안내합니다. [자세한 절차](wizard/README.md#m365-검증만-위저드로-진행)를 참고하세요.

## 중단·재개와 완료 기준

```bash
python3 -m wizard.backup --status                   # 저장된 진행 상황; 실시간 서비스 확인 아님
python3 -m wizard.backup --m365                     # Track 2만 준비·검증; 전체 위저드 진행 상태 보존
python3 -m wizard.backup --resume                   # 원인을 해결한 뒤 실패 단계부터 재개
python3 -m wizard.backup --resume --relogin         # 저장된 운영자 CLI 로그인 갱신
python3 -m wizard.backup --resume --review-consent  # 부족한 초기 앱 동의 검토 후 기존 단계 재개
python3 -m wizard.backup --resume --review-billing  # 기존 과금 정책·대상 재검토
```

`q` 또는 Ctrl+C로 중단할 수 있습니다. `.env`, 로그인 캐시, `wizard/.state`, Track 2 앱·프로비저닝·게시 영수증을 보존하세요. 삭제해서 오류를 우회하거나 검증 목적으로 재게시하지 않습니다. 서비스 응답이 유실된 쓰기는 실제 상태를 대조한 뒤 재개하며, 과금 조회 403은 “정책 없음”이 아닙니다.

| 근거 | 의미 |
| --- | --- |
| `wizard/.state/progress.json` | 위저드 진행·실패 단계. `--status`는 이 기록만 읽음 |
| `wizard/.state/setup-<실행 ID>/setup.json` | 적용 단계 결과와 `resumeFrom`. 재개 이전의 `not-run`은 이번 실행에서 건너뛴 단계이지 실패가 아님 |
| `outputs/verification/<UTC 실행 ID>/verification.json` | 네 트랙의 실제 검증 결과와 개별 보고서 경로 |
| `succeeded` / `incomplete` / `blocked` | 네 트랙의 필수 검증을 모두 통과해야 전체 성공. 로그인 성공·메타데이터 `ready`·일부 Q 성공만으로는 완료가 아님 |

Track 1은 14개 테이블·SQL/GQL Q1–Q5, Track 2는 게시 내용과 데모 사용자의 Teams 포함 검색, Track 3은 워크숍/데모 전체 웹 검색·인용, Track 4는 모든 Q1–Q5에서 SQL·Ontology·GQL·Work IQ·공개 웹의 다섯 원천과 최종 답변을 요구합니다. **필요한 동의 미준비나 Work IQ 서비스 오류가 있으면 최종 검증은 미완료입니다.** Outlook은 메일이 게시된 게시자 사서함으로 확인합니다.

상세 절차는 [위저드 가이드](wizard/README.md), [설정·복구](docs/SETUP.md), [시연 순서](docs/DEMO.md), [검증 기록](docs/VALIDATION.md), [통합 설계](docs/FOUR_IQ_INTEGRATION.md)를 참고하세요. 과거 검증 기록은 현재 계정·배포의 성공을 보장하지 않습니다.

## 고급: 수동 설정과 개별 CLI

위저드를 사용하면 아래 설정을 처음부터 직접 작성할 필요는 없습니다. 기존 환경의 일부 단계만 조정하거나 자동화 코드를 확인할 때 사용하세요. `tools.setup_demo`는 승인된 전체 적용 실행기이고 `tools.run_demo run`은 기존 서비스·권한을 활용하는 실행기이므로 위저드와 역할이 다릅니다.

<details>
<summary>.env 설정 항목, 로그인 프로필, 단계별 적용 및 개별 검증 명령</summary>

## 1. 저장소 확인

```bash
python3 -m tools.run_demo check
python3 -m unittest discover -s tests
```

위 검사는 Azure 로그인이나 `requirements.txt` 설치 없이 실행합니다. `check`는 원본 CSV 14개의 해시와 23,009행, 로컬 Q1–Q5 기준값, 한·영 Fabric Notebook, Microsoft 365 원본 파일 53개와 매니페스트, 영문 Word 사본 27개, 정정본 54개의 한·영 수치 일치와 알려진 잘못된 서술의 잔존 여부, 시나리오 카탈로그, `.env` 템플릿, Markdown 내부 링크를 검사합니다. 함께 제공되는 워크숍 자료에는 [원본 리비전 및 재배포 주의 사항](SOURCES.md)이 적용됩니다.

## 2. 환경 설정 및 로그인

- **실행 환경:** Python 3.10 이상과 Azure CLI가 필요합니다. `.env`를 파일 잠금으로 안전하게 갱신하려면 macOS 또는 Linux에서 설정을 실행하세요.
- **Azure 및 Fabric:** 활성 Azure 구독과 승인된 Fabric 작업 영역이 필요합니다. 작업 영역에는 지원되는 용량이 할당되어 있고 IQ Preview가 활성화되어 있어야 합니다.
- **Microsoft 365:** 격리된 합성 콘텐츠용 데모 환경을 사용하세요. **Azure/Fabric과 같은 테넌트로 전체 데모를 구성할 수 있으며**, 기존 별도 테넌트도 지원합니다. 게시자에게 Teams, SharePoint/OneDrive, Exchange Online 라이선스가 필요합니다. Work IQ 조회 사용자는 별도의 비관리자여야 합니다.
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
| `IQ_AZURE_TENANT_ID` | Azure 구독이 속한 Microsoft Entra 디렉터리의 **테넌트 ID(UUID)**. 기본적으로 Fabric도 이 테넌트를 사용합니다. 단일 테넌트에서는 아래 `IQ_M365_TENANT_ID`와 같은 값입니다. |
| `IQ_AZURE_ACCOUNT` | Azure·Foundry 운영자와 기본 Fabric 사용자의 로그인 UPN(예: `azure-demo@contoso.example`). 표시 이름이나 개체 ID가 아니라 이 계정으로 Azure CLI에 로그인합니다. |
| `AZURE_CONFIG_DIR` | 위 계정용 Azure CLI 로그인 캐시의 로컬 절대 경로(예: `/Users/demo/.azure-iq-demo`). 기본 캐시 및 M365 캐시와 분리된 저장소 밖 경로를 지정합니다. |
| `AZURE_OPENAI_SUBSCRIPTION` | Azure Portal의 **구독**에서 확인한 활성 **구독 ID(UUID)**. 웹·최종 답변 모델과 기본 Search 구독입니다. `IQ_SEARCH_SUBSCRIPTION`으로 Search만 분리할 수 있습니다. 테넌트 ID나 Fabric 작업 영역 ID가 아닙니다. |
| `IQ_FABRIC_TENANT_ID`, `IQ_FABRIC_ACCOUNT`, `IQ_FABRIC_AZURE_CONFIG_DIR` (선택) | [Fabric만 별도 로그인](docs/SETUP.md#separate-fabric-login)하면 자동 저장됩니다. 세 값은 함께 설정하며 Azure·M365 계정은 유지합니다. 다른 Fabric 테넌트는 Track 1에 사용할 수 있지만 Track 4 Ontology는 Search와 같은 테넌트가 필요합니다. |
| `IQ_SEARCH_USE_FABRIC_IDENTITY`, `IQ_SEARCH_SUBSCRIPTION` (선택) | [A/B 분리 구성](docs/SETUP.md#split-search-tenant)은 `true`와 B의 실제 활성 구독 UUID를 지정합니다. Fabric 로그인으로 B의 Search·계획 모델을 관리하며 A의 웹·최종 답변 모델은 유지합니다. 빈 값/`false`는 기존 Azure 인증을 사용합니다. |

### Track 2 · Microsoft 365 게시자 및 관리자

| 설정 | 입력할 값 |
| --- | --- |
| `IQ_M365_TENANT_ID` | Microsoft 365 데모 테넌트의 Entra **테넌트 ID(UUID)**. `track2/provision-config.local.json`의 `tenantId`에도 같은 값을 넣습니다. |
| `IQ_M365_ACCOUNT` | Teams, SharePoint/OneDrive, Exchange Online 라이선스를 갖춘 게시자 로그인 UPN. 같은 값을 로컬 JSON의 `publisherUpn`에 넣습니다. |
| `IQ_M365_AZURE_CONFIG_DIR` (선택) | `m365-app`용 게시자 캐시. 기존 모드의 빈 값은 `.azure-iq-m365-publisher`를 사용합니다. 새 단일 테넌트 모드는 동일 관리자일 때만 `AZURE_CONFIG_DIR`을 공유합니다. |
| `IQ_M365_ADMIN_ACCOUNT` | 새 게시자 한정 Graph 동의를 부여할 권한이 있는 M365 관리자 UPN. 설정이 비어 있으면 터미널에서 `login m365-admin`이 UPN을 묻고, 로그인 확인 후 `.env`에 저장합니다. |
| `IQ_M365_ADMIN_AZURE_CONFIG_DIR` (선택) | `m365-consent`용 관리자 캐시. 기존 모드의 빈 값은 `.azure-iq-m365-admin`을 사용합니다. 새 단일 테넌트 모드는 동일 관리자일 때만 `AZURE_CONFIG_DIR`을 공유합니다. |

`track2/provision-config.local.json`의 `teamDisplayName`에는 샘플을 게시할 비공개 팀 이름을 넣습니다. `queryUpn`은 `IQ_WORKIQ_ACCOUNT`와 일치시키거나 [Track 2 위저드](wizard/README.md#m365-검증만-위저드로-진행)가 동의·공유 준비와 함께 자동 저장하게 합니다.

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

Search·Fabric·M365를 **같은 테넌트**에 둡니다. 기존 `FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE`의 Ontology·Work IQ·Web을 보존하고, 새 `FOUNDRY_IQ_AGENT_KNOWLEDGE_BASE`에는 SQL·Graph Data Agent까지 연결합니다. 기본 Track 4는 원격 Foundry Prompt Agent의 KB 도구를 사용하며 직접 SQL/GQL은 진단 전용입니다. [에이전트 구조·사용법](track4/README.md#foundry-에이전트-구조와-사용법)을 참고하세요.

| 설정 | 입력할 값 |
| --- | --- |
| `IQ_SEARCH_RESOURCE_GROUP` | Search 전용 리소스 그룹 이름(예: `rg-iq-search-demo`). Track 3·4 및 검색 계획 모델의 그룹과 달라야 합니다. |
| `IQ_SEARCH_NAME` | 전역 고유한 Search 서비스 이름(예: `iq-search-example`). 소문자, 숫자, 하이픈을 사용하고 URL은 넣지 않습니다. |
| `IQ_SEARCH_LOCATION` | 자동화가 지원하는 지역은 `eastus`입니다. 비워 두면 `eastus`를 사용합니다. |
| `IQ_KB_MODEL_DEPLOYMENT` | 준비된 [지원 검색 계획 모델](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-create-knowledge-base#supported-models)의 **배포 이름**. 예를 들어 `gpt-5.6-sol`이라는 이름으로 배포된 Track 3 모델을 지정할 수 있습니다. |
| `IQ_KB_MODEL_SUBSCRIPTION`, `IQ_KB_MODEL_RESOURCE_GROUP`, `IQ_KB_MODEL_ACCOUNT` | 계획 배포의 구독 ID, 그룹 이름, Foundry 리소스 이름. 구독 기본값은 선택한 Search 구독입니다. 기존 모드의 빈 그룹·계정은 `AZURE_RESOURCE_GROUP`, `AZURE_AI_ACCOUNT_NAME`을 사용하지만 **분리 모드에서는 B의 전용 그룹·계정을 명시**해야 합니다. 준비된 Track 3 배포 재사용은 같은 Search 테넌트에서만 가능합니다. |
| `FOUNDRY_IQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_ONTOLOGY_SOURCE` | **Fabric Ontology** 지식 베이스와 원천 이름(예: `fabric-ontology-kb`, `fabric-ontology-source`). |
| `FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_WORKIQ_SOURCE` | 같은 Search 서비스 안의 **Work IQ** 지식 베이스와 원천 이름(예: `work-iq-kb`, `work-iq-source`). Ontology 쪽과 다른 이름을 사용합니다. |
| `FOUNDRY_IQ_SEARCH_ENDPOINT` | Search 리소스 개요의 HTTPS 엔드포인트(예: `https://iq-search-example.search.windows.net`). 지식 베이스 경로나 API 키를 넣지 않습니다. |
| `IQ_SEARCH_PRINCIPAL_ID` | Search 리소스의 **ID → 시스템 할당**에서 확인한 관리 ID의 **주체(개체) ID**. Work IQ 페더레이션에 사용하며 Foundry 앱 ID가 아닙니다. |
| `FOUNDRY_PROJECT_ENDPOINT`, `FOUNDRY_PROJECT_RESOURCE_ID` | 승인된 답변 계정 아래 프로젝트 엔드포인트·전체 ARM ID. 승인된 [track4-agent 준비](track4/README.md#foundry-에이전트-구조와-사용법)가 생성/재사용하고 확인값을 저장합니다. |
| `FOUNDRY_AGENT_NAME`, `FOUNDRY_AGENT_VERSION`, `FOUNDRY_IQ_AGENT_KNOWLEDGE_BASE` | 기본 이름 `iq-demo-track4-native`, 새 KB `iq-demo-agent-kb`; 버전은 `track4-agent`의 실제 조회 결과로 고정합니다. |
| `FOUNDRY_MCP_TRANSPORT`, `FOUNDRY_MCP_ENDPOINT`, `FOUNDRY_MCP_CONNECTION` | 기본 `native`: KB 네이티브 MCP와 프로젝트 관리 ID 연결. App Service·자체 서버·OAuth 앱은 불필요하며 CLI는 근거를 조회하지 않습니다. `IQ_TRACK4_*`는 명시적 어댑터 대안 전용입니다. |
| `FOUNDRY_IQ_SQL_SOURCE`, `FOUNDRY_IQ_GRAPH_SOURCE`, `FABRIC_SQL_DATA_AGENT_ID`, `FABRIC_GRAPH_DATA_AGENT_ID` | 두 네이티브 Data Agent 원천. 이름·항목 ID는 준비 단계가 저장하며 기존 Lakehouse/GraphModel을 각각 사용합니다. |

지식 베이스와 원천 이름 네 개는 `search` 계획 전에 정합니다. 재사용할 때는 기존 Search의 지식 베이스·원천 목록에서 실제 이름을 확인하세요. 새 서비스의 엔드포인트와 주체 ID는 비워 두면 `search` 단계 적용 시 채워집니다. 기존 서비스는 아래 단계에서 요구하는 구성과 일치해야 재사용할 수 있습니다.

### Track 4 · 단일·다중 테넌트 네이티브 Work IQ

아래 사용자와 앱은 **구성한 M365 데모 테넌트**에 속하며 Azure/Fabric과 같은 테넌트여도 됩니다. Search 관리 ID를 준비한 뒤 [네이티브 Work IQ 설정](track4/README.md#cross-tenant-native-work-iq)에 따라 활성화, 과금, 사용자 할당, 앱 동의를 각각 확인합니다. Track 2 Graph 앱 동의로 대체할 수 없습니다.

| 설정 | 입력할 값 |
| --- | --- |
| `IQ_WORKIQ_ACCOUNT` | Work IQ에 할당되어 샘플을 읽을 수 있는 **관리자가 아닌 데모 조회 사용자**의 로그인 UPN. 초기 로그인에서 개체 ID와 함께 저장하며 단일 테넌트 새 모드는 두 번째 사용자 로그인입니다. |
| `IQ_WORKIQ_ADMIN_ACCOUNT`, `IQ_WORKIQ_AZURE_CONFIG_DIR` (선택) | Work IQ에 다른 M365 관리자나 캐시를 지정할 때의 UPN과 로컬 절대 경로. 비워 두면 기존 `m365-admin` 설정을 사용합니다. |
| `IQ_WORKIQ_PROVISIONING_CLIENT_ID` | Work IQ 설정에 필요한 Graph 위임 범위가 이미 승인된 **프로비저닝 앱의 클라이언트 ID**. 적용 시 이 앱과 기존 관리자 브라우저 세션을 이용하거나 이미 승인된 `WORKIQ_ADMIN_GRAPH_TOKEN`을 프로세스 환경에만 제공합니다. Track 2 앱이나 아래 조회용 클라이언트와 다릅니다. |
| `IQ_WORKIQ_USER_OID` | M365 테넌트의 Entra 사용자 목록에서 확인한 조회 사용자의 **개체 ID**. Azure 사용자의 개체 ID나 UPN이 아닙니다. |
| `IQ_WORKIQ_BILLING_GROUP_ID`, `IQ_WORKIQ_BILLING_POLICY_ID` | [과금 자동화](track4/README.md#work-iq-billing)의 승인된 조회 사용자 전용 보안 그룹 ID 및 재사용할 정책 ID. `setup workiq-billing --discover-ids`로 확인된 기존 ID를 저장할 수 있으며, 새 정책의 ID도 자동 기록됩니다. |
| `IQ_WORKIQ_BILLING_SUBSCRIPTION_ID`, `IQ_WORKIQ_BILLING_RESOURCE_GROUP`, `IQ_WORKIQ_BILLING_REGION`, `IQ_WORKIQ_MONTHLY_CREDITS` | 새 과금 정책에 필요한 승인된 구독·리소스 그룹·청구 지역 키·월간 Copilot Credits 한도. Foundry나 Search 구성에서 값을 가져오지 않습니다. |
| `IQ_WORKIQ_APP_ID`, `IQ_WORKIQ_CLIENT_ID` | 각각 `access_as_user`를 노출하는 Work IQ API 앱과 사용자가 로그인할 공개 클라이언트 앱의 **애플리케이션(클라이언트) ID**. |
| `IQ_WORKIQ_API_OBJECT_ID`, `IQ_WORKIQ_CLIENT_OBJECT_ID` | 같은 두 앱의 **앱 등록 개체 ID**. 위 클라이언트 ID나 엔터프라이즈 애플리케이션의 서비스 주체 ID와 다릅니다. |
| `IQ_WORKIQ_FEDERATED_CREDENTIAL_ID` | Work IQ API 앱에 Search 시스템 관리 ID를 연결한 페더레이션 자격 증명의 **ID**. 자격 증명 이름이나 Search 주체 ID가 아닙니다. |
| `IQ_WORKIQ_PREVIEW_ACK` | Preview의 과금, 거버넌스, 데이터 처리 및 작업 실행 위험을 검토한 뒤에만 `acknowledged`를 입력합니다. 이 값이 Work IQ를 켜거나 동의를 부여하지는 않습니다. |

위저드는 이미 준비된 별도 비관리자 조회 사용자의 UPN·개체 ID를 로그인에서 기록합니다. 독립 [`workiq-user`](track4/README.md#work-iq-demo-user) 도구로 기본 `demo` 계정을 새로 준비하는 고급 경로는 해당 가이드의 별도 승인 절차를 따르세요. 기존 조회 사용자는 확인한 UPN·개체 ID를 함께 지정합니다. 사용자 암호는 `.env`에 넣지 않습니다. 앱과 페더레이션 값은 후속 `workiq-auth` 단계에서 기록합니다.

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

두 M365 프로필은 같은 데모 테넌트를 사용합니다. 기존 모드는 역할별 캐시를 분리하고, `single-tenant`에서는 정확히 같은 관리자·테넌트만 캐시를 공유합니다. Work IQ 조회 사용자는 별도의 비관리자·캐시로 유지합니다. 새 모드의 전체 세션 준비는 `python3 -m tools.run_demo login all`을 사용합니다.

- **`m365-publisher` (`IQ_M365_ACCOUNT`)**: Teams, SharePoint/OneDrive, Exchange Online 라이선스를 갖춘 게시자입니다. `setup m365-app`에서 앱을 등록할 때 이 CLI 로그인을 사용합니다. 샘플 콘텐츠도 이 게시자의 권한으로 게시하고 검증합니다.
- **`m365-admin` (`IQ_M365_ADMIN_ACCOUNT`)**: `setup m365-consent`에서 Microsoft Graph 위임 권한을 **게시자 한 명에게만** 승인하는 관리자입니다. 콘텐츠를 게시하지 않으며, 이 동의는 테넌트 전체나 Track 4 네이티브 Work IQ에 적용되지 않습니다.

`login` 자체는 앱을 등록하거나 권한을 부여하지 않습니다. 비대화형 관리자 로그인에는 `IQ_M365_ADMIN_ACCOUNT`를 미리 설정합니다. 기존 앱과 게시자 동의를 재사용한다면 두 M365 CLI 로그인은 생략합니다. 대신 기본 브라우저에서 **해당 데모 테넌트의 게시자**로 먼저 로그인하거나, 이미 승인된 단기 위임 `GRAPH_ACCESS_TOKEN`을 프로세스 환경에만 제공합니다. Track 4도 승인된 조회 사용자의 별도 브라우저 세션을 사용합니다. Azure CLI 로그인만으로는 두 M365 앱의 위임 토큰이 생기지 않습니다.

시나리오는 검증된 계정만 사용하며 다른 구독으로 전환하거나 다른 사용자로 대체하지 않습니다. macOS OpenSSL과 신뢰할 수 있는 CA 번들은 [런타임 문제 해결](docs/SETUP.md#runtime)을 참고하세요.

<a name="post-login-run"></a>

## 3. 로그인 후 통합 설정 및 실행

`.env`와 Track 2 로컬 구성의 대상·폴더·채널 접근 범위와 사용 비용을 검토한 뒤 저장소 루트에서 실행하세요.

```bash
python3 -m tools.run_demo run --apply --interactive
```

`--apply`는 검토한 대상으로 쓰기를 허용하며 추가 테넌트 확인을 묻지 않습니다. `--interactive`는 게시자와 설정된 데모/Work IQ 사용자의 이미 승인된 범위로 SSO 및 한 차례의 로그인/MFA 복구를 허용합니다. 동의 부족은 중단하며 새 권한을 부여하지 않습니다. 단기 Graph 토큰을 사용할 때도 게시자와 데모 사용자 토큰을 분리합니다.

| 트랙 | 로그인 후 자동으로 수행 | 실행 전에 준비할 사항 |
| --- | --- | --- |
| 1 · Fabric IQ | 항목 ID가 없으면 승인된 작업 영역에 14개 CSV와 Notebook을 배포·실행하고 Ontology/GraphModel을 구성합니다. ID가 있으면 재배포하지 않고 실데이터를 검증합니다. | 기존 Fabric 용량·작업 영역, IQ 기능 활성화 및 해당 계정의 접근 권한 |
| 2 · Work IQ | 이미 승인된 앱으로 팀·저장 위치를 준비하고 아직 완료 기록이 없는 샘플만 게시합니다. 기존 60개 게시 기록은 재게시 없이 조회·검색합니다. 새 게시 후에는 인덱싱을 최대 세 차례 더 확인합니다. | 게시자 라이선스, 등록 앱·위임 동의와 검토한 대상. 데모 사용자 공유·동의는 위저드에서 승인 후 준비합니다. |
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
| 4 | `search-model` | A/B 분리 모드 전용입니다. B의 전용 Foundry 그룹·계정에 고정 계획 모델을 준비하고 A 모델 설정은 바꾸지 않습니다. |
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
python3 -m tools.run_demo setup track4-agent --apply --confirm-tenant "$APPROVED_M365_TENANT_ID"
```

`workiq-user` 계획이 표시한 테넌트와 UPN을 확인한 뒤 [데모 계정 적용 명령](track4/README.md#work-iq-demo-user)을 실행합니다. `--share-samples`를 붙이면 Q1–Q5에 해당하는 파일 5개에만 읽기 권한을 부여하고, `--apply` 없이 실행하면 그 권한을 조회만 합니다. 파일 권한은 SharePoint 라이선스나 Work IQ 과금 배정을 대신하지 않습니다.

`workiq-billing`과 `workiq-auth --check-existing`의 읽기 전용 점검은 격리 M365 관리자 세션을 사용하며 Azure 구독 조회 권한을 요구하지 않습니다. 과금 조회가 `403`이면 정책이 **없다**고 판단하지 않습니다. 정책 생성·배정은 [과금 적용 명령](track4/README.md#work-iq-billing)을, 누락된 Preview 활성화나 별도 앱 동의는 [Work IQ 인증 설정](track4/README.md#automatic-search-and-knowledge-base-setup)을 사용하세요. `workiq-auth` 자체는 새 과금 정책을 만들지 않습니다.

Track 2 게시자 동의는 `WorkIQAgent.Ask` 및 `access_as_user`를 대체하지 **않습니다**. 활성화·과금·할당·동의와 Preview 위험을 검토한 후에만 `IQ_WORKIQ_PREVIEW_ACK=acknowledged`를 설정합니다. 이 설정 자체가 자격을 검증하지는 않습니다. Work IQ Preview는 작업을 실행하거나 Azure 규정 준수 경계 밖에서 데이터를 처리할 수 있습니다. 조회 프롬프트로 읽기 전용을 강제하거나 워크숍 폴더로 범위를 제한할 수는 없습니다.

Git에서 제외되는 Track 2 구성, 앱·프로비저닝 상태, 게시 기록은 테넌트별로 보존합니다. 설정 절차는 기존 게시 구성을 덮어쓰거나 대상이 기록되지 않은 예전 게시 기록에서 쓰기를 재개하지 않습니다. 클라우드 작업이 실패하거나 시간 초과되면 같은 승인 대상에서 재시도하기 전에 상태를 확인하세요. 기존 콘텐츠를 검증하기 위해 다시 게시하지 않습니다.

<a name="4-verify-live-and-review-the-evidence"></a>
<a name="4-verify-and-review-the-evidence"></a>

## 4. 실행 검증 및 근거 확인

```bash
# Track 1–3을 검증하고 Track 4는 메타데이터만 확인합니다. 전체 성공으로 처리하지 않습니다.
python3 -m tools.run_demo verify --interactive

# 네이티브 Work IQ Preview 승인 및 지식 베이스 설정 후 Q1–Q5의 다섯 가지 근거를 모두 검증합니다.
python3 -m tools.run_demo verify --interactive --include-native-workiq
```

`verify`는 리소스 생성, 게시, 권한 변경을 하지 않습니다. Track 1은 원본 CSV와 SQL 테이블의 모든 행(중복 및 null 포함), 지표 쿼리 5개의 값, GQL 쿼리 5개를 확인합니다. Track 2는 게시 내용과 설정된 데모 사용자의 Teams 포함 검색을 확인하며 Outlook은 게시자 사서함으로 검사합니다. Track 3은 기본적으로 전용 대상 파일을 사용합니다. 다른 승인 파일은 `--track3-config PATH`, `.env`의 배포는 `--shared-foundry`로 명시해 선택합니다. Track 4의 `ready`는 메타데이터 준비일 뿐이며 `--include-native-workiq`를 지정한 모든 시나리오의 다섯 원천·유효 인용이 필요합니다. 공개 웹 질의에는 Fabric 행, M365 콘텐츠, 내부 식별자를 전달하지 않습니다.

두 명령 모두 `outputs/verification/<UTC-run-id>/`에 트랙별 보고서와 `verification.json`을 저장합니다. `run`은 설정 상태도 기록합니다. `track4.json`의 `report` 참조를 따라가면 Search 지식 베이스와 Work IQ 차단 원인을 볼 수 있습니다. 한 트랙이 차단돼도 독립된 나머지 트랙은 실행하며, 차단·미완료·메타데이터 전용이면 0이 아닌 코드로 종료합니다. 보고서는 비공개로 보관하고 발표 전에 원문 인용과 권한을 확인하세요.

과거 실행 결과는 [검증 기록](docs/VALIDATION.md#post-login-verification)을 참고하세요. 당시의 계정·정책·검증 범위에 대한 기록이며 새 환경이나 현재의 강화된 검증을 통과했다는 의미가 아닙니다.

</details>
