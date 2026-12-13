# 데모 환경 설정

**한국어** · [English](SETUP.en.md)

설정과 검증 명령의 실행 순서는 [루트 README](../README.md)를 참고하세요. 이 문서는 접근 요구 사항과 문제 해결 방법을 설명합니다. 오프라인 시뮬레이션 모드는 없습니다. 현재 Fabric, Microsoft 365 또는 Foundry 호출로 얻은 결과만 시연합니다.

**대화형 전체 구성:** 저장소 루트에서 `python3 -m wizard.backup`를 실행하면 로그인부터 전체 설정·실제 검증까지 안내합니다. 중단한 단계는 `python3 -m wizard.backup --resume`으로 이어갑니다. 전용 코드·문서·테스트와 수동 승인 절차는 [CLI 마법사](../wizard/README.md)에 모았습니다.

<a name="fabric-query-access"></a>

## 기존 조회 사용자의 Fabric 읽기 권한

Foundry 프로젝트 역할·Search 관리 ID 권한은 Fabric 데이터 접근을 대신하지 않습니다. **워크스페이스 사용자 등록은 유일한 방법은 아니며**, 게시된 Data Agent와 Lakehouse/필요 테이블만 개별 공유할 수도 있습니다. 이 데모는 같은 전용 workspace의 여러 원천을 사용하므로, 사용자 승인 후 기존 조회 사용자에게 **가장 낮은 workspace 역할인 Viewer**를 부여하는 별도 자동화를 제공합니다.

[공식 workspace 역할](https://learn.microsoft.com/fabric/fundamentals/roles-workspaces)에 따르면 Viewer는 Lakehouse/웨어하우스 SQL analytics endpoint의 **ReadData**를 포함하지만 Spark/OneLake **ReadAll**, 항목 수정·삭제, Notebook 실행, 사용자 관리는 허용하지 않습니다. **워크스페이스의 현재·후속 항목 전체 읽기 범위**이므로 항목별 공유보다 넓습니다. RLS/CLS·원천별 정책·별도 Graph/OneLake 권한·라이선스/용량 요건을 우회하지 않습니다. 일부 항목만 허용해야 하는 환경에서는 workspace 등록 대신 [Data Agent 및 원천 개별 공유](https://learn.microsoft.com/fabric/data-science/data-agent-sharing)를 검토하세요. **기본 동작은 Viewer만**이며, 아래 명시적 옵션을 쓰지 않으면 OneLake 역할·SQL 메타데이터를 변경하지 않습니다. SQL GRANT/REVOKE/DENY나 접근 모드는 어느 옵션도 변경하지 않습니다.

전제조건은 저장된 `FABRIC_WORKSPACE_ID`, `IQ_WORKIQ_USER_OID`, `IQ_WORKIQ_ACCOUNT`와 분리된 로그인 캐시가 실제 데모 대상과 일치하는 것입니다. 실행자는 해당 workspace의 **Member 또는 Admin**이며 [역할 추가 API](https://learn.microsoft.com/rest/api/fabric/core/workspaces/add-workspace-role-assignment)가 요구하는 `Workspace.ReadWrite.All` 또는 기존 CLI 레거시 위임 권한이 있어야 합니다. 새 동의·로그인·관리자 역할은 자동 획득하지 않습니다.

```bash
# 저장된 대상/현재 직접 역할만 조회; 쓰기 없음
python3 -m wizard fabric-query-access </dev/null
# 승인한 기존 사용자 한 명에게 Viewer 추가 후 역할 목록 재조회
python3 -m wizard fabric-query-access --apply </dev/null
# 사용자 원천 메타데이터 접근 및 원래 5원천 Q1 재확인
python3 -m wizard track4-internals </dev/null
python3 -m wizard track4 --scenario Q1 </dev/null
```

실제 구현은 `tools/provision_fabric_query_access.py`입니다. 사용자 토큰의 tenant·개체 ID와 저장된 값을 대조하고 정확한 workspace를 확인한 뒤, 페이지 전체에서 직접 역할이 없을 때만 `principal.type=User`, `role=Viewer`를 POST합니다. 기존 Viewer/상위 역할은 보존하고 재실행 시 중복 추가·승격·강등하지 않습니다. 그룹 상속 권한을 제거하거나 유효 권한 전체를 최소화하는 도구는 아닙니다. 변경 응답과 역할 목록 재조회를 확인하며 불확실한 쓰기는 자동 재시도하지 않습니다. 같은 명령을 다시 실행하면 실제 목록부터 확인합니다. 결과는 비공개 `outputs/dev-wizard/<run>/fabric-query-access/access.json`에 저장하며 토큰·다른 사용자 목록을 내보내지 않습니다.

### 선택적 OneLake 테이블 읽기와 SQL 관리 진단

Viewer여도 OneLake 테이블 목록이 0개이거나 주문 Delta 메타데이터가 403이면 **별도로 승인한 읽기 범위**를 계획·적용합니다. `--onelake-tables`는 기존 SQL Data Agent가 사용하는 Lakehouse **한 곳의 전체 `Tables` 경로(현재·후속 테이블)**에만 `Read`를 부여합니다. `Files`, 항목 `ReadAll`, Write, Contributor/Admin은 추가하지 않습니다. `IQDemoQueryTablesReader`에 저장된 조회 사용자 한 명만 넣으며 기존 `DefaultReader`와 다른 역할은 보존합니다.

```bash
# 읽기 역할 계획, 이어서 승인된 역할 적용
python3 -m wizard fabric-query-access --onelake-tables </dev/null
python3 -m wizard fabric-query-access --onelake-tables --apply </dev/null
# 선택적 유지보수 계획/적용: 기존 SQL endpoint의 workshop 14테이블만
python3 -m wizard fabric-query-access --refresh-sql-metadata </dev/null
python3 -m wizard fabric-query-access --refresh-sql-metadata --apply </dev/null
# 읽기 전용 관리 진단: --apply 불필요, 네이티브 질문의 대체 경로가 아님
python3 -m wizard fabric-query-access --sql-security-check </dev/null
```

테이블 역할은 [단일 역할 생성 API](https://learn.microsoft.com/rest/api/fabric/core/onelake-data-access-security/create-or-update-single-data-access-role)의 `preview=true`, 충돌 시 `Abort`, 제공된 ETag를 사용합니다. 역할 전체를 교체하지 않으며 동명 역할의 범위/구성원이 다르면 중단합니다. 정확한 역할과 기존 역할 보존을 재조회하고 재실행은 쓰기 없이 재사용합니다. 적용된 읽기 역할은 시험 후 자동 삭제하지 않습니다. 실행자에게 해당 OneLake 보안 역할 관리 권한이 있어야 합니다.

`--refresh-sql-metadata`는 [SQL endpoint metadata refresh](https://learn.microsoft.com/rest/api/fabric/sqlendpoint/items/refresh-sql-endpoint-metadata)를 `recreateTables=false`로 실행합니다. 기존에 연결된 endpoint만 검증하고 14개 테이블 각각의 성공과 장기 실행 작업을 확인합니다. 실행자는 해당 API의 Contributor 이상 항목 권한과 `Item.ReadWrite.All` 또는 기존 레거시 위임 권한이 필요합니다. **조회 사용자에게 이 관리 권한을 부여하는 옵션이 아닙니다.** 매번 명시적으로 선택해야 하며 보안 역할 동기화 완료나 네이티브 SQL 복구의 증명도 아닙니다.

`--sql-security-check`는 기존 SQL 드라이버와 각 실제 호출자의 분리된 SQL 토큰으로 `SUSER_SNAME`, `DB_NAME`, 주문·결제 `HAS_PERMS_BY_NAME`, `IS_ROLEMEMBER`를 확인합니다. 선택된 workshop 14테이블 각각의 SELECT·VIEW DEFINITION·카탈로그 가시 열 수도 비교합니다. 운영자는 두 테이블의 활성 SQL 보안 predicate/명시적 SELECT DENY 개수, 조회 사용자 OID에 대응하는 명시적 SQL principal 존재 여부와 기존 Query Insights 최근 90분·두 호출자·최대 100행 실행 **메타데이터**도 읽습니다. [실행 이력](https://learn.microsoft.com/sql/relational-databases/system-views/queryinsights-exec-requests-history-transact-sql?view=fabric)은 Contributor 이상이 필요하고 지연될 수 있습니다. SQL 원문·사용자명·업무 행은 내보내지 않으며 SQL 정책을 변경하지 않습니다. 이는 **관리용 권한 검사만의 직접 SQL**이고 업무 SQL 조회·네이티브 OBO 검증·누락 답변 보충이 아닙니다. 수집 실패는 명시적으로 미완료입니다.

`track4-internals`에는 두 실제 사용자의 [게시된 Fabric MCP](https://learn.microsoft.com/fabric/data-science/data-agent-mcp-server) `initialize` → `notifications/initialized` → `tools/list` 비교가 포함됩니다. 업무 도구를 호출하지 않고 도구 수·메타데이터 해시만 기록하며 사용자/원천의 상세 설명과 세션 토큰은 저장하지 않습니다. 게시 런타임 진입 성공을 Search OBO나 SQL 실행 성공으로 간주하지 않습니다.

별도 `track4-source-trial --source-variant sql-only-view-definition --apply`는 [SQL 객체 권한](https://learn.microsoft.com/fabric/data-warehouse/sql-granular-permissions)의 **명시적 임시 변경 시험**입니다. 기존 14개 테이블·저장된 사용자 한 명에게만 VIEW DEFINITION을 부여하고, 실제 사용자의 권한 함수로 적용을 확인한 뒤 원래 네이티브 질문을 실행합니다. 성공/실패 후 해당 임시 권한과 KB 5원천을 원복·재조회합니다. 기존 명시적 권한/동명이인 충돌은 덮어쓰지 않습니다. SQL 관리자 권한이 필요하지만 조회 사용자에게 Write/역할을 추가하지 않습니다. **Fabric이 GRANT 시 자동 초기화한 SQL 사용자·CONNECT는 VIEW DEFINITION 원복 후에도 남을 수 있습니다.** `--sql-security-check`의 principal/명시적 권한·CONNECT·역할 개수로 잔존 상태를 확인합니다. 기본 실행·권한 진단은 이 시험을 자동 실행하지 않습니다.

원래 대화형 위저드·전체 설정의 역할 부여 범위는 변경하지 않았으므로 **workspace·원천 준비 후, Track 4 검증 전에 이 명시적 단계를 실행**하세요. `wizard.dev`가 기존 위저드와 잠금을 공유하므로 입력 대기 중이면 `q`로 먼저 일시정지합니다. `.env`·기존 진행 기록·모델·KB·용량·과금은 변경하지 않습니다.

**검증 기준:** 역할 등록/메타데이터 조회 성공은 SQL 성공이 아닙니다. `track4-internals`는 진단 전용이라 수집 성공에도 종료 `1`일 수 있습니다. 원래 조회 사용자의 실제 MCP 결과에 SQL 표가 있어야 원천 복구로 판단하며, 전체 완료에는 내부 근거·지표 검증도 필요합니다. 권한 전파가 지연될 수 있으나 오류를 임의로 전파 지연으로 단정하거나 권한을 Contributor로 올리지 않습니다. 실제 적용과 남은 오류는 [최신 검증 현황](VALIDATION.md)에 기록합니다.

<a name="scripted-new-account-setup"></a>

## 새 계정의 스크립트 기반 설정

새 worktree에서 시작하고 Azure CLI를 설치합니다. 모든 명령은 저장소 루트의 대화형 터미널에서 실행하세요. 암호·토큰을 파일이나 채팅에 직접 입력하지 않습니다.

### 1. 실제 로그인으로 개인 설정 자동 저장

**새 단일 테넌트 환경의 권장 경로:** 관리자(Azure·Fabric·M365 게시/관리)와 기존 비관리자 조회 사용자로 초기에 로그인합니다. 아래 UPN은 실제 같은 테넌트의 계정으로 바꾸세요. 현재 데모의 조회 사용자는 `AdilE@M365CPI94840726.onmicrosoft.com`이며 다른 검증 계정을 만들지 않습니다.

```bash
python3 -m tools.demo_environment init --login --single-tenant --name iq-demo \
  --admin-upn "admin@<tenant>.onmicrosoft.com" \
  --query-upn "AdilE@<tenant>.onmicrosoft.com"
python3 -m tools.run_demo login all
python3 -m wizard.backup
```

관리자용 CLI 캐시는 **같은 테넌트·같은 계정**인 역할에서만 공유하고 조회 사용자 캐시는 분리합니다. 단일 테넌트 위저드는 초기 로그인에서 `login all`을 자동 실행해 유효한 CLI 세션을 재사용하고, 준비된 관리자·Track 2 게시자/조회·네이티브 Work IQ 앱을 **실제 작업에 필요한 기존 승인 범위**로 인증합니다. 미등록 앱과 명시적인 동의 부족은 초기 결과에 `deferred`로 표시하며 인증 완료로 간주하지 않습니다. 새 앱은 승인된 등록·동의 직후 별도 세션 단계에서 준비합니다. 게시자 세션은 Fabric 생성 전, 네이티브 Work IQ 세션은 앱·페더레이션 준비 후, Track 2 조회 세션은 사용자 동의·샘플 공유 준비 후에 확인합니다. 이 후속 단계는 인증 실패 시 중단하고 해당 단계부터 재개합니다.

앱·사용자·테넌트별 MSAL 세션은 `IQ_MSAL_CACHE_DIR`의 **OS 암호화 저장소(macOS Keychain/Linux secret service)**에 보관하고 이후 silent refresh를 먼저 사용합니다. 캐시가 준비되면 M365의 비대화형 호출도 재사용하며, `python3 -m tools.run_demo login apps --silent`는 브라우저·새 동의·클라우드 변경 없이 앱 세션만 확인합니다. `--app publisher`처럼 확인할 앱을 선택할 수도 있습니다. 캐시 누락·정책 요구는 명시적으로 실패하며 위저드의 자동 로그인 플래그가 있어도 `--silent`에서 브라우저를 열지 않습니다. 암호화 저장소가 없거나 잠겨 있으면 평문으로 대체하지 않고 중단합니다. 관리자와 AdilE, 서로 다른 앱의 refresh token을 공유하지 않습니다.

CLI 로그인 한 번이 모든 앱의 최초 인증·동의를 대신하지 않습니다. 앱별 최초 인증, MFA, Conditional Access, 동의 변경·만료·철회에는 재로그인이 필요할 수 있습니다. 영구 로그인은 보장하지 않으며 토큰을 `.env`·일반 JSON·보고서에 저장하지 않습니다.

단일 테넌트 초기화는 Azure F2 대상과 새 공유 작업 영역 이름을 저장하며 기존 작업 영역 UUID 없이 전체 설정을 계획할 수 있습니다. 초기 적용 순서는 **공급자 → 기존 인증 재사용 → M365 앱·게시자 동의·세션 → `fabric-capacity` → Fabric 항목**입니다. Fabric은 `Microsoft.Fabric/capacities` **F2**, Search는 `Microsoft.Search/searchServices` **Basic**입니다. **Search F2는 없습니다.** F2와 Search는 유휴 상태에도 과금될 수 있으며 최종 대상·비용 승인을 받아야 생성합니다. F2 지역 SKU 제공 여부와 실제 CU 쿼터·Preview 사용 자격은 다릅니다. 용량의 크기 변경·자동 재개·Trial 대체·기존 작업 영역 이동은 하지 않습니다.

기존 전체 데모 앱에서 `Chat.Read`만 빠져 `m365-app`이 실패했다면 `python3 -m wizard.backup --resume`을 사용하세요. 승인된 전체 설정은 기존 ID·리디렉션·다른 권한을 검증하고 누락된 선언만 추가하며, 실제 게시자 동의는 다음 `m365-consent` 단계에서 별도로 처리합니다. 게시자 동의도 `Chat.Read`만 부족한 정확한 이전 구성에 한해 같은 `Principal` 동의 ID를 확장합니다. 다른 동의·설정은 보존하고 다른 권한 차이나 감지된 동시 변경은 중단합니다. 앱 재생성·설정 삭제·캐시 초기화는 필요하지 않습니다.

위저드의 Fabric 단계에서 관리자 테넌트의 실제 활성 구독을 **이름·UUID**로 선택하고, 전용 RG·새 F2 용량 이름·Fabric 지역·새 작업 영역 이름을 입력합니다. 최종 승인 후 RG와 F2를 자동 생성하고 준비 상태를 확인한 뒤 새 작업 영역을 연결하므로 포털에서 미리 생성할 필요가 없습니다. Fabric 구독/지역은 모델·Search와 별도로 선택할 수 있지만 테넌트는 같아야 합니다. 기존 모델/Search 및 M365 과금 바인딩은 유지하며, 생성된 ID나 미확정 작업이 있으면 같은 대상을 조정합니다. 기존 공유 용량을 덮어쓰지 않도록 별도 이름을 사용하세요.

**기존 A/B 환경 전환:** `.env`를 삭제하거나 초기화하지 말고 먼저 아래 읽기 전용 계획을 확인하세요.

```bash
python3 -m tools.single_tenant --subscription "<기존 A의 승인된 구독 UUID>" \
  --admin-upn "admin@<tenant>.onmicrosoft.com" \
  --query-upn "AdilE@<tenant>.onmicrosoft.com"
```

동일 명령에 `--apply --confirm-tenant "<M365 테넌트 UUID>"`를 추가하면 관리자 신원을 확인하고 저장소 밖 `0600` 스냅샷을 만든 뒤 **로컬 바인딩만** 전환합니다. 실제 리소스 생성 명령이 아닙니다. 기존 M365 게시 구성·앱 ID·과금 정책·원본 게시 영수증·위저드 진행 파일·B 리소스·이전 캐시는 유지합니다. B Fabric 항목·Search·선택된 페더레이션 ID만 비우고 A의 새 이름을 설정합니다. 새 Search 페더레이션은 다른 이름으로 **추가**하므로 B의 기존 자격 증명을 덮어쓰지 않습니다. 미확정 과금/작업 영역 쓰기, 프로세스 설정 덮어쓰기나 동시 변경이 있으면 전환을 중단합니다. 스냅샷은 조정용이며 자동 복원·클라우드 롤백은 하지 않습니다.

전환 후 `login all`과 `python3 -m wizard.backup --resume`을 실행하고 `REVIEW`로 새 구성을 재검토하세요. 위저드 로그인 단계에서도 동일 관리자의 기존 구성에 대해 변경 계획과 `MIGRATE <tenant-UUID>` 승인을 거쳐 이 백업·전환을 실행할 수 있습니다. 새 초기화·전환은 기존 Work/Fabric/Web KB를 준비하고 `track4-agent`에서 SQL·Graph Data Agent가 포함된 새 5원천 KB와 원격 에이전트를 연결합니다. 이전 기록·로그인·로컬 검사는 새 스택의 배포나 검색 성공이 아닙니다.

### 기존 분리 프로필 초기화 경로

명시적으로 기존 다중 프로필 흐름을 유지할 때만 아래 명령을 사용합니다. **JSON 파일을 미리 만들 필요가 없습니다.** Azure → M365 게시자 → M365 관리자 → **Track 4 Work IQ 조회 사용자** 순서입니다.

```bash
python3 -m tools.demo_environment init --login --name iq-demo
```

브라우저에서 각 용도로 사용할 새 계정을 선택하세요. **단일 테넌트 구성에서는 Azure/Fabric과 M365에 같은 테넌트를 선택합니다.** Azure 운영자·게시자·관리자는 필요한 권한과 라이선스가 있으면 같은 계정이어도 됩니다. Azure의 활성 구독이나 M365 테넌트가 여러 개면 표시된 번호로 승인 대상을 선택합니다. 관리자와 조회 사용자는 게시자와 같은 M365 테넌트로 로그인하며 네 프로필의 캐시는 항상 분리합니다. 기존 다중 테넌트 구성도 지원합니다.

이전 `The M365 tenant must differ from the Azure/Fabric tenant` 오류가 발생했다면 아래 명령을 다시 실행하세요. 실패한 시도는 설정을 저장하지 않았으며, 새 캐시는 자동 생성됩니다. `IQ_AZURE_TENANT_ID`와 `IQ_M365_TENANT_ID`는 자동으로 같은 값이 저장될 수 있습니다.

조회 사용자는 **이미 존재하며 로그인 가능한 비관리자 계정**을 준비하세요. 게시자·관리자와 같은 M365 테넌트여야 하지만 다른 사용자여야 합니다. UPN뿐 아니라 토큰의 개체 ID도 비교해 관리자·게시자 계정의 별칭을 조회 사용자로 저장하지 않습니다.

스크립트는 현재 CLI 프로필과 실제 발급 토큰의 사용자·테넌트를 대조합니다. 네 로그인이 끝나면 UPN·테넌트·선택한 Azure 구독과 조회 사용자 개체 ID를 보여 줍니다. 확인 질문에 `y`를 입력하면 Git에서 제외되는 `.env`와 `track2/provision-config.local.json`을 권한 `0600`으로 자동 저장합니다. `IQ_WORKIQ_ACCOUNT`, `IQ_WORKIQ_USER_OID`도 채워지므로 수동 입력이나 일반 로그인 세 개의 반복 실행은 필요 없습니다.

인증 캐시는 기본 `~/.azure`를 재사용하지 않고 `~/.cache/microsoft-iq-demo/iq-demo-<임의값>/`의 새 전용 경로 아래 네 프로필로 분리합니다. 조회 캐시는 `IQ_WORKIQ_QUERY_AZURE_CONFIG_DIR`이며 관리자용 `IQ_WORKIQ_AZURE_CONFIG_DIR`과 다릅니다. 경로를 직접 지정하려면 아직 존재하지 않는 외부 경로를 `--cache-root`로 전달하세요. 비밀번호·토큰은 설정 파일에 쓰지 않고 Azure CLI의 인증 캐시에만 관리됩니다. 이 단계는 리소스 생성, 권한 동의, 과금 활성화를 하지 않으며 비관리자 여부·라이선스도 증명하지 않습니다. 이후 설정에서 디렉터리 역할을 별도로 확인합니다.

**이 로그인은 조회 사용자 신원 확인입니다.** 네이티브 Work IQ는 나중에 앱·동의·과금 설정을 마친 뒤 전용 앱 대상의 토큰을 별도 브라우저 인증으로 발급합니다. Azure CLI 조회 캐시를 그 토큰으로 대체하거나 전용 앱 로그인이 완료됐다고 표시하지 않습니다. 조회 사용자가 아직 없다면 관리자에게 먼저 계정을 준비받거나, 고급 JSON 초기화 경로에서 `workiq-user`로 생성한 뒤 진행하세요.

취소·로그인 실패 시 설정 파일을 저장하지 않습니다. 오류에 표시된 전용 캐시는 삭제하거나 다른 계정 캐시로 바꾸지 않고 보존합니다. `--cache-root` 없이 같은 명령을 다시 실행하면 새 경로에서 다시 로그인합니다. 이미 `.env`나 로컬 상태가 있으면 덮어쓰지 않으므로 먼저 백업하고 새 worktree를 사용하세요. 기존 데모 프로세스 환경 변수도 해제해야 합니다.

이전 `/private/path/new-account.json` 예시의 파일 없음 오류는 `--login` 경로에는 해당하지 않습니다. 미리 만든 JSON 파일은 이 명령에서 읽지 않습니다.

<a name="separate-fabric-login"></a>

### Fabric만 다른 계정으로 로그인

이 절과 다음 B 분리 절은 `IQ_DEPLOYMENT_MODE`가 비어 있는 기존 구성 전용입니다. `single-tenant`에서는 다른 계정·테넌트로 바꾸지 않고 위 전환/초기화 경로를 사용합니다.

기존 `.env`가 있으면 초기화를 다시 하지 않고 다음 명령을 실행합니다. Azure 구독·계정과 M365 게시자·관리자·조회 사용자 설정은 유지합니다.

```bash
python3 -m tools.demo_environment login-fabric
```

새 전용 캐시에서 브라우저로 로그인하고 실제 Fabric API 접근을 확인합니다. 접근 가능한 **용량 연결 공유 작업 영역**을 표시하고 저장 여부를 확인한 뒤 `IQ_FABRIC_TENANT_ID`, `IQ_FABRIC_ACCOUNT`, `IQ_FABRIC_AZURE_CONFIG_DIR`과 선택한 `FABRIC_WORKSPACE_ID`만 저장합니다. 적합한 작업 영역이 없으면 계정만 저장할 수 있으며, **My workspace는 자동 선택하지 않습니다.** 작업 영역·용량 생성이나 구매는 하지 않습니다. 기존 작업 영역·항목 ID가 새 계정과 맞지 않으면 덮어쓰지 않고 중단합니다.

세 `IQ_FABRIC_*` 값은 모두 함께 설정하며, 모두 비어 있으면 기존 Azure 인증을 그대로 사용합니다. Fabric REST·OneLake·SQL·GraphModel은 전용 Fabric 캐시를 사용합니다. 아래 Search 분리를 선택하지 않으면 Foundry·Azure 관리는 기존 Azure 캐시를 사용합니다. 이미 저장한 Fabric 계정으로 다시 로그인할 때는 `python3 -m tools.run_demo login fabric`을 실행하세요.

저장한 **B 계정을 다른 계정으로 교체**하려면 아직 Fabric·Search 리소스 ID가 없는 상태에서 다음 명령을 사용합니다.

```bash
python3 -m tools.demo_environment login-fabric --replace
```

새 전용 캐시에서 다른 계정으로 로그인하고 Fabric 접근을 확인합니다. A/B 분리 모드에서는 새 B 테넌트의 실제 활성 Azure 구독도 ARM에서 조회해 선택하며, 없으면 Search 구독을 비워 두고 배포 차단을 표시합니다. 표시한 B 계정·구독을 확인하고 저장 질문에 `y`를 입력해야 교체합니다. A·M365 설정과 이전 B 캐시는 유지합니다. 취소·인증 실패·동시 설정 변경 시 기존 설정은 그대로 두며, 이미 저장된 작업 영역·항목·Search ID가 있으면 자원 이동으로 간주해 자동 교체하지 않습니다.

**테넌트 제한:** 다른 Fabric 테넌트로 Track 1을 구성할 수 있지만, Track 4의 네이티브 Ontology는 Fabric과 Search가 같은 테넌트여야 합니다. 전체 설정은 이 조건이 맞지 않으면 리소스 쓰기 전에 중단합니다. 같은 테넌트에서 사용자만 다르면 Fabric 사용자가 Search 정의 읽기·검색 권한도 가져야 합니다. Azure 구독·Search 이동이나 역할 추가는 자동으로 하지 않습니다.

<a name="split-search-tenant"></a>

### Fabric·Search·계획 모델만 B 테넌트에 배치

**현재 Work IQ 제한(2026-12-04):** 이 분리는 Fabric SQL·GQL·네이티브 Ontology에 사용할 수 있지만, A의 단일 테넌트 Work IQ 앱과 B Search 시스템 관리 ID를 직접 연결한 경로는 실제 토큰 교환에서 `AADSTS700236`으로 실패했습니다. `workiq-auth` 계획·감사는 이를 차단하고 적용도 Graph 쓰기 전에 중단합니다. B를 보존하면서 A에 Work IQ용 Search를 별도로 두려면 추가 비용 승인과 엔드포인트·인증·프로비저닝 경로 분리 구현이 필요하며 아직 적용되지 않았습니다. 아래 설정만으로 다섯 원천 완료를 기대하지 마세요. [현재 진단](VALIDATION.md)을 참고하세요.

**A에는 Track 3 웹 모델·Track 4 최종 답변 모델·M365를 유지하고, B에는 Fabric·Azure AI Search·Search 계획 모델을 둡니다.** 먼저 위 Fabric 전용 로그인을 완료하고, `.env`에 다음 설정을 추가합니다. 기존 `AZURE_*`, `IQ_TRACK3_*`, M365 계정과 캐시는 바꾸지 않습니다.

```dotenv
IQ_SEARCH_USE_FABRIC_IDENTITY=true
IQ_SEARCH_SUBSCRIPTION=<B의 실제 활성 Azure 구독 UUID>
IQ_KB_MODEL_RESOURCE_GROUP=rg-iq-demo-planner
IQ_KB_MODEL_ACCOUNT=<B 계획 모델용 고유 Foundry 계정 이름>
IQ_KB_MODEL_DEPLOYMENT=gpt-5.6-sol
```

`IQ_KB_MODEL_SUBSCRIPTION`은 비우면 Search 구독을 사용합니다. 분리 모드에서 Search 구독·계획 모델 그룹·계정은 A의 값으로 대체하지 않습니다. B Fabric 계정이 **B 소유의 실제 활성 구독**에 배포·역할 할당 권한을 가져야 합니다. `az login --allow-no-subscriptions`의 `N/A(tenant level account)`는 구독이 아니며, Fabric Trial이 Azure 구독을 제공하지도 않습니다. A 구독의 디렉터리를 자동 이전하거나 새 구독을 구매하지 않습니다.

전체 설정은 분리 모드에서만 `search-model`을 Search 앞에 추가합니다. `eastus`에서 기존 레시피의 고정 모델·버전·용량을 확인하며, 쿼터가 없으면 다른 모델로 바꾸지 않고 중단합니다. 별도 단계의 계획과 적용은 다음과 같습니다.

```bash
python3 -m tools.run_demo setup search-model
python3 -m tools.run_demo setup search-model --apply --confirm-tenant "<B tenant UUID>"
```

전체 `tools.setup_demo --apply`에는 기존 A/M365 확인 옵션과 함께 **`--confirm-search-tenant "<B tenant UUID>"`**가 필요합니다. `search-model`, `search`, `knowledge`의 단계별 `--confirm-tenant`도 B입니다. Search와 계획 모델의 ARM·역할·검색 호출은 B 캐시를 사용하고, 웹·최종 답변은 A 캐시를 유지합니다. Work IQ 앱·조회 사용자·과금이 M365 A에 있을 때 B 발급자 페더레이션을 추가하는 것만으로는 동작하지 않으므로 위 제한을 먼저 해결해야 합니다. B 공유 작업 영역과 지원 용량도 별도로 필요하며 My workspace를 자동 선택하지 않습니다.

### 2. 로그인으로 확인할 수 없는 배포 입력

```bash
nano .env
```

자동 저장한 계정 값은 유지하고, 아래 값은 승인된 대상으로 채웁니다. 기본 리전은 `eastus`이며 다른 리전은 기능 검증이 필요합니다.

| 설정 | 별도 확인 사항 |
| --- | --- |
| `FABRIC_WORKSPACE_ID` | 승인된 용량에 연결된 실제 Fabric 작업 영역 UUID. 로그인만으로 배포 작업 영역을 임의 선택하지 않음 |
| `IQ_WORKIQ_PROVISIONING_CLIENT_ID` | M365 관리자에게 필요한 위임 권한이 사전 동의된 프로비저닝 앱의 클라이언트 UUID |
| `IQ_WORKIQ_ACCOUNT`, `IQ_WORKIQ_USER_OID` | `--login`에서 자동 저장됨. 고급 JSON 경로에서만 별도로 지정. 새 계정 생성은 검증된 초기 도메인의 `demo@...onmicrosoft.com`만 허용하며 다른 기존 사용자는 개체 ID도 고정해야 함 |

기존 승인된 JSON으로 비대화형 초기화만 하려면 `init --settings <실제로-존재하는-JSON-절대경로> --name iq-demo`를 사용할 수 있습니다. 이 대체 모드는 로그인하지 않으므로 이후 `tools.run_demo login azure`, `login m365-publisher`, `login m365-admin`을 각각 실행합니다. `--settings`와 `--login`은 함께 사용할 수 없습니다.

<a name="demo-prerequisites"></a>

### 3. 공급자·Work IQ 선행 설정

**Azure 공급자는 구독별로 등록해야 합니다.** 다음 조회는 리소스를 만들거나 설정을 바꾸지 않습니다. A의 모델 구독, 선택한 Search·계획 모델 구독, 설정된 M365 과금 구독을 각 전용 로그인 캐시로 검사합니다.

```bash
python3 -m tools.setup_demo --azure-prereqs
```

대상을 검토한 뒤에만 등록합니다. 확인 UUID는 현재 설정 계획의 `context` 값입니다. A/B 분리 모드에서는 `--confirm-search-tenant`에 **B**를 지정하고, M365 과금 구독이 설정되었다면 `--confirm-m365-tenant`도 필요합니다.

```bash
python3 -m tools.setup_demo --azure-prereqs --apply --register-providers \
  --confirm-azure-tenant "<A tenant UUID>" \
  --confirm-search-tenant "<B Fabric/Search tenant UUID>" \
  --confirm-m365-tenant "<M365 tenant UUID>"
```

필요한 공급자만 등록합니다: 모델 구독의 `Microsoft.CognitiveServices`·`Microsoft.Quota`, Search 구독의 `Microsoft.Search`, 지정된 과금 구독의 `Microsoft.PowerPlatform`입니다. 기존 Fabric 용량을 사용하는 이 단계는 ARM Fabric 용량을 새로 만들지 않으므로 `Microsoft.Fabric`을 임의 등록하지 않습니다. 구독의 Owner/Contributor 또는 해당 `register/action` 권한이 필요합니다. 이미 등록된 공급자는 재사용하고 진행 중인 등록은 다시 제출하지 않으며, 대기 시간 초과·권한 오류는 중단 후 재실행할 수 있습니다.

**등록은 모델 할당량 확보나 배포 완료가 아닙니다.** 각 모델 단계는 고정된 모델·버전·SKU·리전·요청 용량을 생성 전에 검사합니다. 등록 후에도 할당량이 없으면 [Azure My quotas](https://portal.azure.com/#blade/Microsoft_Azure_Capacity/QuotaMenuBlade/myQuotas)에서 정확한 구독·`eastus`·모델/SKU의 증액을 요청해야 합니다. `az quota`가 해당 공급자를 지원하지 않는 경우 Cognitive Services 모델/사용량 API 결과와 공식 한도를 확인하며, 빈 결과나 “No Limit”을 무제한으로 취급하지 않습니다. 자동으로 모델이나 리전을 바꾸지 않습니다.

**Work IQ의 자동화 범위:** 지원되는 동일 테넌트 Search/Work IQ 앱과 승인된 입력이 준비되면 기존 실행기가 단일 조회 사용자 그룹·한도 있는 Work IQ 전용 정책 생성/연결 또는 승인된 기존 유효 정책의 읽기 전용 재검증 → 유효 과금 확인 → Work IQ 활성화 → API·클라이언트 앱·Search 관리 ID 페더레이션 → 명시적으로 허용한 동의를 처리합니다. A 앱/B 관리 ID 조합은 차단합니다. 월 크레딧 한도와 과금 대상은 임의로 정할 수 없습니다.

처음 한 번은 M365 관리자가 다음과 같이 **프로비저닝용 앱**을 준비합니다. 이는 이후 스크립트가 만드는 Work IQ API/조회 클라이언트와 별개입니다.

1. [Microsoft Entra 관리 센터](https://entra.microsoft.com/)의 **앱 등록 → 새 등록**에서 데모 전용 단일 테넌트 앱을 만듭니다.
2. **인증 → 플랫폼 추가 → 모바일 및 데스크톱 애플리케이션**에서 `http://localhost` 리디렉션을 등록합니다. 공용 클라이언트로 사용하며 클라이언트 암호는 만들지 않습니다.
3. **API 권한 → Microsoft Graph → 위임된 권한**에 아래 작업별 권한을 추가하고, 권한 있는 관리자가 검토 후 **관리자 동의 부여**를 실행합니다. 기본 Azure CLI 앱이나 운영 앱에 일괄 추가하지 않습니다.
4. **개요 → 애플리케이션(클라이언트) ID**를 복사합니다. 이 UUID가 `IQ_WORKIQ_PROVISIONING_CLIENT_ID`입니다.

관리자 CLI 로그인 후에도 프로비저닝 앱에서 `AADSTS50058`이 발생하면 [마법사의 관리자 SSO 복구 안내](../wizard/README.md)를 따르세요. 대화형 위저드는 확인 질문 없이 동일한 대상·범위로 기존 브라우저 세션 재사용을 한 번 시도하며 **계정 선택을 강제하지 않습니다.** 정책상 로그인·MFA가 필요하면 직접 완료해야 합니다. 도구를 직접 실행할 때는 기존 터미널 확인을 유지합니다. 동의 부족·거부된 정책·알 수 없는 오류는 로그인 재시도로 우회하지 않습니다.

| 작업 | 프로비저닝 앱에 사전 동의할 Graph 위임 권한 |
| --- | --- |
| 앱 구성·디렉터리/사용자 확인 | `User.Read`, `Directory.Read.All`, `Application.ReadWrite.All` |
| 기존 유효 정책·사용자 과금 조회 | `CopilotCostManagement-Policy.Read.All`, `CopilotCostManagement-UserData.Read.All` |
| 정책 생성·그룹 연결 시만 | `CopilotCostManagement-Policy.ReadWrite.All`, `CopilotCostManagement-Assignment.ReadWrite.All` |
| 새 단일 사용자 그룹 생성 시만 | `Group.ReadWrite.All` |
| `--grant-workiq-consent` 사용 시만 | `DelegatedPermissionGrant.ReadWrite.All` |

**새 정책을 구성할 때만** 승인된 M365 테넌트의 Azure 구독·리소스 그룹, 지원되는 과금 지역 키와 양의 월 Copilot Credits 한도를 준비한 뒤 실행합니다.

전체 위저드는 새 관리형 과금 입력에서 없는 RG를 읽기 전용으로 확인하고 최종 배포 승인 후 `eastus`에 생성할 수 있습니다. 별도 `tools.provision_workiq_billing --configure` 입력 도구는 기존 RG를 요구하며, 직접 적용은 명시적 `--create-resource-group`으로 없는 RG 생성을 승인할 수 있습니다. 기존 유효 정책 재사용에서는 생성하지 않습니다. B Search 구독이나 임의의 과금 대상으로 대체하지 않습니다.

```bash
python3 -m tools.provision_workiq_billing --configure
```

마법사는 앱 ID, **M365 테넌트 소유** 과금 구독·기존 리소스 그룹, 과금 지역 키(예: `UnitedStates`이며 `eastus` 아님), 승인된 월 크레딧, 기존 그룹 ID 또는 새 그룹 이름을 묻습니다. M365 관리자 캐시에서 구독·리소스 그룹을 읽어 검증하고 확인 후 비밀이 아닌 값만 `.env`에 저장합니다. 새 그룹 이름은 이후 실행할 명령에 표시하므로 그 명령을 보존하세요. 마법사 자체는 활성화·동의·과금 쓰기를 하지 않으며, 기존 정책/미확인 생성 기록이 있으면 덮어쓰지 않습니다. 프로비저닝 앱의 실제 동의·서비스 자격은 적용 단계에서 별도로 확인합니다.

기존의 한도 있는 전용 그룹/정책 ID는 `python3 -m tools.provision_workiq_billing --discover-ids`로 확인·저장합니다. **전체 사용자·무제한 등 현재 유효 정책을 변경 없이 재사용하려면 `python3 -m wizard.backup`의 4단계에서 3번**을 선택하세요. 실제 조회 사용자의 허용 결정·정책·과금 대상·범위·한도를 읽어 검토하고, 방금 조회한 정책 UUID의 표시된 기본값을 Enter로 승인하거나 같은 UUID를 직접 입력합니다. 다른 UUID나 취소는 중단하고, 승인 직후 정책이 달라져도 저장하지 않습니다. 정책 ID와 검토 해시를 저장하며, 설정 실행 시 재검증만 합니다. 과금 그룹/정책/할당/한도/기존 Azure 과금 리소스는 생성·변경하지 않습니다. 이 모드에는 새 과금 좌표·전용 그룹이나 `--create-billing-group`이 필요하지 않으며 해당 옵션을 함께 쓰면 거부됩니다. 승인이 저장되면 `python3 -m tools.provision_workiq_billing`로 읽기 전용 재검증할 수 있습니다.

403은 정책이 없다는 뜻이 아니라 조회 권한 부족입니다. 미확정 쓰기·사용 불가·불완전한 결정·승인 후 변경은 중단하며 생성으로 우회하지 않습니다. 무제한·여러 정책의 높은 한도는 그대로 적용될 수 있으며 새 비용 상한을 보장하지 않습니다. 정책/월 한도·라이선스·잔액·조직 정책 승인과 최초 Work IQ 활성화의 Global Administrator 작업은 관리자가 승인해야 하며 스크립트가 우회하지 않습니다. 최초 활성화·관리자/사용자 동의에는 아래 전체 명령의 `--enable-workiq --grant-workiq-consent`가 필요합니다.

공식 안내: [공급자 등록](https://learn.microsoft.com/azure/azure-resource-manager/management/resource-providers-and-types), [Work IQ 활성화와 과금 전제조건](https://learn.microsoft.com/microsoft-365/copilot/extensibility/work-iq/enable-work-iq), [네이티브 Work IQ 원천의 앱·동의 구성](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-work-iq).

### 4. 전체 설정 계획 확인

```bash
python3 -m tools.setup_demo --create-billing-group "IQ demo query billing"
```

위 명령은 관리형 과금 경로의 예입니다. 기존 유효 정책 재사용 모드에서는 `--create-billing-group`을 생략합니다. 계획의 `missingSettings`를 `.env`에 모두 채우세요. 초기화 후의 변경은 `.env`에 반영하며 기존 상태를 보호하기 위해 `init`을 다시 실행하지 않습니다. 기존 승인 정책 ID를 쓰지 않으면 `.env.example`의 `IQ_WORKIQ_BILLING_SUBSCRIPTION_ID`, `IQ_WORKIQ_BILLING_RESOURCE_GROUP`, `IQ_WORKIQ_BILLING_REGION`, `IQ_WORKIQ_MONTHLY_CREDITS`가 필요합니다. 월별 크레딧 설정은 전체 Azure 비용 상한이 아닙니다. 과금 대상 구독은 **M365 테넌트 소유**여야 합니다. 단일 테넌트에서는 승인된 Azure/Fabric 구독을 재사용할 수 있지만 관리자 캐시에서 구독·리소스 그룹 접근을 별도로 확인합니다. 다중 테넌트에서는 다른 테넌트의 Azure/Fabric 구독을 과금 대상으로 쓸 수 없습니다. 관리형 경로에서 `--create-billing-group`을 생략하면 승인된 `IQ_WORKIQ_BILLING_GROUP_ID`가 필요합니다. 새 그룹 생성에는 사전 동의된 `Group.ReadWrite.All`이 추가로 필요하며, 같은 이름 또는 결과가 불확실한 이전 생성은 자동 재시도하지 않습니다.

실제 비용·Preview·데이터 처리·권한과 출력된 계획을 검토한 뒤에만 적용합니다. 단일 테넌트에서는 아래 두 확인 옵션에 **동일한 테넌트 UUID**를 입력합니다. 같은 테넌트여도 앱 동의·라이선스·과금·Search 관리 ID 페더레이션은 생략되지 않습니다.

```bash
python3 -m tools.setup_demo --apply --register-providers \
  --confirm-azure-tenant "<Azure tenant UUID>" \
  --confirm-m365-tenant "<M365 tenant UUID>" \
  --ack-costs --ack-preview-and-billing \
  --create-billing-group "IQ demo query billing" \
  --enable-workiq --grant-workiq-consent
```

마지막 두 플래그는 명시적으로 Preview 활성화와 네이티브 Work IQ 관리자·조회 사용자 동의를 허용합니다. 이미 구성했다면 생략하세요. 분리 모드에서는 `--confirm-search-tenant "<B tenant UUID>"`도 추가합니다. 도구는 과금 승인 후 Preview 검토 값을 `.env`에 기록합니다. 단일 테넌트에서는 초기 인증·M365 앱·동의·게시자 세션을 Fabric 앞에 준비하고, 이후 대상·게시 → 모델 → Search → 조회 사용자·과금·Work IQ 인증 및 `workiq-session` → 지식 베이스 → `query-session` → 네 트랙 실제 검증 순서입니다. `--prepare-m365`는 `query-session` 직전에 조회 사용자 동의·공유를 검토합니다. 과거 분리 모드의 순서는 유지합니다. 실패 즉시 멈추며 `outputs/setup/<UTC>/setup.json`에 재개 단계를 남깁니다. 원인을 해결·확인한 뒤 같은 승인 옵션과 `--from-stage <resumeFrom>`으로 재개합니다. 완료된 게시의 영수증을 보존하여 중복 전송을 방지합니다.

**자동화 밖의 필수 전제조건:** Fabric 용량·작업 영역과 기능 사용 자격, 구매된 라이선스와 준비된 게시자 사서함·OneDrive, 사전 동의된 프로비저닝 앱, 승인된 M365 과금 대상·잔액·관리 권한이 필요합니다. 새 조회 사용자는 초기 암호를 개인 파일로 전달받아 직접 암호 변경과 브라우저 로그인을 완료해야 합니다. 준비 중 인증 단계가 멈추면 이 작업 후 `--from-stage workiq-auth`로 재개합니다. `--license-sku <UUID> --usage-location <CC>`는 이미 구매한 승인 SharePoint SKU만 조회 사용자에게 할당합니다. 라이선스 구매·MFA 우회·운영 사용자 권한 확대는 하지 않습니다. 새 단일 테넌트 모드의 Azure F2 생성은 별도 최종 비용 승인 후에만 수행합니다. 권한 전파·검색 인덱싱이 늦으면 성공으로 바꾸지 않고 준비 후 해당 단계부터 재개합니다.

### 상태 보존·복구·정리

다른 설정 프로세스를 멈춘 뒤 개인 외부 경로로 백업합니다. 백업은 암호화되지 않은 운영 메타데이터·게시 영수증이며 인증 캐시는 포함하지 않습니다. Git·공유 드라이브에 넣지 마세요.

```bash
python3 -m tools.demo_environment backup --output "$HOME/.config/microsoft-iq-demo/iq-state.json"
python3 -m tools.demo_environment restore --input "$HOME/.config/microsoft-iq-demo/iq-state.json" \
  --confirm-azure-tenant "<Azure tenant UUID>" --confirm-m365-tenant "<M365 tenant UUID>"
python3 -m tools.run_demo verify --m365-sso --include-native-workiq
python3 -m tools.demo_environment inventory
```

복구는 승인 테넌트·게시자·체크섬·허용 경로를 확인하고 기존 충돌 상태를 덮어쓰지 않습니다. 새 호스트에서는 `.env`의 외부 캐시 절대 경로를 검토하고 세 계정으로 다시 로그인한 뒤 **쓰기 전에** 실제 검증을 실행합니다. 상태를 잃었는데 같은 이름의 팀이 발견되면 생성을 멈춥니다. `setup m365-targets --apply --confirm-tenant <UUID> --interactive --existing-team-id <UUID>` 또는 전체 실행기의 같은 옵션으로 검토한 비공개 게시자 전용 팀만 채택할 수 있습니다. 팀 채택은 메일·스레드 게시 영수증 복구가 아니므로 기록 없이 재게시하지 마세요.

`inventory`는 기록된 리소스·앱·동의·사용자·라이선스·과금 연결·콘텐츠의 정리 점검표만 출력합니다. 생성 소유권을 확인하지 않으며 삭제하지 않습니다. 담당자가 실리소스와 기록을 대조하고 데모 전용 항목만 개별 승인 후 제거합니다.

<a name="runtime"></a>

## 런타임

```bash
python3 -m pip install -r requirements.txt
```

SQL 엔드포인트 계정에 Lakehouse 테이블 읽기 권한이 필요합니다. 기존 독립 실행은 `Authentication=ActiveDirectoryDefault`를 사용할 수 있습니다. 아래의 분리된 데모 구성은 전용 Fabric 계정이 있으면 그 계정, 없으면 선택한 Azure CLI 계정으로 SQL 인증을 고정합니다. 로컬 CSV 테스트에는 `requirements.txt` 설치가 필요하지 않습니다.

macOS에서 [CLI 마법사](../wizard/README.md)와 `tools.run_demo verify/run`, `tools.verify_fabric`, `tools.run_track4_demo`, SQL을 사용하는 `tools.live_demo`는 동일한 도우미로 설치된 Homebrew `openssl@3` 경로와 두 라이브러리 파일을 확인합니다. 통합 실행은 자식 프로세스에 전달하고 독립 SQL 실행은 드라이버를 불러오기 전에 같은 Python·인자로 한 번 재실행합니다. 명령 앞에 별도 환경 변수를 붙일 필요가 없으며, 기존의 비어 있지 않은 `DYLD_LIBRARY_PATH`는 보존합니다. 자동 설치나 시스템·셸·`.env` 변경은 하지 않습니다. 도움말과 Track 4 메타데이터 전용 검사는 이 네이티브 설정을 요구하지 않습니다.

Homebrew 이외의 OpenSSL 설치를 쓰거나 기존 경로를 명시적으로 바꿔야 할 때만 승인된 라이브러리 디렉터리를 프로세스에 지정합니다.

```bash
DYLD_LIBRARY_PATH="$(brew --prefix openssl@3)/lib" python3 -m tools.verify_fabric
```

`DYLD_LIBRARY_PATH`는 필요한 명령에만 적용합니다.

Fabric API, OneLake, Track 2의 Microsoft Graph에 연결할 때는 Python의 기본 신뢰 저장소에 `certifi` 공개 CA를 추가합니다. Python에 기본 CA 파일이 없더라도 데모를 실행하는 같은 `python3`에 위 패키지를 설치하면 공개 인증서를 검증할 수 있습니다. 조직 프록시 등에서 별도 CA를 사용하는 경우에는 승인된 PEM CA 번들 경로를 `SSL_CERT_FILE`에 지정하세요. 이 명시적 설정이 우선하며 TLS 검증을 끄지 않습니다.

<a name="separate-azure-identity-for-tracks-1-3-and-4"></a>

## Track 1·3·4의 고정 Azure 인증 컨텍스트

단일 테넌트에서는 Fabric IQ, Web IQ, Foundry IQ와 Track 2 Microsoft 365가 같은 Entra 테넌트를 사용합니다. `IQ_AZURE_TENANT_ID`와 `IQ_M365_TENANT_ID`를 같은 UUID로 지정합니다. Azure 운영자·게시자·관리자는 같은 계정을 사용할 수 있지만 조회 사용자는 별도의 비관리자로 유지합니다. `IQ_AZURE_ACCOUNT`에는 로그인 UPN 또는 CI용 페더레이션 앱 클라이언트 ID를 지정합니다. `AZURE_CONFIG_DIR`은 저장소 밖에서 일반 Azure CLI 캐시와 분리합니다. `single-tenant` 모드에서만 동일 관리자 역할의 CLI 캐시를 공유하며 조회 사용자·앱별 암호화 세션은 분리합니다. 기존의 서로 다른 Azure/M365 테넌트 구성도 각 컨텍스트를 고정해 지원합니다.

통합 실행기와 Track 1·3·4 실행기는 Git에서 제외되는 루트 `.env`에서 비밀이 아닌 설정을 읽습니다. README의 비공개 파일 설정으로 `.env.example`을 복사합니다. 프로세스 환경 변수는 빈 값도 우선합니다. `.env`에는 `$HOME` 대신 실제 절대 경로를 적습니다. 프로비저닝 스크립트는 생성된 설정 중 누락되거나 빈 값만 채우며 액세스 토큰, API 키, 암호 또는 클라이언트 암호를 저장하지 않습니다. 명시적 과금 리소스 준비와 별도 M365 동의는 [Track 4 설정](../track4/README.md#automatic-search-and-knowledge-base-setup)을 참고하세요.

Track 4는 명시적으로 구성한 네이티브 Work IQ 원천과 별도로 인증한 Track 2 사용자를 통해서만 Track 2에 접근합니다. [`workiq-user`](../track4/README.md#work-iq-demo-user)는 격리된 비관리자 계정을 준비하고 승인된 샘플 파일의 읽기 권한을 선택적으로 부여합니다. 임시 암호 인계 파일은 저장소 밖의 개인 파일로만 유지합니다. [후속 설정](../track4/README.md#automatic-search-and-knowledge-base-setup)은 기존 설정을 확인하고, `workiq-billing`은 승인된 과금 좌표와 명시적 적용 확인이 있을 때만 정책을 만들거나 연결합니다. 테넌트 간 검색은 아직 검증하지 않았습니다.

```bash
python3 -m tools.run_demo login azure
```

스크립트는 대상을 `track2/provision-config.local.json`과 비교합니다. 해당 파일이 없으면 `IQ_M365_TENANT_ID`를 Track 2 테넌트 UUID로 지정하고, 사용자 로그인인 경우 `IQ_M365_ACCOUNT`를 게시자 UPN으로 지정합니다. 이 값들은 Git에 넣지 않습니다. 같은 테넌트·운영자 계정은 허용하되, 설정과 다른 Azure 로그인·토큰, 게시자 상태 불일치, 비활성 Foundry 구독은 거부합니다.

선택한 Fabric 테넌트의 Lakehouse로 Fabric 대상 변수를 설정합니다. 기존 Foundry 배포를 사용한다면 `AZURE_OPENAI_SUBSCRIPTION`, `AZURE_RESOURCE_GROUP`, `AZURE_AI_ACCOUNT_NAME`을 설정합니다. 구성한 Azure OpenAI 엔드포인트는 활성 구독에 있는 해당 리소스와 일치해야 합니다. 이 모드에서 Foundry API 키나 Bearer 토큰 재정의를 사용하지 않습니다. 독립 Track 4는 Fabric SQL, Ontology, GQL, 네이티브 Work IQ, 공개 웹 근거를 요구합니다. 기존 Microsoft Graph Search 어댑터는 사용하지 않습니다.

<a name="track-3-and-track-4-settings"></a>

### Track 3·4 설정

통합 실행기의 `setup track3-model` 단계는 Web IQ 전용 리소스 그룹과 배포를 만듭니다. 통합 검증기는 기본적으로 해당 로컬 대상 파일을 사용합니다. 독립 Track 3 브리핑에서 이 파일을 고르려면 `--provisioned-config`를 지정합니다. Track 4 대상은 변경하지 않습니다.

고정 Azure 프로필로 로그인한 뒤 `.env` 또는 프로세스 환경에서 다음 값을 설정합니다.

| 설정 | 대상과 접근 권한 |
| --- | --- |
| `AZURE_OPENAI_SUBSCRIPTION`, `AZURE_RESOURCE_GROUP`, `AZURE_AI_ACCOUNT_NAME` | 명시적으로 선택한 활성 Azure 구독과 승인된 Foundry 계정. 실행 계정에는 계정 및 배포 메타데이터에 대한 Azure 읽기 권한이 필요합니다. |
| `AZURE_OPENAI_MODEL`, 선택 사항 `AZURE_OPENAI_ENDPOINT` | Responses 및 Web Search를 지원하는 준비된 배포. 엔드포인트를 생략하면 Track 3·4 독립 실행기가 구성된 계정에서 결정합니다. 명시적으로 지정한 URL은 그 계정과 일치해야 합니다. 실행 계정에 Entra 추론 권한이 필요합니다. |
| `FABRIC_WORKSPACE_ID`, `FABRIC_LAKEHOUSE_ID` (Track 1·4) | Track 1 원본 CSV 14개를 적재한 Lakehouse의 작업 영역·항목 ID. Lakehouse에 대한 Fabric REST 읽기 권한과 SQL 분석 엔드포인트의 `SELECT` 권한이 필요합니다. |
| `FABRIC_ONTOLOGY_ID`, `FABRIC_GRAPH_MODEL_ID` (Track 1·4) | 기존 Track 1 Ontology와 구체화된 GraphModel. 기본 Track 4는 네이티브 Data Agent KB 원천을 사용하고 직접 고정 GQL은 Track 1/진단 모드에만 남습니다. |
| `FOUNDRY_IQ_SEARCH_ENDPOINT`, `FOUNDRY_IQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_ONTOLOGY_SOURCE` (Track 4만) | 기존 Search 서비스와 Ontology 전용 지식 베이스 및 원천. [Track 4 설정](../track4/README.md#configure-the-sources)을 참고하세요. Search는 Fabric 작업 영역과 같은 테넌트에 있어야 합니다. Azure 사용자에게 Fabric 접근 권한과 Search 정의 읽기·검색 권한이 필요합니다. |
| `FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_WORKIQ_SOURCE` (Track 4만) | 같은 Search 서비스에 만든 하나의 Work IQ 원천 전용 지식 베이스. |
| `FOUNDRY_PROJECT_ENDPOINT`, `FOUNDRY_PROJECT_RESOURCE_ID` (Track 4만) | 승인된 `track4-agent` 적용이 기존 답변 계정 아래 `iq-track4`와 시스템 ID·최소 역할을 생성/재사용하고 확인값을 저장합니다. [준비·사용법](../track4/README.md#foundry-에이전트-구조와-사용법)을 참고하세요. |
| `FOUNDRY_MCP_TRANSPORT`, `FOUNDRY_MCP_ENDPOINT`, `FOUNDRY_MCP_CONNECTION` | 기본 `native`: 5원천 KB의 네이티브 MCP와 `ProjectManagedIdentity` 연결. 별도 App Service·OAuth 앱은 만들지 않습니다. `IQ_TRACK4_*`는 명시적 어댑터 대안 전용입니다. Work IQ assertion 자동 전달은 미검증입니다. |
| `FOUNDRY_AGENT_NAME`, `FOUNDRY_AGENT_VERSION`, `FOUNDRY_IQ_AGENT_KNOWLEDGE_BASE` | 원격 Prompt Agent와 기존 3원천 KB와 다른 5원천 KB. `track4-agent` 적용이 실제 버전과 두 `FABRIC_*_DATA_AGENT_ID`를 저장합니다. |
| `IQ_WORKIQ_APP_ID`, `IQ_WORKIQ_CLIENT_ID`, `IQ_WORKIQ_USER_OID`, `IQ_WORKIQ_PREVIEW_ACK` (Track 4만) | Work IQ API·공개 클라이언트 앱 ID, 대상 M365 사용자 개체 ID, Preview 검토를 명시하는 `acknowledged` 값. 자동 설정에는 `IQ_WORKIQ_ACCOUNT`에 승인된 조회 사용자 UPN을 지정합니다. [단일·다중 테넌트 설정](../track4/README.md#cross-tenant-native-work-iq)을 참고하세요. |

Track 3은 Foundry 설정만 필요하고 Fabric에 연결하지 않습니다. 기본 Track 4는 직접 SQL 클라이언트 없이 기존 Lakehouse/GraphModel에 바인딩한 Data Agent를 KB를 통해 조회합니다. `FABRIC_SQL_SERVER`와 `FABRIC_SQL_DATABASE`는 별도 SQL CLI의 입력이며 Track 4 실행기의 입력은 아닙니다. [새 Track 4 답변 모델 배포](../track4/README.md#run-q1q5)는 `.env`의 구독과 전용 그룹·계정을 사용하는 `setup track4-model` 단계로 준비합니다. 이 단계에는 프로비저닝 및 계정 범위 역할 할당 권한이 필요합니다. 일반 시나리오 실행은 배포를 만들거나 역할을 변경하지 않습니다. 어떤 모드도 대체 구독을 고르지 않습니다. 소유자가 [비활성 구독을 다시 활성화](https://learn.microsoft.com/azure/cost-management-billing/manage/subscription-disabled)하거나 대체 구독을 승인해야 합니다.

## 서비스 설정

| 트랙 | 환경 변수 또는 구성 | 필요한 접근 권한 |
| --- | --- | --- |
| Fabric IQ | `FABRIC_SQL_SERVER`, `FABRIC_SQL_DATABASE` | SQL 엔드포인트 읽기 권한이 있는 Entra 계정 |
| Work IQ 검색 | `GRAPH_ACCESS_TOKEN`, `TRACK2_SHAREPOINT_SCOPE`, `TRACK2_ONEDRIVE_SCOPE`, `TRACK2_OUTLOOK_SCOPE`, `TRACK2_TEAMS_SCOPE` | 단기 위임 토큰과 원천별 Graph 읽기 권한. 데모 접근 제어 기능은 없음 |
| Track 4 네이티브 Work IQ | Search 지식 베이스·원천 및 위의 `IQ_WORKIQ_*` 설정 | 별도 Track 2 사용자, Work IQ 활성화·과금, 앱 동의 및 관리 ID 페더레이션. Graph 토큰으로 대체하지 않음 |
| Work IQ 프로비저닝 | `--interactive`(게시자 한정) 또는 `GRAPH_ACCESS_TOKEN`, 로컬 `track2/provision-config.local.json` | 위임 권한 `User.Read`, `Team.Create`, `Team.ReadBasic.All`, `TeamMember.Read.All`, `Channel.Create`, `Channel.ReadBasic.All`, `ChannelMember.ReadWrite.All`, `Files.ReadWrite.All`, `Sites.ReadWrite.All`. 두 계정 설정에는 `User.ReadBasic.All`도 필요 |
| Work IQ 게시 | `--interactive` 또는 `GRAPH_ACCESS_TOKEN`, 생성된 `track2/publish-config.provisioned.local.json` | 위임 권한 `User.Read`, `Files.ReadWrite.All`, `Sites.ReadWrite.All`, `Mail.Send`, `ChannelMessage.Send`, 게시자 한정 동의 |
| Work IQ 검증 | `--interactive` 또는 게시자/데모 사용자 토큰, 게시 구성·영수증·`IQ_WORKIQ_ACCOUNT` 또는 `queryUpn` | 게시자 위임 `User.Read`, `Team.ReadBasic.All`, `Channel.ReadBasic.All`, `ChannelMessage.Read.All`, `Sites.Read.All`, `Files.Read.All`, `Mail.Read`, `Chat.Read`; 데모 사용자 읽기 범위는 Track 2 안내 참고 |
| Web IQ / Foundry IQ | 승인된 배포 대상과 격리된 Azure CLI 로그인. 통합 검증기는 키 또는 Bearer 토큰 재정의를 허용하지 않음 | 승인 배포에 대한 접근, Responses API, Web Search 도구 |

Graph 검색에는 최소 권한을 사용합니다. SharePoint는 `Sites.Read.All`, OneDrive는 `Files.Read.All`, Outlook은 `Mail.Read`, Teams `chatMessage` 검색은 `ChannelMessage.Read.All`과 `Chat.Read`(또는 `Chat.ReadWrite`)가 필요합니다. 기존 앱/게시자 범위와 설정된 데모 사용자(현재 AdilE)의 읽기 동의를 관리자가 검토하며 검증기는 부여하지 않습니다. [기능 확인과 사용자 준비](../track2/README.md#3-게시-및-검색-검증)를 참고하세요. 검색 어댑터는 위임 권한이나 질의 범위가 없으면 원천을 사용 불가로 표시하며 사용자 토큰을 애플리케이션 권한으로 승격하지 않습니다.

## Track 2 사전 조건

격리된 데모 테넌트에서 `publisherUpn`에 활성 Teams, SharePoint Online(OneDrive 접근 포함), Exchange Online 서비스 플랜과 사용할 수 있는 사서함이 있는지 확인합니다. 단일 테넌트 `IQ Workshop Provisioner` 공개 클라이언트를 등록합니다. 권한 있는 Entra 관리자는 테넌트 전체가 아니라 **`publisherUpn`에만** Microsoft Graph 위임 권한에 동의합니다. 검증에서는 동의에 `Global Administrator`를 사용했습니다. 별도 관리자가 동의를 부여하면 게시자에게 해당 역할이 필요하지 않습니다. [Track 2 사전 조건](../track2/README.md#prerequisites)과 Track 2 가이드의 등록·동의 명령을 참고하세요.

## M365 대상 안전 수칙

Git에서 제외되는 로컬 상태는 테넌트별로 보존하며 기존 앱 개체를 재사용하기 전에 확인합니다. `python3 -m tools.run_demo setup m365-targets`는 네트워크 호출 없이 계획을 출력합니다. `--interactive --apply`와 테넌트 승인 후 비공개 팀, SharePoint Documents 라이브러리, 게시자 OneDrive, 각 드라이브의 세 콘텐츠 폴더와 일곱 공유 채널을 준비합니다. 진행 상황은 재개할 수 있도록 저장합니다. 추가 테스트 계정은 사용하지 않습니다.

프로비저닝 도구는 테넌트 전체 공유 정책을 변경하거나 기존 권한을 제거하거나 계정을 만들고 라이선스를 할당하지 않습니다. 실제 접근 권한을 증명하지도 않습니다. 두 계정으로 직접 폴더 접근 및 채널 표시를 확인한 후 게시하세요. 상속된 SharePoint 권한과 테넌트 정책은 해당 서비스에서 확인해야 합니다. 생성된 게시 구성은 `track2/publish-config.provisioned.local.json`이며 게시자는 그 대상에 콘텐츠를 올립니다.

대상 생성 후 `python3 -m wizard.backup --m365`가 설정된 데모 사용자에게 필요한 동의와 모든 샘플 폴더·채널 공유를 검토 후 준비합니다. 접근 제어 기능·접근 차단·보안 트리밍은 구현하거나 검증하지 않습니다. 기존 Microsoft 인증·권한은 유지하며 기존 공유를 회수하지 않습니다.

게시 도구는 워크숍 메일 15개를 로그인한 게시자의 사서함으로만 보내며 샘플 역할명은 텍스트로만 표시합니다. 팀 스레드는 로그인 사용자로 구성된 채널에 게시합니다. `python3 -m tools.run_demo setup m365-publish`로 쓰기 계획을 확인한 뒤 `--apply`를 추가해 표시된 테넌트를 승인합니다. 운영 사서함이나 공유 사서함은 사용하지 않습니다.

## 운영 통제

- 테넌트 소유자, 데모 운영자, 예산 담당자, 정리 담당자를 지정합니다.
- 합성 워크숍 콘텐츠만 사용하고 고객 데이터나 내부 레코드를 추가하지 않습니다.
- 게시자의 `.local.json` 구성과 `publish_state.local.json` 상태 파일을 Git이나 팀 외부로 공유하는 백업에 넣지 않습니다.
- Foundry에 연결하기 전에 설정된 데모 사용자로 샘플 검색 기능을 확인합니다.
- 지원되지 않는 원천이거나 접근을 확인할 수 없으면 중단합니다. 기존 Graph Search 흐름은 토큰 사용자가 Fabric 사용자와 일치해야 합니다. 독립 Track 4는 별도로 인증한 M365 사용자의 테넌트 및 개체 ID를 고정하며 두 계정을 같은 사람으로 가정하지 않습니다.
- 시연 후 단기 토큰을 폐기합니다. 이메일 보존 기간을 확인하고 이 데모를 위해 만든 리소스만 제거합니다.

## 공식 참고 자료

- [Fabric Lakehouse SQL 분석 엔드포인트](https://learn.microsoft.com/en-us/fabric/data-engineering/lakehouse-sql-analytics-endpoint)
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
