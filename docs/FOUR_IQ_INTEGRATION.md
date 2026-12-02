# Four-IQ 통합 설계

**한국어** · [English](FOUR_IQ_INTEGRATION.en.md)

Track 4 데모에서 Fabric IQ, Work IQ, Web IQ, Foundry IQ를 연결하는 권장 설계입니다. Microsoft Learn이 제시한 사전 조건과 이 저장소에서 구현하거나 검증한 통제를 구분합니다.

## 목표 아키텍처

```mermaid
flowchart LR
    U["데모 사용자"] --> A["Track 4 실행기와 Responses API"]

    subgraph T1["Azure 및 Fabric 테넌트"]
        A --> S["Fabric SQL 지표"]
        A --> K1["Ontology 지식 베이스"]
        A --> K2["Work IQ 지식 베이스"]
        A --> G["구체화된 GraphModel GQL"]
        A --> W["Foundry Web Search"]
        K1 --> F["Fabric IQ Ontology"]
    end

    subgraph T2["별도의 Microsoft 365 테넌트"]
        K2 --> M["Work IQ 문서·메일·회의·Teams"]
    end
```

목표는 다음 근거를 한 답변에 결합하는 것입니다.

- **Fabric IQ:** 업무 의미와 엔터티 관계.
- **Fabric SQL:** 반복 실행할 수 있는 승인된 지표 계산.
- **Work IQ:** 로그인한 Microsoft 365 사용자가 접근할 수 있는 업무 맥락.
- **Web IQ:** 날짜가 있는 공개 외부 정보.
- **Foundry IQ:** 구성된 지식 원천의 관리형 검색과 답변 합성.

지식 원천, 조회 활동, 참조, 원천 권한을 처음부터 끝까지 검증하기 전에는 통합이 완료됐다고 설명하지 않습니다.

## 저장소의 현재 상태

| 기능 | 구현 | 검증 상태 |
| --- | --- | --- |
| Fabric Ontology 및 GraphModel | REST로 배포하고 구체화 | 기본 확인에서 노드 유형 14개, 간선 유형 18개, Product 노드 1,200개, Order→Customer 간선 2,003개 확인 |
| Fabric SQL 지표 | Lakehouse SQL 엔드포인트의 고정 Q1–Q5 | Track 1에서 SQL 쿼리 다섯 개의 결과를 로컬 기준값과 대조했고, Track 4도 같은 쿼리를 사용 |
| GraphModel GQL | Track 4가 시나리오별 고정 읽기 전용 관계 쿼리를 실행 | 기존 GraphModel에서 Q1–Q5가 각각 5행 반환. 다섯 원천 결합 답변은 아직 미검증 |
| Track 2 Microsoft 365 | 위임된 Microsoft Graph 검색 및 채널 직접 조회 | 게시 항목 60개와 Q1–Q5 결과를 확인. Teams 검색 인덱스와 제한 사용자 차단은 미검증 |
| 공개 웹 검색 | Foundry Responses API `web_search` | Track 3 공개 시나리오 8개 검증. 현재 Track 4의 다섯 원천 답변은 실행하지 않음 |
| Foundry IQ 지식 베이스 | Search, Work IQ 앱·페더레이션, 지식 베이스 단계별 설정. Track 4는 두 단일 원천 지식 베이스를 각각 호출 | 데모 환경의 Search 미구성. 설정 적용과 지식 베이스 검색 미검증 |
| 네이티브 Fabric Ontology 지식 원천 | 기존 원천을 사용하고 활동·참조·작업 영역·Ontology ID를 확인 | 원천과 지식 베이스를 구성해야 하며 대상 환경 검증 대기 중 |
| 네이티브 Work IQ 지식 원천 | 별도 사용자 인증 및 출처가 확인되는 Work IQ 검색 | 대상 환경에서 원천, 인증, 테넌트 간 설정 모두 미검증 |
| Track 4 통합 답변 | SQL, Ontology, GQL, 네이티브 Work IQ, 웹 근거와 각 인용이 있어야 Responses API로 합성 | 다섯 원천 경로 구현, 전체 실행 미검증 |

독립 Track 4 실행기는 다섯 원천 중 하나라도 없으면 합성을 차단합니다. 지식 베이스를 직접 호출하며 원격 에이전트를 만들지 않습니다. 이전 `tools.live_demo`의 Graph Search 경로와는 별개입니다. [통합 설정](../README.md#3-set-up-one-stage-at-a-time), [Track 4 계약](../track4/contracts.md), [검증 근거](VALIDATION.md)를 참고하세요.

## 1. Fabric IQ: 업무 의미와 관계

Track 1 Lakehouse는 원본 워크숍 CSV 기반 테이블 14개를 갖고, Ontology에는 노드 유형 14개와 간선 유형 18개가 있습니다. 그래프는 `Order -> Customer`, `Payment -> Order`, `CampaignAttribution -> Campaign/Order` 같은 관계를 포함합니다.

### 권장 사용 방식

1. Fabric Ontology 항목을 Foundry IQ의 **Fabric Ontology 지식 원천**으로 등록합니다.
2. 해당 지식 원천을 지식 베이스에서 참조합니다.
3. Track 4가 지식 베이스를 호출합니다. 원격 Foundry 에이전트에 연결하는 방법은 별도의 대안입니다.
4. 승인된 숫자 지표에는 고정 SQL Q1–Q5를 유지합니다.
5. 업무 의미와 관계에는 Ontology 검색을 사용합니다.
6. 별도의 고정 읽기 전용 GQL을 실행하고 쿼리와 반환 행을 표시합니다.

Microsoft Learn은 Ontology 근거 연결과 명시적 그래프 질의를 구분합니다. Ontology 검색 활동은 해당 지식 원천을 사용했음을 보여주지만 구체화된 GraphModel에 GQL을 실행했다는 증거는 아닙니다. Track 4는 직접 GQL 호출을 따로 기록합니다.

### 구성 경계

- Foundry IQ와 Fabric 작업 영역은 같은 Microsoft Entra 테넌트에 있어야 합니다.
- 로그인 계정에는 Fabric 읽기 권한과 적절한 Foundry IQ·Azure AI Search 권한이 필요합니다.
- Fabric Ontology 지식 원천은 공개 Preview입니다. 데이터를 인덱스에 수집하지 않고 실제 데이터를 조회합니다.
- 지식 원천 검색 시 호출자의 액세스 토큰으로 Fabric 권한을 확인합니다.
- GraphModel GQL도 Preview입니다. 공식 Graph REST API는 위임 호출에 Workspace Viewer 역할과 `Workspace.Read.All` 또는 `Workspace.ReadWrite.All` 범위를 요구합니다. 이 환경에서는 기존 Fabric CLI의 `user_impersonation` 위임 토큰으로도 성공했습니다.
- 이 저장소의 그래프는 Decimal 속성을 원본 문자열로 표현합니다. 승인된 계산은 SQL Decimal 값으로 하고 그래프 프로젝션 값은 관계 시연에만 사용합니다.

공식 문서:

- [Foundry IQ에서 Ontology 에이전트 만들기](https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-create-agent-foundry-iq)
- [Fabric Ontology 지식 원천 만들기](https://learn.microsoft.com/en-us/azure/search/agentic-knowledge-source-how-to-fabric-ontology)
- [Fabric GraphModel 쿼리 실행](https://learn.microsoft.com/en-us/rest/api/fabric/graphmodel/items/execute-query%28beta%29)

## 2. Work IQ: 테넌트 간 업무 맥락

Track 2는 별도의 Microsoft 365 테넌트에 게시됩니다. Track 4 Azure 계정을 그 테넌트에 추가하거나 Azure 역할을 할당하는 것만으로는 Track 2 콘텐츠를 검색할 수 없습니다.

네이티브 Work IQ 지식 원천에는 다음이 필요합니다.

- Microsoft 365 테넌트에서 Work IQ 활성화.
- 사용량 기반 과금 계획과 조회 사용자 할당.
- 고객이 소유하는 Microsoft Entra 앱 등록.
- `access_as_user` 위임 범위.
- `WorkIQAgent.Ask` 위임 권한 및 요구되는 테넌트 동의.
- 올바른 페더레이션 자격 증명이 있는 Foundry IQ 서비스 관리 ID.
- 사용자를 로그인시키고 Work IQ API 앱 대상 사용자 어설션을 받는 클라이언트 앱.
- 검색 요청에서 `x-ms-query-work-iq-source-authorization` 헤더로 어설션 전달.

앱 등록과 Foundry IQ 서비스 간 관계는 Microsoft Entra 페더레이션 규칙을 따릅니다.

- 앱과 Foundry IQ 서비스가 같은 테넌트에 있으면 `tenantId`를 생략할 수 있습니다.
- 다른 테넌트라면 앱 등록의 테넌트 ID를 설정합니다.
- 페더레이션 자격 증명 ID는 자격 증명 개체 ID이며 자격 증명 이름이나 Foundry 서비스 주체 ID가 아닙니다.
- Work IQ 지식 원천은 사용자 어설션을 위임 Work IQ 토큰으로 교환하고 로그인 사용자의 Microsoft 365 권한을 적용합니다.

Work IQ 지식 원천은 공개 Preview입니다. Microsoft는 Preview에서 작업 실행과 유사한 기능을 사용할 수 있다고 안내하므로 활성화 전에 접근을 제한하고 거버넌스를 검토합니다. 고정 프롬프트도 접근을 워크숍 폴더로 제한하지 못합니다. 접근 가능한 데이터가 시연에 적절한 격리 사용자만 사용하세요. 검색은 40~60초 이상 걸릴 수 있으므로 시간 제한이 필요합니다.

### Microsoft 365 로그인 방식

| 방식 | 장점 | 제약 |
| --- | --- | --- |
| 별도 Track 2 게시자 로그인 | 워크숍 문서와 사서함 콘텐츠를 게시한 계정 사용 | 로그인 계정 두 개와 명시적 계정 선택이 필요. Azure 계정과 M365 계정을 동일인으로 간주하지 않음 |
| Azure 테넌트 사용자를 Track 2에 초대 | 여러 서비스에서 하나의 데모 계정을 사용할 가능성 | 게스트는 명시적으로 공유한 데이터만 볼 수 있음. 네이티브 Work IQ의 게스트 및 테넌트 간 동작은 검증 필요 |

Microsoft Graph 메일 검색 문서에 따르면 사용자는 자신의 사서함만 검색할 수 있고 위임된 다른 사서함은 검색할 수 없습니다. 로그인 사용자 기준으로 검색하고 항목 권한을 적용합니다. 이는 게스트 또는 다른 테넌트에서 네이티브 Work IQ가 어떻게 동작하는지까지 보장하지 않습니다. 테넌트 간 Work IQ 동작은 시연 전에 별도로 검증해야 합니다.

공식 문서:

- [Work IQ 지식 원천 만들기](https://learn.microsoft.com/en-us/azure/search/agentic-knowledge-source-how-to-work-iq)
- [조직에서 Work IQ API 활성화](https://learn.microsoft.com/en-us/microsoft-365/copilot/extensibility/work-iq/enable-work-iq)
- [Microsoft Search API](https://learn.microsoft.com/en-us/graph/api/resources/search-api-overview)
- [Outlook 메시지 검색](https://learn.microsoft.com/en-us/graph/search-concept-messages)

## 3. Web IQ: 공개 외부 정보

공개 상태, 서비스 공지, 게시된 가이드는 기존 Track 3 Foundry Web Search 경로를 사용합니다. 공개 검색 프롬프트에 내부 고객, 주문, 캠페인, 사서함, Teams 또는 Graph 식별자를 넣지 않습니다.

각 공개 출처에서 다음을 표시합니다.

- 출처 URL.
- 게시 시각 또는 조회 시각.
- 상태 공지, 정책 안내, 뉴스 기사 중 어떤 자료인지.
- 어떤 내부 주장을 뒷받침할 수 있고 어떤 주장은 뒷받침할 수 없는지.

공개 결제 서비스 공지는 특정 내부 주문의 근본 원인을 입증하지 않습니다.

## 4. Foundry IQ: 관리형 검색과 합성

Track 4 실행기는 전용 Foundry IQ 지식 베이스에서 Fabric Ontology와 Work IQ를 검색하고 고정 Fabric SQL과 GQL을 실행하며 Web Search 인용을 수집합니다. 다섯 근거를 Responses API에 전달하고 원천이 확인되는 활동과 참조 인용을 요구합니다. 구성된 지식 베이스를 호출해 두 네이티브 검색과 결합 답변을 검증해야 합니다. 이전 검증은 SQL과 웹만 포함했습니다.

SQL Q1–Q5와 읽기 전용 GQL은 합성 전 명시적으로 수집하는 근거입니다. 에이전트에 지식 베이스를 연결했다고 해서 특정 도구나 그래프 탐색을 답변에 사용했다는 뜻은 아닙니다. 각 전용 지식 베이스에는 해당 원천 하나만 있어야 합니다. Ontology 지식 베이스에 Work IQ를 추가하면 사전 점검이 차단됩니다.

Work IQ 검색을 검증할 때 확인할 항목:

- `activity.type == "workIQ"`.
- 일치하는 `knowledgeSourceName`.
- `references.type == "workIQ"`.
- 인용한 원천 데이터와 대상 링크.
- 로그인한 사용자.
- 성공 또는 원천별 `400`, `206`, `502` 실패.

## 5. 구현 및 검증 순서

1. **사전 조건 확인**\
   Azure/Fabric 테넌트와 별도 Microsoft 365 테넌트를 확인합니다. Preview 대상 여부, 지원 지역, 과금, 라이선스, 동의 및 데모 사용자를 확인합니다. Foundry IQ 서비스와 Fabric 작업 영역이 같은 테넌트에 있는지 검증합니다.

2. **Fabric 지식 원천 만들기**\
   OneLake 카탈로그 또는 Azure AI Search REST/SDK로 기존 Ontology를 선택하고 실행기 전용 지식 베이스를 만듭니다. 알려진 엔터티와 관계를 질의하고 검색 활동 및 답변 인용을 SQL·GQL 근거와 대조합니다.

3. **Work IQ 지식 원천 만들기**\
   Work IQ를 활성화하고 과금 계획에 사용자를 할당합니다. 고객 앱을 등록하고 위임 권한에 동의합니다. 앱에 Foundry IQ 관리 ID의 페더레이션 자격 증명을 구성합니다. 지정 M365 사용자를 인증해 앱 대상 어설션을 전달합니다. 알려진 워크숍 문서로 활동 및 `workIQ` 참조를 검증합니다. 검증할 수 없거나 접근 불가인 결과는 캐시로 대신하지 않습니다.

4. **통합하고 시연하기**\
   원천별 성공, 근거 없음, 실패 및 생략 상태를 표시합니다. SQL 사실, 그래프 사실, Work IQ 인용, 공개 웹 인용, 모델 합성을 구분합니다. 시간 제한과 일부 원천만 응답한 경우의 동작을 명확히 표시합니다. 근거 또는 인용을 하나라도 빠뜨리면 독립 실행의 합성이 차단되는지 확인합니다.

5. **안전 검사 실행**\
   허용된 사용자와 제한 사용자로 각각 질의합니다. 만료, 잘못된 형식, 누락 사용자 어설션을 검사합니다. 원천 장애와 지식 베이스 부분 응답을 검사합니다. Q1–Q5 계산 및 인용을 반복 확인하고 공개 Web Search로 내부 자료가 전달되지 않는지 확인합니다.

## 시연 결과 기준

원천에 연결된 답변은 다음을 모두 보여줄 수 있을 때 시연합니다.

- 실제 사용한 원천.
- 로그인한 사용자와 실제 접근 범위.
- 현재 실행의 질의 또는 검색 활동.
- 원천 참조 또는 추적 ID.
- SQL 분모 및 지표 주의 사항.
- 공개 인용의 적용 범위.
- 명확한 실패 및 근거 없음 상태.

권한을 할당했다고 해서 통합된 것은 아닙니다. 이전에 검증한 답변은 Fabric SQL과 공개 웹 근거만 결합했습니다. 별도의 그래프 질의와 Microsoft 365 검사는 그 답변에서 해당 근거를 사용했다는 의미가 아닙니다. 새로운 다섯 원천 Track 4 경로는 지식 베이스를 구성하고 대상 테넌트에서 Ontology와 Work IQ 검색을 검증해야 합니다.
