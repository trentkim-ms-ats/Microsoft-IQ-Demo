# Four-IQ 통합 설계

**한국어** · [English](FOUR_IQ_INTEGRATION.en.md)

Track 4 데모에서 Fabric IQ, Work IQ, Web IQ, Foundry IQ를 연결하는 권장 설계입니다. Microsoft Learn이 제시한 사전 조건과 이 저장소에서 구현하거나 검증한 통제를 구분합니다.

[A/B 분리 구성](SETUP.md#split-search-tenant)에서는 Fabric·Azure AI Search·검색 계획 모델을 B에 두고, 웹·최종 답변 모델과 M365는 A에 유지합니다. 아래 그림의 구역은 서비스 묶음이며 모든 모델이 같은 테넌트에 있어야 한다는 뜻은 아닙니다.

## 목표 아키텍처

```mermaid
flowchart LR
    U["데모 사용자"] --> C["Track 4 클라이언트"]
    C --> A["원격 Foundry Prompt Agent · 고정 버전"]

    subgraph T1["관리자 M365 테넌트 하나"]
        A -->|"서버 측 네이티브 MCP"| KB["5원천 Foundry IQ KB · Search Basic"]
        KB --> S["SQL Fabric Data Agent → Lakehouse"]
        KB --> G["Graph Fabric Data Agent → GraphModel"]
        KB --> O["Fabric Ontology Knowledge Source"]
        KB --> W["Work IQ Knowledge Source"]
        KB --> E["Web Knowledge Source"]
        O --> F["Fabric IQ Ontology"]
        W --> M["Microsoft 365 · AdilE"]
        E --> P["공개 웹"]
    end
    KB -->|"네이티브 grounding"| A
    A --> R["반환 형식·호출 검증 · 근거 한계 → 검토용 답변"]
```

목표는 다음 근거를 한 답변에 결합하는 것입니다.

- **Fabric IQ:** 업무 의미와 엔터티 관계.
- **Fabric SQL:** 반복 실행할 수 있는 승인된 지표 계산.
- **Work IQ:** 로그인한 Microsoft 365 사용자가 접근할 수 있는 업무 맥락.
- **Web IQ:** 날짜가 있는 공개 외부 정보.
- **Foundry IQ:** 구성된 지식 원천의 관리형 검색과 답변 합성.

지식 원천, 조회 활동, 참조, 원천 권한을 처음부터 끝까지 검증하기 전에는 통합이 완료됐다고 설명하지 않습니다.

## 구현과 환경별 검증 상태(2026-12-03 문서 정리)

과거 서비스 근거는 [2026-11-30 승인 환경 기록](VALIDATION.md#post-login-verification)이며, 현재 교체 B 환경을 다시 조회한 결과가 아닙니다. 현재 환경에는 실제 B 구독이 선택됐지만 용량 연결 공유 작업 영역과 Work IQ 과금·동의 등 전제조건이 남아 있습니다.

| 기능 | 구현 | 과거 승인 환경 | 현재 교체 B 환경 |
| --- | --- | --- | --- |
| Fabric Ontology 및 GraphModel | REST 배포·구체화 | 노드 유형 14개·간선 유형 18개, Product 1,200개·Order→Customer 2,003개 확인 | 공유 작업 영역 미지정, 재검증 대기 |
| Fabric SQL 지표 | 고정 Q1–Q5 | SQL 다섯 개를 기준값과 대조 | 재검증 대기 |
| GraphModel GQL | 시나리오별 고정 관계 쿼리 | Q1–Q5 각각 5행 | 재검증 대기 |
| Track 2 Microsoft 365 | Graph 검색·채널 직접 조회, 정정 게시본 | 과거 원본 항목 60개와 Q1–Q5 확인. Teams 검색 인덱스 미검증 | A의 과거 게시물은 보존. 현재 데모는 AdilE 기능 확인만 포함하며 접근 제어는 구현·검증하지 않음 |
| 공개 웹 검색 | Responses `web_search` | Track 3 공개 시나리오 8개 통과 | A 모델 유지, 이번 수정에서 재실행하지 않음 |
| Foundry IQ 지식 베이스 | Search·앱·페더레이션·통합 KB/과거 분리 경로 | 승인된 Search Basic과 과거 Ontology KB 생성·조회 확인 | 새 단일 테넌트 통합 KB의 실제 배포·검색은 별도 검증 필요 |
| 네이티브 Fabric Ontology | 활동·참조·작업 영역·Ontology ID 검사 | Q1 네이티브 참조 1개와 데이터 행 확인 | 새 B에서 재검증 대기 |
| 네이티브 Work IQ | 별도 비관리자 사용자로 검색 | 인증·다섯 원천 합성 미실행 | 활성화·권한·과금 설정 및 검증 대기 |
| Track 4 통합 답변 | 다섯 원천과 각 인용이 있어야 합성 | 전체 Q1–Q5 미완료 | 전체 Q1–Q5 미완료 |

위 표는 과거 환경의 기록입니다. 현재 기본 구현은 Foundry Prompt Agent를 **KB 네이티브 MCP에 직접 연결**하며 SQL·GQL도 두 Data Agent 원천을 통해 같은 KB에 포함합니다. 별도 App Service·자체 MCP 서버는 없습니다. CLI는 조회하지 않으며 반환되지 않은 기록은 미검증입니다. 네이티브 grounding만으로 전체 표·원천별 활동을 입증하지 않으며 Work IQ assertion 전달도 별도 검증 항목입니다. 새 배포·검색 성공을 과거 영수증이나 로컬 테스트로 주장하지 않습니다. [구조·사용법](../track4/README.md#foundry-에이전트-구조와-사용법), [계약](../track4/contracts.md), [검증 근거](VALIDATION.md)를 참고하세요.

## 1. Fabric IQ: 업무 의미와 관계

Track 1 Lakehouse는 원본 워크숍 CSV 기반 테이블 14개를 갖고, Ontology에는 노드 유형 14개와 간선 유형 18개가 있습니다. 그래프는 `Order -> Customer`, `Payment -> Order`, `CampaignAttribution -> Campaign/Order` 같은 관계를 포함합니다.

### 권장 사용 방식

1. Fabric Ontology 항목을 Foundry IQ의 **Fabric Ontology 지식 원천**으로 등록합니다.
2. 해당 지식 원천을 지식 베이스에서 참조합니다.
3. 원격 Foundry Prompt Agent에 KB 네이티브 MCP를 프로젝트 관리 ID로 직접 연결하고 승인된 사용자 문맥으로 호출합니다.
4. Lakehouse SQL Data Agent를 같은 KB에 연결합니다. 전체 표·실행 기록이 제공되지 않으면 고정 Q1–Q5 수치 검증은 미검증입니다.
5. 업무 의미와 관계에는 Ontology 검색을 사용합니다.
6. GraphModel Data Agent도 같은 KB에 연결하고 GQL 예제 템플릿·반환 행·실행 추적 한계를 표시합니다.

Ontology 활동은 GraphModel GQL 실행의 증거가 아닙니다. 새 경로는 별도 Graph Data Agent의 원천 ID를 사전 점검하며 네이티브 grounding만으로 구조화된 결과·실행을 입증하지 않습니다. Data Agent가 생성하는 쿼리의 템플릿을 실제 고정 GQL이라고 주장하지 않습니다.

### 구성 경계

- Foundry IQ 지식 베이스를 제공하는 **Azure AI Search**와 Fabric 작업 영역은 같은 Microsoft Entra 테넌트에 있어야 합니다. 웹·최종 답변 모델까지 같은 테넌트일 필요는 없습니다.
- 로그인 계정에는 Fabric 읽기 권한과 적절한 Foundry IQ·Azure AI Search 권한이 필요합니다.
- Fabric Ontology 지식 원천은 공개 Preview입니다. 데이터를 인덱스에 수집하지 않고 실제 데이터를 조회합니다.
- 지식 원천 검색 시 호출자의 액세스 토큰으로 Fabric 권한을 확인합니다.
- GraphModel GQL도 Preview입니다. 공식 Graph REST API는 위임 호출에 Workspace Viewer 역할과 `Workspace.Read.All` 또는 `Workspace.ReadWrite.All` 범위를 요구합니다. 이 환경에서는 기존 Fabric CLI의 `user_impersonation` 위임 토큰으로도 성공했습니다.
- 이 저장소의 그래프는 Decimal 속성을 원본 문자열로 표현합니다. 승인된 계산은 SQL Decimal 값으로 하고 그래프 프로젝션 값은 관계 시연에만 사용합니다.

공식 문서:

- [Foundry IQ에서 Ontology 에이전트 만들기](https://learn.microsoft.com/en-us/fabric/iq/ontology/how-to-create-agent-foundry-iq)
- [Fabric Ontology 지식 원천 만들기](https://learn.microsoft.com/en-us/azure/search/agentic-knowledge-source-how-to-fabric-ontology)
- [Fabric GraphModel 쿼리 실행](https://learn.microsoft.com/en-us/rest/api/fabric/graphmodel/items/execute-query%28beta%29)

## 2. Work IQ: 단일·다중 테넌트 업무 맥락

Track 2는 Azure/Fabric과 같은 Microsoft 365 테넌트에 게시할 수 있으며 기존 별도 테넌트 구성도 지원합니다. 위 그림의 구역은 서비스 경계이며 서로 다른 디렉터리가 필수라는 뜻은 아닙니다. 동일 테넌트여도 Azure 역할만으로 Track 2 콘텐츠를 검색할 수 없습니다. Azure 운영자·게시자·관리자는 권한에 따라 같은 계정을 사용할 수 있지만 Work IQ 조회 사용자는 별도의 비관리자로 유지하고 네 로그인 캐시를 분리합니다.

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

단일 KB의 Track 4는 네이티브 `web` Knowledge Source를 사용하며 Track 3의 별도 Foundry Web Search 경로는 유지합니다. 공개 검색 입력은 합성 데모의 일반 주제로 제한하며 조회된 내부 고객·주문·사서함·Teams 식별자나 지표를 웹에 보내지 않도록 지시합니다. 이 지시는 서비스 수준의 데이터 유출 방지 통제가 아니므로 실제 민감한 데이터로 확장하기 전에 별도 정책 검토가 필요합니다.

각 공개 출처에서 다음을 표시합니다.

- 출처 URL.
- 게시 시각 또는 조회 시각.
- 상태 공지, 정책 안내, 뉴스 기사 중 어떤 자료인지.
- 어떤 내부 주장을 뒷받침할 수 있고 어떤 주장은 뒷받침할 수 없는지.

공개 결제 서비스 공지는 특정 내부 주문의 근본 원인을 입증하지 않습니다.

## 4. Foundry IQ: 관리형 검색과 합성

승인된 `track4-agent`는 기존 답변 계정 아래 프로젝트·시스템 ID·최소 역할·네이티브 MCP 연결·원격 Prompt Agent와 `FOUNDRY_IQ_AGENT_KNOWLEDGE_BASE`의 SQL·Graph Data Agent, Ontology·Work IQ·Web을 준비합니다. Foundry가 KB 네이티브 MCP를 직접 실행하고 같은 에이전트가 답변합니다. CLI의 `tools.foundry_knowledge.retrieve`·직접 SQL/GQL·별도 합성 모델 호출은 없습니다. Search 사용자 문맥은 Agent Service가 전달하지만 별도 Work IQ assertion 지원과 원천별 실행/지표 검증은 미검증입니다.

KB에는 `fabricOntology`, `workIQ`, `web` 하나씩과 서로 다른 `fabricDataAgent` 둘이 정확히 있어야 합니다. 다섯 원천 모두 `alwaysQuerySource`·`failOnError`를 사용하며 원천 이름·활동·참조·Data Agent ID를 대조합니다. 오류·빈 근거는 합성을 차단하며 명시된 비차단 문서 길이 경고만 보존해 허용합니다. Web은 서비스의 구조화된 요약 근거이며, SQL은 전체 수치 계약을 유지합니다.

기존 3원천 KB는 덮어쓰지 않고 새 이름으로 5원천 KB를 준비합니다. 과거 직접 실행은 `--legacy-direct` 진단 전용으로만 보존하며 전체 데모 통과에서 제외합니다. 로컬 검사는 실서비스 성공이 아니고 기존 Fabric 용량·Ontology 오류를 해결했다고 주장하지 않습니다. [공식 Data Agent 원천 계약](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-fabric-data-agent)과 [함수 도구 계약](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/function-calling)을 따릅니다.

Work IQ 검색을 검증할 때 확인할 항목:

- `activity.type == "workIQ"`.
- 일치하는 `knowledgeSourceName`.
- `references.type == "workIQ"`.
- 활동에 연결된 비어 있지 않은 참조 본문. 구조화 인용 메타데이터가 없다는 이유만으로 실패하지 않음.
- `citationMetadataStatus`의 제공 여부. 제공된 인용의 필터링·안전한 HTTPS 링크는 검증하되 본문 링크로 인용 플래그를 추정하지 않음.
- 로그인한 사용자.
- 성공 또는 원천별 `400`, `206`, `502` 실패.

`[workiq-N]`은 Work IQ가 반환한 본문 발췌를 가리킵니다. 원본 문서의 독립 검증과 서비스 조회 성공은 별개이며, [문서의 구조화 인용 예시](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-work-iq#work-iq-specific-response-fields)를 모든 정상 응답의 필수 조건으로 적용하지 않습니다. 자세한 판정은 [응답 계약](../track4/contracts.md)을 따릅니다.

## 5. 구현 및 검증 순서

1. **사전 조건 확인**\
   단일 테넌트에서는 Azure/Fabric과 Microsoft 365 테넌트 ID를 같은 UUID로 설정합니다. 기존 다중 테넌트에서는 각 ID를 고정합니다. Preview 대상 여부, 지원 지역, 과금, 라이선스, 동의 및 별도 비관리자 조회 사용자를 확인합니다. Foundry IQ 지식 베이스의 Azure AI Search와 Fabric 작업 영역은 반드시 같은 테넌트에 있어야 합니다.

2. **Fabric 지식 원천 만들기**\
   OneLake 카탈로그 또는 Azure AI Search REST/SDK로 기존 Ontology를 선택하고 실행기 전용 지식 베이스를 만듭니다. 알려진 엔터티와 관계를 질의하고 검색 활동 및 답변 인용을 SQL·GQL 근거와 대조합니다.

3. **Work IQ 지식 원천 만들기**\
   Work IQ를 활성화하고 과금 계획에 사용자를 할당합니다. 고객 앱을 등록하고 위임 권한에 동의합니다. 앱에 Foundry IQ 관리 ID의 페더레이션 자격 증명을 구성합니다. 지정 M365 사용자를 인증해 앱 대상 어설션을 전달합니다. 알려진 워크숍 문서로 활동 및 `workIQ` 참조를 검증합니다. 검증할 수 없거나 접근 불가인 결과는 캐시로 대신하지 않습니다.

4. **통합하고 시연하기**\
   원천별 성공, 근거 없음, 실패 및 생략 상태를 표시합니다. SQL 사실, 그래프 사실, Work IQ 인용, 공개 웹 인용, 모델 합성을 구분합니다. 시간 제한과 일부 원천만 응답한 경우의 동작을 명확히 표시합니다. 근거 또는 인용을 하나라도 빠뜨리면 독립 실행의 합성이 차단되는지 확인합니다.

5. **안전 검사 실행**\
   설정된 데모 사용자로 질의합니다. 만료, 잘못된 형식, 누락 사용자 어설션을 검사합니다. 원천 장애와 지식 베이스 부분 응답을 검사합니다. Q1–Q5 계산 및 인용을 반복 확인하고 공개 Web Search로 내부 자료가 전달되지 않는지 확인합니다.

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
