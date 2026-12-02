# Track 4 · Foundry IQ

**한국어** · [English](README.en.md)

Track 4는 Fabric SQL 지표, 네이티브 Foundry IQ Fabric Ontology 검색, 직접 GraphModel GQL, 테넌트 간 네이티브 Work IQ 검색, 공개 Web Search를 한 답변에 결합합니다. 지식 베이스를 직접 호출하며 원격 Foundry 에이전트를 만들거나 Track 3 보고서에 의존하지 않습니다. 직접 GraphModel 조회와 Q1 네이티브 Ontology 검색은 검증했습니다. 네이티브 Work IQ가 포함된 다섯 원천 시나리오는 아직 검증하지 못했습니다.

[응답 계약](contracts.md), [에이전트 지침 예시](agent-instructions.txt), [데모 지표 및 응답 정책](knowledge/definitions.md)을 함께 참고하세요. 지침 파일은 열람용이며 독립 실행기의 프롬프트나 실행 언어를 바꾸지 않습니다.

## 시나리오 안내

| 시나리오 | 업무 질문과 근거의 한계 |
| --- | --- |
| Q1 | 캠페인 귀속 주문 중 결제 성공 기록이 있는 주문을 비교합니다. 재시도 성공을 포함하고 분모에 미확인 결제도 남깁니다. 최초 승인율이나 전환율이 아닙니다. |
| Q2 | 배송 기록이 있는 주문의 지연 여부에 따라 반품과 Complaint 티켓을 비교합니다. GQL은 배송·주문·반품 관계의 예이며 인과관계를 보여주지는 않습니다. |
| Q3 | 프로모션 유형별 순액/총액 및 반복 고객이 한 주문 비율을 비교합니다. 비율의 기준은 주문입니다. 기존 M365 문서에 값이 다른 대리 지표가 있어도 SQL을 대체하지 않습니다. |
| Q4 | 이력상 품절 스냅샷에 한 번이라도 포함된 상품을 가진 주문의 취소율 및 문의를 비교합니다. 스냅샷과 주문 날짜는 맞추지 않으며 GQL 예시는 품절로 필터링하지 않습니다. |
| Q5 | 채널·등급·반품 사유별 반복 고객을 비교합니다. GQL은 개별 반품 관계의 예이며 SQL은 반품 후 구매가 아니라 전체 구매 이력을 사용합니다. |

[Track 1](../track1/README.md#metric-definitions-and-caveats)의 전체 정의와 [scenarios.json](scenarios.json)의 제약을 사용하세요. 기존 Track 2 자료는 별도로 작성한 워크숍 서술이지 검증된 지표 출력이 아닙니다. 문서의 주장을 현재 SQL 조회 결과와 대조합니다.

<a name="work-iq-demo-user"></a>

## Work IQ 데모 계정

Track 2 게시 후 아래 명령으로 격리 테넌트의 조회 사용자 UPN과 남는 SharePoint 좌석을 확인합니다. 조회 사용자 UPN·개체 ID를 비워 두면 테넌트의 초기 `onmicrosoft.com` 도메인에서 기본 `demo` UPN을 결정합니다. 기존 `m365-admin` CLI 캐시 또는 이미 승인된 프로세스 전용 `WORKIQ_ADMIN_GRAPH_TOKEN`을 사용합니다. 계정 생성에는 [승인된 Graph 사용자 생성 범위](https://learn.microsoft.com/graph/api/user-post-users#permissions)와 해당 관리자 역할이 필요합니다. 로그인이나 추가 동의 창을 열지 않습니다.

```bash
python3 -m tools.run_demo setup workiq-user
# 계획에 표시된 승인 대상의 테넌트 UUID와 UPN을 각각 아래 변수로 지정합니다.
python3 -m tools.run_demo setup workiq-user --apply \
  --confirm-tenant "$APPROVED_M365_TENANT_ID" --confirm-user "$APPROVED_WORKIQ_QUERY_UPN" --share-samples
python3 -m tools.run_demo setup workiq-user --share-samples
```

적용 시 활성 `Member`이고 디렉터리 역할이 없는지 확인한 뒤 `IQ_WORKIQ_ACCOUNT`와 `IQ_WORKIQ_USER_OID`를 `.env`에 고정합니다. 같은 계정은 재사용하고 암호를 재설정하지 않습니다. 고정되지 않은 동명 계정이나 고정된 개체가 사라졌으면 중단합니다. 생성 직후 로컬 POSIX 환경의 `~/.iq-workshop-workiq/demo-<tenant-id>.txt`에만 임시 암호가 있습니다(폴더 `0700`, 파일 `0600`). 지정 사용자가 처음 로그인해 암호를 변경하고 필요한 MFA를 완료한 뒤 이 파일을 삭제하세요. 파일 경로만 출력하며 암호는 로그나 `.env`에 기록하지 않습니다. 쓰기 결과가 불확실하면 먼저 테넌트에서 결과를 확인하세요. 기존 파일을 덮어쓰거나 계정을 자동 재생성하지 않습니다.

**기존 조회 사용자로 전환:** 격리 M365 테넌트의 **Entra ID → 사용자**에서 승인된 활성 비관리자 `Member`의 로그인 UPN과 개체 ID를 확인하고, `.env`의 `IQ_WORKIQ_ACCOUNT`와 `IQ_WORKIQ_USER_OID`를 함께 바꿉니다. `workiq-user`로 두 값이 기존 클라우드 전용 계정과 일치하는지 확인하고, 위 명령의 `--confirm-user`에 그 UPN을 사용합니다. 이 경로는 계정을 생성하거나 암호를 재설정하지 않습니다. 새 조회 사용자의 SharePoint 라이선스·파일 읽기 권한, Work IQ 과금 배정, `access_as_user` 동의는 각각 다시 확인합니다. 로그인은 Microsoft 브라우저 화면에서만 진행하고 암호를 명령이나 `.env`에 넣지 마세요.

`--share-samples`는 게시자의 기존 브라우저 세션(`prompt=none`) 또는 승인된 `GRAPH_ACCESS_TOKEN`을 사용합니다. Q1–Q5에 대응하는 Participants SharePoint 파일 `SP10`, `SP06`, `SP08`, `SP07`, `SP09`의 게시 기록, 실제 경로와 문서 본문이 일치할 때만 지정 사용자에게 읽기 권한을 부여합니다. 사이트 전체나 폴더 단위 권한, 팀·사서함·관리자 권한을 부여하거나 초대 메일을 보내지 않습니다. 기존 권한은 읽어 확인하고 누락 항목에만 쓰며, `--apply` 없이 실행하면 읽기 전용으로 확인합니다. 결과가 불확실하면 읽기 전용 명령으로 먼저 확인하고 이미 적용된 권한은 다시 부여하지 마세요. 계정만 준비할 때는 `--share-samples`를 뺍니다.

조직 사용자가 파일을 열려면 [SharePoint 라이선스](https://learn.microsoft.com/office365/servicedescriptions/sharepoint-online-service-description/sharepoint-online-service-description)가 별도로 필요합니다. 관리자가 승인한 미사용 좌석이 있으면 적용 명령에 `--license-sku "$APPROVED_SHAREPOINT_SKU_ID" --usage-location "$APPROVED_USAGE_LOCATION"`을 추가합니다. 플랜에 표시된 SKU의 UUID와 승인된 두 글자 국가 코드(예: `KR`)를 사용합니다. 기존 라이선스의 남는 좌석에만 SharePoint 플랜을 할당하며 구매·좌석 이전·기존 할당 변경을 하지 않습니다. 파일 권한 확인만으로 사용자가 문서를 읽거나 네이티브 Work IQ 검색에 성공했다고 판단하지 않습니다.

**격리 데모 테넌트 검증(2026-12-01):** 기존 비관리자 조회 계정의 활성 SharePoint 라이선스와 다섯 파일의 읽기 권한을 확인했습니다. Work IQ 과금 정책과 사용자 배정 조회는 기존 권한에서 `403`이었습니다. Preview 활성화와 별도 앱·동의가 아직 구성되지 않아 네이티브 Q1–Q5는 실행하지 않았습니다.

<a name="work-iq-billing"></a>

## Work IQ 과금 배정

`workiq-billing`은 [Microsoft Graph Cost Management 베타 API](https://learn.microsoft.com/microsoft-365/copilot/extensibility/api/admin-settings/cost-management/overview)를 사용합니다. 그룹은 격리 M365 테넌트의 비공개 정적 보안 그룹이어야 하며, `IQ_WORKIQ_ACCOUNT`·`IQ_WORKIQ_USER_OID`로 고정한 조회 사용자만 직접 속해야 합니다. 메일 사용·디렉터리 역할 할당이 가능한 그룹은 허용하지 않습니다. 스크립트는 그룹이나 멤버를 만들거나 변경하지 않습니다.

UUID를 복사하는 대신 기존 관리자 세션으로 ID를 찾아 `.env`에 저장할 수 있습니다. 아래 세 가지 중 해당하는 명령만 사용하세요. 이름을 넘길 때는 검토한 리소스의 정확한 표시 이름을 지정합니다.

```bash
# 이미 유효한 Work IQ 배정이 있으면 정책과 그 정책에 연결된 단일 그룹을 조회
python3 -m tools.run_demo setup workiq-billing --discover-ids

# 배정 전의 기존 정책과 그룹을 검토한 정확한 이름으로 조회
python3 -m tools.run_demo setup workiq-billing --discover-ids \
  --billing-group-name "$APPROVED_WORKIQ_GROUP_NAME" --billing-policy-name "$APPROVED_WORKIQ_POLICY_NAME"

# 새 정책을 만들기 전에 기존 그룹만 조회. Copilot 과금 API를 호출하지 않음
python3 -m tools.run_demo setup workiq-billing --discover-ids group \
  --billing-group-name "$APPROVED_WORKIQ_GROUP_NAME"
```

`--discover-ids`는 Graph에 읽기 요청만 보냅니다. `status: ready`는 요청한 ID를 확인해 `.env`에 저장했다는 뜻이며, 결과의 `savedIds`에서 확인할 수 있습니다. 기존 값을 덮어쓰지 않으며, 중복 이름, 다중 그룹 대상, 다른 멤버, 기존 ID 충돌 또는 필요한 조회의 `403`이면 저장하지 않습니다. 실제 소비 허용 여부는 `effectiveBilling`을 확인하세요. ID만 확인한 경우 `unverified`, 명시적으로 그룹만 조회한 경우 `not-checked`입니다.

전체 조회에서 사용하는 기존 위임 권한은 `User.Read`, `Directory.Read.All`, `CopilotCostManagement-UserData.Read.All`, `CopilotCostManagement-Policy.Read.All`, `CopilotCostManagement-Assignment.Read.All`입니다(정책과 배정은 각각의 `ReadWrite.All`로도 읽기 가능). 기존 격리 M365 관리자 CLI 세션 또는 이미 승인된 프로세스 전용 `WORKIQ_ADMIN_GRAPH_TOKEN`을 사용합니다. 새 로그인이나 동의를 요청하지 않으며, 전체 조회가 실패해도 그룹만 저장하는 모드로 자동 전환하지 않습니다.

| 적용 방식 | 승인된 설정 |
| --- | --- |
| 기존 정책 재사용 | 조회로 채운 `IQ_WORKIQ_BILLING_GROUP_ID`와 `IQ_WORKIQ_BILLING_POLICY_ID`를 검토합니다. 승인된 UUID를 직접 지정할 수도 있습니다. 정책은 Work IQ만 활성화한 그룹 한정 정책이어야 하며, 유한한 월간 한도와 프로비저닝을 마친 PAYG 리소스가 있어야 합니다. 다른 그룹이 이미 배정된 정책은 변경하지 않습니다. |
| 새 정책 생성 | 정책 ID를 비워 두고 `IQ_WORKIQ_BILLING_SUBSCRIPTION_ID`, `IQ_WORKIQ_BILLING_RESOURCE_GROUP`, `IQ_WORKIQ_BILLING_REGION`, `IQ_WORKIQ_MONTHLY_CREDITS`를 모두 지정합니다. 격리 M365 관리자 CLI 세션에서 **같은 테넌트의 기존 활성 구독과 리소스 그룹**을 확인합니다. 청구 지역 키(예: `UnitedStates`)는 ARM 지역(예: `eastus`)과 다릅니다. 승인된 양의 정수 크레딧 한도를 정책 전체와 사용자 각각에 적용하며 매월 UTC 기준으로 재설정됩니다. |

읽기 전용 점검은 기존 `m365-admin` CLI 세션 또는 프로세스 전용 `WORKIQ_ADMIN_GRAPH_TOKEN`으로 조회 사용자와 유효 과금 배정을 검사합니다. 적용에는 `User.Read`, `Directory.Read.All`, `CopilotCostManagement-UserData.Read.All`, `CopilotCostManagement-Assignment.ReadWrite.All` 및 **기존 정책은 `CopilotCostManagement-Policy.Read.All`**, **새 정책은 `CopilotCostManagement-Policy.ReadWrite.All`**이 이미 승인된 위임 토큰이 필요합니다. 새 정책 생성 시 Microsoft 365의 Billing 또는 Global Administrator 역할도 필요합니다. 적용은 같은 관리자용 기존 CLI 세션, 이미 승인된 토큰 또는 `IQ_WORKIQ_PROVISIONING_CLIENT_ID`의 사전 동의 및 기존 브라우저 세션(`prompt=none`)을 사용하며 새 동의를 요청하지 않습니다.

```bash
python3 -m tools.run_demo setup workiq-billing
# 승인한 격리 M365 테넌트 UUID와 조회 사용자 UPN을 지정합니다.
python3 -m tools.run_demo setup workiq-billing --apply \
  --confirm-tenant "$APPROVED_M365_TENANT_ID" --confirm-user "$APPROVED_WORKIQ_QUERY_UPN" \
  --ack-preview-and-billing
```

새 정책은 사용자가 배정되지 않은 `disabled` 상태로 만들고, Microsoft가 승인된 대상에 청구 리소스를 프로비저닝한 뒤에만 그룹을 연결합니다. 구독이나 리소스 그룹을 만들지 않습니다. 과금 점검·적용에서 `ready`는 Graph가 해당 사용자의 Work IQ 소비를 허용했고 정책과 청구 리소스가 준비됐음을 뜻합니다. `403`, 미평가 상태, 다른 정책 적용 또는 한도 소진은 배정 누락으로 간주하지 않습니다.

정책 ID와 비밀이 아닌 쓰기 시도 ID(`IQ_WORKIQ_BILLING_CREATE_ID`, `IQ_WORKIQ_BILLING_LINK_ID`)는 Git에서 제외되는 `.env`에 보관합니다. Azure 리소스나 사용자 배정이 전파 중이면 같은 대상으로 다시 실행해 읽어 확인합니다. 쓰기 결과가 불명확하면 시도 ID를 지우거나 다른 경로로 재실행하지 마세요. M365에서 해당 정책(`IQ Workshop Work IQ` 뒤에 하이픈 없는 조회 사용자 개체 ID)과 그룹 연결을 읽어 확인하고, 생성이 확인됐지만 ID가 저장되지 않았다면 검토한 정책 ID를 고정해 재개합니다.

스크립트는 Preview나 앱 동의를 설정하지 않습니다. Graph 베타에는 **Auto-apply new services**를 제어하는 문서화된 필드가 없으므로 [M365 관리 센터 → Copilot → Cost Management → Configuration](https://learn.microsoft.com/en-us/copilot/implement/usage-based-billing-copilot-credits-setup)에서 자동 추가가 꺼져 있는지 확인하세요. 포털에서 최초 설정을 하는 경우 기본 **All users**를 활성화하지 말고 **Customize setup configuration**에서 지정 그룹과 **Work IQ API for custom apps and agents**만 선택합니다.

<a name="automatic-search-and-knowledge-base-setup"></a>

## Search와 지식 베이스 자동 설정

기존 서비스와 권한으로 실행할 때는 [로그인 후 통합 설정](../README.md#post-login-run)을 사용합니다. 아래는 [최초 승인 및 단계별 설정](../README.md#3-set-up-one-stage-at-a-time)으로, `.env`를 읽으며 적용 전 표시된 테넌트를 확인합니다. `IQ_SEARCH_RESOURCE_GROUP`을 Foundry 모델 스택과 분리합니다. `IQ_KB_MODEL_*`은 답변 모델과 독립된 **검색 계획** 모델을 지정합니다. 준비된 [지원 모델](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-create-knowledge-base#supported-models)이어야 하며 답변 모델과 다른 Foundry 계정에 둘 수 있습니다.

1. 오프라인 계획을 검토합니다. Basic 요금을 승인한 뒤 Search 전용 서비스를 만들거나 재사용합니다.

   ```bash
   python3 -m tools.run_demo setup search
   python3 -m tools.run_demo setup search --apply
   ```

   스크립트는 Fabric Ontology와 계획 모델 배포를 확인합니다. 시스템 관리 ID와 키 인증을 사용하지 않는 데이터 접근을 갖춘 Basic Search 서비스를 만들고 Azure 사용자에게 Search 역할을, Search 관리 ID에는 모델 접근 권한을 부여합니다. 지정 태그와 구성에 일치하는 서비스만 재사용하며 다른 서비스는 교체하지 않습니다. 정확한 리소스 범위의 역할을 다시 조회해 확인한 뒤 Search 엔드포인트와 관리 ID를 `.env`에 씁니다. 서비스 생성 후 중단되면 같은 설정으로 다시 실행해 기존 서비스를 재사용합니다. Azure 사용자는 생성 및 역할 할당 권한이 있어야 합니다. Search Basic과 모델 사용에 요금이 발생합니다.

2. [데모 계정](#work-iq-demo-user)과 [과금 배정](#work-iq-billing)을 준비하고 **별도의 Track 2 테넌트**에서 나머지 Work IQ 설정을 확인합니다. 읽기 전용 점검은 로그인이나 추가 동의 창을 열지 않습니다. `IQ_WORKIQ_ACCOUNT`가 비어 있어도 정책, Work IQ 서비스 주체와 지정된 이름의 앱은 점검할 수 있습니다.

   ```bash
   python3 -m tools.run_demo setup workiq-auth --check-existing
   python3 -m tools.run_demo setup workiq-auth --apply --ack-preview-and-billing
   ```

   읽기 전용 점검은 `m365-admin`의 기존 CLI 캐시 또는 이미 승인된 `WORKIQ_ADMIN_GRAPH_TOKEN`을 사용합니다. Graph의 과금 읽기에는 `CopilotCostManagement-Policy.Read.All` 및 사용자 확인용 `CopilotCostManagement-UserData.Read.All`이 필요합니다. `403`이면 기존 권한으로는 확인할 수 없다는 뜻입니다. 점검의 종료 코드 `2`는 확인되지 않았거나 누락된 항목이 있다는 뜻이며, 새 과금 정책을 만들라는 뜻은 아닙니다.

   적용 시 스크립트는 지정 사용자의 Work IQ 사용 허용 여부, 유효한 정책, 준비된 Azure 청구 리소스를 확인합니다. 적용에는 `User.Read`, `Directory.Read.All`, `Application.ReadWrite.All` 및 위 과금 읽기 범위가 이미 승인된 프로비저닝 앱과 관리자 브라우저 세션(`prompt=none`), 또는 같은 테넌트 및 계정의 승인된 `WORKIQ_ADMIN_GRAPH_TOKEN`이 필요합니다. 이 토큰은 프로세스 환경에만 전달하고 `.env`에 저장하지 않습니다.

   Work IQ 서비스 주체가 없다면 Preview와 과금 위험을 검토한 뒤 해당 M365 테넌트의 전역 관리자가 `--enable-workiq`를 명시합니다. 조회 사용자 할당이 없다면 아래처럼 **이미 승인된 기존 정책과 그룹**을 지정할 수 있습니다. `APPROVED_WORKIQ_POLICY_ID`와 `APPROVED_WORKIQ_GROUP_ID`는 검토한 정책·그룹의 UUID로 설정하세요. 이미 배정됐으면 두 옵션을 빼세요.

   ```bash
   python3 -m tools.run_demo setup workiq-auth --apply --ack-preview-and-billing --enable-workiq \
     --assign-billing-policy "$APPROVED_WORKIQ_POLICY_ID" --billing-group "$APPROVED_WORKIQ_GROUP_ID"
   ```

   그룹 연결에는 사전 승인된 `CopilotCostManagement-Assignment.ReadWrite.All`이 추가로 필요하며 과금이 활성화될 수 있습니다. 연결 그룹은 과금 대상이므로 다른 멤버를 추가하지 마세요. 실제 사용자 적용이 확인되기 전에는 앱 설정을 진행하지 않습니다. 새 정책이 필요하면 별도의 [`workiq-billing` 단계](#work-iq-billing)를 사용합니다.

   일치하는 Work IQ 앱·페더레이션은 재사용하고 누락 항목은 준비하되, 기본 적용은 동의를 부여하지 않습니다. 아래 두 동의는 각각 별도로 승인받은 경우에만 적용합니다. `APPROVED_M365_TENANT_ID`와 `APPROVED_WORKIQ_QUERY_UPN`을 승인된 테넌트 UUID 및 `IQ_WORKIQ_ACCOUNT`와 일치하는 UPN으로 설정하세요. 이 쓰기에는 사전 승인된 `DelegatedPermissionGrant.ReadWrite.All`과 적절한 관리자 역할이 필요합니다. `WorkIQAgent.Ask` 관리자 동의는 테넌트 전체이며 **Track 2 게시자 한정 동의와 별개**입니다.

   ```bash
   python3 -m tools.provision_workiq_auth --apply --confirm-tenant "$APPROVED_M365_TENANT_ID" \
     --ack-preview-and-billing --grant-admin-consent --confirm-admin-consent-tenant "$APPROVED_M365_TENANT_ID"
   python3 -m tools.provision_workiq_auth --apply --confirm-tenant "$APPROVED_M365_TENANT_ID" \
     --ack-preview-and-billing --grant-user-consent --confirm-user "$APPROVED_WORKIQ_QUERY_UPN"
   ```

   준비한 앱·사용자·페더레이션 ID는 비밀이 아닌 값만 `.env`에 기록합니다. 설정이 완료돼도 실제 Work IQ 검색 통과를 뜻하지는 않습니다.

3. M365 구성과 위험 검토 후 `.env`에 `IQ_WORKIQ_PREVIEW_ACK=acknowledged`를 설정합니다. 계획을 검토하고 단일 원천 지식 베이스 두 개를 만들거나 확인합니다.

   ```bash
   python3 -m tools.run_demo setup knowledge
   python3 -m tools.run_demo setup knowledge --apply
   ```

   일치하지 않는 기존 정의는 덮어쓰지 않습니다. 단계가 중단되면 보고된 원인을 해결하고 같은 설정으로 다시 실행합니다. 역할 전파에 몇 분이 걸릴 수 있습니다. 정의를 만들었다고 Ontology·Work IQ 검색, 원천 권한, 모델 호출이 성공한 것은 **아닙니다**. 아래 사전 점검을 마친 뒤 시나리오를 실행해 검증합니다.

<a name="configure-the-sources"></a>

## 원천 구성

### Fabric SQL, Ontology, GraphModel

1. 기존 Track 1 작업 영역, Lakehouse, Ontology, 구체화된 GraphModel을 선택합니다. `FABRIC_WORKSPACE_ID`, `FABRIC_LAKEHOUSE_ID`, `FABRIC_ONTOLOGY_ID`, `FABRIC_GRAPH_MODEL_ID`를 설정하세요. Azure **사용자**에게 SQL 읽기 접근 및 Fabric Graph 작업 영역 접근이 필요합니다. 사전 점검은 Ontology의 Lakehouse 바인딩과 GraphModel 프로젝션을 검사합니다. GQL은 시나리오 실행 시에만 호출합니다.
2. Fabric 작업 영역과 같은 Entra 테넌트의 [에이전트 검색 지원 지역](https://learn.microsoft.com/azure/search/search-region-support)에 Azure AI Search를 준비합니다. [Fabric Ontology 지식 원천](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-fabric-ontology)과 **해당 원천만** 포함하는 전용 지식 베이스를 구성합니다. 지원되는 모델 및 검색 추론을 구성합니다. Ontology 검색은 공개 Preview입니다.
3. Azure 데모 사용자가 Search 지식 베이스·원천 정의를 읽고 Search에서 검색하고 Fabric 데이터에 접근할 수 있도록 권한을 지정합니다. Search 관리 ID로 Azure OpenAI 모델을 사용할 때에는 [지식 베이스 사전 조건](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-create-knowledge-base#prerequisites)에 따라 해당 관리 ID에 모델 접근 권한을 부여합니다.
4. `FOUNDRY_IQ_SEARCH_ENDPOINT`를 HTTPS `*.search.windows.net` 엔드포인트로, `FOUNDRY_IQ_KNOWLEDGE_BASE`를 Ontology 지식 베이스 이름으로, `FOUNDRY_IQ_ONTOLOGY_SOURCE`를 원천 이름으로 설정합니다.

<a name="cross-tenant-native-work-iq"></a>

### 테넌트 간 네이티브 Work IQ

Work IQ는 공개 Preview입니다. Microsoft는 지식 원천이 **작업 실행 기능**을 쓰거나 요금을 발생시키거나 Azure 규정 준수 경계 밖에서 데이터를 처리할 수 있다고 안내합니다. 고정 검색 프롬프트는 서비스의 읽기 전용 경계를 강제하거나 워크숍 폴더로 조회를 제한하지 못합니다. 활성화 전 권한 있는 담당자와 테넌트 정책, 데이터 처리, 과금, 권한을 검토하세요. 적절한 합성 콘텐츠에만 접근하는 격리 데모 사용자를 사용합니다.

1. Track 2 Microsoft 365 테넌트에서 Work IQ 및 Copilot Studio 사용량 기반 과금 계획을 활성화하고 조회 사용자를 할당합니다. 고객 소유 Work IQ API 앱에 `api://<app-id>/access_as_user`, `WorkIQAgent.Ask`와 필요한 관리자 동의를 구성합니다. 기존 게시자 한정 Microsoft Graph 동의와 별개입니다.
2. Search 서비스 관리 ID 및 Work IQ 앱의 해당 페더레이션 자격 증명을 구성합니다. 테넌트 간 구성은 Work IQ 지식 원천의 `entraAppAuthentication.tenantId`에 Track 2 앱 테넌트를 지정합니다. `access_as_user`를 요청할 수 있는 공개 클라이언트와 [대화형 데스크톱 로그인](https://learn.microsoft.com/entra/identity-platform/scenario-desktop-app-registration)용 `http://localhost` 리디렉션을 구성합니다. [공식 Work IQ 설정](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-work-iq)을 참고하세요.
3. Ontology 원천과 **같은 Search 서비스**에 **Work IQ 원천만** 있는 두 번째 지식 베이스를 구성합니다. 위 자동화 또는 지원되는 REST API·SDK를 이용합니다. 두 지식 베이스 모두 `low` 검색 추론을 지원하는 모델을 구성하고 Search 관리 ID에 모델 접근을 부여합니다. 실행기는 원천 종류, 앱 ID, 테넌트, 페더레이션 자격 증명 ID를 검사합니다. 리소스 생성은 별도의 명시적 설정 단계입니다.
4. 다음 값을 소스 제어 밖에서 설정합니다.

| 설정 | 의미 |
| --- | --- |
| `FOUNDRY_IQ_WORKIQ_KNOWLEDGE_BASE`, `FOUNDRY_IQ_WORKIQ_SOURCE` | Work IQ 전용 지식 베이스와 원천 이름 |
| `IQ_WORKIQ_APP_ID`, `IQ_WORKIQ_CLIENT_ID` | Work IQ API 앱 클라이언트 ID 및 공개 클라이언트 앱 ID |
| `IQ_WORKIQ_USER_OID` | Azure 사용자가 아닌 **Track 2 테넌트의 조회 사용자** 개체 ID |
| `IQ_M365_TENANT_ID` | Track 2 테넌트 ID. `track2/provision-config.local.json`에서 제공하면 선택 사항 |
| `IQ_WORKIQ_ACCOUNT` | 승인된 관리자가 아닌 조회 사용자의 로그인 UPN. 통합 설정에서는 명시해야 합니다. |
| `IQ_WORKIQ_PREVIEW_ACK=acknowledged` | Preview 거버넌스, 과금, 데이터 처리 및 작업 실행 위험의 검토 확인 |

시나리오를 실행하기 전에 기본 브라우저에 지정 Microsoft 365 조회 사용자로 로그인하세요. MSAL은 기존 세션에서 `access_as_user` 토큰을 받으며, 브라우저 세션이나 동의가 없으면 새 권한을 요청하지 않고 중단합니다. 토큰은 지정 테넌트, 사용자 개체 ID, 앱, 클라이언트, 범위, 만료 조건과 일치해야 하며 메모리에만 보관합니다. 보고서에는 실제 사용자 개체 ID(`userObjectId`)와 로그인 힌트(`loginHint`)를 구분합니다. 사용자의 토큰이나 조회 결과를 다른 사용자에게 재사용하지 않습니다.

<a name="run-q1q5"></a>

## Q1–Q5 실행

[환경 설정](../docs/SETUP.md) 후 기존 리소스를 확인합니다.

```bash
python3 -m tools.run_track4_demo --preflight-only
python3 -m tools.run_track4_demo --scenario Q1
python3 -m tools.run_track4_demo
```

사전 점검은 리소스 정의만 읽습니다. Work IQ 사용자를 인증하거나 SQL/GQL 검색, Work IQ 접근, Web Search 또는 추론을 입증하지 않습니다. 시나리오 성공에는 현재 실행에서 조회한 다섯 원천의 근거와 유효한 `[sql-Qn]`, `[ontology-N]`, `[graph-1]`, `[workiq-N]`, `[WEB-Qn-NN]` 인용이 있는 완료된 답변이 필요합니다. 오류, 부분 검색, 빈 결과 또는 누락 인용이 있으면 성공으로 처리하지 않습니다.

새 Foundry 답변 모델 배포가 필요하면 `.env`에 전용 그룹과 계정 이름을 설정한 뒤 다음을 실행합니다. 구독도 `.env`에서 읽습니다. 배포가 준비되면 위 시나리오 명령으로 확인합니다.

```bash
python3 -m tools.run_demo setup track4-model
python3 -m tools.run_demo setup track4-model --apply
```

이 설정 단계는 전용 계정과 계정 범위 추론 역할을 준비하거나 재사용합니다. Search 리소스를 만들거나 Fabric·M365 권한을 바꾸거나 동의를 부여하지 않습니다. Azure 모델, Search, Work IQ 사용에는 요금이 발생할 수 있습니다.

`outputs/track4/<UTC-run-id>/demo.json`과 `demo.md`에서 실제 GQL, 그래프 행, Ontology·Work IQ 활동 및 참조 ID, 원본 링크, 인용, 한계를 확인하세요. 민감한 내용이 포함될 수 있는 비공개 로컬 보고서이므로 접근을 제한하고 커밋하지 않습니다. Ontology 검색만으로 GQL 질의를 입증할 수 없으며 GQL 예시 5행은 승인된 집계 지표가 아닙니다.

이전 `tools.live_demo --track all --scenario Q1`은 기존 사용자 및 상태 규칙을 유지하는 별도의 SQL/Graph Search/웹 실행 흐름입니다.
