# Track 4 · Foundry IQ

**한국어** · [English](README.en.md)

Track 4의 기본 경로는 **Foundry 프로젝트에 등록된 원격 Prompt Agent → `knowledge_base_retrieve` 도구 → 다섯 원천 KB → 같은 에이전트의 답변**입니다. SQL과 GQL도 네이티브 Fabric Data Agent 지식 원천을 거치며 로컬 실행기가 직접 SQL/GQL을 실행하거나 별도 모델로 합성하지 않습니다. 2026-12-08 승인된 `gpt-6.1-sol`/에이전트 v4 시험은 Q1–Q5 최종 답변을 복구했고, **2026-12-09 사용자 지시로 `.env`의 기본 모델/에이전트도 이 버전으로 전환했습니다.** 이후 원래 조회 사용자 Q1에 Ontology 링크의 CSV 집계가 일부 반환됐지만 SQL Data Agent 실행·Graph 관계·내부 업무 정책 근거는 여전히 검증되지 않아 전체 데모는 미완료입니다. 기존 모델/v3은 Azure에 보존합니다. [최신 결과](../docs/VALIDATION.md)를 참고하세요.

[응답 계약](contracts.md), [데모 지표 및 응답 정책](knowledge/definitions.md)을 함께 참고하세요. 실제 원격 에이전트 정의·도구·지침은 [`tools/foundry_agent.py`](../tools/foundry_agent.py)에 있습니다. [기존 지침 예시](agent-instructions.txt)는 열람용입니다.

## Foundry 에이전트 구조와 사용법

```mermaid
flowchart LR
    U["데모 사용자"] --> C["Track 4 클라이언트"]
    C -->|"이름·버전 고정 agent_reference"| A["Foundry 원격 Prompt Agent"]
    A -->|"서버 측 knowledge_base_retrieve"| KB["새 5원천 Foundry IQ KB · 네이티브 MCP"]
    KB --> S["SQL Fabric Data Agent"]
    KB --> G["Graph Fabric Data Agent"]
    KB --> O["Fabric Ontology"]
    KB --> W["Work IQ"]
    KB --> E["공개 Web"]
    S --> L["기존 Lakehouse · SQL"]
    G --> M["기존 GraphModel · GQL"]
    KB -->|"네이티브 grounding"| A
    A -->|"같은 에이전트의 답변 JSON"| V["반환 형식·호출 검증 · 근거 한계 표시"]
    V --> R["사람이 검토할 답변·비공개 보고서"]
```

등록된 Prompt Agent가 **Foundry IQ KB의 네이티브 MCP를 직접 실행**합니다. 주소는 `https://<search>.search.windows.net/knowledgebases/<five-source-kb>/mcp?api-version=2026-11-01-preview`입니다. 자체 MCP 서버·App Service·호스팅 쿼터·어댑터 OAuth 앱은 필요하지 않습니다. CLI는 승인된 쿼리 사용자로 Q1–Q5를 제출하고 정확히 허용된 MCP 요청만 승인한 뒤 반환 출력만 검증·저장합니다. 로컬 KB 조회나 `function_call_output`은 없으며 최종 답변도 같은 Foundry 에이전트가 생성합니다.

네이티브 승인 응답은 [공식 Prompt Agent 예제](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/model-context-protocol)처럼 **동일한 `conversation`**으로 보냅니다. 먼저 해당 대화의 항목을 읽어 검증한 원래 승인 요청이 저장돼 있는지 확인합니다. 이미 저장돼 있고 ID·서버·도구·인자가 같으면 승인 결정만 보냅니다. 완전한 조회에서 원래 요청이 없는 경우에만 그 요청과 결정을 함께 전달합니다. 기존 v3에서는 요청 부재로 400이었으나 새 v4에서는 이미 저장돼 있어 무조건 재전송할 수 없습니다. 부분/잘못된 조회나 변경·중복·이미 결정된 승인은 실행 전에 차단합니다. `previous_response_id`와 혼용하지 않으며 에이전트 이름·버전과 승인 검사를 유지합니다.

**Foundry 화면에서 `approval responses but weren't passed as input` 오류가 날 때:** 승인 거부나 Search 권한 오류가 아니라 승인 응답에 대응하는 원래 MCP 요청을 실행 입력에서 찾지 못했다는 뜻입니다. 위 보완은 이 저장소 CLI의 요청 구성에만 적용되며 Foundry Playground의 자동 승인 처리를 수정하지 않습니다. 새 대화에서 다시 시도할 수 있지만 이 환경에서는 새 대화만으로 해결되지 않았습니다. 현재 재실행은 `python3 -m wizard track4 --scenario Q1`을 사용합니다. 2026-12-08 10:33 UTC 실제 조회 사용자로 같은 내부 실행 경로의 원본 요청·승인 ID 일치와 MCP 완료를 재확인했습니다. 승인 ID 하나를 다른 대화에 복사하거나 `require_approval`을 꺼서 우회하지 마세요. 이 기록은 기존 모델/v3의 관측입니다. 새 모델/v4 시험은 최종 답변을 복구했지만, 그것이 SQL·내부 원천 근거까지 확보했다는 뜻은 아닙니다.

프로젝트 연결은 `ProjectManagedIdentity`, `RemoteTool`, Search audience `https://search.azure.com/`, `metadata.ApiType=Azure`를 사용하며 다른 프로젝트에 공유하지 않습니다(`isSharedToAll=false`). 프로젝트 시스템 관리 ID에는 **기존 Search 서비스 범위의 Search Index Data Reader**, 쿼리 사용자와 운영자에는 **해당 프로젝트 범위의 Foundry User**를 부여합니다. 프로젝트 Conversations/Responses API는 실제로 `agents/write`를 요구하므로 엔드포인트 호출용 Foundry Agent Consumer만으로는 403이 발생합니다. Foundry User에는 프로젝트 내 에이전트 작성 권한도 포함되며 구독·상위 계정 권한이나 디렉터리 관리자 역할은 부여하지 않습니다. ARM Owner만으로 Foundry 데이터-plane 권한이 생기지도 않습니다. 사용자 Foundry 토큰으로 호출하면 [Agent Service가 별도의 Search 원천 사용자 토큰을 전달](https://learn.microsoft.com/azure/foundry/agents/how-to/foundry-iq-connect#pass-per-user-authorization-tokens-to-foundry-iq)합니다. 작업 인증과 원천 권한 검사는 별개입니다.

**Work IQ 인증 경계:** [Work IQ는 고객 앱 audience의 사용자 assertion](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-work-iq#enforce-permissions-at-query-time)을 `x-ms-query-work-iq-source-authorization`에 요구합니다. Search 사용자 토큰이 이를 대신하지 않습니다. 현재 네이티브 CLI는 이 assertion을 전달하지 않으며 자동 전달 지원은 입증되지 않았습니다. 토큰을 structured inputs에 넣는 예제는 [자격 증명을 넣지 말라는 보안 경고](https://learn.microsoft.com/azure/foundry/agents/how-to/structured-inputs)와 충돌하므로 사용하지 않습니다. 토큰을 모델 메시지·공유 연결·`.env`·보고서에 넣어 우회하지 않습니다.

별도 `python3 -m wizard track4-direct --scenario Q1 </dev/null`은 기존 사용자 로그인·동의만 사용하여 Work IQ 단독, 원래 5원천 순으로 KB를 직접 조회합니다. 동일한 비관리자 사용자에 대한 Search 토큰과 Work IQ assertion을 검증해 각각의 헤더로 전달하며, 원천 활동과 반환 근거를 검사합니다. KB나 에이전트를 변경하지 않습니다. 이 명령은 Agent·MCP 호출이나 에이전트의 최종 답변이 아니며 전체 데모 수용 성공으로 기록하지 않습니다. 원본 문서 접근도 별도 확인이 필요합니다. 로그인·동의·권한이 없으면 중단합니다.

새 KB `FOUNDRY_IQ_AGENT_KNOWLEDGE_BASE`에는 Ontology·Work IQ·Web과 서로 다른 두 `fabricDataAgent` 원천이 있습니다. SQL Data Agent는 기존 Lakehouse 하나, Graph Data Agent는 기존 GraphModel 하나만 게시합니다. 기존 3원천 `FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE`는 보존하며 새 KB 이름과 같으면 거부합니다.

1. 기존 Track 1·Search 계획 모델·Work IQ를 준비하고 변경된 프로젝트·최소 역할 범위를 검증합니다. 기존 F2·Search·모델·Work IQ 공개 클라이언트·과금은 보존합니다.
2. `provision_track4_agent --apply`가 필요한 경우 기존 답변 계정의 프로젝트 관리/시스템 ID를 활성화하고 `iq-track4` 프로젝트, 최소 역할, 네이티브 연결, Data Agent 두 개, 5원천 KB, 에이전트를 생성·조회 확인합니다. 충돌하는 기존 리소스를 덮어쓰지 않습니다. 확인된 ID와 진행 중 Fabric 작업 ID만 비밀이 아닌 `.env`에 저장합니다.
3. **승인된 비관리자 쿼리 사용자**의 Foundry 로그인과 기존 Fabric 항목·Data Agent 접근 권한을 확인합니다. 전용 workspace 전체 읽기가 승인됐다면 `python3 -m wizard fabric-query-access </dev/null`로 계획을 보고 같은 명령에 `--apply`를 추가해 기존 사용자를 Viewer로 등록합니다. [범위·전제조건·항목별 공유 대안](../docs/SETUP.md#fabric-query-access)을 확인하세요. 관리자 토큰으로 사용자 원천 권한을 대체하거나 MFA·동의를 우회하지 않습니다. Work IQ assertion 전달 여부는 별도의 실제 실행 검증 항목입니다.
4. 메타데이터 사전 점검, Q1, Q1–Q5를 실행합니다. 실제 실행 전 조회 사용자로 게시 SQL Data Agent 주문 건수 진단을 호출하며 도구 오류, 오류 문구, 인식 가능한 결과 증거가 없으면 중단합니다. CSV뿐 아니라 JSON 결과 파일 참조, 구조화된 `order_count` 행 또는 명시적인 텍스트 값도 인식합니다. 다른 표현은 미확인으로 차단할 수 있습니다. 이 추가 호출은 추론 비용을 유발할 수 있습니다. 반환 증거만으로 SQL 결과나 Foundry/Search 성공이 증명되지는 않습니다. 메타데이터 preflight는 진단을 실행하지 않습니다.

새 SQL 에이전트 생성 시 staging의 사용 가능한 테이블 ID 14개를 선택하고 공식 Publish API를 호출합니다. 이 신규 생성 경로는 모의 API로 검증됐으며 실제 신규 에이전트 검증은 필요합니다. 쓰기 결과가 불확실하면 중단하고 재시도하지 않습니다. 기존 에이전트는 자동으로 덮어쓰거나 재게시하지 않습니다. 실패 시 `python3 -m wizard fabric-mcp-permissions --sql-probe order-count </dev/null`로 두 사용자를 비교합니다.

```bash
python3 -m tools.provision_track4_agent
# 변경된 Azure 배포 범위를 검토·검증한 뒤:
python3 -m tools.provision_track4_agent --apply --confirm-tenant "$APPROVED_M365_TENANT_ID"
python3 -m wizard preflight
python3 -m wizard track4 --scenario Q1
python3 -m wizard track4
python3 -m wizard track4-diagnose
python3 -m wizard track4-sources --model gpt-6.1-sol --agent-version 4
python3 -m wizard track4-source-trial --model gpt-6.1-sol --agent-version 4 --source-variant medium
```

원천 시험의 기본은 읽기 전용 계획이며 명시적 `--apply`만 임시 변경·같은 에이전트 Q1·ETag 원복을 수행합니다. `--source-variant sql-only`는 기존 SQL 원천만 임시로 남기고, `sql-only-operator`는 같은 시험의 호출 계정만 운영자로 바꾸는 진단 대조군입니다. `graph-only`·`graph-only-operator`도 기존 Graph 원천에 같은 대조를 수행합니다. 모두 원래 5원천을 복원하며 기본 조회 사용자를 대체하지 않습니다. 초기 대조에서는 조회 사용자 오류와 Lakehouse 메타데이터 401을 함께 확인했습니다. **2026-12-09 사용자 승인 후 Viewer 등록으로 메타데이터 접근은 복구됐지만 SQL-only와 원래 5원천 Q1은 여전히 `400 tool_user_error`였습니다. 사용자 용량 재시작 뒤에도 SQL은 조회 사용자 실패 → 운영자 실제 행 → 조회 사용자 실패, Graph도 조회 사용자 실패 / 운영자 실제 행으로 재현됐습니다.** 역할 등록·재시작·운영자 성공만으로 SQL/전체 데모 복구를 선언하지 않습니다.

`ontology-only`, `workiq-only`, `web-only`, `without-workiq`, `sql-graph`, `ontology-web`도 진단용 원천 부분집합입니다. `--scenario Q2`처럼 기존 질문을 지정할 수 있습니다. 적용 중에는 공유 KB가 임시로 바뀌므로 다른 사용자의 호출에 영향을 줄 수 있습니다. 매 실행 후 `rollbackStatus`를 확인하고, 동시 변경으로 원복이 차단되면 저장된 before/proposed 정의를 검토하세요. 원천 부분집합의 응답은 5원천 수용 검증이 아닙니다.

`--source-variant instructions --scenario Q2`는 KB의 검색 지침만 임시로 바꿔 수치 질의에서 SQL을 지표 원천으로 우선하고 불필요한 원천 확장을 줄이는 진단입니다. `ticket_orders`는 SQL의 `complaint_orders`와 다른 지표라고 명시합니다. 에이전트 정의를 바꾸거나 전체 5원천 성공을 증명하지 않으며, 원격 실행 결과와 `rollbackStatus`를 확인해야 합니다.

원천 진단의 `--agent-version`은 저장된 기본 버전이 아니라 지정한 버전을 먼저 엄격히 검사합니다. 일반 실행은 계속 저장된 `FOUNDRY_AGENT_VERSION`을 사용합니다. 정의가 다르면 지침이나 도구 내용 대신 불일치 필드명과 알려진 승인 정책 충돌을 표시하고 실행을 중단합니다. 번호만 변경해서 검사를 우회하지 마세요.

사용자 친화적인 별도 후보 지침은 `python3 -m tools.provision_track4_agent --preview-json-markdown`으로 로컬에서만 확인합니다. JSON의 `scenarioId`와 `answer`는 유지하고 `answer`에만 Markdown을 요청하며, 기존 인용·Q2 지표·도구 승인 규칙은 그대로입니다. 이 명령은 버전 생성이나 핀 변경을 하지 않습니다. 향후 별도 등록·확인된 버전을 사용할 때만 `FOUNDRY_AGENT_VERSION`과 `FOUNDRY_AGENT_INSTRUCTION_PROFILE=json-markdown`을 명시적으로 함께 선택해야 하며 엄격한 정의 검증은 유지됩니다. 현재 이 프로필의 게시·프로비저닝 경로는 비활성화되어 있습니다. 기본 `legacy`는 기존 v7 정의를 유지합니다.

2026-12-12 확인한 v6의 MCP 설정은 `require_approval=never`이며 현재 실행기는 도구 실행 전 요청을 검사할 수 있는 `always`를 요구합니다. v6 지침에도 Q2 불만 지표 구분이 없습니다. 단순히 정의를 일치시키면 실행 전 검사를 건너뛰므로 허용하지 않습니다. `tools.provision_track4_agent --repair-agent-from 6 --apply --confirm-tenant <tenant-id>`는 검토한 v6 정의와 기존 프로젝트·연결을 확인한 후 승인 필수 및 Q2 지침을 적용한 버전을 생성하거나 재사용하고, 확인된 버전만 기존 `.env` 핀과 비교하여 교체합니다. 역할, Fabric Data Agent, KB 및 이전 버전은 바꾸지 않습니다. 생성 응답이 불확실하면 재시도하지 말고 기존 버전 목록을 먼저 확인하세요.

SQL-only Q1 시험의 `--sql-probe`는 일반 업무 질문 대신 검토한 읽기 전용 진단 질문 하나만 보냅니다. `order-count`는 주문 테이블의 `COUNT_BIG(*)`, `sql-permissions`는 주문·결제 테이블의 현재 호출자 `SELECT` 권한과 `db_datareader` 소속, `onelake-role-count`는 SQL 카탈로그의 `OLS_` 보안 역할 수를 요청합니다. 모두 **등록된 같은 에이전트·네이티브 KB MCP·SQL Data Agent 경로**를 사용하며 로컬 SQL이나 별도 합성을 사용하지 않습니다. 모델이 생성한 SQL의 정확한 일치는 보장하지 않고, 역할 수 0만으로 SQL 접근 모드를 판정하지 않습니다. Q1 지표 검증은 적용하지 않으며 진단 종료 `1`·`acceptanceEligible=false`를 유지합니다. 등록된 에이전트 정의·버전은 변경하지 않고 원래 5원천을 ETag 원복합니다.

```bash
python3 -m wizard track4-source-trial --model gpt-6.1-sol --agent-version 4 --source-variant sql-only --sql-probe order-count --apply </dev/null
python3 -m wizard track4-source-trial --model gpt-6.1-sol --agent-version 4 --source-variant sql-only --sql-probe sql-permissions --apply </dev/null
python3 -m wizard track4-source-trial --model gpt-6.1-sol --agent-version 4 --source-variant sql-only-operator --sql-probe onelake-role-count --apply </dev/null
```

앞의 두 질문도 `sql-only-operator`로 같은 운영자 대조를 할 수 있습니다. 다른 원천·Q2–Q5·어댑터·임의 질문에는 이 옵션을 사용할 수 없습니다. 일반 실행은 기존 Q1–Q5 질문을 그대로 사용합니다.

Q1 원본 상태·캠페인별 집계 대조는 `--sql-probe q1-raw-campaign`을 사용합니다. 시험이 복원된 후 `python3 -m wizard q1-review --trial-report <source-trial/trial.json> </dev/null`은 조회자의 기준 SQL 결과와 모든 캠페인·지표를 비교하고 해당 시간대 조회자의 결제 관련 SQL 이력을 읽습니다. 결과는 비공개 출력 디렉터리에 저장합니다. SQL에는 민감한 리터럴이 있을 수 있으므로 공유 전 검토해야 하며, 시간과 사용자 상관만으로 Foundry 요청과 SQL의 직접 연결은 증명되지 않습니다. 이 진단은 전체 5원천 수용 검증이 아닙니다.

`sql-only-agent-endpoint`는 같은 조회 사용자·등록 에이전트 v4·기존 SQL 원천을 에이전트 전용 `/agents/<name>/endpoint/protocols/openai/` 경로에서 비교합니다. 새 대화와 `x-agent-version-override`를 사용하고 원래 5원천을 복구합니다. 기존 진단 구현의 출력 예산은 32,768(일반 경로 16,000)이므로 엄밀한 경로만의 대조는 아닙니다. 운영 경로는 변경하지 않습니다.

```bash
python3 -m wizard track4-source-trial --model gpt-6.1-sol --agent-version 4 --source-variant sql-only-agent-endpoint --sql-probe order-count --apply </dev/null
```

`sql-only-view-definition`은 선택된 workshop 14테이블에만 실제 조회 사용자의 VIEW DEFINITION을 임시 부여하고 동일 네이티브 질문을 실행하는 권한 대조입니다. 기존 SELECT가 있고 VIEW DEFINITION이 없는 경우에만 실행하며 기존 명시적 권한을 덮어쓰지 않습니다. 실제 사용자 권한 적용 확인 후 질의하며 임시 VIEW DEFINITION·5원천을 모두 원복합니다. Fabric이 자동 초기화한 SQL 사용자·CONNECT는 남을 수 있습니다. 운영자의 SQL 권한 관리 권한이 필요하며 기본 경로·Write 권한은 바꾸지 않습니다.

```bash
python3 -m wizard track4-source-trial --model gpt-6.1-sol --agent-version 4 --source-variant sql-only-view-definition --sql-probe order-count --apply </dev/null
```

**2026-12-10 보완 결과:** [명시적 Tables-only 읽기 역할](../docs/SETUP.md#fabric-query-access)을 적용해 조회 사용자의 테이블 목록 **0→27개**, 주문 메타데이터 **403→열 10개**를 복구했습니다. 그러나 SQL-only `order-count`·`sql-permissions`는 여전히 `400`이며 전용 엔드포인트의 `order-count`도 같은 오류입니다. 14개 SQL 메타데이터 refresh 성공과 실제 조회 사용자 SQL 로그인·주문/결제 SELECT `1/1`도 확인했지만 **관리용 권한 검사이지 네이티브 SQL 성공은 아닙니다.** 두 테이블의 활성 SQL predicate·명시적 SELECT DENY는 0개입니다. 남은 경계는 호출자별 네이티브 원천 준비·위임 실행이며 실제 유효 신원/하위 거절 추적은 노출되지 않았습니다. 단순 SELECT 부족으로 단정하거나 Write/Admin으로 확대하지 않습니다. 영수증·한계는 [최신 검증 현황](../docs/VALIDATION.md)에 있습니다.

`onelake-role-count`는 성공이 보장된 SQL 모드 조회 API가 아닙니다. 현재 후속 시험에서 Data Agent가 시스템 카탈로그 조회를 실행하지 않았다고 응답했으므로 최초 반환 0을 모드 판별 근거로 쓰지 않습니다. HTTP 200·최종 설명·원천 링크만으로 SQL 실행을 확정하지 않습니다.

`python3 -m wizard track4-internals </dev/null`은 운영자/조회 사용자 메타데이터·workspace/항목 ACL(GraphModel 포함)·OneLake 역할/유효 접근·계정 요건·관련 AI 설정·기존 로그와 각 사용자가 자신의 비대화형 Entra 로그만 읽습니다. 기본 감사는 최근 90분·최대 30행이며 `--request-id`로 기존 요청을 지정하면 상관 로그의 최대 15분 구간에 앞뒤 1분을 더해 최대 200행을 읽고 중복 최근 감사를 생략합니다. 각 사용자의 SQL 토큰 발급 자격도 검사하지만 토큰을 SQL/모델에 주입하거나 SQL을 실행하지 않습니다. 설정·권한 변경은 없으며 원문 정책·사용자명·IP·기기·토큰·원시 오류 문장은 내보내지 않습니다. 실패/부분 목록은 접근 허용으로 대체하지 않습니다.

이 읽기 전용 진단은 두 사용자의 전체 Lakehouse 테이블 목록, 정확한 endpoint 연결 일치 여부, 주문 테이블 OneLake Delta 카탈로그 메타데이터, Data Agent 게시 여부/endpoint discovery도 대조합니다. 게시된 Fabric MCP의 초기화·도구 목록도 실제 사용자별로 확인하되 도구 호출/업무 질의는 하지 않습니다. 비공개 이름·주소·열 이름·도구 설명은 요약에서 제외합니다. Data Agent 정의 내보내기 비교도 포함하지만 [해당 API 자체는 Read와 Write를 모두 요구](https://learn.microsoft.com/rest/api/fabric/dataagent/items/get-data-agent-definition)하므로 조회 사용자의 내보내기 거절은 게시된 에이전트 질의 실패의 증거나 Write 부여 사유가 아닙니다. Lakehouse `ReadAll`과 Data Agent `ReadAll`도 서로 다른 항목의 권한입니다.

**추가 읽기 역할 적용 전의 재시작 대조**에서는 정확한 Lakehouse–SQL endpoint 연결과 조회 사용자 `ReadData`를 확인했습니다. 당시 Lakehouse `ReadAll` 부재의 SQL 영향은 미확인인 User identity/Delegated identity 모드에 달린 가설이었습니다. 위의 Tables-only 적용 후에도 네이티브 SQL 오류가 남았으므로 이를 단독 원인으로 사용하지 않습니다. GraphModel은 조회 사용자 `Read`만 / 운영자 `Execute` 포함으로 구체적인 실행 권한 차이가 있지만 변경 대조 전에는 해당 400의 단독 원인이나 SQL 원인으로 확대하지 않습니다. 당시 완전한 요청 시간대 자체 감사에는 운영자의 SQL 토큰 발급 2건, 조회 사용자의 Fabric 발급 6건만 관측됐습니다. 이후 실제 사용자 SQL 로그인·SELECT 권한도 확인했지만 캐시·감사 집계 한계 때문에 SQL 미도달/전체 OBO 성공은 단정하지 않습니다. 최신 역할 적용·남은 공급자 추적 조건은 [검증 현황](../docs/VALIDATION.md)에 있습니다.

마지막 일반 5원천 Q1은 Ontology 링크의 `1500,919,0.613,581,0` CSV와 Graph의 `Campaign` 노드 접근 오류 설명을 반환했습니다. 숫자가 나왔다는 이유로 SQL Data Agent 성공으로 바꾸지 않았고 직후 SQL-only 조회 사용자 오류도 재확인했습니다. 원래 질문이 같더라도 서버가 생성한 SQL/GQL은 달라질 수 있습니다.

**기존 출력 형식 오류 수정:** 네이티브 답변은 일반 `text` 모드에서 두 필드의 JSON만 반환하도록 지시하고 CLI에서 실제 JSON·필드·시나리오를 엄격히 검사합니다. 서비스가 출력 스키마를 강제하는 방식은 아닙니다. 현재 프로젝트 Responses 경로는 `json_schema`를 거부하지만 같은 모델의 계정 경로는 지원합니다. `json_object`는 일반 질문·승인 입력의 `json` 키워드를 요구합니다. 둘 다 사용하지 않으므로 일반 Q1–Q5 입력을 바꿀 필요가 없습니다. 기존 버전을 유지한 채 정확한 현재 버전에서 업그레이드합니다. 아래 예시는 `.env`의 현재 버전이 `1`인 경우이며 `2`이면 두 명령 모두 `2`를 지정합니다.

```bash
python3 -m tools.provision_track4_agent --upgrade-agent-from 1
# 계획 검토·검증 후 같은 버전을 지정:
python3 -m tools.provision_track4_agent --apply --upgrade-agent-from 1 \
  --confirm-tenant "$APPROVED_M365_TENANT_ID"
```

이 모드는 검토한 이전 출력 형식 외의 차이가 없을 때만 새 버전을 생성/재사용하고 조회 사용자 역할을 프로젝트 범위에서 보완합니다. 읽어 확인한 새 버전으로 `.env`의 이전 버전 값을 비교·교체하며 이전 에이전트 버전을 삭제하지 않습니다. `FOUNDRY_AGENT_VERSION`의 프로세스 환경 변수 재정의는 거부합니다. Fabric 항목 조회·용량 재개·원천 변경은 하지 않습니다. Playground에서도 새 버전을 선택하고 새 대화를 시작하세요. `json` 입력/출력 형식 오류는 HTTP 400이며 사용자 권한 부족의 HTTP 403과 별개입니다.

전체 설정/위저드의 `knowledge` 다음 `track4-agent` 단계가 같은 준비 함수를 사용하므로 별도 호스팅 단계가 없습니다. 새 기본 이름은 `iq-demo-track4-native`이며 기존 함수/어댑터 에이전트를 몰래 전환하지 않습니다. 기본 KB는 `iq-demo-agent-kb`, 원천은 `iq-demo-sql`·`iq-demo-graph`, 연결은 `iq-demo-native-kb`입니다. `FOUNDRY_MCP_TRANSPORT=native`가 기본이며 엔드포인트는 Search·KB·API 버전에서 계산합니다. 다른 KB나 App Service 주소를 지정하면 거부합니다. 준비 스크립트는 확인된 버전·Data Agent ID·프로젝트/연결 주소를 고정합니다.

기존 `tools.provision_track4_remote`, `tools.track4_mcp_server`, `track4/mcp/requirements.txt`는 **명시적 `FOUNDRY_MCP_TRANSPORT=adapter` 대안**에만 남아 있습니다. 네이티브 기본 실행·설정은 이를 호출하거나 App Service를 만들지 않습니다.

**Data Agent 경계:** [F2 이상 지원](https://learn.microsoft.com/fabric/data-science/how-to-create-data-agent)과 [Graph 원천 Preview](https://learn.microsoft.com/fabric/data-science/data-agent-add-datasources)를 사용합니다. Data Agent는 예제·지침을 참고해 쿼리를 생성하며 고정 SQL/GQL이 정확히 실행됐다는 보장은 하지 않습니다. 템플릿은 실행 추적이 아닙니다. 네이티브 MCP 입력은 `{"query_variants":["Q1: <전체 질문>"]}` 하나(최대 400자)이며 임의 재작성·잘라내기·추가 인자·중복 호출은 거부합니다. Retrieve API의 `alwaysQuerySource`·`failOnError`를 이 MCP 입력에 추가하지 않습니다. KB에 5원천이 연결됐다는 사실만으로 모두 조회됐다고 주장하지 않습니다.

네이티브 MCP는 grounding을 반환하며 Retrieve API의 전체 `activity`·`references`나 어댑터 `modelEvidence` 봉투를 보장하지 않습니다. 따라서 기본 에이전트는 `{"scenarioId":"Q1","answer":"..."}`를 반환하고 CLI는 형식·질문·승인/응답 연결을 검사합니다. 실제 grounding/호출 ID는 그대로 저장합니다. 원천별 전체 표가 없으면 지표 검증을 수행한 척하거나 서술에서 표를 재구성하지 않습니다. 정확한 SQL 값·원문 발췌의 기존 엄격한 검증기는 명시적 진단/어댑터 경로에 유지됩니다.

`--legacy-direct`는 과거 직접 SQL/GQL 경로의 진단 전용 옵션이며 `acceptanceEligible: false`로 전체 데모 통과에서 제외합니다. 새 구성 누락 시 자동 우회하지 않습니다. 과거 `--provision`·`--prepare-knowledge`는 이 명시적 진단 모드에서만 허용합니다.

보고서는 `agentResponseStatus`, `agentExecutionStatus`, `nativeGroundingStatus`, `evidenceValidation`, `metricValidation`을 구분합니다. 완료 답변은 원천별 검증을 입증하지 않으므로 기본 결과는 **미검증**·`acceptanceEligible: false`입니다. 이는 Work IQ/Fabric 실패 분류가 아닙니다. 실제 도구 오류는 실패이며 로컬 조회로 빈 부분을 채우지 않습니다. 대화 정리 실패도 보고하며 삭제가 개별 항목의 완전한 삭제를 보장하지 않으므로 Foundry 보존 정책을 검토해야 합니다.

최종 답변 검증이 실패해도 `agentDiagnostics`에 실패 단계·대화/승인 ID·각 응답 ID·출력 유형·모델·정수 사용량을 보존합니다. 프롬프트·도구 결과·암호화 reasoning·토큰은 이 진단 요약에 넣지 않습니다. `track4-diagnose`는 승인 직후 도구 선택, 명시적 모델 지정, 계정 경로의 등록 에이전트 지원을 제한적으로 비교하며 운영 경로·권한을 자동 변경하지 않습니다. 운영자의 모델 단독 대조군은 사용자 에이전트 실행을 대체하지 않으며 진단 종료 `1`은 데모 성공이 아님을 나타냅니다.

진단/원천 시험의 승인 후 Responses 호출이 실패하면 대화 삭제 전에 저장된 항목을 읽고 유형별 개수와 도구 오류의 허용된 코드·상태·고정 신호만 남깁니다. 이 검사 실패가 원래 오류나 정리를 가리지 않습니다. 저장된 `mcp_call`이 없더라도 원천이 호출되지 않았다고 단정하지 않습니다.

## 네이티브 MCP 구현·배포 상태

현재 `.env`는 기존 답변 계정의 `gpt-6.1-sol`과 원격 `iq-demo-track4-native` **v4**를 고정하며, 일반 `python3 -m wizard track4 </dev/null`이 이 대상을 사용합니다. 기존 5원천 KB·연결·조회 사용자·역할을 그대로 재사용합니다. 조회 사용자 403, JSON 입력 400 및 승인 상태 처리를 수정하고 새 모델에서 Q1–Q5 최종 답변을 확인했으며 Ontology 링크 집계도 일부 반환됐지만 **SQL 원천 실행·Graph 관계·내부 업무 정책 근거와 원천별 검증은 여전히 미완료**입니다. 기본값 전환은 로컬 설정 두 항목만 바꿨으며 새 모델 배포·에이전트 생성·용량·과금 변경은 하지 않았습니다. 기존 `gpt-6.2-sol`/v3은 삭제하지 않았고, 이 모델의 프로젝트 Responses 답변 누락 원인도 해결된 것으로 간주하지 않습니다. 세부 재현·영수증은 [최신 검증 현황](../docs/VALIDATION.md)에 있습니다.

기존 모델/v3의 복구 실험은 API 버전·입력 형식·출력 예산·저장/폴링/background와 **기존 에이전트 전용 stable endpoint**까지 실제 실행했습니다. 버전 3을 헤더로 고정하고 그 주소 아래 새 대화를 만든 실제 조회 사용자 Q1도 MCP 완료 후 `mcp_call`·`reasoning`만 반환했습니다(입력 1,431 + 출력 327토큰, 답변 없음). 새 게시가 필요한 상태는 아니며 전용 엔드포인트 전환도 해결책으로 입증되지 않았습니다. 운영 CLI는 변경하지 않았고 진단 상태는 정리했습니다. 대안별 결과·기존 AzureDiagnostics 조회·지원 요청용 ID는 [검증 현황](../docs/VALIDATION.md)에 보존했습니다.

과거 App Service B1 검증의 `InternalSubscriptionIsOverQuotaForSku`·한도 0 거부는 **이전 어댑터 배포 이력**입니다. 네이티브 경로는 App Service를 사용하지 않으므로 쿼터 증가를 전제하지 않습니다. 기존 모델·F2·Search·과금 정책은 변경하지 않습니다.

## 이전 원천 실행 상태(2026-12-06 UTC)

12월 5일 기록은 Work IQ의 정상 텍스트 응답을 구조화 인용 메타데이터 미제공 때문에 `no-evidence`로 분류해 합성을 실행하지 않았습니다. 이는 당시 검증기의 과도한 조건이지 Work IQ 서비스 실패의 증거가 아닙니다. 12월 6일 12:58:39 UTC 단독 Q1은 HTTP 200, 정상 Work IQ 활동·참조 1개, 본문 10,648자와 Markdown 링크 24개(중복 포함)를 반환했습니다. 현재는 원천에 연결된 비어 있지 않은 본문을 `succeeded`로 처리하고 `citationMetadataStatus: not-provided`를 별도 기록합니다. `[workiq-N]`은 반환된 본문 발췌이며 원본 문서의 인용 플래그를 입증하지 않습니다.

12월 6일 종합 검증의 GQL Q1–Q5 `429 CapacityLimitExceeded`와 필수 Ontology 원천의 통합 KB `502`는 별도 차단입니다. 기존 실패 영수증을 소급 성공으로 바꾸지 않으며 F2의 ARM `Active`만으로 복구를 주장하지 않습니다. 보고서와 재개 조건은 [검증 현황](../docs/VALIDATION.md)에 있습니다.

문서별 제목·내용 길이 제한만 알리는 정확한 네이티브 경고는 JSON/Markdown에 남깁니다. 다른 경고·실제 오류·빈 근거 및 최종 발췌 인용 누락은 계속 차단합니다. 제공된 구조화 Work IQ 인용의 필터링·HTTPS 검사는 유지하지만 미제공만으로 실패하지 않습니다. 네이티브 Web 인용에는 원문 페이지 관측 시각이 없을 수 있으며 보고서는 이를 임의로 만들지 않습니다.

## 보존한 이전 구성: 하나의 KB 아래 세 원천

새 초기화·승인된 위저드 전환은 `FOUNDRY_IQ_UNIFIED_KNOWLEDGE_BASE=iq-demo-unified-kb`, `FOUNDRY_IQ_WEB_SOURCE=iq-demo-web` 같은 새 이름을 설정합니다. 하나의 KB에 기존 `FOUNDRY_IQ_ONTOLOGY_SOURCE`, `FOUNDRY_IQ_WORKIQ_SOURCE`와 네이티브 Web 원천을 연결합니다. 기존 단일 원천 KB 정의·B 리소스는 덮어쓰거나 삭제하지 않습니다.

이전 `--legacy-direct` 실행기는 시나리오당 한 번의 `retrieve`로 세 원천을 강제 조회하고 두 인증 헤더를 전달합니다. 관리자 Fabric/Search 토큰과 별도 AdilE Work IQ 어설션을 혼용하지 않으며, 소스·활동·참조·웹 URL을 확인합니다. Web `sourceData`는 서비스의 요약 근거이지 웹 페이지 원문이 아닙니다. SQL·직접 GQL은 이전 경로에만 남아 있으며 새 기본 경로의 우회 수단이 아닙니다.

Web 소스의 비제한 도메인 설정은 `{"domains": null}` 또는 서버가 null 필드를 생략한 `{}`로 반환될 수 있습니다. 설정·실행 점검은 이 두 표현만 동등하게 처리하며, 실제 도메인 제한·알 수 없는 Web 매개변수·잘못된 응답은 거부합니다. 기존 원천을 덮어쓰지 않습니다.

이 경로의 코드·회귀 검사는 실서비스 검증과 구분합니다. 승인된 현재 단일 테넌트에는 새 Search·F2·작업 영역·페더레이션과 통합 KB를 적용했습니다. 일반적인 전환에서도 기존 B 바인딩을 자동 덮어쓰지 않으며 실제 Q1–Q5 통과는 별도로 확인해야 합니다. 통합 이름이 비어 있는 과거 구성만 아래 두 KB 경로를 유지합니다.

## 이전 A/B 차단 이력(2026-12-04 UTC)

아래는 단일 테넌트 전환 전의 진단이며 현재 차단 원인이 아닙니다.

Q1은 SQL·네이티브 Ontology·직접 GQL·공개 웹 조회에 성공했지만 Work IQ 때문에 합성을 실행하지 못했습니다. 14:15 UTC AdilE로 네이티브 Work IQ만 재현한 결과, `502` 안의 실제 원천 오류는 **`AADSTS700236`**입니다. 현재 B Search의 시스템 관리 ID가 A의 단일 테넌트 Work IQ 앱으로 토큰을 교환하는 단계에서 거부됩니다. 사용자 로그인이나 지식 베이스 정의 확인만으로는 이 교환을 검증할 수 없습니다.

실행기는 자유 형식 오류 본문·토큰·프롬프트 대신 원천 오류 코드와 안전한 요청 ID를 보고합니다. `workiq-auth`의 계획·감사는 해당 테넌트 조합을 차단하며, 적용도 ARM 확인 뒤 Graph 쓰기 전에 중단합니다. B Fabric/Ontology를 유지하려면 A의 Work IQ 전용 Search 등 지원되는 경로가 필요하지만, 추가 유료 리소스 승인과 검색 경로 분리 구현은 **아직 완료하지 않았습니다**. 단순 재로그인·재동의로 502가 해결됐다고 판단하지 마세요.

현재 근거, 후속 SSO 상태와 보고서 경로는 [검증 현황](../docs/VALIDATION.md)에 있습니다. 승인된 경로 구성 후 `python3 -m tools.run_track4_demo --interactive`로 Q1–Q5의 다섯 원천과 합성이 모두 성공하는지 확인해야 합니다. 접근 제어 데모나 별도 제한 계정 검증은 포함하지 않습니다.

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

**이전 검증 이력(2026-12-01):** 당시 비관리자 조회 계정의 활성 SharePoint 라이선스와 다섯 파일의 읽기 권한을 확인했고, 과금 조회는 `403`, Preview·앱·동의는 미구성이었습니다. 이후 설정과 실제 조회를 진행했으므로 이 문단을 현재 차단 원인으로 사용하지 마세요. 현재 상태는 위의 단일 테넌트 실행 결과를 따릅니다.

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

**A의 웹·최종 답변 모델과 M365를 유지하고 Fabric·Search·계획 모델만 B에 둘 때**는 [A/B 분리 설정과 제한](../docs/SETUP.md#split-search-tenant)을 먼저 검토하세요. `search-model`이 B의 계획 모델을 준비하고 `search`·`knowledge`는 B를 확인하지만, 이것만으로 Work IQ가 동작하지는 않습니다. A의 단일 테넌트 앱에 B 관리 ID의 페더레이션을 추가한 기존 경로는 실제 조회에서 `AADSTS700236`으로 실패했으며 재적용은 차단합니다.

1. 오프라인 계획을 검토합니다. Basic 요금을 승인한 뒤 Search 전용 서비스를 만들거나 재사용합니다.

   ```bash
   python3 -m tools.run_demo setup search
   python3 -m tools.run_demo setup search --apply
   ```

   스크립트는 Fabric Ontology와 계획 모델 배포를 확인합니다. 시스템 관리 ID와 키 인증을 사용하지 않는 데이터 접근을 갖춘 Basic Search 서비스를 만들고 Azure 사용자에게 Search 역할을, Search 관리 ID에는 모델 접근 권한을 부여합니다. 지정 태그와 구성에 일치하는 서비스만 재사용하며 다른 서비스는 교체하지 않습니다. 정확한 리소스 범위의 역할을 다시 조회해 확인한 뒤 Search 엔드포인트와 관리 ID를 `.env`에 씁니다. 서비스 생성 후 중단되면 같은 설정으로 다시 실행해 기존 서비스를 재사용합니다. Azure 사용자는 생성 및 역할 할당 권한이 있어야 합니다. Search Basic과 모델 사용에 요금이 발생합니다.

2. [데모 계정](#work-iq-demo-user)과 [과금 배정](#work-iq-billing)을 준비하고 **구성한 Track 2 테넌트**에서 나머지 Work IQ 설정을 확인합니다. Azure/Fabric과 같은 테넌트여도 됩니다. 읽기 전용 점검은 로그인이나 추가 동의 창을 열지 않습니다. `IQ_WORKIQ_ACCOUNT`가 비어 있어도 정책, Work IQ 서비스 주체와 지정된 이름의 앱은 점검할 수 있습니다.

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

3. M365 구성과 위험 검토 후 `.env`에 `IQ_WORKIQ_PREVIEW_ACK=acknowledged`를 설정합니다. 새 단일 테넌트는 통합 KB 이름과 Web 원천 이름을 지정합니다. 계획을 검토하면 세 원천과 하나의 KB를 만들거나 확인합니다. 과거 설정에서 통합 이름이 비어 있을 때만 두 단일 원천 KB를 유지합니다.

   ```bash
   python3 -m tools.run_demo setup knowledge
   python3 -m tools.run_demo setup knowledge --apply
   ```

   일치하지 않는 기존 정의는 덮어쓰지 않습니다. 단계가 중단되면 보고된 원인을 해결하고 같은 설정으로 다시 실행합니다. 역할 전파에 몇 분이 걸릴 수 있습니다. 정의를 만들었다고 Ontology·Work IQ 검색, 원천 권한, 모델 호출이 성공한 것은 **아닙니다**. 아래 사전 점검을 마친 뒤 시나리오를 실행해 검증합니다.

<a name="configure-the-sources"></a>

## 원천 구성

### Fabric SQL, Ontology, GraphModel

1. 기존 Track 1 작업 영역, Lakehouse, Ontology, 구체화된 GraphModel을 선택합니다. `FABRIC_WORKSPACE_ID`, `FABRIC_LAKEHOUSE_ID`, `FABRIC_ONTOLOGY_ID`, `FABRIC_GRAPH_MODEL_ID`를 설정하세요. Fabric **사용자**(기본값은 Azure 사용자)에게 SQL 읽기 접근 및 Fabric Graph 작업 영역 접근이 필요합니다. [Fabric 전용 로그인](../docs/SETUP.md#separate-fabric-login)은 Azure·M365 인증을 바꾸지 않습니다. 사전 점검은 Ontology의 Lakehouse 바인딩과 GraphModel 프로젝션을 검사합니다. GQL은 시나리오 실행 시에만 호출합니다.
2. Fabric·M365와 같은 Entra 테넌트의 [지원 지역](https://learn.microsoft.com/azure/search/search-region-support)에 Azure AI Search를 준비합니다. [Fabric Ontology 원천](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-fabric-ontology)을 Work IQ·Web과 동일 통합 KB에 연결하고 지원 모델·검색 추론을 구성합니다. Ontology 검색은 공개 Preview입니다. 과거 분리 구성에만 해당 원천 전용 KB가 적용됩니다.
3. Fabric 사용자가 Search 지식 베이스·원천 정의를 읽고 Search에서 검색하고 Fabric 데이터에 접근할 수 있도록 권한을 지정합니다. Azure 운영자와 다르면 추가 Fabric 사용자 권한은 별도로 승인·부여해야 합니다. Fabric과 Search의 테넌트가 다르면 로그인만으로 해결되지 않으며 전체 설정은 쓰기 전에 중단합니다. Search 관리 ID로 Azure OpenAI 모델을 사용할 때에는 [지식 베이스 사전 조건](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-create-knowledge-base#prerequisites)에 따라 해당 관리 ID에 모델 접근 권한을 부여합니다.
4. `FOUNDRY_IQ_SEARCH_ENDPOINT`를 HTTPS `*.search.windows.net` 엔드포인트로, `FOUNDRY_IQ_KNOWLEDGE_BASE`를 Ontology 지식 베이스 이름으로, `FOUNDRY_IQ_ONTOLOGY_SOURCE`를 원천 이름으로 설정합니다.

<a name="cross-tenant-native-work-iq"></a>

### 네이티브 Work IQ의 테넌트 제약

단일 테넌트에서는 `IQ_AZURE_TENANT_ID`와 `IQ_M365_TENANT_ID`를 같은 UUID로 설정합니다. Azure 운영자·게시자·관리자는 같은 계정을 사용할 수 있지만 조회 사용자는 별도의 비관리자여야 하며 네 로그인 캐시를 분리합니다. 같은 테넌트여도 아래 앱·페더레이션·동의·과금 단계는 필요합니다. 계정 컨텍스트 분리는 지원하지만, 현재 단일 테넌트 앱과 다른 테넌트의 Search 관리 ID를 연결하는 네이티브 Work IQ 경로는 실패하며 적용을 차단합니다.

Work IQ는 공개 Preview입니다. Microsoft는 지식 원천이 **작업 실행 기능**을 쓰거나 요금을 발생시키거나 Azure 규정 준수 경계 밖에서 데이터를 처리할 수 있다고 안내합니다. 고정 검색 프롬프트는 서비스의 읽기 전용 경계를 강제하거나 워크숍 폴더로 조회를 제한하지 못합니다. 활성화 전 권한 있는 담당자와 테넌트 정책, 데이터 처리, 과금, 권한을 검토하세요. 적절한 합성 콘텐츠에만 접근하는 격리 데모 사용자를 사용합니다.

1. Track 2 Microsoft 365 테넌트에서 Work IQ 및 Copilot Studio 사용량 기반 과금 계획을 활성화하고 조회 사용자를 할당합니다. 고객 소유 Work IQ API 앱에 `api://<app-id>/access_as_user`, `WorkIQAgent.Ask`와 필요한 관리자 동의를 구성합니다. 기존 게시자 한정 Microsoft Graph 동의와 별개입니다.
2. **같은 테넌트의** Search 서비스 관리 ID 및 Work IQ 앱에 페더레이션 자격 증명을 구성합니다. `entraAppAuthentication.tenantId`를 지정해도 Entra의 신뢰 제약을 우회하지 못합니다. 페더레이션 발급자는 실제 Search 테넌트의 v2.0 발급자여야 합니다. `access_as_user` 공개 클라이언트와 [대화형 데스크톱 로그인](https://learn.microsoft.com/entra/identity-platform/scenario-desktop-app-registration)용 `http://localhost` 리디렉션을 구성합니다. [공식 Work IQ 설정](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-work-iq)을 참고하세요.
3. Ontology·Work IQ·Web을 **같은 Search 서비스의 하나의 통합 KB**에 연결합니다. `low` 검색 추론 모델과 Search 관리 ID의 모델 접근을 구성합니다. 실행기는 원천 종류·앱 ID·테넌트·페더레이션 ID를 확인합니다. 과거 분리 구성만 두 번째 Work IQ 전용 KB를 사용합니다. 리소스 생성은 명시적 설정 단계입니다.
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

단, [전체 위저드](../wizard/README.md)는 앱·동의 준비 후 조회 사용자 인증이 실제 필요할 때 기존 SSO 실패를 감지하고, 같은 `access_as_user` 범위로 계정 선택/MFA 창을 한 번 자동으로 엽니다. 새 실행과 `--resume` 모두 적용합니다. 독립 Track 4 실행에서는 `--interactive`로 같은 복구를 명시적으로 허용합니다. 실제 터미널이 필요하며 옵션을 생략하면 기존 SSO 전용 동작을 유지합니다. `IQ_WORKIQ_ACCOUNT`로 직접 인증해야 하며 관리자·게시자·Azure CLI 로그인으로 대체하지 않습니다. 동의 부족·다른 사용자·잘못된 토큰·취소·재인증 실패는 중단합니다. 새 권한 동의 화면은 취소하고 별도로 검토하세요. 새 동의나 영구 토큰 캐시를 생성하지 않으므로 이후 실행에서도 브라우저 세션 상태에 따라 로그인이 필요할 수 있습니다.

<a name="run-q1q5"></a>

## Q1–Q5 실행

[환경 설정](../docs/SETUP.md) 후 기존 리소스를 확인합니다.

```bash
python3 -m tools.run_track4_demo --preflight-only
python3 -m tools.run_track4_demo --scenario Q1
python3 -m tools.run_track4_demo
```

`Work IQ SSO failed: login_required`이면 같은 터미널에서 다음을 실행하고 표시된 조회 사용자로 계정 선택/MFA를 완료하세요. 리소스나 권한을 새로 만들지 않고 Q1만 실행합니다.

```bash
python3 -m tools.run_track4_demo --scenario Q1 --interactive
```

실제 실행 보고서의 `preflight.workIQAuthentication.status=ready`가 조회 사용자 인증 통과를 뜻합니다. 이후 Work IQ `/retrieve`의 HTTP 오류나 근거 부족으로 시나리오가 실패할 수 있으므로 인증 성공과 전체 시나리오 성공을 구분하세요.

정상 Work IQ 활동과 연결된 참조 본문이 있으면 구조화 인용 메타데이터가 없어도 원천은 `succeeded`입니다. `citationMetadataStatus`는 제공 여부만 나타내며 원본 문서 독립 검증이나 전체 데모 통과를 뜻하지 않습니다. 본문 링크를 반환되지 않은 인용 플래그로 변환하지 않습니다.

사전 점검은 리소스 정의만 읽습니다. Work IQ 사용자를 인증하거나 SQL/GQL 검색, Work IQ 접근, Web Search 또는 추론을 입증하지 않습니다. 시나리오 성공에는 현재 실행에서 조회한 다섯 원천의 근거와 유효한 `[sql-Qn]`, `[ontology-N]`, `[graph-1]`, `[workiq-N]`, `[WEB-Qn-NN]` 인용이 있는 완료된 답변이 필요합니다. 오류, 부분 검색, 빈 결과 또는 누락 인용이 있으면 성공으로 처리하지 않습니다.

새 Foundry 답변 모델 배포가 필요하면 `.env`에 전용 그룹과 계정 이름을 설정한 뒤 다음을 실행합니다. 구독도 `.env`에서 읽습니다. 배포가 준비되면 위 시나리오 명령으로 확인합니다.

```bash
python3 -m tools.run_demo setup track4-model
python3 -m tools.run_demo setup track4-model --apply
```

이 설정 단계는 전용 계정과 계정 범위 추론 역할을 준비하거나 재사용합니다. Search 리소스를 만들거나 Fabric·M365 권한을 바꾸거나 동의를 부여하지 않습니다. Azure 모델, Search, Work IQ 사용에는 요금이 발생할 수 있습니다.

`outputs/track4/<UTC-run-id>/demo.json`과 `demo.md`에서 에이전트 이름·버전, GQL 예제 템플릿과 그 추적 한계, 그래프 행, Ontology·Work IQ 활동 및 참조 ID, 원본 링크와 인용을 확인하세요. 민감한 내용이 포함될 수 있는 비공개 로컬 보고서이므로 접근을 제한하고 커밋하지 않습니다. GQL 예시 최대 5행은 승인된 집계 지표가 아닙니다.

이전 `tools.live_demo --track all --scenario Q1`은 기존 사용자 및 상태 규칙을 유지하는 별도의 SQL/Graph Search/웹 실행 흐름입니다.
