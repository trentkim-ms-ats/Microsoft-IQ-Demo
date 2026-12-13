# 데모 위저드

**한국어** · [English](README.en.md)

기본 무입력 위저드는 `python3 -m wizard --plan`으로 계획을 확인하고 `python3 -m wizard`로 저장된 설정을 검증합니다. `.env`와 기존 인증이 필요하며 초기 구성·로그인·배포를 수행하지 않습니다. `python3 -m wizard.dev`는 호환 진입점입니다. 두 위저드는 잠금을 공유합니다.

## 대화형 백업 위저드

기존 대화형 초기 구성과 저장된 진행을 유지합니다. 명시적으로 실행할 때 개인 JSON 파일을 먼저 만들 필요가 없습니다.

```bash
python3 -m wizard.backup
```

`wizard/__main__.py`를 절대 경로로 실행하면 기본 무입력 위저드가 실행됩니다. 백업 위저드에는 Python 3.10 이상, macOS/Linux, Azure CLI와 실제 브라우저 로그인이 가능한 터미널이 필요합니다. Python 런타임 패키지가 없으면 기존 루트 `.venv`를 확인하고, 사용할 환경이 없을 때 **승인 후에만** `wizard/.state/runtime`에 가상 환경을 만들어 `requirements.txt`를 설치합니다. 시스템 Python 패키지는 수정하지 않습니다. 네이티브 SQL 드라이버의 OS 의존성은 [런타임 설치 안내](../docs/SETUP.md)를 따릅니다.

macOS에서는 설치된 Homebrew `openssl@3` 경로를 자동으로 찾아 `libssl.3.dylib`·`libcrypto.3.dylib`를 확인한 뒤, Python 런타임 검사와 설정·검증 자식 프로세스에 `DYLD_LIBRARY_PATH`를 전달하고 적용 경로를 표시합니다. **명령 앞에 경로를 직접 붙일 필요가 없습니다.** 기존의 비어 있지 않은 `DYLD_LIBRARY_PATH`는 그대로 보존하며, 셸·시스템 설정·`.env`·진행 파일에는 경로를 저장하지 않습니다. Homebrew 조회 실패나 불완전한 설치는 설정 실행 전에 중단하며 자동 설치하지 않습니다. Homebrew가 없는 Mac은 기존 검색 경로를 유지하고 안내를 표시합니다. 통합 검증과 독립 SQL 실행 도구도 같은 도우미를 사용합니다. Homebrew 이외의 설치는 런타임 안내를 따르세요. Linux 동작과 SQL TLS 검증은 바뀌지 않습니다.

```bash
python3 -m wizard.backup --plan             # 로그인·파일 쓰기·서비스 호출 없이 4개 트랙 구성·검증 범위와 전체 순서 확인
python3 -m wizard.backup --plan --lang ko   # 단계·네 트랙·관리자 전제조건·실행 안내를 한글로 출력
python3 -m wizard.backup --status           # 저장된 진행 상황만 확인; 실시간 서비스 검증 아님
python3 -m wizard.backup --m365             # 기존 게시물의 Track 2 준비·검증만; 전체 진행 상태 보존
python3 -m wizard.backup --resume           # 중단한 마법사/설정 단계부터 재개
python3 -m wizard.backup --resume --relogin  # 저장된 운영자 프로필을 다시 로그인한 뒤 재개
python3 -m wizard.backup --resume --review-billing  # 기존 진행을 보존하고 4단계 과금 재검토
python3 -m wizard.backup --resume --review-consent  # 프로비저닝 앱의 부족한 동의를 명시적으로 승인한 뒤 실패 단계 재개
```

`--lang`은 `--plan`에만 적용하며 기본값은 영어(`en`)입니다. 계획 출력의 언어를 저장하거나 실제 로그인·배포 위저드의 언어를 변경하지 않습니다.

## 진행 순서

| 단계 | 마법사가 처리하는 내용 |
| --- | --- |
| 실행 환경 | Azure CLI·Python 패키지 확인, macOS Homebrew OpenSSL 경로 자동 적용, 기존 오프라인 무결성 검사 |
| 로그인 | 관리자·기존 비관리자 조회 사용자 UPN을 초기 확인하고 CLI와 준비된 앱 세션을 자동 재사용·준비. 실제 작업의 기존 승인 범위를 사용하며 미등록·동의 대기 앱은 `deferred`. 같은 관리자 역할끼리 CLI 캐시 공유, 조회·앱 캐시는 분리 |
| 테넌트 구성 | 새 기본값은 관리자 M365 테넌트 하나. 기존 동일 관리자 A/B 구성은 로그인 단계에서 변경 계획을 표시하고 `MIGRATE <tenant-UUID>` 승인 후 외부 백업·로컬 바인딩 전환. 기존 클라우드 자원·게시물은 보존 |
| Fabric 작업 영역 | 단일 테넌트에서는 관리자 테넌트의 활성 구독(이름·UUID), 전용 리소스 그룹·F2 이름·지역·새 작업 영역 이름 선택. 최종 승인 후 공급자 → RG → F2 준비 완료 → 작업 영역 생성·연결 → Fabric 항목 순서로 자동 실행. 기존 모드는 활성 용량의 공유 작업 영역 선택 |
| Work IQ 입력 | 초기 관리자 동의 안내, 새 한도 정책·기존 전용 그룹/정책 또는 조회 사용자의 기존 유효 정책을 변경 없이 재사용하는 경로 선택. 새 그룹 이름은 재개용 진행 파일에도 보존 |
| 공급자 | 선택된 A/B/M365 구독의 필요한 공급자만 검사. 미등록이면 대상별 테넌트 UUID를 확인한 후에만 등록. 모델 할당량을 확보했다고 간주하지 않음 |
| 적용·실제 검증 | 대상·구독·지역·비용·공유 범위와 네이티브 동의 자동 허용 내역 표시 → 선택적 기존 라이선스 할당 선택 → 배포 승인(Enter 또는 `DEPLOY`) 및 테넌트 UUID 확인 → 기존 전체 자동화 실행 (유효 과금 확인 후 필요한 Work IQ 활성화·동의 포함) |

마지막 단계는 승인된 Fabric·M365·모델·Search·Work IQ 설정과 **원격 Prompt Agent → 네이티브 MCP → SQL/Graph Data Agent를 포함한 5원천 KB**, **네 트랙 실제 검증**을 포함합니다. `knowledge` 다음 `track4-agent`가 승인된 기존 답변 계정 아래 프로젝트·시스템 ID·최소 역할·네이티브 연결을 생성/재사용하고 확인값을 저장합니다. App Service·자체 MCP 서버·OAuth 앱은 만들지 않습니다. 기존 3원천 KB는 보존하고 직접 SQL/GQL은 진단 전용입니다. 네이티브 grounding만으로 엄격한 원천/지표 검증은 완료되지 않으며 Work IQ assertion 전달도 미검증입니다. [사용법](../track4/README.md#foundry-에이전트-구조와-사용법)을 참고하세요. 오프라인·부분 성공으로 완료 처리하지 않습니다.

새 관리형 과금 입력에서는 기존 또는 새 Azure 리소스 그룹 이름을 선택할 수 있습니다. 입력 단계는 정확한 M365 구독과 RG의 존재 여부만 읽고, `DEPLOY` 승인 후 새 정책 단계가 없는 RG를 `eastus`에 생성·재조회합니다. `403`을 존재하지 않는 RG로 간주하지 않습니다. 기존 유효 정책 재사용은 RG·정책·그룹 쓰기를 계속 금지합니다. 최초 앱 신뢰·관리자 동의·MFA와 Fabric 설정/CU 할당량은 자동 확보했다고 간주하지 않습니다.

**Fabric 리소스는 포털에서 미리 만들 필요가 없습니다.** 관리자 로그인 세션으로 선택한 구독의 `Microsoft.Fabric`을 등록하고, 없는 전용 리소스 그룹과 `Microsoft.Fabric/capacities` F2를 만든 뒤 관리자에게 용량 관리 권한을 설정합니다. Azure/Fabric 양쪽에서 `Active` 상태와 선택한 용량을 확인하고 새 작업 영역에 연결한 UUID를 `.env`에 저장하므로 후속 적재·Ontology·Graph가 같은 영역을 사용합니다. Fabric 구독은 모델/Search와 달라도 **동일 관리자 테넌트**여야 하며, 모델/Search·M365 과금 대상은 바뀌지 않습니다. Fabric 지역은 별도 입력(`eastus`, `centralus` 등)이며 생성 전에 F2 제공 여부를 확인합니다. 모델/Search는 기존 `eastus` 경로를 유지합니다.

대상 선택 단계에서는 클라우드 리소스를 만들지 않으며 **최종 과금 승인 후에만** 생성합니다. 이미 생성되었거나 미확정 요청이 있는 대상은 바꾸지 않고 같은 요청을 조정합니다. 기존 공유 `rg-iq-fabric/f2fabric`·`iq-workspace` 같은 소유권 표시 없는 자원은 덮어쓰거나 크기를 바꾸지 않습니다. 새 용량에는 별도 이름을 사용하세요. F2 CU 할당량, 작업 영역 생성 권한·`Workspace.ReadWrite.All`, Fabric/IQ Preview 테넌트 설정은 실제 적용에서 충족되어야 하며 MFA·권한 오류를 우회하지 않습니다.

**Fabric CU 할당량:** 새 F2는 선택한 구독·지역의 실제 `CapacityQuota`에서 **2 CU 이상이 남아 있어야** 합니다. 생성 전에 Fabric 사용량 API의 한도·사용량을 읽고 부족하면 리소스 그룹·용량·작업 영역을 쓰기 전에 중단합니다. SKU 제공 목록에 F2가 있어도 CU 할당량은 0일 수 있습니다. [Azure Fabric 할당량](https://learn.microsoft.com/en-us/fabric/enterprise/fabric-quotas)에서 같은 구독·지역의 한도 증가를 요청한 뒤 `--resume`으로 이어가세요. 이미 검증된 기존 F2의 재사용에는 추가 2 CU를 요구하지 않습니다. 지역·SKU·구독 대체나 할당량 자동 증가는 하지 않습니다.

공급자 등록·배포의 Azure/M365/Search 테넌트 확인에서는 저장된 UUID를 `[기본값]`으로 표시하며, **변경이 없으면 Enter만 눌러 그대로 사용**할 수 있습니다. 다른 UUID를 입력하면 설정을 바꾸지 않고 중단합니다. **배포 승인도 `[DEPLOY]`를 기본값으로 표시하며, Enter를 누르면 표시된 대상·비용·Preview 위험·선택 옵션을 승인합니다.** `q`로 중단할 수 있고 다른 승인 값은 거부합니다. 저장 설정이 이전 실행과 달라졌다면 기존 `REVIEW` 재검토가 필요하며, 확인 도중 설정이 변경돼도 실행 전에 중단합니다. `REVIEW`·초기 동의의 `CONSENT ...` 문구는 여전히 직접 입력해야 합니다.

마법사는 Work IQ Preview 활성화와 네이티브 관리자·조회 사용자 동의의 `[y/N]`를 별도로 묻지 않고 자동 허용 내역을 표시합니다. 네이티브 동의는 데모 API 앱의 `WorkIQAgent.Ask` (테넌트 전체 관리자 동의)와 지정 조회 사용자의 `access_as_user` (사용자 한정 동의) 두 가지입니다. **자동 허용 표시 자체는 실제 부여 완료가 아닙니다.** `DEPLOY`·테넌트 확인 후 실제 적용에서 승인된 유효 과금 정책을 검증하고, 없는 Work IQ 서비스 앱·동의만 추가하며 기존의 정확히 일치하는 항목은 재사용합니다. 실제 결과는 `apiConsent`, `clientConsent`의 `created`/`verified`로 표시합니다. 최초 활성화·권한 부여의 관리자 권한과 서비스 자격은 여전히 필요하며, 과금 검증 실패·비활성 서비스·충돌하는 기존 동의를 우회하지 않습니다. 프로비저닝 앱의 초기 동의 준비와 라이선스 할당 승인은 별도입니다. `tools.setup_demo`를 직접 실행할 때는 기존 `--enable-workiq --grant-workiq-consent` 옵션이 필요합니다.

**초기 앱 인증 준비:** 단일 테넌트 로그인은 선택적 새로고침 질문 대신 `login all`로 준비된 앱의 기존 승인 범위를 한곳에서 인증합니다. 앱이 없거나 명시적으로 동의가 부족하면 초기 결과를 `deferred`로 표시하고 승인된 준비 단계로 넘기며, 다른 계정·앱·정책 오류를 무시하지 않습니다. `m365-session`은 게시자 동의 후 Fabric 생성 전에, `workiq-session`은 네이티브 앱·동의·페더레이션 직후에 실행합니다. `--prepare-m365`의 사용자 동의·공유 검토 후 `query-session`에서 Track 2 조회 인증을 준비합니다. 후속 세션 실패는 해당 단계에서 멈추고 `--resume`으로 재개합니다. 아직 없는 Search ID에 의존하는 앱을 초기 인증 완료로 표시하지 않습니다.

**이전 Track 2 앱 재사용:** 승인된 전체 설정의 `m365-app` 단계는 다른 설정이 정확히 일치하고 `Chat.Read` 선언만 없는 앱에 그 선언만 추가·검증합니다. 앱·클라이언트·서비스 주체 ID, 리디렉션과 다른 권한을 유지하며 이 단계에서는 실제 동의를 부여하지 않습니다. 이어지는 승인된 `m365-consent` 단계는 게시자의 기존 `Principal` 동의에서 `Chat.Read`만 부족한 경우 같은 동의 ID에 그 범위만 추가합니다. 다른 사용자·테넌트 전체 동의는 변경하지 않으며, 다른 권한 차이나 감지된 동시 변경은 중단합니다. 이전 `m365-app` 오류는 설정·캐시를 지우지 말고 `python3 -m wizard.backup --resume`으로 재개하세요.

**게시자·조회 사용자 SSO 복구:** 이후 호출은 `IQ_MSAL_CACHE_DIR`의 OS 암호화 앱·테넌트·사용자 캐시와 silent refresh를 먼저 사용합니다. M365 비대화형 호출도 준비된 캐시를 재사용합니다. 정말 `login_required`·세션/MFA 상호작용이 필요한 경우에만 위저드가 기존 브라우저 세션을 한 번 재사용하며 **계정 선택을 강제하지 않습니다.** 정책상 로그인·MFA가 요구되면 게시자는 `IQ_M365_ACCOUNT`, 조회 사용자는 `IQ_WORKIQ_ACCOUNT`로 직접 완료하세요. 동의 부족·정책 거부·다른 계정/테넌트·취소·재로그인 실패를 우회하지 않으며 평문 저장·관리자 토큰 대체는 없습니다. 새 권한 동의 화면은 취소하고 별도 검토하세요. `python3 -m tools.run_demo login apps --silent`는 위저드 플래그가 있어도 브라우저를 열지 않고 캐시만 확인합니다. 위저드 밖에서는 `tools.run_track4_demo --interactive`, `tools.verify_m365 --interactive`, 통합 `tools.run_demo verify/run --interactive`로 필요한 복구를 명시적으로 허용합니다. CLI 로그인·메타데이터 검사를 앱 인증 완료로 간주하지 않습니다.

**M365 검증 범위:** `IQ_WORKIQ_ACCOUNT`의 데모 사용자(현재 AdilE)로 Teams Microsoft Search와 SharePoint·OneDrive 검색 기능을 확인합니다. 게시물 읽기와 Outlook 사서함 검색은 게시자로 확인합니다. **접근 제어 기능 및 접근 차단·보안 트리밍 검증은 데모에 구현하지 않습니다.** 별도 테스트 계정은 필요 없으며 Microsoft의 기본 인증·권한은 유지합니다. 독립 `tools.verify_m365`는 읽기 전용입니다.

**Web IQ 응답 중단:** 실패 보고서의 `responseDiagnostics`에 응답 ID·상태·`incompleteReason`·오류 코드·토큰 사용량을 기록합니다. `content_filter`이면 재시도나 필터 완화 없이 중단하며, Foundry 관리자가 응답 ID와 배포의 콘텐츠 정책을 확인해야 합니다. `max_output_tokens`도 추론 토큰을 포함하는 예산 소진이므로 자동 증액하지 않습니다. 응답 상태가 `failed`이고 코드가 `server_error`/`rate_limit_exceeded`인 경우에만 동일 요청으로 한 번 추가 시도하며, 추가 사용료가 발생할 수 있습니다. 기존 HTTP 재시도와 인용 검증은 유지하고, 시도 내역은 `responseAttempts`에 보존합니다. 실패 원문·부분 답변·추론 내용은 진단 필드에 저장하지 않습니다.

마법사 입력에서 `q`, 또는 터미널에서 Ctrl+C로 중단할 수 있습니다. 기존 도구로 넘긴 로그인·과금 입력에서는 해당 도구의 안내를 따르거나 Ctrl+C를 사용하세요. 실패한 단계에서 멈추며 임의 롤백·자동 삭제·다른 구독 대체는 없습니다.

## M365 검증만 위저드로 진행

기존 게시물과 테넌트에 묶인 앱·게시 영수증이 있으면 저장소 루트에서 실행하세요.

```bash
python3 -m wizard.backup --m365
```

이 모드는 Fabric·모델·Search·Work IQ 과금 설정이나 Track 4를 다시 실행하지 않습니다. 전체 위저드의 진행/실패 지점도 그대로 보존하며 별도 `wizard/.state/m365-<실행 ID>.json`에 결과를 저장합니다.

| 순서 | 안내·처리 |
| --- | --- |
| 1 · 데모 사용자 | 기존 `IQ_WORKIQ_ACCOUNT`(현재 AdilE)를 자동 선택하고 설정된 사용자 개체와 일치하는지 확인. 추가 UPN 입력 없음 |
| 2 · 동의 | 기존 프로비저닝 앱으로 관리자를 인증. 부족한 `Chat.Read` 선언, 게시자 범위, 데모 사용자 읽기 범위를 표시. 필요할 때 `CONSENT <Track 2 client ID>`를 직접 입력해야 추가 |
| 3 · 샘플 공유 | 게시자로 기존 Team·채널·폴더를 확인. `SHARE <데모 사용자 UPN>` 승인 후 양쪽 드라이브의 세 폴더씩 총 여섯 폴더와 일곱 공유 채널 전체에 접근 준비 |
| 4 · 실제 검증 | 게시 구성에 `queryUpn` 자동 저장. 게시물 읽기와 Q1–Q5 Microsoft Search(Teams 포함)를 실제 서비스에서 검사 |

최초 관리자 프로비저닝 앱에는 이미 승인된 `User.Read`, `Directory.Read.All`, `Application.ReadWrite.All`, `DelegatedPermissionGrant.ReadWrite.All`과 적절한 관리자 역할이 필요합니다. 최초 신뢰·MFA는 우회하지 않습니다. 앱은 기존의 정확한 전체 데모 구성 또는 **`Chat.Read`만 부족한 이전 구성**이어야 합니다. 다른 앱 변경·리디렉션·권한 충돌은 자동 수정하지 않습니다. 지정 사용자 한정 `Principal` 동의만 생성/확장하며 기존 사용자 범위와 테넌트 전체/다른 사용자 동의는 보존합니다.

일곱 채널은 `cs-tier2`, `logistics`, `inventory`, `payments`, `campaign-ops`, `leadership-briefing`, `data-quality`입니다. `General`, `Leadership`, `DataQuality` 컬렉션은 콘텐츠 분류일 뿐 서로 다른 접근 정책이 아닙니다. 기존 리소스와 영수증을 유지하기 위해 실제 폴더 이름 `Participants`, `Leaders`, `Data-Stewards`는 보존하지만 모두 같은 데모 사용자에게 공유합니다. 기존의 더 넓은 권한을 거부하거나 회수하지 않습니다. 사용자 생성·라이선스 구매·기존 게시물 변경·재게시·영수증 초기화도 하지 않습니다.

동의·공유 직전 실제 상태와 로컬 구성을 다시 읽어 변경되면 중단합니다. 응답 유실·부분 실패 후 같은 명령을 다시 실행하면 실제 동의·공유를 먼저 확인하여 완료 항목은 재사용합니다. 검색 인덱싱/권한 전파가 늦거나 서비스 오류가 있으면 `incomplete`이며, 준비 완료만으로 `verificationPassed`나 전체 데모 성공을 표시하지 않습니다. 결과를 확인한 뒤 `python3 -m wizard.backup --resume`으로 전체 위저드를 이어갑니다.

전체 위저드는 `tools.setup_demo --prepare-m365`를 전달하여 최종 검증 전에 이 준비 절차를 실행합니다. 직접 `tools.setup_demo`를 사용할 때는 이 옵션을 명시해야 하며, 최종 네 트랙 검증의 성공 요건은 바뀌지 않습니다.

## 직접 준비하거나 승인해야 하는 사항

**계정·라이선스:** 활성 Azure 구독과 적절한 리소스 생성/역할 할당 권한, Fabric 사용 자격·지원 용량·IQ Preview, Teams·SharePoint/OneDrive·Exchange Online을 사용할 수 있는 M365 게시자가 필요합니다. Work IQ 최초 활성화에는 권한 있는 Global Administrator가 필요합니다. 조회 사용자는 이미 만들어진 별도 비관리자여야 하며 초기 암호 변경과 브라우저 인증은 사용자가 직접 완료해야 합니다. 마법사는 구독·라이선스를 구매하지 않으며, Azure Fabric F2 용량은 표시된 과금·대상을 최종 승인한 경우에만 생성합니다. Search에는 F2가 없으므로 Basic을 사용합니다. 선택적으로 이미 구매한 SharePoint SKU를 지정해 조회 사용자에게 할당할 수 있습니다.

**최초 Work IQ 프로비저닝 앱:** M365 관리자가 [Entra 관리 센터](https://entra.microsoft.com/)에서 다음과 같이 준비합니다. 마법사도 해당 시점에 이 절차를 표시합니다.

1. **앱 등록 → 새 등록**에서 전용 단일 테넌트 앱을 만듭니다.
2. **인증**에서 모바일 및 데스크톱 플랫폼과 `http://localhost` 리디렉션 URI를 구성합니다. 클라이언트 암호는 만들지 않습니다.
3. 아래 Microsoft Graph **위임 권한**을 검토하고, 권한 있는 관리자가 동의합니다.
4. **애플리케이션(클라이언트) ID**를 마법사에 입력합니다. Track 2 앱, 후속 Work IQ API/조회 앱, 개체 ID와 다릅니다.

이 프로비저닝 앱은 등록된 localhost URI를 사용하는 브라우저 인증 흐름입니다. [`isFallbackPublicClient`](https://learn.microsoft.com/en-us/graph/api/resources/application?view=graph-rest-1.0#properties)는 리디렉션 URI로 클라이언트 유형을 구분할 수 없는 흐름의 대체 설정이므로 `null`/`false`라는 이유만으로 차단하지 않습니다. 동의 도구는 단일 테넌트·지정 앱·등록된 `publicClient.redirectUris`를 확인하며, 이 대체 설정을 켜거나 앱 설정을 변경하지 않습니다.

| 위임 권한 | 필요한 경우 |
| --- | --- |
| `User.Read`, `Directory.Read.All`, `Application.ReadWrite.All` | 프로비저닝·디렉터리·앱 구성 |
| `User.ReadWrite.All` | 새 사용자 생성 또는 라이선스 할당용 `usageLocation` 쓰기. UPN/개체 ID가 고정된 기존 AdilE 재사용에는 요청하지 않음 |
| `CopilotCostManagement-Policy.Read.All`, `CopilotCostManagement-UserData.Read.All` | 기존 유효 정책·사용자 과금 조회 (읽기 전용 재사용에도 필요) |
| `CopilotCostManagement-Policy.ReadWrite.All`, `CopilotCostManagement-Assignment.ReadWrite.All` | 정책 생성·그룹 연결 시만 필요 |
| `Group.ReadWrite.All` | 새 조회 사용자 전용 보안 그룹 생성 |
| `DelegatedPermissionGrant.ReadWrite.All` | 마법사가 자동 허용하는 후속 네이티브 동의 기록 |
| `LicenseAssignment.ReadWrite.All` | 이미 구매한 라이선스 SKU 할당을 선택한 경우만 필요 |

초기 앱 동의를 마법사가 몰래 부여하지 않습니다. 입력 저장이나 **API 권한 추가**만으로는 실제 동의가 생기지 않습니다. 실제 적용 도구가 앱 범위·관리자·사용자·과금 정책을 별도로 확인하고, 부족하면 중단합니다.

### 부족한 동의를 스크립트로 준비

이미 격리된 M365 관리자 Azure CLI 세션이 있고, 그 세션의 클라이언트가 별도로 승인된 `DelegatedPermissionGrant.ReadWrite.All` (또는 상위 `Directory.ReadWrite.All`)과 적절한 Entra 디렉터리 역할을 가진 경우 자동화할 수 있습니다. **받는 앱이 자기 권한을 승인하는 방식은 사용하지 않습니다.** 최초 앱 등록/공개 클라이언트 설정, 관리자 역할·PIM 활성화, 최초 신뢰 승인, MFA·Conditional Access는 우회하지 않습니다. 이 기반 권한이 없거나 로그인이 만료되면 새 동의/로그인을 자동 시작하지 않고 중단합니다.

먼저 다음 명령으로 **실제 동의와 부족한 범위만 읽어** 확인합니다. 아직 `.env`에 앱 ID가 없다면 등록한 앱의 `--client-id <UUID>`를 지정할 수 있습니다. 설정이나 동의는 저장하지 않습니다.

```bash
python3 -m wizard.consent --include-native-consent
```

중단된 마법사에서 동의를 준비하고 계속하려면:

```bash
python3 -m wizard.backup --resume --review-consent
```

선택적 기존 라이선스 할당 등 사용할 설정 옵션을 먼저 선택하며, 후속 네이티브 동의는 자동 허용합니다. 저장된 과금 모드와 실제 단계의 요청 범위로 필요한 권한을 계산해 `requiredScopes`, `existingAdministratorScopes`, `existingTenantWideScopes`, **`missingScopes`**, 테넌트·관리자·앱 ID를 표시합니다. 이 프로비저닝 앱의 초기 동의는 별도이므로, 내용을 검토한 뒤 `CONSENT <표시된 provisioningClientId>`를 정확히 입력해야 부족한 동의를 추가합니다. 이후 기존 실패 단계부터 재개하며, 배포 승인(Enter 또는 `DEPLOY`)과 테넌트 UUID 확인은 여전히 별도입니다. 과거 설정 보고서와 실패 단계는 동의 준비 때문에 초기화하지 않습니다. `--review-billing`과 함께 쓰지 마세요. 전체 설정이 이미 완료된 경우에는 별도 명령을 사용합니다.

동의만 적용하고 배포를 재개하지 않을 수도 있습니다.

```bash
python3 -m wizard.consent --apply --confirm-tenant <M365-tenant-UUID> --include-native-consent
```

`--include-native-consent`는 후속 Work IQ 동의를 기록할 권한, `--include-license-assignment`는 선택한 기존 SKU 할당 권한, `--include-group-creation`은 관리형 과금의 새 그룹 생성 권한을 포함합니다. 필요한 옵션만 검토·지정하세요. 기존 유효 정책 재사용은 정책/할당/그룹 쓰기 권한을 새로 요청하지 않습니다. 이 명령은 라이선스를 할당하거나 정책·그룹·후속 앱을 생성하지 않습니다.

추가는 **지정 관리자 한 명에 대한 `Principal` 동의**입니다. 기존 테넌트 전체/다른 사용자 동의는 수정하지 않으며, 관리자 자신의 기존 동의에 범위를 추가할 때도 기존 범위를 유지합니다. 앱의 `requiredResourceAccess`/API 권한 선언 목록도 덮어쓰지 않습니다. 따라서 선언 목록에 표시되는 항목과 실제 동의는 다를 수 있으며, 출력 및 Entra **엔터프라이즈 애플리케이션 → 해당 앱 → 권한**에서 실제 부여 내역을 확인하세요. 기존 권한을 빠뜨린 채 포털의 테넌트 전체 재동의를 누르지 마세요.

승인 직전 동의/앱 상태를 다시 읽고 변경이 있으면 중단하며, 쓰기 후 실제 동의를 재검증합니다. 같은 앱의 동의를 다른 관리자/도구에서 동시에 편집하지 마세요. Graph 범위 업데이트는 기존 범위를 포함한 목록을 쓰는 방식이며 전역 트랜잭션이 아닙니다. 오류/응답 유실 시 쓰기를 즉시 재시도하지 않습니다. 읽기 전용 명령으로 실제 상태를 확인한 뒤 다시 실행하면 이미 충족된 범위는 재부여하지 않습니다. 이 명령은 마법사와 같은 체크아웃 잠금을 사용하며 `.env`·진행 보고서·토큰·비밀을 저장하거나 초기화하지 않습니다.

**관리자로 로그인해도 `AADSTS50058`이 나는 경우:** Azure CLI 로그인 캐시와 프로비저닝 앱 세션은 별개입니다. 암호화 캐시 갱신 후에도 정책상 로그인이 필요하면 대상 테넌트·관리자·클라이언트·동일한 범위를 표시합니다. **위저드는 `[y/N]` 질문과 강제 계정 선택 없이 기존 브라우저 세션 재사용을 한 번 시도합니다.** 필요한 로그인·MFA는 표시된 M365 관리자 (`IQ_WORKIQ_ADMIN_ACCOUNT`, 없으면 `IQ_M365_ADMIN_ACCOUNT`)로 직접 완료하세요. 위저드 밖의 직접 실행은 기존 확인 질문을 유지합니다. 자동 복구 허용은 현재 프로세스에만 적용하고 `.env`나 진행 파일에 저장하지 않습니다. 새 **권한 동의** 화면은 취소하고 Entra 또는 위의 명시적 준비 명령으로 별도 검토하세요. 동의 부족·정책 거부·다른 관리자/테넌트·범위 부족·재로그인 실패는 우회하지 않습니다. `--silent` 캐시 누락은 브라우저 없이 실패하며, 토큰은 평문으로 저장하지 않고 기존 캐시도 삭제하지 않습니다.

캐시에서 재사용한 정상 MSAL 응답에는 `id_token_claims`가 없을 수 있습니다. 이 경우에도 액세스 토큰의 테넌트·Graph 대상·발급 앱·만료·필요 권한과 실제 Graph 관리자 계정을 확인하며, ID 토큰 정보 누락만으로 재로그인을 요구하지 않습니다. ID 토큰 정보가 있다면 그 테넌트도 일치해야 합니다. 이 오류로 중단한 이전 버전은 업데이트 후 캐시를 삭제하지 말고 `python3 -m wizard.backup --resume`으로 재개하세요.

**새 정책의 과금 대상:** M365 테넌트에 속한 활성 Azure 구독, 기존 승인된 리소스 그룹, 과금 지역 키(예: `UnitedStates`, Azure 지역 `eastus`와 다름), 승인된 양의 월간 Copilot Credits 한도가 필요합니다. 리소스 그룹이 없다면 Azure Portal에서 **M365 테넌트와 해당 과금 구독을 선택한 후 리소스 그룹을 생성**하고 재개합니다. 다른 테넌트의 B Search 구독을 자동 대체하지 않습니다. 월 크레딧 한도는 전체 Azure 요금의 상한이 아닙니다.

**기존 유효 정책을 변경 없이 재사용:** 4단계의 `Work IQ billing`에서 **3번**을 선택합니다. 조회 사용자에게 실제 적용되는 Work IQ 허용 결정과 정책을 Graph로 읽고, 정책 ID·이름·적용 범위·월/사용자 한도·서비스·과금 대상을 표시합니다. `All users`, 여러 서비스, `No limit` 정책도 읽기 전용으로 재사용할 수 있지만 표시된 비용·범위를 승인해야 합니다. **방금 조회한 정책 UUID를 `[기본값]`으로 표시하므로 Enter로 승인**하거나 같은 UUID를 직접 입력할 수 있습니다. 특정 UUID를 하드코딩하거나 과거 저장값으로 대체하지 않으며, 다른 UUID·`q` 입력은 중단합니다. 승인 직후 정책이 바뀌면 저장하지 않고 재검토를 요구합니다. 새 구독·리소스 그룹·월 한도·전용 그룹을 입력하거나 생성할 필요가 없습니다.

승인 시 `.env`에 `IQ_WORKIQ_BILLING_MODE=existing-effective`, 정책 ID, 검토 내용의 SHA-256을 저장합니다. 사용자·테넌트도 검토 내용에 포함됩니다. 전체 설정은 과금 단계와 Work IQ 앱 설정 전에 실제 결정을 다시 확인합니다. 정책/과금 대상/범위/한도 등이 달라지면 중단합니다. `python3 -m wizard.backup --resume --review-billing`으로 4단계에서 재검토할 수 있으며, 이전 보고서 파일은 보존하되 새 승인의 완료 근거로 재사용하지 않습니다. 과금 정책·그룹·멤버십·할당·한도·기존 Azure 과금 리소스와 그 공급자는 변경하지 않습니다. 나머지 데모 배포·앱 동의·실제 조회에는 별도 승인과 비용이 필요합니다.

기존 정책의 무제한 설정은 그대로 유지되며, 여러 정책 중 높은 한도가 적용될 수 있습니다. 이 경로는 비용 상한을 새로 보장하지 않습니다. 2번은 기존의 **한도 있는 Work IQ 전용 정책 + 단일 조회 사용자 그룹** 생성/연결 경로용 ID 재사용입니다. ID가 비어 있거나 조회 결과가 HTTP 403인 것은 정책이 없다는 뜻이 아닙니다. 조회 실패·사용 불가·미확정 결정은 신규 생성으로 대체하지 않습니다. 이전 쓰기 예약이 남아 있으면 실제 서비스를 확인하고 조정해야 하며, 예약을 지워 재시도하지 마세요.

**지원 지역·모델:** 기존 검증된 `eastus` 레시피와 정확한 모델/버전/SKU/용량 검사를 유지합니다. 다른 지역·모델로 몰래 대체하거나 할당량을 늘리지 않습니다. 지원되지 않는 지역, 용량 또는 Preview 제한은 관리자/서비스 설정에서 해결한 뒤 재개합니다.

## 파일과 안전한 재개

마법사 구현·설명·테스트와 마법사 고유 런타임 파일은 모두 이 폴더에 모았습니다.

```text
wizard/
  __main__.py          CLI 진입점
  cli.py               기존 도구를 연결하는 대화형 안내
  consent.py           읽기 전용 동의 검토 및 명시적으로 승인된 관리자 한정 추가
  state.py             비공개 진행 저장·동시 실행 잠금
  tests/               서비스 호출 없는 회귀 검사
  README.md
  README.en.md
  .gitignore
  .state/              자동 생성, Git 제외, 디렉터리 0700 / 진행 파일 0600
    progress.json
    wizard.lock
    runtime/           필요한 경우 승인 후 설치한 전용 가상 환경
    setup-.../setup.json
```

기존 도구와의 호환을 위해 공용 설정은 루트 `.env`, 서비스별 기존 구성/게시 기록은 원래 위치를 사용합니다. 실제 검증 근거는 기존 `outputs/verification` 등에 저장됩니다. 인증 캐시는 **저장소 밖**에 두며 같은 관리자·테넌트인 CLI 역할만 새 모드에서 공유하고 다른 사용자·앱 세션은 분리합니다. 토큰·암호·API 키·클라이언트 암호는 진행 파일에 저장하지 않습니다.

`.env`가 이미 있으면 초기화하지 않습니다. 현재 계정과 리소스를 유지하고 재사용을 확인합니다. 완전히 다른 계정으로 새 데모를 만들려면 별도 체크아웃/워크트리를 사용하세요. 셸의 `IQ_*`, `AZURE_CONFIG_DIR` 등 데모 설정 변수가 `.env`를 덮어쓰지 않도록 마법사는 해당 **프로세스 재정의를 거부**합니다. `.env`를 `source`하지 마세요.

마법사 진행은 서비스 상태 증명이 아닙니다. `--resume`은 설정 보고서의 완료 단계를 확인해 실패한 실제 설정 단계부터 재개하고, 매번 적용 승인을 다시 받습니다. 중단 중 `.env`가 달라졌다면 `REVIEW` 확인 후 로그인 단계부터 재검토합니다. 이전 성공 보고서를 새 구성의 성공으로 재사용하지 않습니다.

공급자 등록 직후 `Azure CLI did not return JSON`으로 중단된 이전 버전은 정상적인 빈 등록 응답을 JSON으로 해석한 문제입니다. 수정된 버전은 등록 명령을 출력 없이 실행하고 별도 조회에서 `Registered`가 확인될 때까지 기다립니다. 등록 요청은 이미 접수되었을 수 있으므로 캐시나 진행 파일을 삭제하지 말고 `python3 -m wizard.backup --resume`으로 재개하세요. 등록 완료 항목은 재사용하고 `Registering` 항목은 등록 요청을 반복하지 않고 기다립니다. 조회의 빈 응답·잘못된 JSON이나 실제 명령 실패는 여전히 오류로 중단합니다.

`workiq-auth`에서 정상 Azure CLI 프로필인데도 `Cannot verify the existing Azure CLI profile; sign in separately before running.`으로 멈춘 이전 버전은 `azureProfile.json`의 UTF-8 BOM을 처리하지 못했습니다. 수정된 버전은 BOM 유무에 관계없이 파일을 읽고 기존 테넌트·계정·활성 구독 검사를 유지합니다. 이 인코딩 문제는 재로그인이나 캐시 삭제 없이 `python3 -m wizard.backup --resume`으로 재개할 수 있습니다. 프로필 파일·인증 캐시는 수정하지 않으며, 실제 파일 누락·잘못된 JSON·대상 불일치는 여전히 중단합니다.

`workiq-user`에서 `The live file and local workshop document bodies differ`로 멈춘 이전 버전은 게시한 `csv-reconciled-v1` 교정본을 교정 전 원본과 비교했습니다. 수정된 버전은 게시기와 같은 교정 변환을 적용한 본문으로 다섯 샘플을 검증합니다. 현재 버전의 게시 기록과 문서가 있다면 재게시나 추가 동의 없이 `python3 -m wizard.backup --resume`으로 실패 단계부터 재개하세요. 원본 파일·게시 기록은 수정하지 않습니다. 오래된/버전 없는 기록이나 실제 교정본과 다른 본문은 여전히 공유 전에 차단하므로, 오류가 계속되면 실제 파일과 게시 대상을 확인하고 기록을 지워 재게시하지 마세요.

작업 영역 생성 응답이 끊겼다면 생성 요청을 기록한 채 멈춥니다. 재개 시 같은 테넌트·이름·용량의 작업 영역만 조정 대상으로 표시하며 POST를 자동 반복하지 않습니다. 일치하는 항목이 없으면 Fabric 관리자에게 실제 생성 결과를 확인하세요. 기존 진행 파일을 임의로 지워 재시도하지 마세요.

## 무입력 개발·권한 진단

원래 대화형 진행·설정을 보존하며 `python3 -m wizard … </dev/null`로 별도 검증합니다. 원래 위저드가 입력 대기 중이면 `q`로 먼저 일시정지하세요. `--plan`은 서비스 호출 없이 명령만 출력합니다. 일반 권한 명령은 실제 대상·현재 역할을 읽되 `--apply` 전에는 쓰지 않습니다.

```bash
python3 -m wizard fabric-query-access --onelake-tables </dev/null
python3 -m wizard fabric-query-access --onelake-tables --apply </dev/null
python3 -m wizard fabric-query-access --sql-security-check </dev/null
```

기본 권한 동작은 Viewer-only입니다. `--onelake-tables`는 SQL 원천 Lakehouse 한 곳의 Tables-only 읽기 역할, `--refresh-sql-metadata --apply`는 테이블을 재생성하지 않는 명시적 유지보수입니다. `--sql-security-check`는 실제 두 사용자의 SQL 권한 함수·기존 보안/이력 관리 메타데이터만 확인하며 업무 행·네이티브 질문을 직접 조회하지 않습니다. [권한 범위·운영자 전제조건](../docs/SETUP.md#fabric-query-access)을 확인하세요. 메타데이터 복구나 관리 검사 성공은 네이티브 SQL/전체 데모 완료가 아닙니다.

이 검사는 선택된 14테이블의 SELECT·VIEW DEFINITION·가시 열 수도 비교합니다. `track4-internals`는 게시 Fabric MCP 초기화/도구 목록만 비교하며 도구를 실행하지 않습니다. 별도 `track4-source-trial --model gpt-6.1-sol --agent-version 4 --source-variant sql-only-view-definition --sql-probe order-count --apply </dev/null`은 14테이블의 VIEW DEFINITION 임시 부여 → 실제 사용자 확인 → 원래 네이티브 질문 → 임시 VIEW DEFINITION·5원천 원복 시험입니다. Fabric이 자동 초기화한 SQL 사용자·CONNECT는 원복 후에도 남을 수 있습니다. 기본 실행에는 포함되지 않습니다.

`python3 -m wizard fabric-mcp-permissions </dev/null`은 동일한 게시 Fabric Data Agent에 두 실제 사용자로 고정된 SQL 권한 진단 질문을 직접 보냅니다. 응답은 Fabric 경계 밖으로 전달될 수 있으며 원문 대신 오류 신호와 허용된 일반 단어만 남긴 정제 조각을 기록합니다. 서비스 측 실행 기록이 생길 수 있으며 이 비교는 Foundry·Search 네이티브 경로의 성공을 증명하거나 대체하지 않습니다.

## 개발 검사

```bash
python3 -m unittest discover -s wizard/tests -q
python3 -m tools.run_demo check
```

이 검사는 실제 로그인·등록·동의·과금·프로비저닝을 실행하지 않습니다.
