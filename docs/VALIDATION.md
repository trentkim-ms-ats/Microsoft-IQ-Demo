# 검증 현황

**한국어** · [English](VALIDATION.en.md)

현재 게시 SQL Data Agent 사전 점검은 CSV 외에 JSON 파일 참조와 명시적인 주문 건수 결과도 인식합니다. 아래 기록은 당시 동작과 관측을 보존합니다. 조회 사용자로 직접 MCP를 다시 호출했을 때는 CSV 언급이 반환되었으므로, 이전 차단이 JSON 응답 때문이었다고 확정할 수 없습니다.

## Q1 원본 상태·캠페인별 대조 (2026-12-12 13:47–13:50 UTC)

등록된 기존 에이전트를 바꾸거나 재게시하지 않고, 원본 4테이블·결제 상태·캠페인별 집계를 명시한 `q1-raw-campaign` 진단 질문을 SQL-only KB로 실행했습니다. 반환 CSV 60행은 같은 조회자가 별도로 실행한 `track1/queries.sql` Q1 기준 결과 60행과 캠페인 ID·이름·주문/성공/실패/미상 건수 모두 일치했습니다. 비율은 에이전트가 더 많은 소수 자릿수를 반환해 소수 둘째 자리로 반올림해 비교했으며 모두 일치했습니다.

해당 호출 시간대 조회자의 Query Insights 후보 SQL 중 13:48:21 UTC 문장(`a42f6406-ddcc-4728-a8b1-94646dd8b68e`, 60행)은 원본 `workshop_payments.payment_status`를 `SUCCESS`·`RETRYSUCCESS` 및 `FAILED`와 비교하고 주문별 결제 플래그와 중복 제거된 캠페인·주문을 캠페인별로 집계했습니다. 기준 SQL과 세부 표현은 다릅니다. 특히 발견된 문장은 비율을 반올림하지 않고 캠페인 목록에서 `DISTINCT`를 사용합니다. 같은 시간·사용자와 행 수는 유력한 상관이지만 Foundry 요청 ID와 SQL statement ID의 직접 연결은 확인되지 않았습니다.

이것은 **변경된 진단 질문의 SQL-only 결과**이며 원래 Q1 질문이나 5원천 전체가 복구됐다는 뜻은 아닙니다. 실행 중 공유 KB를 SQL-only로 임시 변경했고 원래 5원천 복원 및 대화 삭제를 확인했습니다. 새 진단 질문은 로컬 코드에만 추가했으며 기존 Data Agent 및 Foundry 에이전트 정의를 수정·재게시하지 않았습니다. 증거: `outputs/dev-wizard/20261212T134632859315Z/source-trial/trial.json`, `outputs/dev-wizard/20261212T134958125952Z/q1-review/review.json` (SQL 원문 포함, 공유 전 검토).

## Q1 결제 집계 및 Q2 원천 격리 (2026-12-11 17:25–17:49 UTC)

**미해결:** SQL-only Q1도 주문 1,500건에 성공 결제 주문 0건을 반환했습니다. 로컬 원본에는 `Success` 814행, `RetrySuccess` 444행, `Failed` 745행, `AUTHORIZED` 0행이 있습니다. Q1 기준의 캠페인별 성공 주문 합계 1,380은 전체 고유 주문 수가 아닙니다. 실제 생성 SQL과 결과 정의가 확인되지 않아 수치 차이의 원인은 확정되지 않았습니다.

운영자가 최근 90분 Query Insights를 읽은 결과, Q1 실행 시각에 가까운 조회자 문장(17:30:32 UTC, statement ID `e0a5fd2f-b53f-4001-9b5e-4191b2fc91ed`)은 성공 상태이고 `Success`·`RetrySuccess` 리터럴은 포함하지만 `AUTHORIZED`는 포함하지 않았습니다. 따라서 원본 상태를 `AUTHORIZED`로 잘못 비교했다는 기존 가설은 이 기록으로 확인되지 않았습니다. 이 검사는 리터럴 존재만 확인하고 원문·파라미터·비교식 또는 요청 ID 연결을 확인하지 않으므로 해당 문장이 Q1 결과를 생성했는지도 확정할 수 없습니다. 17:06 및 16:45의 다른 문장에는 `AUTHORIZED`가 있었지만 같은 이유로 인과관계는 불명입니다. `python3 -m wizard fabric-query-access --sql-security-check </dev/null`은 원문이나 업무 행을 내보내지 않고 이 제한된 이력을 검사합니다.

| Q2 조회자 대조 | 관측 | 해석 |
| --- | --- | --- |
| SQL-only, Graph-only, Ontology-only, Web-only | 각 응답 반환 | 원천별 단일 호출 관측이며 다중 원천 성공이나 수치 검증은 아님 |
| Work IQ-only | 사용자 assertion 헤더 `x-ms-query-work-iq-source-authorization` 누락 오류 | 별도 인증 결함 확인. 네이티브 클라이언트는 현재 해당 assertion을 전달하지 않음 |
| Work IQ 제외 4원천 | 90초 `GatewayTimeout`, RequestId `016fbd6e-6269-4920-a2b0-903038e145ae` | Work IQ만이 시간 초과의 충분한 원인은 아님 |
| SQL+Graph | 90초 `GatewayTimeout`, RequestId `9aac1d15-6a21-427a-8ba2-a4643e9b3259` | 두 원천 조합에서도 재현. 어느 원천·계획 단계가 지연됐는지는 불명 |
| Ontology+Web | 약 46초에 답변·Ontology CSV 반환 | 해당 실행은 제한 내 응답했으나 Web 실행 여부와 수치의 독립 검증은 미확인 |

SQL-only Q4도 약 25초에 CSV를 반환했지만 수치 검증은 하지 않았습니다. 두 원천/네 원천 결과는 반복 측정이나 원천별 실행 추적이 아니며, 조합 자체가 근본원인이라는 증거도 아닙니다. 시험마다 공유 KB를 임시 변경했고 원래 5원천은 모두 `restored-and-verified`, 대화 삭제는 확인됐습니다. 기존 Fabric Data Agent 재게시나 권한 확대는 하지 않았습니다. 오류 문자열로만 반환된 `knowledge_base_retrieve` 실패는 이제 답변 완료와 별도로 `agentExecutionStatus=failed`로 분류합니다.

**다음 점검:** (1) Fabric/SQL 관리자 또는 Microsoft 지원이 위 statement ID와 Q1 요청·UTC 시간으로 실제 실행 SQL, 파라미터, JOIN·결제 상태·집계 단위를 상관하고 `track1/queries.sql`과 비교합니다. 민감정보가 포함될 수 있으므로 원문 취급 권한과 보존 정책을 먼저 확인합니다. (2) Search 진단 설정과 Foundry 추적 대상을 개인정보·비용 검토 후 활성화하고 위 시간 초과 RequestId로 Search 계획, 원천별 호출/지연·재시도·하위 오류와 Fabric 실행 ID를 서비스 측에서 상관합니다. 현재 Search 진단 목적지는 비어 있어 원천별 지연은 알 수 없습니다. (3) Work IQ는 사용자 위임 assertion 전달을 지원하는 공식 네이티브 경로와 앱 권한·동의를 검증한 다음 별도 원천부터 재검사합니다. 헤더 오류가 해결돼도 4원천 시간 초과와 Q1은 별도로 재검사해야 합니다. (4) 복구 후 원래 5원천 Q1–Q5를 실제 조회자로 실행하고 원천별 증거와 기준 SQL 수치를 독립 검증해야 합니다.

증거: `outputs/dev-wizard/20261211T174302061636Z/fabric-query-access/access.json`, `20261211T172902056467Z/source-trial/trial.json`, `20261211T173519215377Z/source-trial/trial.json`, `20261211T173900806139Z/source-trial/trial.json`, `20261211T174422710186Z/source-trial/trial.json`, `20261211T174721092534Z/source-trial/trial.json` (나머지 경로는 `outputs/dev-wizard/` 아래).

## 테이블 재선택·게시 후 재검사 (2026-12-11 16:15 UTC 이후)

사용자가 Fabric UI에서 테이블을 선택하고 다시 게시한 뒤, 무입력 위저드의 동일한 직접 주문 건수 질문은 조회자와 운영자 모두 `isError=false` 및 CSV 참조를 반환했습니다. 조회자 RequestId는 `0dc2f2c4-c6ed-4aec-9053-f5a3606f9ad0`, 운영자는 `22e3c1e8-ebb0-49bb-9a36-57709d7e963f`입니다. CSV 참조만으로 실제 결과 행이나 Foundry/Search 경로의 성공을 확인하지는 않습니다.

운영자가 내보낸 현재 정의에서 draft·published 모두 대상 Lakehouse, 지침과 예제는 스크립트 생성 정의와 같고 필요한 `dbo` 워크숍 테이블 14개가 선택돼 있습니다. 테이블 요소는 자동 생성 정의와 달리 Fabric의 `schema_grouping` 등 메타데이터와 선택되지 않은 추가 요소를 포함합니다. 이는 **현재 정의와 생성 코드의 차이**이며, 재게시 전 실제 정의의 원문이 보존되지 않아 UI 작업이 어느 필드 또는 서비스 내부 상태를 바꿔 실행을 복구했는지는 입증하지 못합니다.

기존 검증은 요소 목록의 순서·길이를 그대로 비교해 이 정상 정의를 거부했습니다. 이제 선택된 스키마·테이블의 정확한 집합, 중복 및 대상·지침·예제는 엄격하게 검사하면서 Fabric의 비선택 메타데이터는 허용합니다. 메타데이터 preflight는 준비 상태일 뿐 실행 성공이 아닙니다. 실제 Track 4 실행은 조회자로 게시 SQL Data Agent 주문 건수 진단을 먼저 실행하고 도구 오류 또는 CSV 참조 부재 시 중단합니다. 이 추가 호출은 추론 비용을 유발할 수 있고 CSV 참조는 실제 SQL 행 검증이 아니므로 전체 데모 성공 판정을 대체하지 않습니다.

기존 생성 코드는 정의에 draft·published 파일을 직접 넣었지만, 실제 테이블 요소를 선택하는 [staging API](https://learn.microsoft.com/rest/api/fabric/dataagent/staging/update-datasource-element)와 [게시 API](https://learn.microsoft.com/rest/api/fabric/dataagent/items/publish-data-agent)는 호출하지 않았습니다. 현재 staging 읽기에서도 14개 테이블 모두 선택된 사용 가능 항목과 사용할 수 없는 중복 항목이 함께 발견됐습니다. 이 차이는 유력한 조사 단서지만 과거 상태가 없어 실패 원인으로 확정할 수 없습니다.

새로 생성한 SQL Data Agent에만 staging에서 확인한 사용 가능한 14개 실제 테이블 ID를 선택하고 공식 Publish API를 호출하도록 변경했습니다. 기존 에이전트는 자동 재게시하지 않습니다. 중간 상태는 저장하며 쓰기 결과가 불확실하면 자동 재시도하지 않고 중단합니다. **새 생성 경로는 모의 API로 검증했지만 실제 신규 에이전트로 검증하지 않았습니다.** 권한 확대는 하지 않았으며 새 환경은 실제 조회자 진단과 전체 네이티브 실행을 별도로 확인해야 합니다.

증거: `outputs/dev-wizard/20261211T161520187417Z/fabric-mcp-permissions/diagnostic.json`, `outputs/dev-wizard/20261211T163017263609Z/track4-internals/diagnostic.json`, `outputs/dev-wizard/20261211T164946435686Z/track4-internals/diagnostic.json`, `outputs/dev-wizard/20261211T163255487856Z/preflight`.

후속 실제 5원천 Q1에서는 추가된 조회자 직접 진단이 CSV 참조와 함께 통과했지만, 네이티브 `knowledge_base_retrieve`가 90초 제한으로 `GatewayTimeout`을 반환했습니다(RequestId `05ebf366-af75-42a5-8151-86f9084ba7f0`). 응답 생성 완료와 별개로 원천·지표 검증은 `unverified`이므로 전체 Q1은 성공으로 처리하지 않습니다. 이 시간 초과만으로 SQL Data Agent가 원인이라고 단정할 수 없습니다. 증거: `outputs/dev-wizard/20261211T163548723609Z/track4`.

Q1 재시도에서는 직접 주문 진단이 다시 통과하고 네이티브 응답도 완료됐으나, SQL Data Agent 링크의 CSV는 60행이며 계약상 필요한 `failed_orders`, `unknown_orders` 대신 `retry_orders`, `missing_payment_orders`를 포함했습니다. 이 CSV는 `approved_orders` 합계 0이지만 워크숍 Q1 기준 합계는 1380입니다. 동일한 실행 SQL과 의미를 독립적으로 확인할 수 없으므로 원인은 미확정이고 Q1 지표 검증은 계속 `unverified`입니다. 별도 `sql-permissions` 직접 진단에서는 조회자가 `isError=false`였으나 CSV 참조가 없었고 운영자 호출은 HTTP 500으로 수집되지 않아 양쪽 권한 질문의 성공도 확인되지 않았습니다. 증거: `outputs/dev-wizard/20261211T164249467099Z/track4`, `outputs/dev-wizard/20261211T163957385347Z/fabric-mcp-permissions/diagnostic.json`.

## API 응답과 지연된 로그 추적 (2026-12-10, 14:41–14:49 UTC)

- 14:41:56 UTC에 시작한 직접 게시 Fabric 주문 건수 대조에서 조회자 `isError=true`, 운영자 `isError=false` 및 CSV 참조가 재현됐습니다. Fabric RequestId는 각각 `cf9152d6-79cd-48e2-83ca-338230583ec6`, `29ec2a80-5c04-493e-a8b9-f2e2f2957042`입니다. 응답의 `_meta`·`structuredContent`와 오류 텍스트를 안전하게 검사했지만 하위 오류 코드나 실행 신원은 공개되지 않았습니다.
- 원래 5원천 네이티브 Q1의 승인 후 Foundry `create_response`는 14:39:01 UTC에 `400`, 약 96.7초, 모델 입력·출력 0/0으로 기록됐습니다. Foundry RequestId `d9c916d0-53ce-4d69-8330-361a0ba516c1`의 프로젝트 POST도 400입니다. 이전 승인 요청은 200이었지만 이 로그만으로 실패한 내부 원천이나 거절 원인을 알 수 없습니다.
- Foundry 요청의 `DurationMs`를 반영해 로그인 감사 조회 범위를 14:36:24–14:40:01 UTC로 넓혔습니다. 조회자에게 관련 성공 이벤트 18개가 확인됐으며 Fabric 리소스 대상 15개 중 Search 클라이언트로 분류된 이벤트가 2개입니다. 모두 오류 코드 0이고 조건부 액세스 상태는 success입니다. 시간상 일치만으로 이 요청의 전달 토큰·실행 신원을 증명하지 못합니다. 운영자 감사 조회는 Graph `401 InvalidAuthenticationToken`으로 불가했습니다. 이전의 완료 시각 중심 2분 창에서 이벤트가 없었다는 관측은 요청 전체에 적용할 수 없습니다.
- 지연 후 90분 Query Insights 재조회는 두 사용자로 한정해 59행, `truncated=false`였습니다. 운영자 14:42:15 UTC 주문 관련 문장은 성공했고 조회자 14:43:48의 권한 검사도 성공했습니다. 요청 ID와 SQL statement ID의 상관이 없고 다른 실행 신원과 수집 지연도 가능하므로 특정 Fabric 호출의 SQL 도달·실패 여부는 확정할 수 없습니다.

**지원 요청:** 위 Fabric 실패·성공 RequestId와 Foundry RequestId, UTC 시각, 동일 질문의 사용자별 차이 및 직접 SQL SELECT 권한 검사 결과를 함께 전달하고, 각 실행의 실제 신원, 원천 준비·토큰 위임 및 SQL 하위 오류를 서비스 측에서 상관해 달라고 요청합니다. 현재 Search 진단 목적지는 0개이며 Foundry 프로젝트 App Insights 연결은 확인되지 않았습니다. 추가 추적 수집은 개인정보·지역·비용을 검토한 뒤 별도 결정합니다. 관리자/쓰기 권한이나 SQL 접근 모드는 변경하지 않았고, 근본원인과 해결은 미확정입니다.

증거: `outputs/dev-wizard/20261210T144156633933Z/fabric-mcp-permissions/diagnostic.json`, `outputs/dev-wizard/20261210T144801378899Z/track4-internals/diagnostic.json`, `outputs/dev-wizard/20261210T144927875541Z/fabric-query-access/access.json`.

## 무입력 재검사: 직접 Fabric 및 원래 Q1 (2026-12-10, 14:33–14:39 UTC)

`python3 -m wizard`로 같은 게시 SQL Data Agent와 실제 두 사용자에게 고정 질문 두 개를 각각 실행했습니다. 두 질문 모두 조회자는 MCP `isError=true`, 운영자는 `isError=false` 및 CSV 참조입니다. 직접 호출의 CSV 참조만으로 실제 SQL 실행 또는 결과 값을 확정하지 않습니다. 오류 `structuredContent`에는 `artifactName`, `deepLinkUrl` 필드가 있으나 허용된 하위 오류 코드·HTTP 상태·요청 ID는 없었습니다. 원문과 해당 필드 값은 보존하지 않았습니다.

| 질문 | 조회 사용자 Fabric RequestId | 운영자 Fabric RequestId |
| --- | --- | --- |
| SQL 권한 확인 | `386816b9-3a02-40b1-9873-eb71d4475237` | `1a2c3026-7ea2-4d33-a508-bb10d4f3dac8` |
| 주문 건수 | `7fcc4f64-649f-4b41-807b-b4e165acc0ce` | `57500fae-1a1f-4b57-8c63-994aa9adc4dd` |

직후 실제 두 사용자 토큰을 쓰는 SQL 관리 검사에서는 주문·결제 SELECT가 모두 1, `db_datareader`는 모두 0이었으며 검사한 두 테이블의 활성 security predicate 및 명시적 SELECT DENY는 각각 0개였습니다. 최근 90분의 해당 사용자 이름에 한정한 Query Insights 조회는 14:34 UTC 무렵 빈 결과였으나 수집 지연과 사용자/요청 ID 미상관 때문에 SQL 미도달 증거가 아닙니다.

원래 5원천 네이티브 Q1은 사전 점검이 `ready`였으나 승인 후 `400 tool_user_error`로 실패했습니다. 이 오류만으로 해당 요청의 SQL 원인이 직접 Fabric 실패와 같다고 확정할 수 없습니다. 설정·권한은 변경하지 않았으며 SQL 또는 전체 데모 복구는 미확인입니다.

증거: `outputs/dev-wizard/20261210T143342974579Z/fabric-mcp-permissions/diagnostic.json`, `outputs/dev-wizard/20261210T143422626817Z/fabric-mcp-permissions/diagnostic.json`, `outputs/dev-wizard/20261210T143453531610Z/fabric-query-access/access.json`, `outputs/dev-wizard/20261210T143541312859Z/track4/20261210T143541599457Z/demo.json`. Query Insights는 충분한 수집 지연 후 재조회하고, 여전히 하위 오류가 없으면 위 두 직접 호출 ID·UTC 시간으로 Microsoft 지원에 실행 신원과 내부 거절 상관을 요청합니다.

## 현재 근본원인 조사 순서

현재까지 확인된 것은 조회 사용자의 직접 게시 Fabric MCP tool call 실패와 운영자 호출 성공의 차이입니다. MCP 초기화·도구 목록 성공은 SQL 실행을 증명하지 않고, Search를 우회한 재현은 Foundry/Search 경로와 공통된 실패 원인을 증명하지 않습니다. 따라서 역할 추가·SQL 모드 전환·관측 수집 활성화는 보류하고 아래 경계별 증거로 분기합니다.

| 순서 | 동일한 무입력 위저드에서 수집할 증거 | 분기와 다음 단계 |
| --- | --- | --- |
| 1. Data Agent 입력 | 실제 두 사용자의 동일한 게시 MCP, 우선 `sql-permissions` 다음 `order-count`; 응답 본문은 저장하지 않고 MCP 오류 형태, 구조화 오류 코드, Fabric RequestId만 보존 | initialize/tools/list 실패면 사용자 인증·게시 런타임 경계. tool call만 조회 사용자에서 실패하면 서비스 내부 원천 준비·위임 실행과 SQL 하위 거절 분리 필요 |
| 2. SQL 도달 | 각 호출 시각 직후 SQL Query Activity/Query Insights에서 제출 사용자, 상태 및 안전한 요청 상관 정보 확인; 기록 지연 후 재조회 | 실패 행과 유효 실행 신원이 있으면 해당 SQL 거절만 조사. 행이 없다는 사실만으로 SQL 미도달을 확정하지 않음 |
| 3. 결과 반환 | SQL 성공 기록과 MCP 결과를 시간·RequestId로 대조 | SQL 성공인데 tool call 실패면 Data Agent 결과 직렬화·반환 경계 조사 |
| 4. Foundry/Search 분리 | 직접 Fabric MCP와 네이티브 Foundry 요청의 각각의 요청 ID·시각·동일 사용자 차이를 별도 보관 | 직접 호출은 성공하고 네이티브만 실패하면 Search→Fabric 위임 경계 우선. 둘 다 같은 호출자 차이로 실패해도 공통 원인은 하위 추적 없이는 미확정 |
| 5. 변경 | 구체적 하위 거절이 확인될 때만 그 경계의 최소 변경 후 같은 고정 질문 재실행 | 관리자/쓰기 권한 부여, 모드 전환, capacity 재시작, 수집 설정 활성화는 근거·승인 없이 하지 않음 |

진단 코드는 MCP `structuredContent`의 필드 이름과 안전한 오류 코드·HTTP 상태·UUID 요청 ID만 기록하도록 보완했고, `fabric-mcp-permissions --sql-probe order-count`로 동일한 두 사용자에게 건수 대조를 선택할 수 있습니다. 집중 회귀 테스트는 통과했습니다. 당시 공유 위저드 잠금 때문에 실제 재실행이 보류됐으나, 이후의 결과는 위 무입력 재검사 절을 따릅니다.

## Fabric·Foundry 관측 가능성 추가 점검 (2026-12-10, 04:44–04:48 UTC)

무입력 위저드에서 동일 게시 Fabric MCP를 실제 두 사용자로 다시 비교했습니다. 조회자는 `isError=true`, 운영자는 `isError=false` 및 CSV 참조입니다. 안전하게 정제한 조회자 오류 조각은 `the data agent run failed [redacted] a result [redacted]`이며 원문이 아닙니다. 인식된 하위 인증·권한·SQL 오류 신호나 AADSTS 코드는 없어서 **정확한 실패 원인과 SQL 도달 여부는 여전히 미확정**입니다. Fabric 호출 RequestId는 조회자 `74ea2ec0-0b20-44cc-817b-4403527c0308`, 운영자 `bc6997a1-cbaa-4935-918f-2c515b95bbc3`입니다. `outputs/dev-wizard/20261210T044518557465Z/fabric-mcp-permissions/diagnostic.json`에 응답 원문 없이 정제된 일부 일반 단어만 남겼습니다.

기존 설정의 읽기 전용 재조회에서 Fabric 테넌트의 `AllowA365Observability=false`, 용량 오버라이드 목록 비어 있음, `MicrosoftFoundryTelemetry=true`, Foundry 프로젝트 연결 목록의 App Insights 연결 없음, Search 진단 목적지 0개가 관측됐습니다. API 설정 이름과 공식 화면의 Agent 365 항목의 정확한 매핑 및 실제 수집 여부는 별도 확인이 필요합니다. Graph `/me`는 두 사용자 모두 `401 InvalidAuthenticationToken`으로 Agent 365 라이선스·감사 접근을 판정할 수 없었습니다. 설정이나 라이선스는 변경하지 않았습니다. 증거: `outputs/dev-wizard/20261210T044541490762Z/track4-internals/diagnostic.json`.

SQL 이력 재검사(`outputs/dev-wizard/20261210T044951902885Z/fabric-query-access/access.json`)에는 04:45:37 UTC에 운영자의 주문 관련 성공 기록이 있으나 최근 직접 호출 시간대의 조회 사용자 기록은 보이지 않았습니다. 시간상 관련 가능성만 있으며 요청 ID와 직접 연결되지 않았고 수집 지연이 가능해 조회자 SQL 미도달을 확정하지 않습니다.

추가 방안:

1. **Microsoft 지원 요청:** 위 직접 Fabric 호출 ID와 아래 네이티브 실패·운영자 성공 ID, UTC 시각, 동일 원천/질문 및 사용자 차이를 함께 전달하여 실행 신원, 원천 준비, SQL 하위 오류를 추적합니다. 공개 응답만으로 원인을 확정하지 않습니다.
2. **Fabric Agent 365 관측:** [공식 절차](https://learn.microsoft.com/fabric/data-science/fabric-data-agent-agent-365-observability)의 테넌트 설정·신규 에이전트 지원 여부·할당된 라이선스·Purview/Defender 권한을 확인합니다. 지원되는 경우 Purview의 `AIInvokeAgent`/`AIExecuteTool`에서 `ConversationId`·`TraceId`를 찾고 Defender `CloudAppEvents`에서 `InvokeAgent`/`ExecuteToolBySDK`의 부모 span과 `ErrorType`/`ErrorCode`/`ErrorMessage`를 비교합니다. 기존 에이전트는 초기 릴리스에서 지원되지 않을 수 있고, 수집은 고객·개인정보 및 지역 경계를 포함할 수 있으므로 승인 없이 활성화하거나 새 에이전트를 만들지 않습니다.
3. **Foundry Traces:** [공식 Fabric–Foundry 관측](https://learn.microsoft.com/fabric/data-science/fabric-data-agent-foundry-observability)은 프로젝트의 App Insights 연결 및 읽기 권한을 요구합니다. 연결하면 이후 에이전트·도구 span을 볼 수 있지만, 현재 Search KB를 경유하는 구조에 Fabric span이 전달되는지는 미검증이며 소급 수집을 가정하지 않습니다. 수집·과금·지역 경계를 검토하고 승인하기 전에는 연결하지 않습니다.
4. **SQL과 모드 대조:** [Query Activity](https://learn.microsoft.com/fabric/data-warehouse/query-activity)는 제출자·상태·SQL 실행을 확인하는 수단이나 기록은 최대 15분 지연될 수 있어 부재가 미도달 증명은 아닙니다. [접근 모드 공식 확인](https://learn.microsoft.com/fabric/onelake/security/troubleshoot-onelake-security-for-sql-analytics-endpoints)은 SQL endpoint의 Security → View data access mode이며, 현재 자동화의 읽기 전용 API로는 확인되지 않았습니다. 화면 조작이나 모드 전환은 하지 않았습니다.

## 직접 게시 Fabric MCP 대조와 실효 권한 API (2026-12-10, 04:37–04:39 UTC)

**조회 사용자 오류는 Search를 거치지 않는 직접 Fabric Data Agent MCP에서도 재현됐습니다.** 같은 게시 SQL Data Agent와 동일한 `sql-permissions` 진단 질문을 각 실제 사용자 토큰으로 두 번씩 실행했습니다. 조회자는 두 번 모두 MCP `isError=true`, 운영자는 두 번 모두 `isError=false`이며 CSV 참조가 포함된 텍스트를 받았습니다. 도구 오류는 HTTP 400이 아닌 MCP 결과 필드이며, CSV 참조만으로 실제 SQL 실행이나 결과값을 검증한 것은 아닙니다. 두 번째 조회자 오류에 대해 제한된 오류 신호를 검사했으나 인증·권한 거절·SQL·원천·라이선스·용량·위임·시간 초과 표시와 AADSTS 코드가 확인되지 않았습니다. 오류 원문과 응답은 저장하지 않았으므로 하위 원인을 특정할 수 없습니다.

| 직접 호출 | 조회 사용자 Fabric RequestId | 운영자 Fabric RequestId |
| --- | --- | --- |
| 첫 대조 | `b1ac6927-f373-44e7-93fd-1f53f9c76691` | `0cacf695-32a3-45fd-aa2b-cbfc62f6a742` |
| 두 번째 대조 | `9197b9aa-add4-4a66-9fe3-012419aec7fe` | `946bb57c-5f43-4de6-bd5c-cf5544f85ece` |

직접 호출은 Foundry·Search를 우회하는 **원인 분리 전용 진단**이며 기존 데모 경로나 결과를 대체하지 않습니다. 따라서 이 관측은 Search만의 문제라는 가설을 약화하지만, 네이티브 실패가 직접 호출과 동일한 내부 원인이라는 사실이나 Search→Fabric 위임 신원, SQL 도달 여부를 증명하지 않습니다. Microsoft 지원에 위 직접 호출 ID와 아래 기존 네이티브 실패/성공 ID를 함께 제공해 Fabric의 사용자별 원천 준비·실행 및 하위 거절을 상관해야 합니다.

[공식 OneLake 실효 권한 미리 보기 API](https://learn.microsoft.com/rest/api/fabric/core/onelake-data-access-security/get-principal-access-records)도 두 사용자 자신의 토큰으로 시도했지만 모두 `404 EntityNotFound`였으며 권한 없음이나 정책 부재의 증거는 아닙니다. SQL endpoint의 실제 User/Delegated identity 모드는 여전히 확인되지 않았습니다. [공식 절차](https://learn.microsoft.com/fabric/onelake/security/troubleshoot-onelake-security-for-sql-analytics-endpoints)는 SQL endpoint의 Security → View data access mode를 안내합니다. 모드 전환이나 용량 재시작은 수행하지 않았습니다.

무입력 `python3 -m wizard.dev fabric-mcp-permissions </dev/null`은 고정된 권한 진단 질문만 사용합니다. Fabric 밖으로 응답이 전달될 수 있고 원문은 저장하지 않으며, 설정 쓰기나 데모 수용 성공을 주장하지 않습니다. 실행 및 서비스 측 기록이 생길 수 있습니다. 영수증은 각각 `outputs/dev-wizard/20261210T043737307726Z/fabric-mcp-permissions/diagnostic.json`, `outputs/dev-wizard/20261210T043819584095Z/fabric-mcp-permissions/diagnostic.json`; 실효 권한 API의 `404`는 `outputs/dev-wizard/20261210T043450143985Z/track4-internals/diagnostic.json`입니다. 재검사한 SQL SELECT와 테이블 목록은 이전과 동일했습니다.

## 최신 추가 추적: 게시 런타임·14테이블 권한·임시 SQL 메타데이터 권한 대조(2026-12-10, 02:53–03:24 UTC)

**네이티브 SQL은 아직 해결되지 않았습니다.** 이번에는 게시된 Fabric MCP 진입과 선택된 원천 전체의 권한을 확인하고, 발견한 VIEW DEFINITION 차이를 실제 임시 부여로 시험했습니다. 모두 같은 조회 사용자·등록 에이전트 v4·`gpt-6.1-sol`·기존 원천을 사용한 무입력 위저드 실행이며 로컬 업무 SQL/직접 Data Agent 업무 질의로 우회하지 않았습니다.

| 추가 대조 | 관측 | 판단의 범위 |
| --- | --- | --- |
| 게시된 Fabric MCP 초기화·도구 목록 | 두 실제 사용자 모두 성공, 프로토콜 `2025-06-18`, 도구 1개·동일 메타데이터 해시 | 게시 런타임 진입은 가능. 업무 도구 호출·Search OBO·SQL 실행을 검증한 것은 아님 |
| 선택된 workshop 14테이블 SQL 관리 메타데이터 | 두 사용자 모두 SELECT=1, 테이블별 가시 열 수도 동일 | 주문/결제 외 선택 테이블 하나의 일반 SELECT/열 목록 누락도 관측되지 않음 |
| VIEW DEFINITION 차이 | 운영자 14개 모두 1, 조회 사용자 모두 0 | 발견한 차이이며 SQL 실패의 원인으로 곧바로 단정하지 않음 |
| 해당 14객체에만 VIEW DEFINITION 임시 부여 | 실제 조회 사용자에서 모두 1로 적용 확인 후에도 네이티브 건수·권한 질문 각각 `400 tool_user_error` | 이 권한 부여도 관측된 즉시 복구책은 아니었음. 내부 유효 신원/캐시 상태는 여전히 미확인 |
| 새 운영자 네이티브 건수 대조 | HTTP 200, 같은 SQL Data Agent 링크 CSV `order_count=2003`·최종 답변 | 같은 시점 전체 서비스·원천이 모든 호출자에게 실패하는 것은 아님. 전체 데모 수용 성공은 아님 |

임시 VIEW DEFINITION 두 시험 모두 권한 원복과 원래 5원천 `restored-and-verified`, 시험 대화 삭제를 확인했습니다. 사후 실제 사용자 검사에서 SELECT는 14개 모두 1, VIEW DEFINITION은 다시 모두 0, 열 목록도 그대로입니다. 성공한 OneLake 읽기 역할 2개와 workspace Viewer는 무쓰기 재검증으로 보존했습니다. **Fabric이 첫 GRANT에서 자동 초기화한 SQL 사용자 레코드와 명시적 CONNECT 1개는 남아 있습니다.** 명시적 권한 총 1개가 그 CONNECT와 일치하고 추가 역할 멤버십은 0개입니다. 이를 “아무 권한도 없는 사용자 레코드”나 사용자 레코드까지의 완전 원복이라고 설명하지 않습니다. SELECT 가능 여부는 전후 동일합니다. SQL 모드·Write/Admin·용량·동의·라이선스·수집 설정은 변경하지 않았습니다.

| 승인 후 요청 시작(UTC) | 결과 | `apim-request-id` |
| --- | --- | --- |
| 03:11:26, 조회 사용자·VIEW DEFINITION 적용·건수 | 400 | `6709a150-745c-419c-93e0-e63aa8ee4674` |
| 03:14:12, 조회 사용자·같은 임시 권한·권한 질문 | 400 | `08aa7c8a-1bb9-4aed-aa79-b9f60f25aede` |
| 03:16:17, 운영자·기존 SQL 원천·건수 | 200·CSV 2003 | `4ed1327b-6b99-4e2a-a4a0-757b98603b5d` |

기존 로그의 동일 요청 상관은 각각 약 8.6초/6.6초 뒤 400·모델 입력/출력 0/0, 운영자는 약 21.0초 뒤 200·1,200/27입니다. 실패 대화에도 하위 도구 오류는 없습니다. 같은 시간창의 조회 사용자 Search→Fabric 토큰 발급 성공도 관측됐지만 이것만으로 전달 토큰·전체 OBO·SQL 실행 성공을 증명하지 않습니다. 최초 승인 요청은 별도이며 승인 재생도 하지 않았습니다. 게시 MCP 조회 사용자 초기화/도구 목록의 Fabric `RequestId`는 각각 `8aaa746f-536f-496f-842a-86804aba36c1` / `91fccdec-19b0-4c12-962f-e9b433a255fa`입니다.

**남은 차단은 위 네이티브 실패 ID의 호출자별 원천 준비·위임 실행 안쪽입니다.** 게시 항목 진입, 14테이블 SELECT/카탈로그 가시성, 이번 메타데이터 권한 부여만으로는 실패를 설명하거나 복구하지 못했습니다. 특정 Microsoft 서비스 버그나 정확한 하위 거절로 확정하려면 공급자 측 Search→Fabric Data Agent→SQL의 유효 신원·원천 준비 실패·하위 요청 ID/오류가 필요합니다. 현재 프로젝트 연결 인벤토리는 RemoteTool 한 개이며 App Insights 연결은 확인되지 않았고 Search 진단 목적지도 0개입니다. [공식 Fabric 운영 관측성](https://learn.microsoft.com/fabric/data-science/fabric-data-agent-foundry-observability)은 별도 App Insights 연결을 요구하지만 현재 Search KB를 경유하는 경로의 span 전달은 미확인입니다. 과금/수집·지역 경계를 바꾸는 설정을 승인 없이 켜거나 이를 복구책이라고 주장하지 않았습니다.

재현·원복 자동화와 문서를 보완했습니다. SQL 관리 진단의 `USER_ID(?)` 경로에서 난 미지원/구문 오류는 카탈로그 JOIN으로 바꿔 해결한 뒤 실제 권한 시험을 진행했습니다. 이 관리 진단 문제는 원래 네이티브 400과 별개입니다. 비공개 영수증(`outputs/dev-wizard/`): 게시 MCP `20261210T025626764477Z/track4-internals/diagnostic.json`; 최초 14테이블 비교 `20261210T025940442289Z/fabric-query-access/access.json`; 위 네이티브 세 시험 순서대로 `20261210T030935623437Z/`, `20261210T031225963490Z/`, `20261210T031428642758Z/`의 `source-trial/trial.json`; 역할 무쓰기 보존 `20261210T031945575085Z/fabric-query-access/access.json`; 최신 요청 상관/게시 MCP 재확인 `20261210T032050063741Z/track4-internals/diagnostic.json`; SQL principal/CONNECT 잔존 검사 `20261210T032356027270Z/fabric-query-access/access.json`. 집중 회귀 197개는 `20261210T032355329725Z/`에서 통과했으며 네이티브 복구 증거를 대신하지 않습니다.

마지막 무입력 무결성 검사(`20261210T032731858946Z/`)와 `git diff --check`도 통과했습니다. 이번 요청의 원천 시험 5건(권한 부여 전 중단 2건 포함) 모두 KB 원복, 생성된 대화 전부 삭제, 실행된 임시 VIEW DEFINITION 2건의 원복을 확인했습니다. 원래 대화형 위저드 세 파일 SHA-256과 요청 시작 대비 `.env` 포함 전체 저장 설정 digest·`gpt-6.1-sol`/v4 고정값도 보존했습니다. 자동 초기화 SQL principal/CONNECT 잔존은 위 예외대로 별도 기록하며 **현재 복구 상태는 여전히 요청한 네 항목 중 메타데이터 2개뿐입니다.**

## 앞선 복구: 테이블 접근 2개 복구, 네이티브 SQL 2개 미해결(2026-12-10, 01:13 UTC 이후)

**승인된 읽기 역할을 실제 적용해 조회 사용자의 테이블 목록과 주문 메타데이터는 복구했습니다. 그러나 두 네이티브 SQL 질문은 여전히 `400 tool_user_error`입니다. 네 항목 전체 복구나 Track 4 완료는 선언하지 않습니다.**

모든 적용·검증은 무입력 `python3 -m wizard.dev … </dev/null`로 진행했습니다. 같은 등록 에이전트 v4·`gpt-6.1-sol`·조회 사용자·기존 SQL Data Agent와 연결을 유지했습니다. F4는 `Active`/배포 `Succeeded`였지만 Resource Health는 형식 미지원 `422`여서 플랫폼 `Available`은 미확인입니다.

| 사용자 요청 항목 | 조회 사용자 변경 전 → 적용 후 | 운영자 대조 | 현재 판정 |
| --- | --- | --- | --- |
| Lakehouse 테이블 목록 | 0 → **27개** | 27개 | 복구 |
| 정확한 주문 테이블 OneLake 메타데이터 | 403 → **열 10개** | 열 10개 | 복구 |
| 네이티브 `order-count` 질문 | 400 → **동일 400** | SQL Data Agent 링크 CSV `order_count=2003`·최종 답변 | 미해결 |
| 네이티브 `sql-permissions` 질문 | 400 → **동일 400** | 기존 대조 CSV `1,1,0`·최종 답변 | 미해결 |

### 적용한 해결과 실패한 대안

1. **OneLake 읽기 역할 영속 적용:** SQL 원천의 기존 Lakehouse 한 곳에 `IQDemoQueryTablesReader`를 추가했습니다. 저장된 조회 사용자 한 명에게 `Tables` 전체의 `Read`만 부여했고 기존 `DefaultReader`·workspace Viewer는 보존했습니다. `Files`, 항목 `ReadAll`, Write/Admin은 추가하지 않았습니다. 단일 역할 API의 충돌 `Abort`·ETag 및 재조회로 검증했으며 재실행은 두 역할을 중복/쓰기 없이 보존했습니다. 직후 실제 사용자 API에서 27개/10열을 확인했습니다. **기존 OneLake 읽기 부족은 이 두 증상의 실제 원인이었지만 SQL 400의 충분한 설명은 아니었습니다.**
2. **전파 후 재시험:** 역할 적용 직후와 약 18분 뒤에도 조회 사용자 `order-count`는 400이었습니다. 이어 기존 SQL endpoint의 workshop 14테이블을 `recreateTables=false`로 refresh했고 전부 `Success`였으나 두 네이티브 질문은 계속 400, 운영자 건수는 다시 2003이었습니다. 이 API 성공을 보안 역할 동기화 완료나 SQL 모드 변경으로 해석하지 않습니다.
3. **실제 사용자별 SQL 권한 관리 검사:** 각각 본인의 토큰으로 정확한 SQL 서버/DB에 로그인해 신원을 대조했습니다. **두 사용자 모두 주문 SELECT=1, 결제 SELECT=1, `db_datareader` 소속=0**입니다. 두 테이블의 활성 SQL security predicate와 명시적 테이블/열 SELECT DENY는 각각 0개입니다. 이는 권한 함수·기존 보안 카탈로그만의 직접 관리 검사이며 업무 행을 읽거나 네이티브 답변을 보충하지 않았습니다. 성공 로그인 후 네이티브 두 질문을 다시 실행해도 400이므로 단순 첫 로그인 준비 부족도 복구책이 아니었습니다.
4. **같은 에이전트 전용 endpoint 대조:** `sql-only-agent-endpoint`로 v4를 헤더 고정하고 새 대화에서 실제 조회 사용자 `order-count`를 실행했지만 승인 후 같은 400입니다. 출력 예산도 16,000→32,768로 달라 엄밀한 경로만의 비교는 아니며 어느 변화도 복구를 입증하지 못했습니다. 운영 경로·기본 모델/버전은 변경하지 않았습니다.

### 남은 원인 경계와 증거의 한계

**일반적인 SQL 로그인 불가·주문/결제 SELECT 미부여·두 테이블의 활성 SQL RLS predicate/명시적 SELECT DENY는 현재 관측과 맞지 않습니다.** 미해결 구간은 호출자별 **Foundry 네이티브 MCP → Search 원천 준비/OBO → Fabric Data Agent → SQL 위임 실행 컨텍스트**입니다. 실제 네이티브 유효 사용자, 생성 SQL과 하위 거절 코드는 아직 노출되지 않아 특정 서비스 결함이나 정확한 단일 원인으로 확정할 수 없습니다.

기존 Query Insights의 두 호출자·최근 90분·최대 100행 메타데이터를 추가했습니다. 실제 조회 사용자의 관리용 권한 검사 성공이 기록되고, 운영자의 네이티브 성공 시간대에 주문 관련 성공도 관측됩니다. 최신 수집은 잘리지 않았고 조회 사용자 주문 관련 실행은 관측되지 않았습니다. **이력은 지연될 수 있고 문자열 기반 분류에는 관리 쿼리도 포함될 수 있으므로, 이 부재를 SQL 미도달 증명으로 쓰거나 시간 상관을 개별 네이티브 요청 연결로 간주하지 않습니다.** 원 SQL·사용자명·업무 행은 내보내지 않습니다.

실제 User/Delegated identity 모드는 여전히 미확인입니다. 모드 전환, 추가 동의·라이선스/과금/용량 변경, 새 로그 수집, 사용자 Write/Contributor/Admin 확대는 하지 않았습니다. [공식 공유 요건](https://learn.microsoft.com/fabric/data-science/data-agent-sharing)도 Lakehouse Read와 적용되는 테이블 접근을 요구하며 조회에 Write를 요구하지 않습니다. 정의 내보내기 401/보안 역할 목록 403은 관리 API 경계이지 복구된 테이블 읽기의 실패나 Write 부여 근거가 아닙니다.

마지막 세 요청의 기존 로그 상관 수집(`20261210T015558886081Z/track4-internals/diagnostic.json`)도 같은 차이를 확인합니다. 전용 endpoint 조회 사용자 건수/일반 경로 권한 질문은 각각 약 36.5초/9.4초 뒤 400·모델 입력/출력 0/0이고, 운영자 건수는 약 17.2초 뒤 200·1,200/27입니다. 이는 승인 후 요청의 사용량이며 최초 승인 요청의 토큰은 별도입니다. Search의 진단 목적지는 0개이고, 이 수집도 정확한 내부 거절을 제공하지 않습니다. 기존 로그를 읽었을 뿐 수집 설정을 추가하지 않았습니다.

현재 공개 오류만으로는 다음 최소 수정점을 결정할 수 없습니다. 아래 성공/실패 요청 ID에 대해 공급자 측 Search→Data Agent→SQL의 effective user, 토큰 교환 및 원천 준비/SQL 하위 거절 추적이 필요합니다. 이 차단을 감추려고 관리자 답변을 조회 사용자 답변으로 대체하거나 로컬 업무 SQL을 사용하지 않습니다.

| 핵심 실행(UTC) | 결과 | `apim-request-id` |
| --- | --- | --- |
| 01:35:15, refresh 후 조회 사용자 건수 | 400 | `dacaec69-e289-4eaf-959f-1131e61c2079` |
| 01:36:43, refresh 후 조회 사용자 권한 질문 | 400 | `254a9cf3-e018-4161-b843-4c77beb334fc` |
| 01:38:08, 같은 SQL 원천 운영자 건수 | 200·CSV 2003 | `cc628883-8a78-4189-bb82-3d3342f49963` |
| 01:43:16, 실제 SQL 로그인 확인 후 조회 사용자 건수 | 400 | `395e9234-a4c0-4eda-9651-1d238c1f02e5` |
| 01:44:43, 같은 조건 조회 사용자 권한 질문 | 400 | `1b9f7b5c-3bc0-4310-b768-af2f7de568d8` |
| 01:51:30, v4 전용 endpoint 조회 사용자 건수 | 400 | `618d71b0-ed82-45f7-be05-2f8183c9f83a` |

위 현재 요청의 모든 원천 시험은 원래 5원천 `restored-and-verified`·대화 삭제를 확인했습니다. 성공한 읽기 역할은 영속 보존하며 `.env`·대화형 위저드 진행·원래 질문/에이전트 정의는 바꾸지 않았습니다. `acceptanceEligible=false`와 진단 종료 `1`은 네이티브 미완료 상태를 유지합니다. [설정 문서](SETUP.md#fabric-query-access)에 기본 Viewer-only와 세 선택 옵션의 범위를 분리했습니다.

비공개 영수증(`outputs/dev-wizard/`): 역할 적용 `20261210T011307699130Z/fabric-query-access/access.json`; 복구된 메타데이터 `20261210T011353685464Z/track4-internals/diagnostic.json`; refresh `20261210T013246302583Z/fabric-query-access/access.json`; 실제 사용자별 권한·SQL 보안/이력과 최종 무쓰기 역할 재확인 `20261210T015456991259Z/fabric-query-access/access.json`. 위 표의 원천 영수증은 순서대로 `20261210T013403277153Z/`, `20261210T013531672255Z/`, `20261210T013657749750Z/`, `20261210T014159296209Z/`, `20261210T014331597371Z/`, `20261210T015017699750Z/`의 `source-trial/trial.json`입니다. 집중 회귀 173개는 `20261210T015456110686Z/`에서 통과했으며 구현 안전성 검증이지 SQL 복구 증거가 아닙니다.

최종 무입력 무결성 검사(`20261210T020035519449Z/`)와 `git diff --check`를 통과했습니다. 현재 요청의 원천 시험 9건 모두 KB 원복·대화 삭제를 재확인했고, 원래 대화형 위저드 세 파일 SHA-256·두 기본 선택 키 외 `.env` digest·`gpt-6.1-sol`/v4 고정값도 보존했습니다. **현재 완료 범위는 네 항목 중 메타데이터 두 개이며, 나머지는 위 서비스 측 추적에 막혀 있습니다.**

## 이전: OneLake 테이블 접근 거절과 최소 SQL 네이티브 대조(2026-12-10 00:27–00:56 UTC)

**조회 사용자의 OneLake 테이블 접근 차이를 실제 API 결과로 확인했습니다. 단순 주문 건수·SQL 권한 확인 질문도 조회 사용자는 `400`, 운영자는 SQL Data Agent 링크 CSV를 반환합니다. 다만 OneLake 거절이 네이티브 SQL `400`으로 연결되는 정확한 단계와 해결책의 효과는 아직 확정하지 못했습니다. 권한을 변경하거나 SQL 복구를 선언하지 않습니다.**

사용자가 무입력 위저드로 계속하라고 지시한 후, 자식 작업 없이 선택적 입력만 기다리던 원래 대화형 위저드를 Ctrl-C로 정상 일시정지했습니다. 리소스·캐시 보존 안내와 잠금 해제를 확인했으며 잠금 파일 강제 삭제나 실행 중 배포 중단은 없었습니다. 이후 모든 실제 진단·원격 실행·테스트는 `python3 -m wizard.dev … </dev/null`로 수행했습니다. 기존 에이전트 v4·`gpt-6.1-sol`·조회 사용자·연결을 유지하고 원천 격리만 임시 적용했습니다. F4는 `Active`였지만 Resource Health API는 해당 형식 미지원 `422`여서 플랫폼 상태를 `Available`이라고 주장하지 않습니다.

### 실제로 확인한 권한 경계

| 읽기 전용 대조 | 운영자 | 조회 사용자 | 해석 |
| --- | --- | --- | --- |
| Lakehouse 상세 및 정확한 SQL endpoint 연결 메타데이터 | 성공·연결 일치 | 성공·같은 연결 일치 | 항목을 전혀 못 보거나 다른 endpoint를 진단한 것은 아님 |
| Lakehouse 테이블 전체 목록 | HTTP 200, 27개; 데모 14개 모두 Managed Delta | HTTP 200, **0개** | 항목 열람 성공과 테이블 가시성이 다름. 부분 목록을 성공으로 바꾼 결과가 아님 |
| 정확한 `dbo.workshop_orders`의 OneLake Delta 카탈로그 메타데이터 | HTTP 200, 열 10개 | **HTTP 403 Forbidden** | 이 테이블의 OneLake 메타데이터 접근 거절은 실제 관측. 테이블 행이나 SQL 로그인 검사는 아님 |
| SQL Data Agent endpoint discovery | 같은 항목, `Agent.published=true` | 같은 항목, `Agent.published=true` | 미게시나 게시된 항목의 전면적 비가시성으로 설명하기 어려움. 실행 허용의 증명은 아님 |
| Lakehouse endpoint discovery | SQL Analytics 연결 속성 `DatabaseName`, `Port` | 동일 | 이 응답은 실제 User/Delegated identity 모드를 제공하지 않음 |
| SQL Data Agent 정의 내보내기 | 9개 part | HTTP 401 | **아래 API 요건 때문에 SQL 오류 원인 근거에서 제외** |

조회 사용자는 workspace `Viewer`, Lakehouse `Read`/`ViewOutput`만 있고 `ReadAll`은 없으며, **정확한 SQL endpoint에는 `Read`/`ReadData`가 있습니다.** Data Agent 항목의 `ReadAll`은 Lakehouse `ReadAll`을 대신하지 않습니다. 유일한 OneLake `DefaultReader` 역할의 항목 상속 조건은 `ReadAll`입니다. 이제 ACL 차이뿐 아니라 실제 OneLake 메타데이터 거절도 확인했지만, 이것만으로 SQL의 유효 권한이나 네이티브 원천 준비가 어디서 거절됐는지는 단정하지 않습니다.

[Data Agent 정의 내보내기 API](https://learn.microsoft.com/rest/api/fabric/dataagent/items/get-data-agent-definition)는 **Read와 Write를 모두 요구**합니다. 반면 [게시된 Data Agent 공유 문서](https://learn.microsoft.com/fabric/data-science/data-agent-sharing)는 Lakehouse `Read`와 적용되는 테이블 접근을 요구하며 조회에 Write를 요구하지 않습니다. 따라서 조회용 계정의 내보내기 401을 SQL 실패 원인이나 **Write/Contributor 부여 근거로 사용하지 않습니다.**

### 같은 네이티브 경로에서 단순화한 질문

아래 질문은 고정된 진단 allowlist에서 선택하고 원래 승인 요청과 정확히 일치할 때만 승인했습니다. 원격 등록 에이전트 → 기존 KB MCP → 기존 SQL Data Agent → 같은 에이전트 최종 답변 구조를 유지했습니다. **모델이 생성한 실제 SQL의 일치나 SQL 엔진 실행 추적까지 확보한 것은 아닙니다.**

| 진단 질문·호출자 | 실제 반환 | 승인 후 `apim-request-id` |
| --- | --- | --- |
| `order-count`, 조회 사용자 | HTTP 400 `tool_user_error`; SQL 행·최종 답변 없음 | `984aa7c9-5e03-4f03-9b0b-d1a605a1664c` |
| `order-count`, 운영자 | HTTP 200, SQL Data Agent 링크 CSV `order_count=2003` 및 최종 답변 | `aebf50f4-c51e-4db3-b4a9-44dd4e438982` |
| `sql-permissions`, 조회 사용자 | 동일 HTTP 400 | `d47152ce-2359-4bce-a34e-981e80e9e914` |
| `sql-permissions`, 운영자 | HTTP 200, CSV `can_select_orders=1, can_select_payments=1, is_datareader=0` | `84baea3d-4ffa-4d38-a209-d6e3434ab318` |
| `onelake-role-count`, 운영자·최초 | HTTP 200, CSV `onelake_security_role_count=0`; 독립 실행 검증 없음 | `b6a88799-114f-4d41-ad61-6a66e31479c6` |
| `onelake-role-count`, 운영자·대소문자 정규화 후 | HTTP 200이나 원천은 시스템 카탈로그를 지원하지 않아 **쿼리를 실행하지 않았다고 명시**. 역할 수/원래 SQL 오류 없음 | `0a086e6b-52ee-444e-bfb9-408dfcba06fe` |

단순 건수·권한 함수에서도 사용자 차이가 나므로 “복잡한 Q1 조인/계산만 잘못됨”은 충분한 설명이 아닙니다. 운영자의 `1,1,0`은 **운영자 자신의 결과**이며 조회 사용자의 권한 값이 아닙니다. `db_datareader` 소속 0인데 SELECT 허용 값이 반환됐으므로 해당 역할의 소속 자체가 모든 호출자에게 필수라고 주장하지 않습니다.

SQL 카탈로그 역할 확인은 접근 모드 판별 근거를 얻으려는 추가 시도였습니다. 최초 0은 대소문자 구분 collation의 접두어 비교 한계가 있어 `UPPER(name)`으로 보완했으나 후속 원천은 실행을 거절했습니다. **첫 0을 Delegated identity 모드의 증거로 사용하지 않으며**, 후속 HTTP 200도 SQL 실행 성공으로 세지 않습니다. 네이티브 서비스가 생성 쿼리/실행 기록을 보장하지 않는 한계를 그대로 보존합니다.

첫 네 건의 요청 로그에서 실패한 승인 후 호출은 각각 약 14.4초/12.1초 뒤 400이며 기록된 입력·출력 토큰은 0/0입니다. 성공 운영자는 약 29.2초/19.2초 뒤 200입니다. 원래 승인 요청은 모두 저장되어 결정만 전달했습니다(`approvalRequestReplayed=false`). 실패 대화는 하위 거절 코드를 노출하지 않았습니다. 이 기록만으로 정확한 Fabric/SQL 내부 실패 단계를 결정하지 않습니다.

해당 네 요청을 포함한 **00:34:21–00:45:16 UTC** 자체 감사는 조회 사용자 Fabric 12건·AI/Search 1건, 운영자 Fabric 27건·SQL 3건·AI/Search 2건이며 둘 다 `truncated=false`입니다. 관측된 모든 이벤트는 `errorCode=0`, 조건부 액세스 성공입니다. 조회 사용자 SQL 발급 이벤트는 이 창에 없지만, 캐시·감사 집계/지연과 개별 요청 span 부재 때문에 SQL 미도달이나 전체 OBO 성공을 확정하지 않습니다. 뒤의 두 역할 수 시험은 이 감사 창에 포함되지 않습니다.

### 현재 결론과 남은 판별

**문제 위치는 workspace 등록 자체보다 아래인 Lakehouse/OneLake 테이블 접근과 네이티브 원천 준비·SQL 실행 경계로 좁혀졌습니다.** OneLake 주문 테이블 메타데이터 거절은 확정이고, 이를 SQL `400`의 단독 원인이라고 하는 것은 아직 가설입니다.

- **SQL User identity 모드라면:** OneLake 테이블 권한과 보안 역할 동기화가 적용됩니다. 최소 주문 테이블 읽기 역할의 승인된 임시 추가 → 같은 네이티브 `order-count` → 원복/재조회 대조가 직접적인 판별입니다. 모든 Lakehouse의 `ReadAll`이나 workspace Contributor로 확대할 이유는 없습니다.
- **SQL Delegated identity 모드라면:** 최종 사용자의 OneLake 권한 부족만으로 SQL 테이블 거절을 설명할 수 없습니다. 기존 `ReadData` 외의 유효 SQL DENY/정책 또는 Data Agent의 메타데이터 준비·사용자 위임 경로를 구분해야 합니다. 특정 SQL DENY가 발견됐다는 뜻은 아닙니다.
- **실제 모드/하위 오류 확보:** [공식 SQL OneLake 문제 해결 문서](https://learn.microsoft.com/fabric/onelake/security/troubleshoot-onelake-security-for-sql-analytics-endpoints)의 **Security → View data access mode** 열람이나 위 성공/실패 요청 ID에 대한 공급자 측 Search → Data Agent → SQL 유효 사용자·하위 거절 추적이 필요합니다. 모드 전환이나 MetadataSync를 진단으로 몰래 실행하지 않습니다.

테이블 범위를 제한한 임시 OneLake 읽기 부여 대조는 승인을 얻지 못해 실행하지 않았습니다. 새 역할·동의·라이선스·감사 수집·SQL 모드·용량은 변경하지 않았습니다. **SQL 복구 및 전체 데모는 미완료**이며 추가 판별은 권한 변경 승인 또는 현재 노출되지 않는 서비스 측 증거에 막혀 있습니다.

여섯 원천 시험 모두 원래 5원천을 `restored-and-verified`로 원복하고 대화 삭제를 확인했으며 `localConfigurationChanged=false`, `acceptanceEligible=false`입니다. 진단 종료 `1`은 이 미확정 상태를 유지합니다. 세 진단 질문과 메타데이터 대조를 무입력 자동화·한영 Track 4 문서에 추가했으며 일반 Q1–Q5와 등록 에이전트 정의는 변경하지 않았습니다.

비공개 영수증(`outputs/dev-wizard/`): 용량 `20261210T002703634395Z/`; 메타데이터·첫 네 요청 감사 `20261210T004441592372Z/track4-internals/diagnostic.json`; 위 여섯 원천 시험은 순서대로 `20261210T003253763925Z/`, `20261210T003607467910Z/`, `20261210T003756569802Z/`, `20261210T004108116246Z/`, `20261210T004924234971Z/`, `20261210T005412458954Z/`의 `source-trial/trial.json`입니다.

최종 집중 회귀 126개(`20261210T005920813500Z/`)와 무입력 무결성 검사(`20261210T005821672729Z/`)를 통과했습니다. 원래 대화형 위저드 세 소스 SHA-256, 두 기본 선택 키 외의 `.env` digest, `gpt-6.1-sol`/v4 고정값도 보존을 확인했습니다. 구현 검증을 SQL/전체 데모 복구로 표시하지 않습니다.

## 이전: SQL 호출 신원 원인 재분석과 당시 추가 실행 차단(2026-12-10)

**기존 SQL-only 영수증 12건의 구성까지 교차 확인했습니다. 조회 사용자 9건은 모두 HTTP 400, 운영자 3건은 모두 실제 CSV와 최종 답변을 반환했습니다.** 아래는 저장된 결과의 재분석이며 12월 10일 새 SQL 실행 결과가 아닙니다.

| 저장된 SQL-only 실행 범위 | 조회 사용자 | 운영자 |
| --- | --- | --- |
| 12월 9일 전체 | 9회 중 9회 `400 tool_user_error` | 3회 중 3회 HTTP 200·SQL Data Agent 링크 CSV·최종 답변 |
| Viewer 등록 이후 부분집합 | 6회 중 6회 같은 400 | 2회 중 2회 같은 성공 |

12건 모두 `gpt-6.1-sol`/v4·Q1이고, ETag와 null 필드를 제외해 정규화한 **실제 SQL-only KB 정의의 SHA-256이 모두 `3acdf60a737ddbbfeee37c6fbf0a6e872f7c2b9d22cc8f9b700a73989c951228`로 동일**했습니다. 승인 후 요청의 필드 집합도 같으며, 모두 저장된 원래 승인 요청에 결정만 보냈습니다(`approvalRequestReplayed=false`). 전부 `restored-and-verified`, 대화 삭제 확인 상태입니다. 현재 저장된 설정에서도 Foundry 운영자 대조와 Fabric ACL/감사에 쓰는 운영자의 로그인 힌트와 tenant가 같습니다. 다만 과거 실제 전달 토큰의 전체 체인까지 증명한 것은 아닙니다.

**추가로 명확해진 해석:** [공식 SQL OneLake 문제 해결 문서](https://learn.microsoft.com/fabric/onelake/security/troubleshoot-onelake-security-for-sql-analytics-endpoints#user-cant-query-a-table-in-user-identity-mode)는 Admin/Member/Contributor와 Viewer의 데이터 권한 평가가 다를 수 있음을 명시합니다. 따라서 **Admin 운영자가 성공했다는 사실은 데이터/서비스가 그 경로에서 응답 가능함을 보여주지만, Viewer의 유효 데이터 권한이 정상이라는 증거는 아닙니다.** 반대로 이 차이만으로 Contributor가 필수라고 결론내리거나 권한을 높이지 않습니다.

원인 후보는 다음처럼 제한됩니다.

- **SQL endpoint가 User identity 모드인 경우:** 조회 사용자의 Lakehouse `ReadAll` 부재와 유일한 `DefaultReader` 역할의 `ReadAll` 조건이 현상과 부합합니다. OneLake 테이블 접근 부족 또는 해당 보안 동기화가 구체적 후보입니다. 실제 모드는 미확인이므로 이 조건을 생략해 원인으로 확정하지 않습니다.
- **Delegated identity 모드인 경우:** 최종 사용자의 OneLake `ReadAll` 부재로 설명할 수 없습니다. 확인된 endpoint `Read`/`ReadData` 외에 실제 SQL의 유효 권한·정책 평가 또는 Fabric Data Agent의 사용자별 원천 준비/위임·실행 경로를 확인해야 합니다. SQL 보안 정책이 실제 존재하거나 거절했다는 증거는 아직 없습니다.
- **네이티브 사용자 위임/실행:** 조회 사용자 자신의 SQL 토큰 발급과 Fabric 대상 인증은 성공하지만, 이것이 Search/Data Agent의 SQL OBO 성공은 아닙니다. 저장된 감사에서 성공 운영자의 SQL 발급과 실패 사용자의 Fabric 발급까지만 관측된 차이는 이 경계를 지지하되, 캐시·감사 집계로 인해 SQL 미도달을 확정하지 않습니다.

운영자가 반환한 CSV는 실제 SQL Data Agent 항목 링크가 있는 grounding입니다. 한편 일반 5원천 조회 사용자의 숫자는 **Ontology 링크**이므로 SQL Data Agent 성공으로 바꿔 해석하지 않습니다. **질문·KB·모델이 같아도 서버가 생성한 SQL이 동일하다는 실행 추적은 없으므로**, 비결정적 쿼리 생성 차이까지 완전히 배제한 실험은 아닙니다.

**추가 실행의 실제 차단:** `python3 -m wizard.dev capacity-diagnose </dev/null`은 `Another wizard is already running in this checkout.`으로 서비스 호출 전에 거절됐습니다. 읽기 전용 프로세스 확인상 같은 체크아웃에서 원래 `python -m wizard`가 실행 중입니다. 정상 `q` 종료 승인도 확보하지 못해 프로세스 종료·기존 터미널 입력·잠금 삭제·다른 경로의 서비스 호출은 하지 않았습니다. 따라서 이번에 용량 상태·SQL 모드·권한을 새로 확인했다거나 네이티브 재대조를 수행했다고 주장하지 않습니다. 코드/설정/권한 변경 없이 이 문서의 기존 증거 해석만 보완했습니다.

잠금 해제 후 가장 먼저 구분할 읽기 전용 확인은 각 호출자의 [Lakehouse 테이블 메타데이터](https://learn.microsoft.com/rest/api/fabric/lakehouse/tables/list-tables)와 [정확한 SQL endpoint 연결 메타데이터](https://learn.microsoft.com/rest/api/fabric/sqlendpoint/items/get-connection-string) 접근입니다. 성공해도 실제 테이블 읽기/OBO의 증거는 아닙니다. 실제 SQL 보안 모드와 아래 요청 ID의 유효 사용자·하위 거절 로그가 최종 판별에 필요합니다. 새 역할 부여·동의·보안 모드 전환이나 로컬 직접 SQL 실행은 수행하지 않았습니다.

## 이전: 재시작 후 SQL·Graph 호출 신원과 실행 진행 비교(2026-12-09 17:02–17:36 UTC)

**재시작은 사용자별 오류를 해결하지 않았습니다. GraphModel의 실행 권한 차이를 확인했고, SQL은 정확한 endpoint `ReadData`와 사용자 자신의 SQL 토큰 발급까지 정상임을 확인했습니다. SQL의 세부 거절 원인은 여전히 확정하지 못했습니다.** 사용자가 재시작한 F4는 `Active`, 재개 성공 시각은 17:00:33 UTC였습니다. 이 조사에서 용량·일정·과금이나 권한은 변경하지 않았습니다.

같은 원격 에이전트 v4·`gpt-6.1-sol`·원래 Q1·네이티브 KB MCP를 유지하고 기존 원천만 임시 분리했습니다. 모든 실행은 무입력 개발 위저드로 수행했으며 로컬 SQL/GQL/KB 조회나 별도 합성은 없습니다.

| 원천·호출 신원 | 재시작 후 실제 결과 | 최종 `apim-request-id` |
| --- | --- | --- |
| SQL-only, 조회 사용자(대조 전) | 승인 후 HTTP 400 `tool_user_error`, SQL 행·최종 답변 없음 | `8e1cdd48-9dfd-4de8-b26b-a0661b7c6a13` |
| SQL-only, 운영자 | 실제 CSV 919 / 1,500 = 약 61.27% 및 같은 에이전트 최종 답변 | `23e04335-a781-4c0f-af25-addce6375140` |
| SQL-only, 조회 사용자(대조 후) | 같은 승인 후 HTTP 400, 여전히 SQL 행 없음 | `727291fd-c98c-405f-852c-2d418da748b9` |
| Graph-only, 조회 사용자 | 같은 승인 후 HTTP 400 `tool_user_error` | `6fa78ab6-7c56-4ab0-8767-6acbdb53a2fe` |
| Graph-only, 운영자 | 실제 Graph CSV 5행 및 같은 에이전트 최종 설명 | `4e9df40b-9f1a-4e73-8664-8a76e5857228` |
| SQL-only, 조회 사용자(아래 5원천 재검증 후) | 승인 후 동일 HTTP 400; 자신의 SQL 토큰 발급 후에도 지속 | `9a16fc14-a066-4650-b80f-2f6ad29b3a6d` |

운영자 SQL 값은 원천의 실제 데이터 반환 증거이며 캠페인별 Q1 집계의 독립 검증은 아닙니다. Graph 5행 예시도 모집단 집계가 아닙니다. **여섯 격리 시험 모두 원래 5원천을 ETag 원복·재조회했고 대화 삭제를 확인**했습니다. Viewer 등록 2시간 이후·용량 재시작 이후에도 같은 SQL 사용자 차이가 나므로 단순한 2시간 이내 공유 전파나 공통 재시작 미완료만으로는 설명되지 않습니다. 모든 캐시/전파 영향을 배제했다는 뜻은 아닙니다.

**원래 5원천 경로에는 부분적인 진전도 있었습니다.** 17:29 시작의 일반 `track4 --scenario Q1`은 원래 조회 사용자로 최종 답변과 grounding 문서 2개를 반환했습니다. 첫 문서는 **Ontology 항목 URL이 붙은 CSV**로 `total_orders=1500`, `orders_with_authorized_payment=919`, 제공 비율 `0.613`, 승인 기록 없는 결제 주문 `581`, 결제 기록 없는 주문 `0`입니다. 이는 SQL Data Agent가 반환한 자료로 확인되지 않았으며, 링크만으로 실제 하위 실행을 증명하지도 않습니다. 두 번째 Graph Data Agent 링크 문서는 **`Campaign` 노드 타입 접근 오류로 쿼리 실행 실패**를 설명하며 업무 규칙은 원본 내부 정책 문서로 검증되지 않았다고 최종 답변도 명시했습니다. 따라서 “모든 내부 데이터가 반환되지 않는다”는 현재 상태가 아니지만 SQL 원천 복구·Graph 관계 검증·Work IQ 업무 근거가 완료된 것도 아닙니다. 이 직후 SQL-only를 다시 실행해 위 마지막 400을 확인했습니다.

일반 Q1은 `agentExecutionStatus=succeeded`, `agentResponseStatus=completed`, `nativeGroundingStatus=provided`이나 지표/원천별 검증은 `unverified`입니다. 최종 response ID는 `resp_04e849d20267f20f006b19906a9b94819087cd9dde30d57d81`입니다. 원래 질문이 같아도 Data Agent가 생성한 SQL/GQL이 같다는 보장은 없으며, 이 대조만으로 특정 권한을 400의 유일한 원인으로 확정하지 않습니다.

**새롭게 좁힌 권한·위임 경계:**

| 확인 사항 | 결론과 남은 한계 |
| --- | --- |
| 정확한 SQL endpoint 연결 | 활성 Lakehouse 상세의 endpoint ID와 목록을 대조해 `bindingConfirmed=true`; 그 정확한 endpoint에서 조회 사용자 `Read` + `ReadData` 확인. 이전 중지 상태의 연결 미확인 한계를 해소 |
| OneLake 정책 | 조회 사용자 Lakehouse `ReadAll` 부재와 `DefaultReader` 조건은 그대로. 실제 SQL의 User identity/Delegated identity 모드는 여전히 미확인이므로 SQL 원인으로 확정하지 않음 |
| GraphModel 실행 권한 | 조회 사용자는 `Read`만, 운영자는 `Execute` 포함. [공식 공유 문서](https://learn.microsoft.com/fabric/graph/share-graph-manage-permissions)는 `Read`를 구조 열람, `Execute`를 쿼리/알고리즘 실행 권한으로 구분. 구체적인 실행 권한 부족을 확인했지만 권한 변경 대조는 하지 않았으므로 이 400의 단독 원인이나 SQL 원인으로 확대하지 않음 |
| 계정 요건 | 두 사용자 모두 enabled `Member`, 관련 Fabric/Power BI 플랜 `Enabled`; 이전 운영자 Graph 프로필 401 한계 해소. Fabric 초기 등록 등 모든 사용자 요건을 증명하지는 않음 |
| SQL 토큰 발급 자격 | 두 사용자 모두 자신의 tenant/object ID·SQL audience·delegated scope가 일치하는 Azure CLI SQL 토큰 발급 성공. 조회 사용자가 SQL 대상 토큰을 전혀 발급받지 못하는 계정은 아님. 토큰은 SQL이나 에이전트에 주입하지 않았고 Fabric OBO/실제 SQL 권한 성공으로 해석하지 않음 |
| 네이티브 요청 시간대의 자체 Entra 감사 | 아래 완전한 범위 결과에서 운영자는 Fabric → SQL 대상 발급까지 관측되지만 조회 사용자는 Fabric 대상까지만 관측. 관측된 실행 진행 차이이며 SQL 접촉 부재의 증명은 아님 |

**완전한 범위 감사:** 성공 운영자/실패 조회 사용자 요청으로 유도한 **17:07:51–17:11:17 UTC** 창에 대해 각 사용자가 자신의 비대화형 이벤트만 읽었습니다(최대 200행, 둘 다 `truncated=false`). 조회 사용자는 Fabric 6건, 운영자는 Fabric 18건·SQL 2건·AI/Search 2건이었고 **관측된 모든 이벤트는 `errorCode=0`, 조건부 액세스 성공**이었습니다. 운영자의 SQL 대상 발급은 17:08:25/17:08:34 UTC, 상관 ID는 `17a65338-d56b-45a1-854e-a22374cc2987` / `cd124e15-27dd-4eab-ade6-5f8afee4ffdc`입니다. 조회 사용자 SQL 이벤트는 이 창에 없었습니다. 공통의 미분류 client app도 두 사용자 모두에게 나타나 그것만으로 실패 원인이라 하지 않습니다.

이 감사는 시간 상관관계이며 Search → Data Agent → SQL의 개별 span 추적이 아닙니다. 캐시된 토큰·감사 집계/지연 때문에 새 SQL 발급 이벤트 없이 호출할 수도 있어 **“조회 사용자는 SQL에 도달하지 않았다” 또는 “모든 OBO가 성공했다”로 단정하지 않습니다.** 실패 대화는 여전히 원래 메시지·도구 목록·승인 요청만 저장하고 원천 거절을 노출하지 않습니다.

**확정에 필요한 다음 근거:** SQL 보안 모드와 실제 데이터 정책 확인 또는 위 성공/실패 요청의 공급자 측 유효 사용자·하위 거절 추적입니다. 승인 전에는 최소 데모 테이블 OneLake 읽기 역할의 임시 추가/원복 시험도 하지 않습니다. Graph 공유 문서는 현재 프로그래밍 방식 공유를 지원하지 않는다고 명시하므로 임의 권한 API를 만들지 않습니다. [Agent 365의 Fabric 호출/도구 감사](https://learn.microsoft.com/fabric/data-science/fabric-data-agent-agent-365-observability)도 조사했지만 기존 두 Graph 토큰에 `ThreatHunting.Read.All`이 없어 해당 고급 헌팅 경로를 실행하지 않았습니다. 추가 동의·라이선스·감사 수집 활성화는 하지 않았으며 기존 Data Agent 및 Graph/Ontology 도구 추적의 문서상 지원 제한도 있습니다.

진단 자동화에 Graph-only 조회 사용자/운영자 대조, GraphModel ACL, 두 사용자의 자체 역사 감사와 SQL 토큰 자격 검사를 추가했습니다. Azure 감사의 `.35Z` 등 가변 소수점 시각을 Python 3.10에서 파싱하지 못하던 진단 버그도 수정했습니다. 이는 네이티브 `tool_user_error`의 원인과 별개입니다. 원문 프롬프트·정책·사용자명·토큰은 요약 진단에 내보내지 않습니다.

비공개 영수증(`outputs/dev-wizard/`): 용량 `20261209T170233191986Z/`; 정확한 endpoint 연결 `20261209T170324081821Z/track4-internals/diagnostic.json`; 처음 SQL 세 실행 `20261209T170401913991Z/`, `20261209T170702848059Z/`, `20261209T170855643953Z/`; Graph 두 실행 `20261209T171322036708Z/`, `20261209T171655237021Z/`의 `source-trial/trial.json`; Graph ACL `20261209T171845083267Z/track4-internals/diagnostic.json`; 완전한 이중 감사 `20261209T172021773110Z/track4-internals/diagnostic.json`; SQL 토큰·감사 권한 최종 확인 `20261209T172808865520Z/track4-internals/diagnostic.json`; 원래 5원천 부분 응답 `20261209T172946661014Z/track4/20261209T172947148621Z/demo.json`; 마지막 SQL-only 실패·원복 `20261209T173428671316Z/source-trial/trial.json`.

집중 회귀 185개를 무입력 위저드로 통과했습니다(`20261209T172807759390Z/`). 기본 조회 사용자·원래 5원천·`gpt-6.1-sol`/v4를 유지하며 **원인 상세와 전체 데모는 미해결**, `fullDemoVerified=false`입니다.

무입력 무결성 검사도 통과했습니다(`20261209T173232405457Z/`). 원래 대화형 위저드 세 소스 SHA-256, 두 기본 선택 키를 제외한 `.env` digest, `gpt-6.1-sol`/v4 선택 보존을 확인했습니다.

## 이전: 원천 ACL·OneLake 정책·위임 감사 비교(2026-12-09 16:38–16:49 UTC)

**구체적인 차이는 조회 사용자의 Lakehouse `ReadAll` 부재이며, SQL 엔드포인트의 `ReadData` 부재는 아닙니다. 다만 이 차이가 원래 SQL 오류의 원인인지는 아직 확정하지 못했습니다.** 모든 수집은 무입력 개발 위저드의 `track4-internals`로 수행했고 원천 ACL·OneLake 역할·사용자 요건·원래 실패 시간대의 위임 로그를 비교했습니다. 데이터 질의·역할 부여·동의·보안 모드 변경은 하지 않았습니다.

| 검증한 가설 | 실제 관측과 해석 |
| --- | --- |
| Viewer 등록 누락 | 운영자는 Admin, 조회 사용자는 Viewer로 재확인. 단순 workspace 미등록은 현재 현상을 설명하지 못함 |
| SQL Data Agent 읽기 누락 | 조회 사용자에 `Read` 및 추가 `ReadAll`이 있음. Data Agent 접근과 연결 Lakehouse의 데이터 접근은 별개 |
| SQL 엔드포인트 `ReadData` 누락 | workspace의 단일 SQL 엔드포인트에서 조회 사용자 `Read` + `ReadData` 확인. 단, 용량 중지로 저장된 Lakehouse와 이 endpoint ID의 정확한 연결은 재확인하지 못함(`bindingConfirmed=false`) |
| OneLake 데이터 읽기 정책 차이 | Lakehouse에서 운영자는 `ReadAll`, 조회 사용자는 `Read`만 있음. 유일한 `DefaultReader` 역할의 가상 멤버 조건은 `ReadAll`이며 조회 사용자의 직접 멤버 등록도 없음. 구체적인 권한 차이지만 SQL 보안 모드 확인 전에는 원인으로 단정할 수 없음 |
| 사용자별 행/열 필터 | 조회된 OneLake 역할은 `DefaultReader` 하나이며 행/열 제약은 없음. SQL `DENY`·RLS·CLS·Purview 정책까지 없다는 뜻은 아님 |
| 계정 비활성/외부 Guest/관련 플랜 정지 | 조회 사용자는 `accountEnabled=true`, `Member`, Fabric/Power BI 관련 플랜 `Enabled`. Fabric Free 초기 등록 및 모든 Data Agent 사용자 요건까지 확인된 것은 아님. 운영자 Graph 프로필은 401로 비교 불가 |
| 토큰 발급 또는 조건부 액세스 차단 | 원래 실패가 포함된 14:31:40–14:37:53 UTC 창에서 Fabric 대상 비대화형 이벤트 8건 모두 `errorCode=0`, `conditionalAccessStatus=success`. 관측된 Fabric 인증 단계의 일괄 차단 가설에 반대되는 증거이며 실제 전달 토큰·SQL 실행 성공의 증명은 아님 |
| 전파 지연만의 문제 | Viewer 부여 2시간 뒤의 SQL 재실행은 용량 선행 점검에서 중단됨. 따라서 2시간 경과 후에도 같은 SQL 오류가 재현됐다고 주장하지 않음 |
| 서버 측 위임·실행 처리 | 승인 후 실패 경계는 유지되지만 기존 응답/대화/계정 로그에는 Search → Data Agent → SQL의 유효 사용자와 원천 거절 사유가 없음. ACL 원인과 서비스 결함을 최종 구분하지 못함 |

**보안 모드에 따른 판정:** [SQL 엔드포인트 OneLake 보안 문서](https://learn.microsoft.com/fabric/onelake/security/sql-analytics-endpoint-onelake-security)에 따르면 **User identity** 모드에서는 OneLake 역할이 데이터 접근을 결정하므로 위 `ReadAll`/테이블 역할 차이가 유력한 후보입니다. **Delegated identity** 모드라면 SQL 권한과 정책을 확인해야 하며 `ReadAll` 부재만으로 실패를 설명할 수 없습니다. 모드는 아직 미확인입니다. 진단을 위해 workspace 전체 쿼리에 영향을 주는 모드 전환이나 광범위한 `ReadAll`/Contributor/Admin 부여는 하지 않습니다. [DefaultReader 동작](https://learn.microsoft.com/fabric/onelake/security/data-access-control-model)과 [Data Agent 공유 요건](https://learn.microsoft.com/fabric/data-science/data-agent-sharing)도 함께 구분합니다.

**추가 실험의 한계:** OneLake effective-access API는 두 사용자 대상 모두 HTTP 400이어서 사용자별 거절의 증거로 쓰지 않습니다. 조회 사용자의 OneLake 역할 목록 403은 정책 관리 메타데이터 접근 제한이지 곧바로 SQL 읽기 거절을 의미하지 않습니다. 원래 시간대 감사의 첫 최대 30행은 `truncated=true`였고, 이를 최대 200행으로 확대하는 후속 읽기는 Graph HTTP 429로 실패했습니다. 실패 기록 부재를 전체 위임 성공으로 해석하거나 자동 반복하지 않았습니다.

**현재 공통 차단은 새로 발생한 용량 중지입니다.** 기존 F4는 이제 `Paused`; Activity Log에는 **15:41:02 UTC 애플리케이션 신원의 `suspend/action` 성공**이 있습니다. 이는 용량이 Active였던 14:32의 사용자별 차이를 소급 설명하지 않습니다. 현재 Lakehouse 상세는 404 `CapacityNotActive`여서 endpoint 연결 확인과 활성 상태의 네이티브 SQL 재대조가 막혔습니다. 중지 앱의 친숙한 이름/목적은 확인하지 못했습니다. F4 재개 승인은 받지 못했으며 용량·일정·과금은 변경하지 않았습니다. Resource Health도 422 `UnsupportedResourceType`이므로 플랫폼 가용성은 미확정입니다.

**다음 판별 조건:** 기존 F4 재개 승인 후 정확한 endpoint 연결과 보안 모드를 확인해야 합니다. User identity라면 필요한 테이블의 최소 OneLake 읽기 역할, Delegated identity라면 SQL 정책을 우선 확인하고, 아래 이전 절의 실패/성공 요청 ID로 공급자 측 유효 사용자·하위 거절 추적을 요청합니다. 변경이 승인되면 같은 원래 조회 사용자·에이전트 v4·Q1의 네이티브 SQL 대조와 원래 5원천 검증으로 확인합니다. 현재는 특정 권한을 원인으로 확정하거나 복구를 선언하지 않습니다.

자동화는 `tools/diagnose_fabric_caller.py`를 기존 `track4-internals`에 통합했습니다. 저장된 두 신원과 조회 사용자 object ID를 검증하며, 관리 API의 ACL은 두 호출자의 권한만, 정책은 역할 종류·멤버 여부·행/열 제약 존재 여부만 내보냅니다. 불완전한 목록과 실패는 `unavailable`로 유지하고 원문 정책·사용자명·토큰은 내보내지 않습니다. `--request-id`가 있으면 상관 로그로 유도한 최대 15분 범위에 앞뒤 1분을 더해 최대 200행을 수집하며 기본은 최근 90분·30행입니다.

비공개 영수증(`outputs/dev-wizard/`): 현재 용량 `20261209T163802172359Z/capacity-diagnostic/diagnostic.json`; ACL·OneLake·계정·원래 시간대의 성공/CA 로그 `20261209T164718130421Z/track4-internals/diagnostic.json`; 확대 감사의 Graph 429 `20261209T164912649214Z/track4-internals/diagnostic.json`. 기존 5원천·기본 조회 사용자·`gpt-6.1-sol`/v4·연결·`.env`·대화형 위저드를 유지하며 `fullDemoVerified=false`입니다.

최종 무입력 집중 회귀 181개(`20261209T165422048582Z/`) 및 무결성 검사(`20261209T165422799297Z/`)를 통과했습니다. 원래 대화형 위저드 세 소스 SHA-256, 두 기본값 키를 제외한 `.env` digest, `gpt-6.1-sol`/v4 선택도 보존을 확인했습니다. 진단 자동화의 검증이며 네이티브 SQL 오류 복구를 뜻하지 않습니다.

## 이전: `400 tool_user_error`의 호출 사용자별 실행 차이 재확인(2026-12-09 14:30–14:45 UTC)

**실패 구간은 승인 후 네이티브 SQL 도구 실행 → 결과 반환이며, 그 안의 정확한 하위 거절 원인은 아직 확정하지 못했습니다.** Viewer 등록 뒤에도 같은 원격 에이전트 v4·`gpt-6.1-sol`·원래 Q1·SQL-only에서 조회 사용자는 실패하지만 운영자는 실제 CSV와 동일 에이전트의 최종 답변을 받았습니다. 따라서 SQL 데이터 부재, 공통 모델/질문/도구 스키마 결함 또는 최종 모델이 받은 표를 버리는 현상으로 설명할 근거는 없습니다. 단, 이 대조만으로 사용자별 ACL과 서버 측 사용자 위임/실행 결함을 구분할 수는 없습니다.

| 현재 수집한 근거 | 확인된 내용과 한계 |
| --- | --- |
| 조회 사용자 SQL-only | 승인 후 HTTP 400 `invalid_request_error` / `tool_user_error`; 고정 신호는 `tool-invocation-error`뿐. 원천의 401/403/502나 AADSTS 코드는 노출되지 않음 |
| 같은 경로의 운영자 SQL-only | 실제 CSV 919 / 1,500 = 약 61.27% 및 최종 답변 반환. 전체 캠페인별 Q1·5원천 검증 통과를 뜻하지 않음 |
| 실패 직후, 삭제 전 대화 항목 전체 재조회 | `message`, `mcp_list_tools`, `mcp_approval_request` 각 1개만 저장됨. `mcp_call`·원천 오류 없음. Fabric 요청이 없었다는 뜻은 아님 |
| 두 신원의 Fabric 메타데이터 | workspace·SQL Data Agent·Lakehouse 모두 읽힘. 실제 테이블/OneLake 정책·SQL 실행 권한을 증명하지 않음 |
| 당시 용량 | F4 `Active`, provisioning `Succeeded`. Resource Health는 422 `UnsupportedResourceType`이므로 플랫폼 상태를 `Available`로 대체하지 않음 |
| 관련 Fabric AI tenant 설정 | `EnableAOAI=true`, 허용/제외 보안 그룹 없음; 용량별 override도 빈 목록. 현재 사용자만 제외하는 Copilot 그룹 제한은 발견하지 못함 |
| 조회 사용자 자신의 비대화형 Entra 로그 | 실패와 겹치는 14:32:31–14:32:40 UTC에 Fabric 대상 토큰 발급 성공(`errorCode=0`) 6건 관측. 토큰 누락/미동의를 확정하는 증거가 아님. 시간 상관관계이며 실제 전달 토큰·원천 실행 span은 아님 |
| 기존 계정 로그 | 실패한 후속 호출은 HTTP 400·입출력 0토큰, 운영자 성공 후속 호출은 HTTP 200·입력 1,289/출력 354토큰. 원천별 오류 메시지는 없고 Search 진단 설정도 `settings:[]` |

Entra 확인은 [문서화된 beta 비대화형 sign-in 필터](https://learn.microsoft.com/graph/api/signin-list?view=graph-rest-beta)로 **저장된 조회 사용자 자신·최근 90분·최대 30행**만 읽었습니다. 원시 사용자명·IP·기기·정책·오류 문장은 보존하지 않고 시각·대상/앱 분류·상관 ID·숫자 코드만 남깁니다. 현재 결과는 `truncated=true`여서 실패 기록의 부재를 전체 위임 성공으로 해석하지 않습니다. 앞선 v1.0 필터 요청의 400은 진단 API 계약 문제이며 네이티브 도구 오류와 구분합니다. 운영자 Graph 감사 조회의 401도 SQL 실패의 원인으로 쓰지 않습니다. 새 동의나 감사 권한은 요청하지 않았습니다.

**남은 범위:** 조회 사용자의 실제 원천별 데이터 정책/사용자 요건 또는 네이티브 서비스의 사용자별 위임·실행 처리입니다. 이를 구분하려면 아래 요청의 Search → Fabric Data Agent → SQL/OneLake 하위 실행과 사용자 컨텍스트에 대한 **서비스 측 추적**이 필요합니다. 현재 로그에는 그 증거가 없어 특정 ACL·라이선스·조건부 액세스·전파 지연·내부 모듈을 원인으로 단정하거나 더 높은 역할을 부여하지 않았습니다.

| 공급자 추적 대상 | UTC 시각 | 최종 `apim-request-id` |
| --- | --- | --- |
| 조회 사용자 실패 | 14:32:27 요청 시작, 약 14:32:40 오류 | `94feacba-7409-4483-a34e-044f5bcaf602` |
| 운영자 성공 대조 | 14:34:38 요청 시작, 약 14:35:27 완료 | `b2e24bf0-7530-4734-8201-fb38899da8c2` |

원복·대화 삭제를 두 SQL-only 실행 모두 확인했습니다. 기본 조회 사용자·v4·5원천·연결·`.env`·원래 대화형 위저드를 유지하며 추가 권한·용량·동의·과금 변경은 없습니다. 진단은 `acceptanceEligible=false`, `fullDemoVerified=false`입니다. `track4-internals`의 종료 1은 원인/데모 미확정 상태를 보존합니다.

비공개 영수증(`outputs/dev-wizard/`): 용량 `20261209T143052021034Z/capacity-diagnostic/diagnostic.json`; 조회 사용자 `20261209T143111575609Z/source-trial/trial.json`; 운영자 `20261209T143322869328Z/source-trial/trial.json`; 설정·상관 로그·비대화형 토큰 감사 `20261209T144421968892Z/track4-internals/diagnostic.json`. 실패 응답 진단은 삭제 전 저장된 오류도 검사하되 원래 예외를 보존하며 원시 프롬프트·도구 내용·자격 증명을 내보내지 않습니다.

최종 무입력 집중 회귀 108개(`20261209T144721018609Z/`)와 무결성 검사(`20261209T144721512193Z/`)·diff 검사를 통과했습니다. 원래 대화형 위저드 세 소스 SHA-256과 두 기본값 키를 제외한 `.env` digest도 기존과 일치했습니다. 이는 진단·기존 구성 보존 확인이며 원천 오류 복구를 뜻하지 않습니다.

**서비스 측 보완 후 검증:** `python3 -m wizard.dev track4 --scenario Q1 </dev/null`에서 원래 조회 사용자·원래 5원천으로 실제 SQL 집계·내부 근거·동일 에이전트 최종 답변이 돌아와야 합니다. SQL-only 운영자 성공이나 단순 HTTP 200만으로 복구라고 하지 않습니다.

## 이전: 조회 사용자 Viewer 등록 완료, SQL 실행 오류는 지속(2026-12-09 13:42–13:54 UTC)

사용자가 기존 조회 사용자의 Fabric workspace 등록을 명시적으로 승인해, **기존 workspace에 해당 사용자 한 명의 Viewer 역할을 추가하고 목록 재조회로 확인**했습니다. 재실행은 `existingRole=Viewer`, `writeAttempted=false`, `cloudChanges=false`여서 중복 추가가 없었습니다. 운영자·조회 사용자 tenant/신원·대상 workspace를 검증했고 Contributor/Admin·SQL ACL·OneLake 역할·새 동의·용량·과금은 변경하지 않았습니다.

새 명령은 `python3 -m wizard.dev fabric-query-access </dev/null`(읽기 전용 계획), `python3 -m wizard.dev fabric-query-access --apply </dev/null`(명시적 등록)입니다. [전제조건·범위·공유 대안](SETUP.md#fabric-query-access)에 따라 Viewer는 이 전용 workspace 전체의 SQL ReadData를 포함하는 최소 workspace 역할이며, 개별 항목만 공유하는 방법보다 넓습니다. Foundry/Search 역할을 Fabric 권한으로 오인하지 않습니다.

| 등록 후 실제 확인 | 결과 |
| --- | --- |
| workspace 역할 | 정확한 기존 조회 사용자 `Viewer`, 역할 목록 재조회 확인 |
| 동일 명령 재실행 | 기존 Viewer 보존, 추가 쓰기 없음 |
| 조회 사용자 workspace·SQL Data Agent·Lakehouse 메타데이터 | 이전 403/401/401 → 세 항목 모두 `readable` |
| 같은 조회 사용자·모델/v4·원래 Q1, SQL-only | 승인 후 HTTP 400 `invalid_request_error` / `tool_user_error`, SQL 표·최종 답변 없음 |
| 원래 5원천의 일반 Q1 | 같은 승인 후 `400 tool_user_error`, SQL/최종 답변 복구 미확인 |
| 등록 약 9분 뒤 동일 SQL-only 재시도 | 같은 HTTP 400, 여전히 SQL 행 없음 |

**권한 등록·메타데이터 접근은 해결됐지만 SQL은 해결됐다고 말할 수 없습니다.** 기존 metadata 접근 거절은 실제 문제였으나, 그것만으로 SQL의 단일 원인까지 확정했던 해석은 충분하지 않습니다. 현재 관측만으로 권한 전파·추가 원천별 정책/사용자 요건·서버 측 사용자 위임/실행 중 무엇이 남았는지는 구분되지 않습니다. [Lakehouse 공유 문서](https://learn.microsoft.com/fabric/data-engineering/lakehouse-sharing)는 공유 변경의 전파가 최대 2시간 걸릴 수 있다고 설명하지만, 이번 오류가 그 이유라는 증거는 아닙니다. 더 높은 역할을 자동 부여하거나 운영자 호출로 기본 사용자를 대체하지 않았습니다.

SQL-only 두 실행 모두 **원래 5원천 정의를 ETag 원복·재조회 확인했고 대화 삭제를 확인**했습니다. 일반 Q1도 대화 정리 오류는 없었습니다. `.env`·기본 조회 사용자·`gpt-6.1-sol`/v4·연결·원래 대화형 위저드를 유지하며 `fullDemoVerified=false`입니다. 재검증은 `python3 -m wizard.dev track4 --scenario Q1 </dev/null`이며, 기대 결과는 오류가 없는 것뿐 아니라 **실제 SQL 집계·내부 근거 반환**입니다.

비공개 영수증(`outputs/dev-wizard/`): 등록 `20261209T134224358911Z/fabric-query-access/access.json`; 중복 없는 재실행 `20261209T134229148759Z/fabric-query-access/access.json`; metadata `20261209T134232782774Z/track4-internals/diagnostic.json`; 첫 SQL-only `20261209T134319354659Z/source-trial/trial.json`(최종 `apim-request-id=d9af1466-7518-4943-b4e2-1791529d4c19`); 일반 Q1 `20261209T134455668338Z/track4/20261209T134455967535Z/demo.json`; SQL-only 재시도 `20261209T135030074567Z/source-trial/trial.json`(최종 `apim-request-id=0cb097f8-482c-4494-82e0-ec99db317f93`).

자동화/위저드의 최종 무입력 집중 회귀 36개(`20261209T135414523749Z/`)와 무결성 검사(`20261209T135419572794Z/`)를 통과했습니다. 최종 코드의 동일 명령 재실행도 기존 Viewer를 쓰기 없이 확인했습니다(`20261209T135414952564Z/fabric-query-access/access.json`). `.env` 보존 digest와 원래 대화형 위저드 세 소스 SHA-256도 기존과 일치했습니다. 쓰기 응답이 불확실하면 `cloudChanges=null`, 성공 미확인으로 보존하며 자동 재시도하지 않습니다. 이 검사는 역할 자동화의 안전성 확인이지 원천 질의 성공 증거가 아닙니다.

## 이전 진단: SQL-only 호출 신원과 Fabric 접근 거절(2026-12-09 08:31–08:54 UTC)

**당시 SQL-only 실행은 호출 신원에 따라 달랐고, 실제 조회 사용자의 Fabric 메타데이터 접근 거절도 확인했습니다.** 위 최신 기록처럼 Viewer 등록 후에도 SQL 오류가 남아 있어 이 차이만으로 SQL의 단일 원인을 확정하지 않습니다. SQL이 비어 있거나 v4가 받은 표를 최종 답변에서 버린 문제가 아닙니다. 같은 `gpt-6.1-sol`/원격 에이전트 v4·네이티브 MCP·원래 Q1에서 SQL 원천만 임시로 남기고, **조회 사용자 → 운영자 → 조회 사용자**로 대조했습니다. 운영자는 SQL CSV를 받았고 전후의 조회 사용자는 승인 후 `400 tool_user_error`로 실패했습니다. 로컬 SQL·KB 조회나 별도 합성은 사용하지 않았습니다.

| SQL-only, 동일 에이전트·질문의 호출 신원 | 실제 결과 | 최종 요청 `apim-request-id` |
| --- | --- | --- |
| 조회 사용자, 운영자 대조 전 | 승인 후 HTTP 400, `invalid_request_error` / `tool_user_error` | `15119387-6230-4a17-981b-17cadc0f8f42` |
| 운영자, 진단 전용 | MCP CSV + 동일 에이전트 최종 답변: 성공 주문 919 / 귀속 주문 1,500 = 약 61.27% | `7d840763-6ba7-47a2-b4e9-9f5ee7421a5a` |
| 조회 사용자, 운영자 대조 후 | 같은 단계의 HTTP 400, 같은 오류 코드 | `85744756-e1de-46b6-ae7a-e4cb05bdbda3` |

별도의 **읽기 전용 메타데이터 대조**에서도 운영자는 workspace·기존 SQL Data Agent·Lakehouse를 모두 읽었지만, 실제 조회 사용자는 각각 **403 `InsufficientPrivileges`·401 `Unauthorized`·401 `Unauthorized`**였습니다. 두 계정은 같은 tenant·CLI client·위임 scope였고 정상 토큰을 취득했습니다. 메타데이터 응답에는 개인 식별자·토큰·설정 원문을 기록하지 않았습니다. Data Agent 상세 조회 거절만으로 질의 권한 누락을 단정하지 않습니다. 질의 전용 공유는 상세 조회를 허용하지 않을 수 있기 때문입니다. 여기서는 **Lakehouse 조회 거절과 같은 네이티브 경로의 신원 교차 결과**를 함께 근거로 삼았습니다.

[Fabric 공유 문서](https://learn.microsoft.com/fabric/data-science/data-agent-sharing)는 공유받은 사용자가 **게시된 Data Agent 질의 권한뿐 아니라 Lakehouse item Read 및 적용되는 테이블 접근 권한**도 가져야 하며, 원천 권한이 부족하면 오류 또는 빈 결과가 날 수 있다고 명시합니다. 프로젝트 `Foundry User`와 프로젝트 관리 ID의 `Search Index Data Reader`는 이 Fabric 권한을 대체하지 않습니다. 기존 사전 검사의 `foundry_data_agent.verify_target`은 `auth.ontology_identity`로 선택한 **Fabric 운영자**의 정의/게시 상태를 검증했습니다. 따라서 그 `ready`는 실제 조회 사용자의 SQL 접근 성공 증거가 아니었습니다.

즉, 일반 5원천 실행은 Web 문서만 반환할 수 있었고 SQL 수치를 받지 못한 최종 모델은 계산 불가라고 답했습니다. SQL-only에서 Web 대체 결과를 제거하자 사용자별 차단이 드러났습니다. 다만 **원래 5원천 실행의 SQL 하위 오류 자체를 직접 관측한 것은 아닙니다.** 어느 Fabric 공유·테이블 ACL·사용자 정책이 구체적으로 거절했는지, 서버 내부의 정확한 위임/오류 처리 구성요소는 기존 로그에 없어 아직 구분하지 못합니다. Ontology·Graph·Work IQ까지 동일 원인이라고 확대하지 않습니다.

**반대 증거도 보존합니다.** 이후 운영자로 원래 5원천 KB를 **설정 쓰기 없이** 호출한 대조군은 승인 후 `400 tool_user_error`로 실패했습니다(`apim-request-id=f88bc40f-ec39-4ed7-8765-746348963b12`, 대화 삭제 확인). 따라서 SQL 사용자 접근 문제를 찾았다고 해서 **그 권한만 보완하면 5원천 전체가 복구된다고 단정할 수 없습니다.** 추가 원천/조합의 차단은 아직 분리되지 않았으며 SQL-only 운영자 성공을 전체 KB 성공으로 대체하지 않습니다.

운영자 결과는 **원천이 실제 행을 반환할 수 있다는 진단 증거**이며 전체 Q1의 캠페인별 집계·내부 업무 근거나 독립 지표 검증 통과가 아닙니다. 운영자로 기본 실행을 바꾸거나 새 권한을 부여하지 않았습니다. 모든 SQL-only 변경은 기존 5원천 정의로 ETag 원복·재조회 확인했고 대화 삭제도 확인했습니다. 기본 v4·조회 사용자·역할·용량·`.env`는 보존했습니다. `acceptanceEligible=false`, `fullDemoVerified=false`입니다.

**복구 방향과 검증:** 조회 사용자에게 게시된 SQL Data Agent 질의와 연결 Lakehouse/필요 테이블의 최소 읽기 접근을 확인·승인 후 부여해야 합니다. 광범위한 관리자 역할이나 운영자 대체는 필요하지 않습니다. 그 후 `python3 -m wizard.dev track4 </dev/null`에서 **원래 조회 사용자·원래 5원천**으로 SQL 표·내부 근거를 확인해야 복구입니다. 이번 요청은 원인 조사이므로 권한 변경은 적용하지 않았습니다.

비공개 영수증(`outputs/dev-wizard/`): 현재 일반 Q1 `20261209T083112155707Z/`; SQL-only 첫 실패 `20261209T083513431084Z/source-trial/trial.json`; 위 표의 조회 사용자 전/후 `20261209T083753478492Z/source-trial/trial.json`, `20261209T084501003374Z/source-trial/trial.json`; 운영자 `20261209T084157929241Z/source-trial/trial.json`; 메타데이터 대조 `20261209T084104197362Z/track4-internals/diagnostic.json`; 무변경 5원천 운영자 대조 `20261209T085130388593Z/source-trial/trial.json`. HTTP 진단은 중첩 오류의 코드·상태·허용된 신호만 남기며 원시 메시지·프롬프트·자격 증명을 저장하지 않습니다.

최종 무입력 회귀는 저장소 609개(6개 건너뜀)·위저드 104개를 통과했습니다(`20261209T085558752421Z/`). 무결성(`20261209T085613261486Z/`)과 diff 검사도 통과했고, 두 기본값 키를 제외한 `.env` digest 및 원래 대화형 위저드 세 소스 SHA-256을 보존했습니다. 이는 진단 코드·정리·기존 구성 보존 확인이지 데모 복구 선언이 아닙니다.

## 사용자 지시로 GPT 6.1 / v4를 기본값으로 전환(2026-12-09 UTC)

`.env`의 **`AZURE_OPENAI_MODEL=gpt-6.1-sol`, `FOUNDRY_AGENT_VERSION=4`** 두 값만 변경했습니다. 기존 `iq-demo-track4-native`, `native` 전송, 5원천 KB·연결·조회 사용자·역할은 그대로입니다. 이미 검증한 배포/v4를 선택한 것이며 새 클라우드 리소스·모델 배포·에이전트 버전·권한·용량·과금 변경은 없습니다. 기존 `gpt-6.2-sol`/v3은 삭제하지 않았습니다. 기본값 전환은 최종 텍스트 복구 버전을 사용하라는 사용자 결정이지, 내부 원천 검증 통과 선언이 아닙니다.

전환 후 무입력 `python3 -m wizard.dev preflight </dev/null`은 저장된 모델/에이전트·KB·연결을 확인하고 `ready`를 반환했습니다. 비공개 영수증: `outputs/dev-wizard/20261209T001559032447Z/preflight/20261209T001559365444Z/demo.json`. 기존 대화형 위저드는 선택적 Team UUID 입력에서 `q`로 안전하게 일시정지했으며 소스나 클라우드 구성을 바꾸지 않았습니다.

이어서 모델·에이전트 재정의 없이 **일반 `python3 -m wizard.dev track4 </dev/null`로 Q1–Q5 모두 v4의 MCP 실행·최종 답변 `completed`를 확인**했습니다. 대화 정리 오류는 없었습니다. 전체 결과는 `remoteExecutionStatus=succeeded`, `agentResponseStatus=completed`이지만 원천·지표 검증은 `unverified`이므로 **`status=incomplete`, 종료 `1`**입니다. 이는 다시 빈 답변이 발생했다는 뜻이 아닙니다. 실제 답변·grounding: `outputs/dev-wizard/20261209T001731642354Z/track4/20261209T001731900426Z/demo.json`.

### SQL·내부 근거가 없다는 의미

이번 일반 Q1–Q5 실행에서도 **원격 v4의 MCP 실행과 최종 답변은 모두 돌아왔지만, 원시 도구 결과에는 공개 Web 문서만 확인**됐습니다. Q1–Q5의 문서 수는 각각 **8·10·13·12·19개**였으며 문서 수 자체는 내부 원천 실행 증거가 아닙니다. SQL 결과를 받은 뒤 최종 모델이 요약에서 뺀 현상으로 관측된 것이 아닙니다. 예를 들어 Q1 최종 답변은 “SQL 집계 결과나 분모·분자 수치가 제공되지 않았기 때문입니다”라고 설명합니다. 아래는 최종 답변의 일반적인 계산 제안을 정답으로 채택한 것이 아니라 원래 시나리오 계약과 비교한 누락입니다.

| 질문 | 필요한 SQL·내부 근거 | 실제로 누락된 결과와 해석상 주의 |
| --- | --- | --- |
| Q1 캠페인별 결제 성공 | 캠페인 귀속 고유 주문 수, `Success` 또는 `RetrySuccess`인 주문 수와 비율; 내부 결제 장애·재시도 기록 | 캠페인별 집계 표와 내부 운영 근거가 없음. 결제 미확인 주문도 분모에 포함하며 첫 시도 승인율·재시도 성공률로 바꾸면 안 됨 |
| Q2 배송 지연과 반품·불만 | 배송 기록이 있는 주문의 지연/비지연 집계, 반품 및 `Complaint` 티켓 주문 비율; 내부 배송/CS 기록 | 두 집단의 비교 수치와 내부 설명 근거가 없음. `InTransit`을 지연으로 세거나 Graph 경로 예시를 전체 비율·인과관계로 쓰면 안 됨 |
| Q3 프로모션별 할인 효과·반복구매 고객 주문 | 프로모션별 net-to-gross와 전체 주문 이력으로 분류한 반복구매 고객의 주문 가중 비율; 내부 프로모션 검토 | 두 지표의 SQL 집계와 내부 의사결정 근거가 없음. net-to-gross는 원가 마진이 아니며 프로모션 이후 재구매율도 아님 |
| Q4 품절 상품군의 취소·문의 | 주문 항목이 있는 주문을 가용량 0 이하 스냅샷 상품 포함 여부로 나눈 집계, 취소율·문의량; 내부 재고/CS 기록 | 집단별 주문·취소·문의 수치와 내부 대응 근거가 없음. 스냅샷을 주문 시점 재고나 품절의 인과효과로 단정하면 안 됨 |
| Q5 채널·등급·반품 사유별 반복구매 | 세그먼트별 반품 고객 중복 제거 및 전체 주문 이력 기반 반복구매 고객 비율; 내부 반품/VOC 기록 | 세그먼트별 고객 수·비율과 내부 문서 근거가 없음. 한 고객은 여러 세그먼트에 나타날 수 있으며 누락된 등급/사유를 임의 보충하면 안 됨 |

원시 grounding의 최상위 키는 `documents`였고, 각 항목에는 `content`, `id`, `knowledgeSourceIndex`, `metadata`, `title`, `url`이 있었습니다. 실제 URL은 공개 사이트였고 `content`는 짧은 공개 검색 제목성 자료였으며 `title`이 URL인 항목도 있었습니다. `metadata`의 `"application/json"`은 SQL 행 집계가 아닙니다. 모든 인덱스가 `0`이어도 설정 순서의 첫 원천 Ontology와의 매핑은 입증되지 않았습니다. SQL 표·Graph/Ontology의 내부 관계 근거·Work IQ 원문은 확인되지 않았습니다. MCP 응답에 REST Retrieve의 `activity`/`references`가 없는 것만으로 직렬화 결함을 단정하지도 않습니다.

이 실행만으로 확인한 누락 경계는 **네이티브 KB 원천 선택·인증·실행·결과 변환 → MCP grounding 반환**이었습니다. 이후 문서 맨 위의 SQL-only 신원 대조로 SQL의 조회 사용자 접근 차단을 분리했습니다. Work IQ 등 다른 원천의 실행·권한·변환 상태는 여전히 구분할 수 없으며 기존 로그에는 원천별 추적이 없습니다.

**재검증 명령:** `python3 -m wizard.dev track4 </dev/null`. 이제 저장된 기본값이 v4이므로 같은 모델을 `track4-model-trial`에 지정하지 않습니다. 기대 결과는 최종 텍스트뿐 아니라 **정의에 맞는 실제 SQL 집계와 내부 근거·5원천 실행 증거**입니다. 그 전에는 `acceptanceEligible=false`, `fullDemoVerified=false`를 유지합니다.

전환 후 무입력 무결성 검사도 통과했습니다(`20261209T002245055700Z/`). 두 키를 제외한 `.env` SHA-256과 원래 대화형 위저드 세 소스 SHA-256이 전환 전과 동일함을 확인했습니다.

## 네이티브 KB 원천 누락 구간과 복구 시도(2026-12-08 17:50–18:26 UTC)

**완전한 복구는 아직 되지 않았습니다.** `gpt-6.1-sol`/v4의 최종 답변 복구와 별개로, 반환된 **원시 MCP grounding 자체에 SQL·내부 근거가 없습니다.** 따라서 최종 모델이 받은 SQL 표를 버렸다거나 CLI가 표를 추출하지 못했다고 설명할 근거는 없습니다. 확인된 경계는 **네이티브 KB MCP의 원천 처리 → grounding 반환**이며, 그 안의 원천 선택·사용자 권한 전달·원천 실행·결과 변환 중 어느 단계가 원인인지는 미확인입니다.

실제 에이전트가 광고한 도구는 `knowledge_base_retrieve(query_variants: string[])`이며 `additionalProperties:false`입니다. 원래 Q1 전체를 그대로 전달합니다. REST Retrieve의 `knowledgeSourceParams`, `alwaysQuerySource`, `failOnError`를 이 MCP 인자에 덧붙일 수 없습니다. [명명된 네이티브 KB 도구](https://learn.microsoft.com/azure/search/agentic-retrieval-how-to-configure-tools)는 별도 도구를 추가하지만, [현재 Foundry Agent Service 연결 문서](https://learn.microsoft.com/azure/foundry/agents/how-to/foundry-iq-connect)는 기본 `knowledge_base_retrieve`만 지원한다고 명시하므로 지원되지 않는 도구로 전환하지 않았습니다.

| 같은 조회 사용자·에이전트 v4의 Q1 비교 | 실제 결과 |
| --- | --- |
| 5원천을 명시한 KB `retrievalInstructions` | 공개 Web grounding만 반환, SQL 근거 없음 |
| KB `low` → `medium` | `mcp_call` + 최종 `message`, 여전히 SQL·내부 근거 없음 |
| SQL 원천의 빈 설명에 내부 분석 용도 명시 | `mcp_call` + 최종 `message`, 여전히 공개 Web 문서만 반환 |

세 변경 모두 ETag로 적용·확인하고 **원래 정의를 복원한 뒤 재조회 확인**했습니다. 대화 삭제도 확인했습니다. 원천 연결·모델·역할·용량·과금·`.env`·원래 위저드는 보존했습니다. Fabric Data Agent가 지원하지 않는 `minimal`은 실행하지 않았습니다. 문서의 `knowledgeSourceIndex:0`을 KB 첫 번째 원천인 Ontology의 실행 증거로 해석하지 않습니다. 이 매핑은 확인되지 않았으며 공개 URL과 실제 본문을 기준으로 공개 자료임을 확인했습니다.

**인증은 가설과 확인 사실을 구분합니다.** 프로젝트 관리 ID는 Search 작업 인증이고, [Foundry는 별도의 Search 사용자 토큰을 자동 전달하도록 문서화](https://learn.microsoft.com/azure/foundry/agents/how-to/configure-user-delegation)되어 있습니다. 따라서 관리 ID 연결만 보고 Fabric 사용자 토큰 누락을 확정하지 않습니다. Work IQ는 별도 앱 audience assertion이 필요하지만 자동 전달 여부는 입증되지 않았습니다. 명시적 헤더 후보 v5에는 자리표시자만 등록했으며, GET/list의 `headers:{}` 때문에 정의를 확인하지 못했습니다. 이것이 헤더 삭제인지 보안상 비반환인지도 미확인입니다. 연결 예제와 달리 [구조화 입력 보안 문서](https://learn.microsoft.com/azure/foundry/agents/how-to/structured-inputs)는 토큰·자격 증명을 넣지 말라고 경고하므로 **실제 토큰을 전달하기 전에 이 경로를 중단하고 실행 코드를 제거**했습니다. 지문·정의·기본 버전 보존 조건을 확인해 폐기 후보 v5만 삭제했으며 v1–v4는 보존했습니다.

기존 로그도 확인했습니다. **Search 서비스의 진단 설정은 실제 `settings:[]`**였습니다. 새 진단 설정·리소스·권한은 만들지 않았습니다. 기존 답변 계정 로그에는 두 요청의 HTTP 200 및 외부 요청 메타데이터가 있지만, 원천 선택·위임 토큰·Fabric/Work IQ 하위 호출·grounding 변환 추적은 없습니다. 현재 증거로 특정 원천의 401/403/502를 만들어 붙이거나 특정 내부 모듈의 결함을 확정할 수 없습니다.

지원 추적에 필요한 최종 응답 `apim-request-id`: `medium` **`28deafc1-6566-41da-8164-5a4f359d48bb`**, SQL 설명 시험 **`039a9dbe-3b98-4b48-ae80-df75b35ef78e`**. 이 요청의 서버 측 원천 선택·권한 전달·하위 호출/오류·반환 결과 추적이 추가로 필요합니다. 비공개 영수증은 `outputs/dev-wizard/` 아래 계약 `20261208T175035453671Z/source-diagnostic/diagnostic.json`, 지침 `20261208T175727470743Z/source-trial/trial.json`, medium `20261208T181321205500Z/source-trial/trial.json`, SQL 설명 `20261208T182001489068Z/source-trial/trial.json`, v5 정리 `20261208T181303514564Z/source-trial/trial.json`, 기존 로그 `20261208T182517842670Z/track4-internals/diagnostic.json`입니다.

**서비스 측 수정 후 검증:** 현재는 `python3 -m wizard.dev track4 </dev/null`로 보존된 배포/v4를 재사용합니다. 기대 결과는 단순 최종 텍스트가 아니라 **실제 SQL 집계 표·내부 근거와 다섯 원천 실행 증거**입니다. 2026-12-09 사용자가 기본값 전환을 명시적으로 지시했지만 전체 데모 완료로 표시하지 않으며 `acceptanceEligible=false`, `fullDemoVerified=false`입니다.

진단 코드의 최종 무입력 회귀는 저장소 601개(6개 건너뜀)·위저드 104개를 통과했습니다(`20261208T182915277871Z/`). 무결성(`20261208T182929373586Z/`), 메타데이터 사전점검(`20261208T182930582866Z/`), diff 검사를 통과했고 설정 digest·`.env`·원래 위저드 세 소스 SHA-256도 동일했습니다. 이는 진단/원복 코드와 기존 구성 보존의 확인이며 차단된 원천 실행을 성공으로 바꾸지 않습니다.

## 승인된 GPT 6.1 시험에서 최종 답변 복구(2026-12-08 17:15–17:39 UTC)

사용자의 `gpt-6.1-sol` 변경 요청에 따라 **동일 답변 계정·동일 `iq-track4` 프로젝트**에 `gpt-6.1-sol` 버전 `2026-09-29`, GlobalStandard/400, `NoAutoUpgrade`를 생성·조회 확인했습니다. 카탈로그의 Responses/Agents 지원과 할당량을 먼저 확인했고 기존 `Microsoft.DefaultV2` 콘텐츠 필터를 보존했습니다. 원격 에이전트 **v4는 v3에서 모델 필드만 변경**했습니다. 기존 `gpt-6.2-sol`·v1–v3·KB·연결·역할·Fabric 용량·과금 정책은 변경하지 않았습니다. 모든 실행은 무입력 `python3 -m wizard.dev`를 사용했습니다.

운영자의 같은 `OK` 요청은 **계정·프로젝트 API 모두 실제 message/OK, 입력 11·출력 5**를 반환했습니다. 따라서 기존 모델에서 재현된 프로젝트 모델 단독 답변 누락은 새 모델에서 재현되지 않았습니다. 이 비교만으로 기존 모델에 대한 Foundry 내부 라우팅/변환 구성요소까지 특정하지는 않습니다.

첫 비관리자 Q1은 기존의 원래 승인 요청 재전송 방식에서 400이었습니다. 안전하게 남은 상세 코드가 없으므로 특정 서비스 오류 문구를 만들어 붙이지 않습니다. 새 대화의 항목 조회에서는 원래 승인이 실제 저장돼 있었고, ID·서버·도구·인자가 같은지 검증한 뒤 **승인 결정만 전송하면 MCP 실행과 최종 답변이 반환**됐습니다. 같은 보완을 일반 `foundry_agent.invoke`로 옮겼습니다. 저장된 승인이 없을 때만 검증한 원래 요청을 함께 보내며, 읽기 실패·부분 페이지·변경/중복된 승인·이미 결정된 승인은 실행 전에 차단합니다. 승인 비활성화, 질문 변경, `previous_response_id` 혼용, 로컬 검색·별도 모델 합성은 없습니다. 중첩 MCP `isError`가 최종 텍스트 누락에 가려지지 않도록 도구 오류도 먼저 검사합니다.

실제 조회 사용자로 **Q1–Q5 모두 `completed`, `mcp_call` + `message`, 모델 `gpt-6.1-sol`, 동일 원격 에이전트 v4의 최종 답변과 대화 삭제**를 확인했습니다. 진단 전용 변환으로 한정하지 않고 수정한 일반 호출 경로에서도 다섯 질문을 다시 확인했습니다. 재실행은 기존 배포/v4를 재사용했고 `cloudChanges=false`입니다.

| 일반 호출 경로의 최종 응답 | `apim-request-id` |
| --- | --- |
| Q1 | `88373e44-865d-4274-ba1c-5445940b5cd1` |
| Q2 | `d86fcba4-5c69-480a-ad3a-dbcafc7d23b1` |
| Q3 | `d796066f-e786-4738-9fc3-8296b7fb4519` |
| Q4 | `e1d29ff3-5682-4672-9970-05dc4c8cc4c3` |
| Q5 | `c8f4bf1f-61b6-4bc2-989c-4f2c86937dff` |

**남은 문제는 내부 원천 근거입니다.** 반환된 grounding에는 공개 Web 문서만 확인됐으며 SQL 집계·Graph 관계·Ontology·Work IQ의 실제 실행 증거가 없습니다. 다섯 답변 모두 실제 지표를 계산할 수 없다고 명시합니다. 예를 들어 Q1은 “지표의 권위 근거인 SQL 집계나 주문·결제 데이터가 제공되지 않았습니다”라고 답합니다. 미제공을 원천 장애로 단정하거나 공개 Web 자료로 수치를 채우지 않습니다. `answerRecovered=true`는 답변 텍스트/에이전트 실행 복구이지 업무 질문의 완전한 해결이 아니며 `acceptanceEligible=false`, `fullDemoVerified=false`, 종료 `1`을 유지합니다.

**이 시험 시점에는 기존 모델/v3의 `.env` 기본값을 보존했습니다.** 이후 2026-12-09 사용자 지시로 v4를 기본값으로 전환했으므로 현재 일반 `wizard.dev track4`는 새 모델/v4를 사용합니다. 기존 모델의 프로젝트 Responses 결함 자체를 수정했다는 뜻은 아닙니다.

비공개 영수증: 카탈로그 `outputs/dev-wizard/20261208T171541391458Z/model-inventory/diagnostic.json`, 최초 400 `20261208T172239171430Z/model-trial/trial.json`, 첫 Q1–Q5 답변 복구 `20261208T172613864920Z/model-trial/trial.json`, 일반 호출 경로 재확인 **`20261208T173457670695Z/model-trial/trial.json`**. 원문 답변/grounding은 이 비공개 시험 보고서에만 저장하며 인증 토큰은 저장하지 않습니다.

전체 오프라인 회귀는 저장소 589개(6개 건너뜀)·위저드 102개를 통과했습니다(`outputs/dev-wizard/20261208T173931843159Z/`). 무결성(`20261208T174237561654Z/`)과 diff 검사도 통과했으며 설정 digest·`.env`·원래 위저드 세 진입/상태 소스 SHA-256은 보존됐습니다. 아래 절은 새 모델 시험 이전의 이력입니다.

## Track 4 네이티브 MCP: 실제 등록과 현재 실행 상태(2026-12-08)

기존 답변 계정 아래 `iq-track4` 프로젝트와 시스템 할당 관리 ID, 프로젝트 한정 네이티브 연결 `iq-demo-native-kb`, 원격 Prompt Agent **`iq-demo-track4-native` 버전 `3`**을 실제 생성·조회 확인하고 `.env`에 고정했습니다. 이전 v1·v2는 보존했습니다. 에이전트는 `active`이며 기존 `gpt-6.2-sol`과 `iq-demo-agent-kb`의 네이티브 MCP 하나만 사용합니다. Ontology·Work IQ·Web·SQL Data Agent·Graph Data Agent 5개 연결도 실제 조회 확인했습니다. 로컬 KB 조회나 별도 MCP 서버·App Service는 사용하지 않습니다.

조회 사용자의 Conversations API 403은 `Microsoft.CognitiveServices/accounts/AIServices/agents/write` 누락으로 재현했습니다. 기존 Consumer의 엔드포인트 호출 권한으로는 이 프로젝트 작성용 API를 사용할 수 없어 **동일 프로젝트 범위의 Foundry User**를 추가하고 실제 사용자의 대화 생성 200을 확인했습니다. 구독·상위 계정·디렉터리 관리자 권한은 추가하지 않았습니다. 운영자도 프로젝트 한정 Foundry User, 프로젝트 관리 ID는 기존 Search 서비스의 Search Index Data Reader를 사용합니다. 연결은 비밀을 저장하지 않으며 `isSharedToAll=false`입니다.

사용자가 인용한 `json` 오류는 403이 아니라 v1 `json_object`의 **HTTP 400**입니다. 입력을 바꾸지 않는 strict-schema v2도 프로젝트 Responses 경로에서 `json_schema`를 거부해 400이었습니다. 아래의 추가 비교에서 같은 모델의 계정 경로는 해당 형식을 지원함을 확인했으므로 모델 자체의 기능 제한으로 해석하지 않습니다. v3은 일반 `text` 모드에서 기존 JSON 응답 지침을 유지하고 CLI가 두 필드·시나리오·문자열을 엄격히 검증합니다. 모델 배포는 변경하지 않았습니다. 원래 승인 요청이 conversation에 저장되지 않는 추가 400은, 검증한 원래 요청과 승인 응답을 같은 conversation에 함께 전달해 해결했습니다.

**최종 답변은 아직 미완료입니다.** 05:31 UTC 실제 비관리자 Q1에서 대화 생성·정확한 도구 승인·서버 측 MCP 실행·대화 삭제가 모두 HTTP 오류 없이 완료됐습니다. 실제 도구 결과는 공개 Web 문서를 반환했지만 모델의 최종 답변 텍스트가 없었습니다. 5원천 전체 실행이나 지표 계산 성공으로 해석하지 않습니다. 일반 CLI Q1도 같은 오류로 실패했습니다: `outputs/track4/20261208T053452935726Z/demo.json`. 표준 사전 검사만의 준비 완료 영수증은 `outputs/track4/20261208T053300796054Z/demo.json`입니다.

기존 모델에 `Reply with OK only.`만 보낸 독립 진단에서도 프로젝트 Responses API는 운영자·조회 사용자 모두 `completed`·0토큰·답변 없음이었고, **같은 배포의 계정 Responses/Chat Completions API는 실제 OK 답변을 반환**했습니다. 계정 API를 별도 답변 합성 우회로 사용하지 않았습니다. 기존 모델과 서버 측 에이전트 구조를 보존하는 범위에서 이 차단이 남습니다.

04:54 UTC의 `404 CapacityNotActive` / F4 Paused 영수증(`outputs/track4/20261208T045421575070Z/demo.json`)은 과거 관측입니다. **05:32 UTC에는 F4 / Active**로 조회됐고 표준 사전 검사도 통과했습니다. 이번 작업은 용량 크기·상태·과금 정책을 변경하거나 재개하지 않았습니다. 원천별 실행·Work IQ assertion 자동 전달은 계속 미검증이며 Work IQ 실패로 분류하지 않습니다. 최종 오프라인 검사는 저장소 553개·위저드 80개, 무결성·diff 검사 통과입니다.

### 프로젝트 Responses 경로 원인 분리(2026-12-08 07:03–07:04 UTC)

에이전트·KB·도구·대화 없이 **동일 호스트, 동일 운영자, 동일 `https://ai.azure.com` 토큰, 동일 배포와 요청 본문**으로 비교했습니다. 바꾼 것은 계정 `/openai/v1/responses`와 프로젝트 `/api/projects/iq-track4/openai/v1/responses` 경로뿐입니다. 공식 [프로젝트 SDK의 기본 경로·인증](https://learn.microsoft.com/python/api/azure-ai-projects/azure.ai.projects.aiprojectclient?view=azure-python#get-openai-client)과도 일치합니다. 아래 스트리밍은 같은 요청에 `stream: true`만 추가했고 Chat Completions는 그 API의 대응 메시지 형식을 사용했습니다.

| 호출 | 실제 HTTP/결과 | 보고된 토큰 |
| --- | --- | --- |
| 계정 Responses | 200, `completed`, `OK` | 입력 11 + 출력 5 = 16 |
| 프로젝트 Responses | 200, `completed`, 빈 `output` | 0 |
| 계정 Responses 스트리밍 | 200, `output_text.delta`로 `OK` | 16 |
| 프로젝트 Responses 스트리밍 | 200, reasoning 항목만 있고 텍스트 delta 없음 | 입력 11 + 출력 16 = 27 |
| 같은 프로젝트 Chat Completions | 200, `OK` | 입력 11 + 출력 4 = 15 |

기능 판정도 다릅니다. `reasoning: {"effort":"low"}`는 계정 경로에서 200/OK지만 프로젝트 Responses에서는 `unsupported_parameter` 400입니다. 동일한 strict `json_schema`도 계정은 200/`{"answer":"OK"}`, 프로젝트는 해당 모델 버전에서 지원하지 않는다는 400입니다. ARM 배포·카탈로그는 `responses=true`, `agentsV2=true`, `GenerallyAvailable`를 반환하고, 프로젝트 배포 목록은 `chat_completion=true`만 노출합니다. 두 목록의 스키마가 다르므로 목록 필드 부재만으로 내부 기능 등록 누락을 단정하지 않습니다.

**확인된 장애 지점은 프로젝트 전체나 모델 자체가 아니라 프로젝트 범위 Responses 경로입니다.** 모델 기능 등록·판정 불일치와 응답 변환/집계 호환 문제가 유력하지만, 어느 내부 구성요소가 텍스트·사용량을 누락시키는지는 서비스 추적 없이는 확정할 수 없습니다. 프로젝트 스트리밍이 27토큰을 보고하므로 비스트리밍의 0토큰은 추론 미실행·무료 호출의 증거가 아닙니다. 실제 원시 HTTP/SSE에 답변 텍스트가 없고 필터 차단도 없어 CLI 텍스트 추출 오류·원천 조회·권한 오류로 설명되지 않습니다. 조회한 프로젝트 연결에는 RemoteTool만 있으며 Application Insights/Azure Monitor 연결은 없어 내부 추적은 확보하지 못했습니다.

[같은 버전의 기능 오판정 공개 사례](https://learn.microsoft.com/en-us/answers/questions/6082523/gpt-6-2-sol-foundry-project-responses-endpoint-ref)와 [빈 출력·0토큰 비교 사례](https://github.com/orgs/microsoft-foundry/discussions/485)가 일치합니다. 이는 독립적인 사용자 보고이며 이 리소스의 내부 원인이나 수정 배포를 Microsoft 엔지니어링이 확인한 것은 아닙니다. 서비스 측 모델 기능 등록과 Responses 처리 경로의 조사가 필요하며 모델·에이전트·권한·용량·과금 설정은 변경하지 않았습니다.

비공개 진단 영수증은 세션의 `track4-native-validation/route-*.json`에 요청 본문·UTC·응답·요청 ID로 보존했습니다. 계정/프로젝트 기본 비교의 `apim-request-id`는 각각 `974cf159-f889-4af1-a8b0-5d24af29cf48` / `0c4759f1-1828-4edf-a077-16554fe79b93`입니다. 인증 토큰은 저장하지 않았고 암호화 reasoning은 해석하지 않았습니다. 이 모델 단독 진단은 전체 Q1–Q5 성공이 아닙니다.

### 복구 대안 실측과 남은 차단(2026-12-08 10:03–10:13 UTC)

기존 모델·배포·에이전트 v3·권한·용량·과금은 바꾸지 않고 다음 대안을 실제 호출했습니다. **최종 답변을 복구한 대안은 없으며 운영 CLI의 호출 경로도 변경하지 않았습니다.**

| 대안 | 실제 결과 |
| --- | --- |
| 새 최소 요청, 구조화 메시지 입력, `service_tier=default`, 출력 예산 8,192 | 모두 프로젝트 Responses 200이지만 답변 없음·보고된 사용량 0 |
| 명시적 API 버전 | `/openai/v1/responses`의 `api-version` 쿼리는 400. 별도 `/openai/responses?api-version=2025-11-15-preview` 경로는 200이지만 reasoning만 있고 답변 없음 |
| 저장 후 GET, background 실행 후 폴링 | 저장·조회된 완료 응답도 빈 출력·0토큰. 진단에서 만든 저장 응답 삭제 확인 |
| 기존 에이전트의 전용 stable endpoint | `x-agent-version-override: 3`으로 실제 v3 승인 생성. 비관리자 사용자의 새 대화에서 MCP 실행까지 완료했지만 최종 답변 없음 |
| 승인·대화 상태 전달 변경 | `previous_response_id`만으로는 원래 승인 요청 누락 400. 원래 요청을 함께 보낸 운영자 실행은 `tool_user_error` 400. 실제 조회 사용자는 전용 엔드포인트의 별도 대화로 실행 성공했으나 답변은 여전히 없음 |
| 에이전트 요청 재정의 | 진단용 `instructions` 재정의는 400으로 거부. 별도 `tool_choice=none` 요청도 승인 요청을 반환했으므로 도구 없는 정상 추론으로 간주하지 않음 |
| 계정 API에 `agent_reference`만 전달 | 모델 배포 누락 400. 계정의 정상 모델 추론을 저장된 원격 에이전트 실행으로 대체하지 않음 |

전용 주소는 [공식 stable endpoint](https://learn.microsoft.com/azure/foundry/agents/how-to/configure-agent)의 `/agents/iq-demo-track4-native/endpoint/protocols/openai/responses?api-version=v1`입니다. **별도 게시나 새 Agent Application 없이 이미 존재**했고 GET agent의 `agent_endpoint`에서 확인했습니다. 프로젝트 대화 ID를 이 주소에 재사용하면 `conversation_not_found`였으며 같은 에이전트 주소 아래 `/conversations`에서 새로 만든 대화는 정상 동작했습니다. 이는 진단에서 확인한 상태 범위 차이이며 최종 답변 복구는 아닙니다.

10:09:56 UTC 실제 조회 사용자의 정확한 Q1 승인 후 SSE에는 `mcp_call` 완료와 공개 Web 문서가 있었지만 `output_text.delta`·최종 message는 없었습니다. 완료 응답은 입력 **1,431**, 출력 **327**(reasoning **128**), 합계 **1,758**토큰을 보고하고 출력 항목은 `mcp_call`, `reasoning`뿐입니다. 응답 ID는 `resp_033b59e83199ae0f006b17d7951a748190bda8c3ab053a21c8`, `apim-request-id`는 **`cdff0c3e-b6e3-457d-8c91-e7a67c580e86`**입니다. 따라서 스트리밍·새 대화·전용 엔드포인트로도 증상이 남으며 0토큰만의 문제가 아닙니다. 도구 결과는 5원천 전체 실행이나 지표 계산을 증명하지 않습니다.

프로젝트에는 여전히 Application Insights 연결이 없지만, 상위 계정에 **기존 정책이 설정한 AzureDiagnostics**가 있어 해당 리소스·최근 2시간·요청 ID로 한정해 읽었습니다. 같은 요청의 `create_response` 로그는 HTTP 200이면서 토큰을 0/0으로 기록해 SSE 사용량과도 다릅니다. 공개된 로그에는 경로·결과·시간·사용량 메타데이터만 있고 내부 엔진 오류나 누락된 최종 텍스트는 없어 정확한 내부 원인은 확정하지 못했습니다. Resource Health는 409 `AuthError`로 플랫폼 가용성을 확인하지 못했으며 공급자 등록·진단 설정·역할은 변경하지 않았습니다.

[같은 배포를 connected model로 연결하는 대안](https://learn.microsoft.com/azure/foundry/agents/how-to/connected-models)도 검토했으나 공식 제한에 Foundry IQ 미지원이 명시돼 있습니다. 업스트림 Responses [공식 예제](https://github.com/microsoft-foundry/foundry-samples/tree/main/samples/python/foundry-models/connected-models)는 별도 Preview/feature flight도 요구합니다. 이 환경의 지원 여부를 입증하지 않은 채 연결·비밀·게이트웨이를 추가하거나 지원 제한을 우회하지 않았습니다. 현재 조건에서 검증된 해결책은 없으며, 위 요청 ID로 Microsoft의 모델 기능 판정·응답 처리 경로 추적이 필요합니다. 다른 지원 모델을 사용하는 변경도 적용하지 않았습니다.

비공개 `track4-native-validation/recovery-20261208/*.json`에 각 요청·SSE·로그 조회·정리 영수증을 보존했습니다. 진단에서 만든 저장 응답과 대화는 삭제 확인했고 토큰은 저장하지 않았습니다. Q1 최종 답변이 해결되지 않았으므로 이 결과를 Q1–Q5나 전체 데모 성공으로 기록하지 않습니다.

**사용자 승인 오류 후 재확인(10:33–10:34 UTC):** 사용자가 보고한 `mcpr_0b9b1a79266ea572006b17dc5acf888190bbf20e340108d6f4`의 원래 대화·클라이언트 요청은 확보하지 못했습니다. 기존 CLI가 Foundry 화면까지 고친 것으로 해석하지 않습니다. 실제 조회 사용자·변경 없는 v3·새 대화로 현재 `foundry_agent.invoke`를 실행해 원래 `mcp_approval_request`와 대응하는 `mcp_approval_response`가 같은 입력·대화에 포함되고 연결된 MCP가 `completed`임을 다시 확인했습니다. 이 실행에는 승인 누락 400이 없었으나 최종 출력은 여전히 `mcp_call`·`reasoning`뿐이어서 `Foundry Responses API returned no answer text.`로 실패했습니다. 대화 삭제를 확인했고 `.env`와 정의 fingerprint도 보존했습니다. 비공개 영수증은 `track4-native-validation/reported-approval-cli-recheck-20261208T103417Z.json`입니다. 사용자의 원래 실행 자체가 복구됐다고 주장하거나 승인을 비활성화하지 않았습니다.

### 무입력 위저드 Q1–Q5 재검증(2026-12-08 14:30–14:49 UTC)

새 진입점 `python3 -m wizard.dev track4`로 Q1–Q5를 모두 다시 실행했습니다. 14:30 UTC 기준 실행과 진단 보완 후 14:45–14:49 UTC 실행 모두 **5개 전부 최종 답변 누락으로 실패**했습니다. 최근 실행은 각각 정확한 승인 요청·응답 연결 검사를 통과하고 `mcp_call`을 반환했지만 assistant message가 없었습니다. Q3은 `reasoning`도 있었고, 나머지는 `mcp_call`만 있었습니다. 최종 응답의 보고 사용량은 모두 0이며, 앞선 SSE 관측 때문에 이를 실제 미추론·미과금으로 해석하지 않습니다. 5원천 전체 실행이나 지표 계산 성공도 입증되지 않았습니다.

새 `python3 -m wizard.dev track4-diagnose`는 프로토콜 대안만 제한적으로 비교하며 운영 경로·모델·에이전트 정의·역할을 바꾸지 않습니다. 운영자의 모델 단독 대조군과 실제 조회 사용자의 시나리오 실행을 분리합니다. 진단 자체는 `acceptanceEligible=false`와 종료 `1`로 기록합니다.

| 추가 비교 | 실제 결과 |
| --- | --- |
| 승인 직후의 두 번째 요청에 `tool_choice=none` 명시 | MCP 항목만 반환하고 최종 답변 없음 |
| 기존 `agent_reference`에 동일한 `model`도 명시 | MCP 항목만 반환하고 최종 답변 없음 |
| 운영자의 같은 모델·본문으로 계정/프로젝트 경로 비교 | 계정은 `OK`, 16토큰. 프로젝트는 reasoning만 있고 답변 없음·보고된 사용량 0 |
| 운영자의 계정 대조군에 `agent_reference`까지 추가 | `400 unknown_parameter`. 정상 모델 추론을 저장된 에이전트 실행으로 대체할 수 없었음 |
| 실제 조회 사용자의 계정 경로 + 모델 + 에이전트 참조 | `401 PermissionDenied`. 사용자 권한을 확대하거나 운영자 답변으로 대체하지 않음 |

계정/프로젝트 모델 대조군의 `apim-request-id`는 `f115f42d-7691-43ba-b315-e3f354af39dc` / **`d835e416-e6f8-4c56-bb47-9b913f4c3d68`**입니다. 해당 프로젝트 응답은 `resp_0368bdd6a5c7c63e016b1817dfba6487d18c33bed9aad967d4`입니다. 계정의 에이전트 참조 거부는 `c7c5a4ca-beb0-4589-82b0-dd63e70aeadc`입니다. 정확한 내부 원인은 서비스 엔지니어링 추적이 필요하며 현재 모델·등록 에이전트 유지 조건에서 검증된 클라이언트 복구는 없습니다. 공개 사례의 대체 모델 사용을 이 환경에서 검증한 해결책으로 주장하거나 임의 적용하지 않았습니다.

**실패 근거 유실은 수정했습니다.** 이제 `AgentExecutionError`와 시나리오 보고서의 `agentDiagnostics`에 실패 단계, 대화/승인 ID, 초기·최종 응답 ID, 출력 유형, 모델과 정수 사용량을 남깁니다. 프롬프트·grounding·암호화 reasoning·자격 증명은 이 요약에서 제외합니다. Q1–Q5는 모두 `answer-validation`에서 실패했으며 보고서와 위저드의 `fullDemoVerified`는 계속 실패/`false`입니다. 모델·권한·용량·과금, `.env`, 원래 위저드 세 진입/상태 소스의 SHA-256은 변경하지 않았습니다.

비공개 영수증:
- 최초 Q1–Q5: `outputs/dev-wizard/20261208T143026505289Z/track4/20261208T143026806567Z/demo.json`
- 프로토콜/경로 비교와 대화 삭제 확인: `outputs/dev-wizard/20261208T144344493828Z/track4-diagnostic/diagnostic.json`
- 진단 ID를 보존하는 Q1–Q5 재실행: `outputs/dev-wizard/20261208T144556998703Z/track4/20261208T144557289545Z/demo.json`

**기존 모델 재사용 대안의 추가 조회:** 현재 답변 계정에는 `gpt-6.2-sol` 배포 하나뿐입니다. 같은 테넌트·구독의 기존 Web IQ/Search 계획 계정에는 `gpt-5.6-sol`이 있지만, 프로젝트 목록은 비어 있고 프로젝트 관리·계정 관리 ID도 비활성/부재여서 즉시 에이전트 대상으로 쓸 수 없습니다. 기존 모델을 추가 배포하지 않고 재사용할 수 있는 후보지만 새 프로젝트·최소 권한과 모델 선택/토폴로지 변경이 필요합니다. 이 변경의 승인을 요청했으나 사용자가 부재해 승인을 받지 못했습니다. Azure 쓰기와 기본 대상 전환은 하지 않았고, [배포 계획](../.azure/deployment-plan.md)에 **미승인·미검증 제안**으로만 분리했습니다. 현재 요청의 실제 답변 복구는 계속 차단입니다.

### 공식 reasoning context 옵션 추가 비교(2026-12-08 15:03 UTC)

새 모델·프로젝트 없이 현재 배포에서 [공식 `reasoning.context` 모드](https://learn.microsoft.com/azure/foundry/openai/how-to/reasoning#preserve-reasoning-across-calls)를 추가로 분리했습니다. `python3 -m wizard.dev track4-reasoning`은 `current_turn`, `all_turns` 각각에 대해 동일 모델·운영자·`OK` 요청의 계정/프로젝트 대조군만 호출했습니다.

| 모드 | 계정 Responses | 프로젝트 Responses |
| --- | --- | --- |
| `current_turn` | 200, `OK`, 16토큰, 실제 적용 모드 일치 | 400 `unsupported_parameter` |
| `all_turns` | 200, `OK`, 16토큰, 실제 적용 모드 일치 | 400 `unsupported_parameter` |

프로젝트가 두 옵션을 모두 거부하므로 해당 모드의 실제 Q1/MCP 실행은 시작하지 않았습니다. 단순 대화 이력 유실을 context 옵션으로 복구하는 방법은 이 프로젝트에서 사용할 수 없었습니다. 이는 같은 모델의 기능 판정이 경로에 따라 달라지는 추가 근거이지 내부 서비스 원인의 확정은 아닙니다. 실제 Q1–Q5 상태는 앞선 5개 실패 그대로이며 실행하지 않은 질문을 성공으로 표시하지 않습니다. 공개 문서가 요구하는 v1은 이미 사용 중이므로 근거 없이 새 API 버전 문자열을 추측하지 않았습니다.

프로젝트 요청 ID(`apim-request-id`)는 `3d7cbd7a-632f-4616-ad2d-00cb3cc9d71e` / `5dd3dac0-32a5-478d-b43a-5f8aa577c1ef`입니다. 비공개 영수증은 `outputs/dev-wizard/20261208T150204236684Z/track4-diagnostic/diagnostic.json`입니다. 설정·역할·모델·에이전트 버전을 바꾸거나 암호화 reasoning을 해석하지 않았습니다.

### 전체 이력 무상태 재전송(2026-12-08 15:15–15:16 UTC)

[공식 전체 이력 재전송 방식](https://learn.microsoft.com/azure/foundry/openai/how-to/reasoning#preserve-reasoning-without-stored-responses)을 `python3 -m wizard.dev track4-replay --scenario Q1`로 추가 시험했습니다. 실제 조회 사용자와 기존 에이전트 v3을 유지하고, `store=false`로 원래 질문과 반환된 모든 출력 항목을 그대로 재전송했습니다. 초기 승인 요청은 기존 검증을 통과한 뒤 원본과 일치하는 결정만 추가했습니다. conversation/previous response에 의존하지 않았으며 도구 결과·암호화 reasoning을 바꾸거나 해독하거나 보고서에 저장하지 않았습니다.

- 승인 전 응답은 `mcp_list_tools`와 `mcp_approval_request`, 1,128토큰이었습니다.
- 전체 이력과 승인 전달 후에도 `mcp_call`·`reasoning`만 반환했고, 최종 답변은 없었습니다. 보고 사용량은 0이었으며 MCP 결과의 다섯 원천 전체 실행을 입증하지 않습니다.
- 대화 삭제를 확인한 뒤, 같은 도구 결과까지 포함한 전체 이력으로 같은 에이전트에 `tool_choice=none` 답변 턴을 한 번 보냈습니다. 답변 대신 새 `mcp_approval_request`가 반환돼 실패 처리했으며, 새 승인을 보내거나 추가 검색을 실행하지 않았습니다.

승인 후/추가 답변 턴의 `apim-request-id`는 `daac5542-7055-4ba2-95d8-393df1762798` / `f21b7d91-8ec6-4f3d-a754-da488560435f`입니다. 비공개 영수증: `outputs/dev-wizard/20261208T151453969857Z/track4-diagnostic/diagnostic.json`. 기존 대화형 위저드가 입력 대기 중 잡고 있던 잠금은 해당 터미널에서 `q`로 안전하게 일시 중지한 뒤 새 위저드만 사용했습니다. 저장 설정과 원래 위저드 소스의 SHA-256은 유지됐습니다. 단순 이력 재전송으로는 복구되지 않았으며, 앞선 실제 Q1–Q5의 다섯 실패와 미완료 판정은 바뀌지 않습니다.

이후 새 위저드의 전체 구현 검증은 저장소 564개(6개 건너뜀)와 위저드 96개, 무결성·공백 검사를 통과했습니다. 영수증은 `outputs/dev-wizard/20261208T151814809775Z/`와 `20261208T151829468463Z/`입니다. 이는 서비스 복구가 아닙니다. 기존 모델 재사용안의 정확한 변경 범위에 대해 다시 승인을 요청했지만 사용자가 부재해 승인을 받지 못했으며, 모델·프로젝트·역할·기본 대상을 변경하지 않았습니다.

### 내부 장애 경계의 요청 ID 상관 분석(2026-12-08 15:48–15:51 UTC)

`python3 -m wizard.dev track4-internals`로 현재 배포·연결·기존 정책 로그·계정 메트릭을 읽었습니다. 새 추론이나 Azure 설정 쓰기는 하지 않았습니다. 최초 최근 12시간 조회는 500행 상한에 도달해 완전한 집계로 취급하지 않았고, 이어 `--request-id`로 앞서 실행한 8개 대조/에이전트 요청만 선택해 **21개 관련 행**을 확보했습니다. 모든 사용량 행은 같은 `gpt-6.2-sol` / `2026-11-17`을 표시했습니다. 이는 기록된 모델 정체성이지 숨겨진 백엔드 선택 자체의 증명은 아닙니다.

| 기존 실행 | 원시 HTTP/SSE 토큰(입력/출력) | 같은 ID의 사용량 로그(입력/생성) | 실제 답변 |
| --- | --- | --- | --- |
| 계정 Responses JSON | 11 / 5 | `[11]` / `[5]` | `OK` |
| 프로젝트 Responses JSON | 0 / 0 | `[0]` / `[0]` | 없음 |
| 계정 Responses SSE | 11 / 5 | `[11]` / `[5]` | `OK` |
| 프로젝트 Responses SSE | 11 / 16 | `[0]` / `[0]` | reasoning만, 텍스트 delta 없음 |
| 프로젝트 Chat Completions | 11 / 4 | `[11]` / `[4]` | `OK` |
| stable 에이전트 Q1 승인 후 SSE | 1,431 / 327 | `[0]` / `[0]` | MCP와 reasoning만 |
| 무상태 Q1 승인 후 | 0 / 0 | `[0]` / `[0]` | MCP와 reasoning만 |
| 추가 답변 턴 | 1,090 / 64 | `[1090]` / `[64]` | 답변 대신 새 승인 요청 |

`RequestResponse`는 단일 토큰 숫자, `AzureOpenAIRequestUsage`는 배열을 반환했습니다. 최초 `tolong()`의 null은 배열 변환 실패였으며 사용량 누락으로 단정하지 않습니다. 원래 배열을 읽어도 실패한 프로젝트 요청의 값은 실제 `[0]`이었습니다. **SSE 사용량과 거버넌스 로그 사이의 불일치는 같은 요청 ID로 확인**됐습니다. 프로젝트 SSE `43ef7346-5e8a-4f73-8813-f61a03effbcc`와 에이전트 SSE `cdff0c3e-b6e3-457d-8c91-e7a67c580e86`가 직접 비교 대상입니다. 앞의 계정 SSE 대조군은 `e6b895e1-25a1-4a81-af0f-28a82a76383c`, 프로젝트 Chat 대조군은 `5d0de085-d893-4e86-b327-d6ff70ffeca1`입니다.

로그에 노출된 서비스 작업도 구분됩니다. 계정 Responses는 **`create-response`**, 실패한 프로젝트 Responses는 **`create_response`**, 프로젝트 입구는 `Projects_Wildcard_Post`입니다. 정상 프로젝트 Chat은 `Projects_OpenAI_ChatCompletions_Create`입니다. 예를 들어 프로젝트 단독 JSON 요청 `d835e416-e6f8-4c56-bb47-9b913f4c3d68`는 `create_response` HTTP 200과 같은 ID의 사용량 행, 첫 토큰 624ms·마지막 토큰 1,682ms가 있으나 최종 텍스트는 없습니다. **작업명·처리 시간은 관측된 메타데이터이며 내부 추론 완료나 원시 답변 생성의 직접 증거가 아닙니다.**

따라서 현재 특정할 수 있는 범위는 **프로젝트 Responses의 `create_response` 처리 경로에서 발생하는 답변 부재와 사용량 보고 불일치**입니다. 계정 모델 자체의 가용성, 프로젝트 전체 인증, CLI 텍스트 파싱이나 MCP만으로는 도구 없는 동일 증상을 설명하지 못합니다. 하지만 다음 세 가설 중 정확한 내부 구성요소는 구분하지 못했습니다.

- 모델 기능 판정/등록: ARM은 `responses/agentsV2=true`, 프로젝트 목록은 `chat_completion=true`만 반환합니다. 목록 스키마 차이만으로 잘못된 기능 등록을 확정하지 않습니다. 실제 옵션 거부 차이는 별도의 확인된 현상입니다.
- 요청 변환/내부 모델 라우팅: 같은 배포/버전이 로그에 있지만 내부 선택된 백엔드, 변환된 모델 입력과 provider 요청의 원문은 없습니다. 잘못된 모델 경로 또는 입력 변환을 완전히 배제하지 못합니다.
- 결과 변환/응답·사용량 집계: 외부 SSE에도 message/text 이벤트가 없고 사용량 채널도 서로 달라 이 경로의 호환 문제가 의심됩니다. 그러나 백엔드가 생성한 원시 message를 확보하지 못했으므로 특정 serializer가 이미 생성된 답변을 버렸다고 확정하지 않습니다.

현재 프로젝트 연결 API의 구분 필드는 `category`가 아니라 `type=RemoteTool`이며, 연결은 기존 KB 하나입니다. 계정의 정책 로그는 내부 GenAI span 트리가 아닙니다. 사용 가능한 로그 필드에는 선택된 backend ID·provider의 원시 출력·서비스 간 span이 없고, 내부 모듈명/메서드/정확한 누락 지점을 확정하려면 위 요청 ID로 Microsoft 측 `create_response` 추적을 대조해야 합니다. 새 계측·역할이나 지원 티켓을 생성하지 않았습니다.

읽기 전용 메트릭 수집기의 UTC offset 직렬화로 발생한 400은 `Z` 시각 형식으로 수정하고 재조회했습니다. 12시간 집계는 요청 100건, 처리 입력 36,249·생성 1,882토큰이지만 여러 API를 합친 값이므로 특정 실패 요청의 추론/청구량이나 복구를 증명하지 않습니다. 현재 Q1–Q5의 최종 답변 실패는 그대로이며 `exactInternalComponentConfirmed=false`, `acceptanceEligible=false`입니다.

비공개 영수증: 최초 필드 목록 `outputs/dev-wizard/20261208T154853923755Z/track4-internals/diagnostic.json`, 8개 요청 상관 분석·정상 메트릭 `outputs/dev-wizard/20261208T155110428611Z/track4-internals/diagnostic.json`. 두 실행 모두 종료 `1`로 수집과 데모 성공을 분리했습니다.

후속 전체 회귀는 새 위저드로 저장소 570개(6개 건너뜀)·위저드 97개와 무결성·diff 검사를 통과했습니다. 영수증은 `outputs/dev-wizard/20261208T155440992543Z/`, `20261208T155455172827Z/`입니다. `.env`, 원래 위저드 세 진입/상태 소스의 SHA-256과 설정 digest는 기존 값 그대로이며 전체 데모 성공은 `false`입니다.

### 계정 Responses API 대체 호출 재시도(2026-12-08 16:33 UTC / 12-09 01:33 KST)

사용자가 제안한 계정 Responses API를 새 `python3 -m wizard.dev track4-account` 진입점으로 다시 호출했습니다. 기존 답변 계정의 `/openai/v1/responses`, 같은 `gpt-6.2-sol`, 고정 `Reply with exactly OK.` 입력을 사용하고 모델 단독/고정 v3 에이전트 참조 요청을 운영자와 실제 조회 사용자로 분리했습니다. 모두 `store=false`이며 에이전트 참조 요청에는 등록 도구를 비활성화하는 `tools=[]`·`tool_choice=none` 재정의를 넣지 않았습니다.

| 신원 / 계정 요청 | 실제 결과 | `apim-request-id` |
| --- | --- | --- |
| 운영자 / 모델 단독 | 200, `completed`, `OK`, 입력 11·출력 5 | `373e2b62-1416-479d-89ee-744f43ac1904` |
| 운영자 / 모델 + `agent_reference` v3 | 400 `unknown_parameter` | `9eed6abb-324c-4952-a841-0c9168d862d7` |
| 조회 사용자 / 모델 단독 | 401 `PermissionDenied` | `e575e520-8fa4-4921-acdc-b5bffce55454` |
| 조회 사용자 / 모델 + `agent_reference` v3 | 401 `PermissionDenied` | `06a90c9e-3f51-42cb-830e-1b9e9832ef6d` |

**계정 경로의 모델 추론은 정상이나 기존 등록 에이전트를 이 주소로 호출하는 대안은 실패했습니다.** 조회 사용자의 권한을 넓혀도 운영자 대조군의 에이전트 참조 거부가 해결된다는 근거는 없으므로 역할을 추가하지 않았습니다. 모델 단독 성공을 MCP·Q1–Q5 성공으로 기록하거나, 도구 결과를 별도 계정 추론으로 합성하지 않았습니다. 에이전트 참조를 무시하고 모델 답변만 돌려주는 경우도 에이전트 복구로 판정하지 않습니다.

첫 시도는 공통 KB 사전검사의 Fabric `404 CapacityNotActive`에서 계정 호출 전에 중단됐습니다(`outputs/dev-wizard/20261208T163234897641Z/track4-diagnostic/diagnostic.json`). KB를 실행하지 않는 이 진단만 Fabric 용량 검사와 분리하고 기존 에이전트/연결·신원 검사는 유지해 위 네 번을 실행했습니다. 일반 MCP/Q1–Q5 진단의 KB 검사는 그대로이며 용량 재개·크기·과금이나 리소스 설정을 바꾸지 않았습니다. 입력 대기 중이던 원래 위저드는 터미널에서 `q`로 안전하게 일시정지한 뒤 새 위저드만 사용했습니다.

실제 계정 호출 영수증은 `outputs/dev-wizard/20261208T163320506156Z/track4-diagnostic/diagnostic.json`입니다. `registeredAgentExecutionVerified=false`, `acceptanceEligible=false`, 위저드의 `fullDemoVerified=false`와 종료 `1`로 기록했습니다. 프롬프트/도구 본문·인증 토큰은 영수증에 저장하지 않았습니다. 관련 회귀 53개(`outputs/dev-wizard/20261208T163320081716Z/`)와 무결성 검사(`20261208T163442479076Z/`), diff 검사를 통과했습니다. 저장 설정 digest와 `.env`·원래 위저드 세 진입/상태 소스의 SHA-256도 유지됐습니다.

### 공식 선택자·reasoning 완료 재검증(2026-12-08 16:53–16:59 UTC)

`python3 -m wizard.dev track4-parameters`로 임의 별칭이 아니라 [공식 에이전트 URL 선택 방식](https://learn.microsoft.com/azure/foundry/agents/quickstarts/prompt-agent)과 모델별 완료 옵션을 비교했습니다. Python SDK의 `agent_name`은 클라이언트 base URL 선택이며 서버 본문 파라미터가 아닙니다. SDK의 `extra_body`는 필드를 본문 최상위에 병합하므로 새 서버 측 선택자가 아닙니다. 현재 SDK 소스의 기능 헤더도 비교했습니다(azure-sdk-for-python 커밋 `ab5115ef7f0eeb8c5a301955b9cebf12c08997fd`).

| 요청 | 실제 결과 |
| --- | --- |
| 계정 `agent_reference`, 모델 생략 | 400, 안전하게 보존된 상세 코드 없음; 특정 누락 필드로 단정하지 않음 |
| 계정 모델 + `agent_reference` | 400 `unknown_parameter; parameter=agent_reference`로 정확한 거부 필드 확인 |
| 프로젝트 모델 단독, `max_output_tokens=32768` | 200 `completed`, 출력 없음; `incomplete / max_output_tokens`가 아님 |
| 계정 모델 + 32,768토큰 + `reasoning.effort=low` | 200 `completed`, `OK`, 입력 11·출력 5 |
| 프로젝트의 같은 `reasoning.effort=low` | 400 `unsupported_parameter; parameter=reasoning.effort` |
| v3 고정 에이전트 URL, 기능 헤더 없음/SDK와 같음 | 둘 다 200, 도구 목록·MCP 승인 요청; 승인을 전송하지 않은 선택자 확인일 뿐 최종 답변 성공이 아님 |

기존 실패 응답의 `reasoning`만 보고 실행 중이라고 판단할 수 없습니다. [모델 문서](https://learn.microsoft.com/azure/foundry/openai/how-to/reasoning)에 따라 reasoning과 가시 출력을 함께 포함하는 예산을 16,000에서 **32,768**로 늘려 추가 비교했지만 프로젝트 모델 단독 결과는 여전히 종료 상태 `completed`·빈 출력이었습니다. 앞선 SSE의 실제 사용량도 예산 소진을 보여 주지 않았습니다. 옵션·헤더를 바꿔 해결됐다고 주장하거나 거부되는 reasoning 옵션을 기본 운영 경로에 적용하지 않았습니다.

이후 `python3 -m wizard.dev track4-completion --scenario Q1`로 실제 조회 사용자·에이전트 v3·서버 측 네이티브 KB MCP를 유지해 최종 응답까지 시도했습니다. 첫 시도는 새 진단의 프로젝트 범위 대화와 에이전트 URL을 혼용해 `conversation_not_found`였으며 대화 삭제를 확인했습니다. SDK와 동일하게 **생성·응답·삭제 모두 같은 에이전트 URL**을 사용하도록 진단을 수정한 재시도는 승인·MCP 응답까지 진행했지만, 다시 `completed`와 `mcp_call`·`reasoning`만 반환해 최종 답변 검증에서 실패했습니다. 두 응답 모두 32,768 예산을 사용했고 대화 삭제를 확인했습니다. 이 결과는 reasoning 완료 대기나 예산 증가로 복구되지 않았음을 보여 주며, 다섯 원천 전체 실행이나 특정 Foundry 내부 모듈의 결함을 확정하지는 않습니다.

주요 `apim-request-id`: 계정 참조 거부 `5e4d53af-a3ad-43cf-9ec2-d159e37c303d`, 프로젝트 32,768 대조군 `9a552283-bacd-40e2-8c56-468edb148737`, 프로젝트 effort 거부 `252fc921-ce7b-48d2-bf19-b7053248fbef`, 수정된 에이전트 Q1 승인 후 `4df052af-a4ae-4641-ae86-29c18ac65a95`. 비공개 영수증은 `outputs/dev-wizard/20261208T165334435535Z/track4-diagnostic/diagnostic.json`, 첫 완료 시도 `20261208T165635014709Z/track4-diagnostic/diagnostic.json`, 수정 후 `20261208T165810017619Z/track4-diagnostic/diagnostic.json`입니다. 모두 `acceptanceEligible=false`·전체 데모 미완료입니다.

### Fabric CapacityNotActive의 실제 중지 주체(2026-12-08 16:53–16:56 UTC)

`python3 -m wizard.dev capacity-diagnose`로 Foundry와 다른 저장된 Fabric 구독의 용량 자체를 읽었습니다. Activity Log에는 다음 성공 이력이 있습니다.

| UTC 시각 | KST 시각 | 실제 작업 / 주체 |
| --- | --- | --- |
| 12-08 05:01:27 | 12-08 14:01:27 | 운영자 계정으로 `resume/action` |
| 12-08 15:37:19 | 12-09 00:37:19 | 앱 자격으로 `suspend/action`; 디렉터리 조회에서 테넌트 거버넌스 자동화 앱임을 확인 |
| 12-08 16:40:45 | 12-09 01:40:45 | 운영자 계정으로 `resume/action` |

따라서 이후 16:32 UTC의 `CapacityNotActive`에는 선행하는 실제 중지 작업이 있습니다. 유휴 상태의 Fabric이 자체적으로 멈췄다거나 로컬 위저드의 `q`가 Azure 용량을 중지했다고 추정할 필요가 없습니다. 다만 자동화 앱의 구체적인 정책·스케줄·판단 조건은 Activity Log만으로 확인되지 않았습니다. **이번 진단은 중지·재개를 실행하지 않았으며**, 조회 시점에는 이미 F4 `Active / Succeeded`였습니다. Resource Health는 422 `UnsupportedResourceType`으로 지원되지 않아 플랫폼 Health 정상으로 바꾸어 표현하지 않습니다.

원본 claims·사용자 계정은 보존하지 않고 앱 ID·유형, 운영자 일치 여부, 작업 시각과 상관 ID만 기록했습니다. 앱 표시 이름·유형 조회를 포함한 비공개 영수증은 `outputs/dev-wizard/20261208T165628184553Z/capacity-diagnostic/diagnostic.json`입니다. 중지/마지막 재개 상관 ID는 `189e5dbd-dfb7-4dfa-9035-c42a5253711d` / `7219e039-669c-4a7a-b53d-308c7a1b2058`입니다. 이 현재 용량 상태와 별개로 Foundry 최종 답변 문제는 위 재시도에서도 남아 있습니다.

무입력 위저드의 전체 오프라인 회귀는 저장소 579개(6개 건너뜀)·위저드 100개와 무결성·diff 검사를 통과했습니다. 영수증은 `outputs/dev-wizard/20261208T170108490082Z/`, `20261208T170122911777Z/`입니다. 저장 설정과 원래 대화형 위저드 진입/상태 소스의 SHA-256은 유지됐으며, 구현 검증을 Track 4 복구로 표시하지 않았습니다.

## 이전 함수 도구 재설계: 구현 검증 이력(2026-12-06)

아래는 네이티브 MCP로 대체하기 전 기록입니다. 현재 구성·등록 상태는 위 절과 [Track 4 사용법](../track4/README.md#foundry-에이전트-구조와-사용법)을 따릅니다.

기본 실행을 원격 Foundry Prompt Agent의 `knowledge_base_retrieve` 함수 도구와 새 5원천 KB로 전환했습니다. SQL·Graph는 각각 기존 Lakehouse/GraphModel 하나에 바인딩한 네이티브 Fabric Data Agent를 거칩니다. 기존 3원천 KB와 실패 영수증은 보존하며 직접 SQL/GQL·별도 합성 모델 경로는 명시적인 `--legacy-direct` 진단에서만 사용할 수 있습니다.

**실행 전 검증:** 저장소 테스트 525개와 위저드 테스트 80개(총 605개), 실제 `python3 -m tools.run_demo check`, 컴파일 및 `git diff --check`가 통과했습니다. Data Agent의 SQL·Graph 정의 각 8개 part는 공개 Microsoft JSON 스키마로 검증했습니다. 원격 버전·동일 대화의 도구 결과 반환, 미허용/중복 도구 차단, 두 동일 종류 원천의 식별, Q1–Q5 전체 SQL 행 수·값, Graph 자료형·중복·행 상한, 실패 근거 보존, HTTP 200 에이전트 버전 생성, Fabric 201/202 및 작업 ID 저장·재개, 기존 정의 재사용·충돌, 빈 입력의 쓰기 전 차단을 검사했습니다. Work IQ 정상 텍스트와 선택적 인용 메타데이터의 기존 판정도 유지합니다.

이는 모의 서비스 응답을 사용하는 구현 검증이지 실제 원격 에이전트 등록·Data Agent 실행·Q1–Q5 통과가 아닙니다. 읽기 전용 준비 계획은 현재 `FOUNDRY_PROJECT_ENDPOINT`와 `FOUNDRY_PROJECT_RESOURCE_ID`가 없음을 확인했습니다. 새 프로젝트·모델·용량·과금·역할을 생성하지 않았으며 기존 Fabric `429`/Ontology `502`가 해결됐다고 주장하지 않습니다. 전체 설정은 필요한 기존 프로젝트 설정이 없으면 적용 전 차단합니다. [구조·사용법](../track4/README.md#foundry-에이전트-구조와-사용법)을 따르세요.

Data Agent는 예제에서 쿼리를 생성하므로 `queryTemplate`을 실제 실행된 고정 SQL/GQL이라고 표시하지 않습니다. `data-agent-template-not-execution-trace` 경계를 기록하고 반환된 표 자체를 검증합니다. 이후 실제 배포·서비스 호환성·권한·용량 검증은 별도로 필요합니다.

## 이전 단일 테넌트 상태(2026-12-06 UTC 실제 실행)

최신 실제 위저드 재실행의 종합 결과 `outputs/verification/20261206T062041918764Z/verification.json`은 **미완료**이며 종료 코드 1, 재개 단계 `verify`입니다. Track 2·3은 통과했지만 Track 1의 SQL·14개 테이블 비교 통과와 별개로 GQL Q1–Q5가 `429 CapacityLimitExceeded`로 거부됐고, Track 4의 모든 시나리오는 통합 KB `502`로 차단돼 합성이 실행되지 않았습니다. 동일 F2는 ARM에서 `Succeeded / Active`이나 이것이 질의 가용성 증거는 아닙니다. 30초 간격의 읽기 전용 GQL 재시도 3회도 모두 같은 `429`였으며 `Retry-After`는 없었습니다. Azure Monitor는 Fabric 용량의 플랫폼 메트릭을 지원하지 않아 과부하를 유발한 작업은 확인하지 못했습니다. SKU·용량·정책을 변경하거나 일시 중지/재시작으로 우회하지 않았습니다.

변경 없는 KB에서 `minimal` 의미 의도와 공식 SSE 전송을 추가 진단했습니다. SSE는 실제 `response.completed`와 `200`, Work IQ 참조 본문을 반환했으나 구조화된 인용 데이터는 없었습니다. 이는 Work IQ 조회 실패로 분류하지 않습니다. 두 방식 모두 저장된 KB 구성을 변경하지 않았으며 진단용 단독 조회를 전체 데모 통과로 계산하지 않았습니다. 별도 네이티브 `502` 응답은 필수 원천 `iq-demo-ontology`의 Fabric Ontology 연결 실패를 명시했습니다. 연결 실패의 내부 원인이나 `429`와의 인과관계까지 확인한 것은 아닙니다. 전체 재검증에는 F2·Ontology 질의 복구와 모든 Q1–Q5의 실제 근거·합성 성공이 필요합니다.

**Work IQ 판정 정정(2026-12-06):** 12:58:39 UTC(21:58:39 KST) 네이티브 단독 Q1은 HTTP 200, 정상 Work IQ 활동·참조 1개, 본문 10,648자 및 Markdown 링크 24개(중복 포함)를 반환했습니다. 요청 ID는 `9b69d70d-dc11-4383-9a86-06e5868b2d0b`이며 두 참조 포함 옵션은 모두 `true`였습니다. [공식 안내의 인용 예시](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-work-iq#work-iq-specific-response-fields)를 모든 정상 응답의 필수 조건으로 적용한 기존 `no-evidence` 판정은 과도했습니다. 현재 검증기는 정상 활동에 연결된 비어 있지 않은 본문을 `succeeded`로 보존하고, 구조화 인용 제공 여부를 `citationMetadataStatus`로 분리합니다. 해당 원문은 `not-provided`로 처리되며 인용 플래그나 원본 링크 메타데이터를 생성하지 않습니다. 저장된 응답 재검증은 새 서비스 조회나 전체 데모 통과가 아니며 과거 위저드·검증 영수증을 변경하지 않습니다. [응답 계약](../track4/contracts.md)을 참고하세요.

**Ontology 연결 추가 진단(09:25 UTC):** 실제 원천·작업 영역·Ontology·Graph 연결과 동일 테넌트, `https://search.azure.com` 대상의 위임 OBO 토큰은 검증됐습니다. 지원되는 `low` 원천 단독 조회도 `502`입니다. Search를 거치지 않는 네이티브 Ontology MCP는 HTTP 200 내부에 JSON-RPC `RequestBlocked`와 `Retry-After: 120`을 반환했고, 3분 동안 Fabric 요청 없이 대기한 뒤에도 같은 오류였습니다. 마지막 세 원천 통합 KB 조회도 `502`이며 요청 ID는 `563d0bdb-e94f-4904-a406-08360c8b76ad`입니다. 연결을 복구했다고 주장하지 않습니다. Ontology는 `minimal`을 지원하지 않으며 실제 실행의 `low` 설정은 변경하지 않았습니다.

Notebook·Graph 실행 작업은 없었고, 자식 Eventhouse의 `minimumConsumptionUnits`는 0이므로 상시 실행 설정이 원인이라는 근거는 없습니다. 기존 Capacity Metrics 모델에는 해당 새 F2의 행이 없어 과부하 작업을 특정하지 못했습니다. [기존 용량 일시 중지·재개](https://learn.microsoft.com/fabric/enterprise/pause-resume)는 용량 제한 해제 후보지만 누적 초과·평준화 CU의 즉시 정산을 수반합니다. 금액이 확인되지 않은 이 조치는 승인 없이 실행하지 않았습니다. KB·SKU·권한·테넌트 정책은 보존했습니다.

## 이전 단일 테넌트 검증(2026-12-05 UTC)

위저드를 실제 `--resume`으로 재시작했습니다. **Track 1–3은 통과했지만 전체 데모는 미완료**입니다. 같은 테넌트의 F2·Basic Search·Work IQ·통합 KB 설정은 준비됐으며, 현재 차단은 이전 A/B 토큰 교환 오류와 다릅니다.

| 구분 | 실제 결과 |
| --- | --- |
| Track 1 · Fabric IQ | CSV 14개·23,009행과 SQL 일치, 누락·추가 0행. SQL/GQL Q1–Q5 통과 |
| Track 2 · Work IQ | 게시 내용·버전 확인 통과. Q1–Q5 모두 SharePoint·OneDrive·Outlook·Teams 네이티브 Microsoft Search에서 일치. Teams 컨테이너 ID 차이는 기록된 메시지의 조회 사용자 재읽기로 검증 |
| Track 3 · Web IQ | 워크숍 Q1–Q3 및 데모 Q1–Q5 웹 검색·인용 통과 |
| Track 4 · Foundry IQ | 통합 KB·인증 사전 점검 통과. 보완 후 Q1에서 SQL·Ontology·GQL·네이티브 Web 통과. 당시 검증기는 정상 Work IQ 텍스트를 `no-evidence`로 기록해 합성을 미실행했으며 이 과도한 판정은 현재 수정됨 |
| 비용·보존 | 승인된 Central US F2는 `Succeeded / Active`이며 활성 요금 발생. 기존 게시 영수증·앱·암호화 세션·유효 과금 정책 보존 |

종합 결과는 `outputs/verification/20261205T162617898921Z/verification.json`의 `incomplete`이며 위저드 종료 코드는 1, 재개 단계는 `verify`입니다. 경고 해석·보고서 저장 보완 후 실제 Q1 재검증은 `outputs/track4/20261205T170917377298Z/demo.json`과 `demo.md`에 있습니다. 독립 Q1 결과가 종합 영수증을 성공으로 바꾸지는 않습니다.

**당시 판정과 현재 기준:** 네이티브 Work IQ는 텍스트와 출처 링크를 반환했지만 구조화된 `application/vnd.ms-workiq-reference` 데이터는 제공하지 않았습니다. 짧은 질의·재정렬 해제·호환 Preview·단독 진단도 이 제공 여부를 바꾸지 못했으며 서비스 내부 이유는 확인되지 않았습니다. [SDK 계약](https://learn.microsoft.com/python/api/azure-search-documents/azure.search.documents.knowledgebases.models.knowledgebaseworkiqreference?view=azure-python-preview)의 `source_data`는 선택적 사전이므로 예시 메타데이터 미제공만으로 서비스 실패를 주장하지 않습니다. 현재는 원천에 연결된 본문 발췌를 유효한 Work IQ 근거로 처리하되 원본 문서 인용의 독립 검증과 구분합니다. 명시적으로 필터링되거나 안전하지 않은 구조화 인용은 기존 검사대로 거부하며 Markdown 링크로 우회하지 않습니다.

문서별 제목·내용 길이 제한만 알리는 정확한 네이티브 경고는 원천의 실제 근거·인용 검증을 유지하면서 JSON/Markdown에 보존합니다. 오류·알 수 없는 경고·예산 소진은 계속 차단합니다. 네이티브 Web 보고서는 원문 페이지 관측 시각을 임의로 만들지 않습니다.

## 이전 A/B 환경 진단 이력(2026-12-04 UTC)

아래는 단일 테넌트 전환 전의 실제 진단 기록입니다. 현재 설정의 차단 원인이나 전체 성공으로 재사용하지 않습니다.

| 구분 | 마지막 관측과 남은 조건 |
| --- | --- |
| Azure/M365 A | 기존 모델·앱·동의·과금 설정 보존. 관리자 Graph 재점검은 `401 InvalidAuthenticationToken / TokenCreatedWithOutdatedPolicies`로 중단되어 재로그인 필요 |
| Fabric/Search B | 선택한 B 구독과 Lakehouse·GraphModel·Ontology 메타데이터 확인. 08:43 UTC Q1에서 SQL 60행, 직접 GQL 5행, 네이티브 Ontology 참조 1건 성공 |
| Search·계획 모델 B | 기존 Basic 서비스 실행 중. Resource Health는 `Available`이고 진단 설정은 없음. 플랫폼 가용성은 Work IQ 토큰 교환 성공을 뜻하지 않음 |
| 네이티브 Work IQ | 14:15 UTC AdilE 로그인 후 Q1 재현: `502`, 원천 활동의 실제 오류는 **`AADSTS700236`**. B Search 관리 ID에서 A의 단일 테넌트 앱으로 토큰을 교환하는 경로가 거부됨 |
| M365 콘텐츠·범위 | 게시 영수증 60건과 대상 ID 보존. 이번 진단에서 재게시·문서 직접 읽기 검증은 하지 않음. 데모에는 접근 제어 기능이나 차단·검색 제외 검증이 없음 |
| 전체 데모 | 다섯 원천 Q1–Q5 합성과 인용 검증 미완료. Work IQ를 생략하거나 Graph 결과로 대체하지 않음 |

08:43 UTC의 네 원천 성공·Work IQ 실패는 `outputs/track4/20261204T084351634523Z/demo.json`에 있습니다. 14:15 UTC의 원천 오류·요청 ID와 Resource Health 등 진단 근거는 `outputs/track4-diagnostics/20261204T141507Z/diagnosis.json`에 보존했습니다. 14:20 UTC 일반 실행은 `login_required`로 시나리오 전에 중단됐습니다(`outputs/track4/20261204T142021962962Z/demo.json`). 이 후속 SSO 실패는 앞서 재현한 토큰 교환 오류가 해결됐다는 뜻이 아닙니다.

**남은 승인 및 구현:** 현재 자동화는 단일 테넌트 Work IQ 앱과 시스템 할당 Search ID를 사용합니다. 서로 다른 테넌트의 이 조합은 계획·재점검에서 차단하고, 적용 시 ARM 신원을 확인한 뒤 Graph 쓰기 전에 중단합니다. B Fabric/Ontology는 그대로 두고 A에 Work IQ 전용 Search를 별도로 두는 방향은 추가 Basic 요금 승인과 엔드포인트·인증·프로비저닝 경로 분리 구현이 필요하며 **아직 적용하지 않았습니다**. 기존 Search를 A로 단순 이동하면 Fabric과 Search의 동일 테넌트 조건도 깨집니다. 재동의, 발급자 UUID 바꿔치기, 비밀 추가나 계정 대체로 우회하지 않습니다. [Entra 페더레이션 제약](https://learn.microsoft.com/entra/workload-id/workload-identity-federation-config-app-trust-managed-identity)을 참고하세요.

승인된 검색 경로가 준비된 뒤 대화형 터미널에서 `python3 -m tools.run_track4_demo --interactive`로 재검증합니다. **Q1–Q5 각각 다섯 원천 `succeeded`와 `synthesisStatus: succeeded`**가 확인돼야 완료입니다.

## 저장소 검사 이력

아래 해시·원본 일치 및 검사 건수는 해당 시점의 이력입니다. 이후 접근 제어 데모 제거 과정에서 문서·콘텐츠를 수정했으므로 현재 패키지를 원본과 바이트 단위로 동일하다고 해석하지 마세요. 현재 출처·수정 범위는 [출처](../SOURCES.md)를 따릅니다.

2026-12-03 감사 보완은 원본 해시를 유지하면서 CSV 기반 수치 정정과 한·영 Word 수치 일치 검사를 추가했습니다. 문서의 A/B·단일 테넌트 로그인 안내와 공식 링크를 수정하고 `verify_fabric --help`가 설정·서비스 호출 전에 종료하도록 했습니다. 기존 게시 영수증은 정정본 성공으로 인정하거나 자동 재발송하지 않습니다. 이 검사들은 라이브 서비스 배포 증거가 아닙니다.

보완 후 기본 Python과 가상환경에서 각각 **기존·추가 회귀 355개 + 마법사 25개, 총 380개**가 통과했습니다. 정정 수치·내보내기·게시 페이로드·이전 영수증 차단·안전한 도움말을 검사했고 원본 해시·의존성 일관성·문서 내부 링크·공백 검사도 통과했습니다.

정정본 Word 54개는 OOXML 스키마 검사를 통과했고 LibreOffice로 PDF 변환했습니다. 한글 글꼴 탐색을 로컬 렌더러에 명시하여 한글 누락을 해결했습니다. 54개 전체의 버전 고지와 본문 문단 일치, 한국어본의 한글 추출, 한·영 대표 문서 화면을 확인했습니다. 모든 페이지의 시각적 수동 검수나 Microsoft Word 자체 렌더링 검증은 아닙니다.

### 이전 로컬 구현 검사 이력

CLI 마법사 보완 후 기본 Python과 가상환경에서 각각 **기존 346개 + 마법사 25개, 총 371개**가 통과했습니다. `wizard/`의 별도 회귀 검사는 신규 초기화 연결, A/B 경로·구독 누락 시 A 대체 금지, 명시적 적용 승인·취소, 공유 작업 영역 생성·불확실 응답의 중복 POST 금지, 비공개 진행·동시 실행 잠금, 변경된 설정 재검토, 실제 실패 단계 재개와 최종 검증 실패 시 미완료 처리를 확인합니다. CLI 계획/상태/독립 파일 진입점, Python 컴파일, 문서 36개의 링크·무결성, Git 제외·공백 검사도 통과했습니다. 서비스 응답은 모의했으며 이 작업에서는 현재 `.env`·인증 캐시·실제 리소스를 변경하거나 마법사로 배포하지 않았습니다. 원격 CI와 새 환경의 전체 라이브 검증은 여전히 미실행입니다.

직전 공급자·Work IQ 선행 설정 보완 시점에는 기본 Python과 가상환경에서 각각 **346개 통과**했습니다. A/B/과금 캐시 분리, 등록의 명시적 승인·재실행·대기 제한, 과금 입력 확인·취소·기존 정책·동시 변경 차단을 추가했습니다. 당시 실제 읽기 전용 조회에서 A CognitiveServices/Quota와 B Quota는 미등록, B Search/CognitiveServices는 등록 상태였습니다. Work IQ는 활성화·앱이 없고 조회 사용자는 준비되었으나, 과금 조회는 403으로 미확인입니다. 추가 적용 확인을 받지 못해 공급자 등록·활성화·동의·과금 쓰기는 실행하지 않았습니다.

직전 B 계정 교체 시점에는 회귀 검사 9개를 추가하여 기본 Python과 가상환경에서 각각 **335개 통과**했습니다. 기존 값 일치 확인, A/M365 바이트 보존, 취소·동시 변경·기존 리소스 차단, 새 로그인 실행과 실제 B 테넌트 구독 선택·안전한 페이지 처리를 검사했습니다. 아래 326개 결과와 기존 B의 서비스 상태는 교체 전 기록이며, 새 B의 준비 상태를 뜻하지 않습니다.

이후 실제 브라우저 로그인과 사용자 구독 선택·저장 확인으로 **B 계정 교체를 완료**했습니다. 새 B의 Fabric API 접근과 선택한 실제 Azure 구독의 동일 테넌트·Enabled 상태를 다시 확인했습니다. A/M365와 나머지 설정 바이트·게시 상태·기존 캐시는 보존했습니다. 새 B에는 활성 FTL64 2개와 PP3 1개가 보이지만 용량 연결 공유 작업 영역은 없습니다. 갱신한 설정 계획에는 B 구독 누락이 없으며, 공유 작업 영역과 Work IQ 과금·권한 설정은 여전히 필요합니다. 새 리소스 생성·용량 구매·동의 부여는 하지 않았습니다.

이번 보완의 오프라인 회귀 테스트 **326개**가 기본 Python과 격리 가상환경에서 모두 통과했습니다. SQL 전체 계약, 값·원문 발췌 기반 합성, 웹 완료·응답 ID, CLI 실패 코드, Outlook 링크, 새 계정 설정·백업·복구·팀 채택·과금 그룹 생성·설정 중단을 검사합니다. 로그인 기반 초기화는 실제 서비스 대신 CLI 응답을 모의하여 계정·구독 선택, 토큰 사용자·테넌트 일치, 취소, 상태 덮어쓰기 방지와 비밀 제외 저장을 검사했습니다. 단일 테넌트 회귀 검사에는 같은 운영자 계정의 초기화·백업·복구·통합 실행, 비관리자 조회 사용자 분리, Work IQ 앱·발급자·페더레이션, 과금 정책 재사용, Search 원천 생성과 동일 테넌트의 명시/생략 `tenantId` 검증을 포함합니다. Fabric 전용 회귀 검사는 독립 캐시·토큰·SQL·GQL 사용자, 공유 작업 영역 선택, 개인 작업 영역 제외, 취소 시 비저장, 재로그인·백업 컨텍스트와 Fabric/Search 테넌트 불일치 차단을 확인합니다. 잘못된 테넌트·조회 사용자·관리자 역할은 계속 차단하며 기존 다중 테넌트 검사도 유지합니다. 이는 새 계정의 실제 로그인·서비스 성공 증거는 아닙니다. `requirements.txt`는 `requirements.lock`의 전이 의존성까지 고정하며, 격리 가상환경에서 설치·의존성 일관성과 실제 SDK import를 확인했습니다. PR CI에는 Python 3.10–3.12 오프라인 검사와 별도의 의존성 설치 검사를 추가했습니다. 원격 CI 실행 결과는 아직 없습니다.

**교체 전 B의 이력:** 분리 구성 회귀 검사는 B Search·계획 모델의 캐시·구독·역할 경로, B 입력 누락 시 A 대체 금지, A 웹·답변 모델 유지, M365 사용자 assertion 유지, B 페더레이션 발급자, 별도 B 적용 확인과 백업·복구를 포함했습니다. 당시 개인 `.env`에 분리 플래그와 B 계획 모델 전용 대상을 저장하고 나머지 바이트·권한을 보존했습니다. **이전 B**의 ARM 구독 목록이 비어 `IQ_SEARCH_SUBSCRIPTION`을 비워 두었으나, 이후 계정 교체와 실제 구독 선택으로 해소됐습니다. CLI의 `N/A(tenant level account)`는 실제 Azure 구독이 아닙니다.

**교체 전 Fabric 관측 이력:** 이전 B에서는 API·Trial 용량과 개인 작업 영역만 확인했고, 실제 Azure 구독 접근이 미해결이었습니다. 이 문단은 교체된 B의 상태가 아닙니다. 현재 남은 조건은 위 표를 따르세요. 아래 날짜가 있는 서비스 검증 역시 과거 승인 환경의 기록이며 새 환경이나 강화된 응답 계약의 전체 라이브 통과를 뜻하지 않습니다.

로컬 테스트는 원본 데이터의 무결성, Fabric 배포 도구와 서비스 어댑터 계약을 검사합니다. Microsoft 서비스에 접속하지 않으므로 데모 실행의 성공을 입증하지는 않습니다.

```bash
python3 -m tools.run_demo check
python3 -m unittest discover -s tests
python3 -m unittest discover -s wizard/tests
```

검사 범위의 **원본 파일 67개**는 [출처](../SOURCES.md)에 고정한 원본 리비전과 바이트 단위로 일치했습니다. 누락이나 추가 파일은 없었습니다. Track 1의 CSV 14개(23,009행)와 Track 2의 콘텐츠 정의 및 생성 파일 53개입니다. 로컬 검사에는 Track 1 한·영 Notebook 4개, Track 2의 원본 업무 항목 60개와 매니페스트, 영문 Word 사본 27개, 시나리오 범위, `.env.example` 스키마, Markdown 내부 링크 및 앵커도 포함됩니다. 영문 사본은 게시 범위에 포함되지 않습니다.

Fabric, M365 앱, M365 대상, M365 게시, Track 4 모델, Search, 지식 베이스 계획은 적용 없이 통과했습니다. Search와 지식 베이스 계획에는 임시 리소스 그룹 값을 사용했습니다. M365 동의, 새 Track 3 모델, Work IQ 인증 계획은 각각 CLI 캐시, 리소스 그룹, 관리자 설정이 없어 중단됐습니다. 검증에서는 기존 M365 및 Track 3 리소스를 재사용했습니다. 계획 통과는 선택된 권한, 용량 또는 과금 설정으로 새 리소스를 배포할 수 있다는 증거가 아닙니다.

<a name="live-acceptance-gates"></a>
<a name="acceptance-criteria"></a>

## 검증 통과 기준

<a name="post-login-verification"></a>

### 기존 승인 환경의 로그인 후 통합 검증(2026-11-30 UTC)

`python3 -m tools.run_demo run --apply --m365-sso`는 중간 확인이나 추가 권한 요청 없이 네 트랙을 순서대로 확인했습니다. 전체 결과는 **`incomplete`(종료 코드 `1`)**입니다. 비공개 보고서는 `outputs/verification/20261130T165343747867Z/verification.json`에 있습니다.

| 트랙 | 이번 실행 결과 |
| --- | --- |
| 1 · Fabric IQ | **통과.** 기존 항목을 재사용했습니다. 원본 CSV 14개(23,009행)가 Lakehouse SQL과 일치했습니다(중복·null 포함, 불일치 0행). SQL Q1–Q5의 지표값과 행 수 `60 / 2 / 4 / 2 / 81`이 일치했고, GraphModel GQL은 질문마다 관계 행 5개를 반환했습니다. |
| 2 · Work IQ | **통과.** 기존 게시자 SSO로 재게시 없이 샘플 60개를 읽었습니다(SharePoint 15개, OneDrive 12개, Outlook 15개, Teams 스레드 18개·메시지 55개). Q1–Q5의 SharePoint·OneDrive·Outlook 검색과 Teams 채널 직접 조회를 확인했습니다. Teams 검색 인덱스는 확인하지 않았습니다. |
| 3 · Web IQ | **통과.** 기존 Foundry 배포로 워크숍 3개와 데모 5개의 공개 웹 검색 및 인용 기준을 통과했습니다. 중복 제외 허용 인용 수는 워크숍 `4 / 2 / 6`, 데모 `7 / 6 / 9 / 7 / 5`입니다. |
| 4 · Foundry IQ | **부분 검증, 전체 트랙 차단.** 승인된 Search Basic과 계획 모델을 재사용했습니다. Ontology 원천과 단일 원천 지식 베이스를 자동 생성하고 다시 읽어 확인했습니다. Q1에서 원본 행을 포함한 네이티브 Ontology 참조 1건을 받았고, 답변 모델도 추론 요청을 완료했습니다. 네이티브 Work IQ 인증과 다섯 원천의 Q1–Q5 합성은 실행하지 않았습니다. `track4.json`에서 상세 보고서를 찾을 수 있습니다. |

격리 M365 테넌트의 관리자 세션에서 활성 Azure 구독은 보이지 않았고, 조회된 활성 청구 계약은 레거시 MOSP 한 건이었습니다. Graph 과금 정책 조회가 HTTP `403`을 반환해 정책 존재 여부는 확인하지 못했습니다. Work IQ Preview 확인과 조회 사용자·앱 설정도 없었습니다. 승인된 청구 대상, 사용자 할당, Preview 활성화와 별도 앱 동의가 확인되기 전에는 Track 4를 통과로 표시하지 않습니다. 이번 실행은 승인된 리소스의 재사용과 Ontology 정의 생성을 검증했으며, 빈 테넌트에 처음부터 배포하지는 않았습니다.

### `.env` 재구성 후 검증(2026-11-30 UTC)

`.env`가 없는 상태에서 README 순서대로 설정했습니다. 승인된 Fabric 작업 영역에서 Lakehouse·Ontology·GraphModel을 새로 만들고 항목 ID를 `.env`에 저장했습니다. 기존 M365 앱, 게시자 동의·게시물과 Foundry 모델은 검증 후 재사용했습니다. Fabric Notebook에서 Spark의 Q4 취소율이 이중 반올림으로 `17.14%`가 된 문제를, 취소 주문 수를 전체 주문 수로 나눈 뒤 한 번만 반올림하도록 수정했습니다(`17.13%`). Track 2의 Graph 프로비저닝·게시 클라이언트도 다른 데모 요청과 동일한 검증된 CA 설정을 사용하도록 수정했습니다.

`python3 -m tools.run_demo verify --m365-interactive --include-native-workiq` 결과는 **`incomplete`(종료 코드 `1`)**입니다. 비공개 보고서는 `outputs/verification/20261130T155932943372Z/verification.json`에 있습니다.

| 트랙 | 이번 실행 결과 |
| --- | --- |
| 1 · Fabric IQ | 원본 CSV 14개(23,009행)가 Lakehouse SQL과 일치했습니다(중복·null 포함, 불일치 0행). SQL Q1–Q5는 지표값과 행 수 `60 / 2 / 4 / 2 / 81`이 일치했습니다. 14개 Lakehouse 바인딩을 가진 Ontology와 노드 유형 14개·간선 유형 18개의 GraphModel을 검증했고, GQL은 질문별로 관계 행 5개를 반환했습니다. |
| 2 · Work IQ | 게시물 60개를 재게시하지 않고 읽어서 확인했습니다(SharePoint 15개, OneDrive 12개, Outlook 15개, Teams 스레드 18개·메시지 55개). Q1–Q5 모두 세 Graph 검색 인덱스와 Teams 채널 직접 조회에서 일치했습니다. Teams 검색 인덱스는 확인하지 않았습니다. |
| 3 · Web IQ | 워크숍 3개와 데모 5개의 웹 검색 및 인용 검사를 모두 통과했습니다. 중복 제외 허용 인용 수는 워크숍 `4 / 4 / 8`, 데모 `8 / 6 / 9 / 7 / 6`입니다. |
| 4 · Foundry IQ | **차단.** Fabric, GraphModel, 답변 모델 메타데이터는 확인했습니다. 새 Ontology와 `gpt-5.6-sol` 검색 계획 모델로 Search 및 지식 베이스 계획을 확인했지만 Search 서비스를 만들지 않았습니다. 조회 사용자 로그인과 Q1–Q5는 실행하지 않았습니다. |

당시에는 Search Basic 승인과 [네이티브 Work IQ 설정](../track4/README.md#automatic-search-and-knowledge-base-setup)이 남아 있었습니다. 위의 재검증에서는 승인된 Search Basic을 사용했습니다. 기존 게시자 한정 Graph 동의로는 네이티브 Work IQ 요건을 충족할 수 없습니다.

### 이전 검증(2026-11-29 UTC)

`python3 -m tools.run_demo verify --m365-interactive`는 네 단계를 모두 실행하고 종료 코드 `1`을 반환했습니다. 비공개 종합 보고서 `outputs/verification/20261129T154041740775Z/verification.json`에 최초 실행을 보존했습니다. 아래 개별 재검증은 별도의 근거이며 종합 보고서의 `incomplete` 상태를 바꾸지 않습니다.

| 트랙 | 검증 결과 |
| --- | --- |
| 1 · Fabric IQ | Lakehouse SQL 테이블 14개가 중복과 null을 포함해 원본 CSV와 일치했습니다(23,009행, 불일치 0행). 고정 SQL Q1–Q5의 결과 행은 `60 / 2 / 4 / 2 / 81`개이며 지표값이 로컬 기준과 일치했습니다. 기존 Ontology 바인딩과 노드 유형 14개·간선 유형 18개의 GraphModel 프로젝션을 확인했고 GQL은 질문별로 관계 행 5개를 반환했습니다. 최초 실행은 Q5에서 SQL 연결이 끊겼습니다. 지표별 SQL 세션을 분리한 전체 Track 1 재검증 결과는 `track1-recheck.json`에 있습니다. Ontology UI나 그래프 전체 행은 검사하지 않았습니다. |
| 2 · Work IQ | 위임 권한 읽기 검증으로 게시 샘플 60개를 확인했습니다. SharePoint 파일 15개, OneDrive 파일 12개, 게시자 받은 편지함의 Outlook 샘플 15개, 공유 채널 7개의 Teams 스레드 18개(메시지 55개)입니다. Q1–Q5 모두 검사한 Graph 인덱스 세 곳과 채널 직접 조회에서 관련 콘텐츠를 찾았으며 실패가 없었습니다. Teams Microsoft Search는 확인하지 않았습니다. 네이티브 Work IQ 검색도 아닙니다. |
| 3 · Web IQ | 종합 실행과 개별 재검증에서 공개 시나리오 8개가 웹 검색 및 인용 기준을 통과했습니다. 중복을 제외한 허용 인용 수는 워크숍 `3 / 4 / 7`, 데모 `9 / 8 / 6 / 5 / 7`입니다. 워크숍 Q2의 최초 응답은 정책 외 인용 2개를 반환해 답변을 보류했습니다. 질의를 정확한 공식 호스트로 제한한 뒤 재실행한 Q2는 허용 인용 4개, 거부 0개였습니다. 통과 기준은 완화하지 않았습니다. 시연 전에 인용한 원본 자료를 검토하세요. |
| 4 · Foundry IQ | **메타데이터 사전 점검에서 중단됐습니다.** 사용자, 카탈로그, Lakehouse, GraphModel, Foundry 배포는 `ready`였지만 `FOUNDRY_IQ_SEARCH_ENDPOINT`가 없었습니다. 선택한 구독의 읽기 전용 리소스 목록에서 보이는 Azure AI Search 서비스도 없었습니다. Work IQ 사전 점검 및 로그인을 실행하지 않았습니다. 두 네이티브 검색과 다섯 가지 근거의 합성 답변은 아직 검증하지 않았습니다. |

이번 검증은 리소스 생성, 샘플 재게시, 동의 부여, Preview 활성화를 하지 않았습니다. Track 4를 완료하려면 [승인된 Search·Work IQ·지식 베이스 준비](../README.md#3-set-up-one-stage-at-a-time)를 마친 뒤 `python3 -m tools.run_demo verify --m365-interactive --include-native-workiq`를 실행하고 [현재 다섯 가지 근거 계약](../track4/contracts.md)에 따라 Q1–Q5를 확인하세요. 아래의 과거 SQL + 웹 검증 결과는 이 계약을 충족하지 않습니다.

### 순차 실행 검토(2026-11-23 UTC)

Track 1 원본 파일 14개가 로컬 매니페스트 검사를 통과했습니다. Track 2의 게시자 한정 프로비저닝 및 게시 계획도 쓰기 없이 검증했고, Web IQ 카탈로그 두 개가 구성 검사를 통과했습니다. `materialize_graph.py --verify-only`는 기존 Ontology와 GraphModel 정의를 읽고 새로 고침 없이 GQL 기본 확인 쿼리 두 개를 실행했습니다. 그래프 유형과 건수를 확인했으며 Decimal 속성 아홉 개는 그래프에서만 원본 문자열로 표현합니다. 이 명령은 적격성, UI 상태나 다른 그래프 행을 검사하지 않았습니다.

이전 Track 4는 전용 로그인, 이미 검증한 대상, 신뢰할 수 있는 CA 번들을 사용한 메타데이터 사전 점검을 통과했습니다. 새 Ontology 지식 베이스 검사는 당시 포함하지 않았습니다. 사용자 설정이 없는 초기 호출은 설계대로 차단됐고 CA 번들이 없었던 호출은 TLS 검증에 실패했습니다. 기존 대상 실행기는 프로비저닝 경로와 마찬가지로 검증된 같은 계정의 `services.ai.azure.com` 엔드포인트를 허용합니다. 메타데이터가 준비돼도 SQL 실행, 추론, Ontology 검색 또는 현재 인용 품질을 입증하지는 않습니다.

`--track3-provisioned-config track3/foundry.provisioned.local.json`을 사용한 순차 재실행은 워크숍 3개와 데모 5개의 Web IQ 시나리오를 모두 통과했습니다. 실행 보고서는 `outputs/track3/20261123T150032011814Z-{workshop,demo}/`에 있습니다. 원본 출처는 사람이 검토해야 합니다. 또한 Track 2 원본 파일 53개를 보관된 원본 리비전과 바이트 단위로 비교했고, 해당 원천 디렉터리에 다른 파일이나 추가 파일이 없었습니다.

같은 순차 실행에서 기존 대상을 재사용해 Track 4 시나리오 5개를 모두 통과했습니다. Fabric이 `60 / 2 / 4 / 2 / 81`행을 반환했고 모든 시나리오에서 허용된 웹 근거와 완료된 합성 응답을 얻었습니다. Work IQ는 생략했습니다. 당시 보고서는 `outputs/track4/20261123T150638052912Z/demo.json`입니다. 이 재실행으로 Track 2를 다시 검증하거나 네이티브 Foundry IQ 연결을 입증하지는 않았습니다. 아래 Track 2 읽기 검증은 과거 기록입니다.

### Track 4 전용 배포와 시연(2026-11-23 UTC)

`python3 -m tools.run_track4_demo --provision "$AZURE_OPENAI_SUBSCRIPTION"`은 선택한 Azure 계정으로 기존 워크숍 Lakehouse를 검증한 뒤 `rg-iq-foundryiq`(East US)에 키 인증을 사용하지 않는 별도 Foundry 계정을 만들었습니다. ARM에서 `gpt-6.2-sol` 버전 `2026-11-17`의 `Succeeded` 상태, `GlobalStandard`, 용량 400 단위, 자동 버전 업그레이드 없음이 확인됐습니다. 로그인 사용자는 새 계정 범위에서만 추론 접근 권한을 받았습니다. 기존 Lakehouse와 다른 배포는 변경하지 않았습니다.

전체 실행은 코드 `0`으로 종료했습니다. 추론 기본 확인과 합성 요청 5개가 모두 응답 ID와 함께 완료되었습니다. Q1–Q5가 Fabric에서 반환한 행은 `60 / 2 / 4 / 2 / 81`, 중복을 제외한 허용 웹 인용은 `4 / 6 / 6 / 6 / 5`개였습니다. JSON과 Markdown 보고서는 로컬 `outputs/track4/20261123T062117571901Z/`에 저장했습니다. 과거 보고서나 Track 2 데이터는 읽지 않았습니다. 실행 검증은 파이프라인의 동작을 보여줄 뿐 모든 해석이나 인용이 발표에 적합하다고 보장하지 않습니다.

`--scenario Q1` 재실행도 완료됐습니다. 프로비저닝을 다시 적용한 뒤에도 배포 ETag, 모델 버전, 용량은 그대로였습니다.

### Track 3 전용 배포(2026-11-23 UTC)

`tools.provision_track3_foundry --apply`로 기존 Azure 구독의 `eastus`에 `rg-iq-webiq`와 `iq-webiq-a9737323`을 만들고 `gpt-5.6-sol` 버전 `2026-07-09`(`GlobalStandard`)를 배포했습니다. 계정과 배포 모두 `Succeeded`였고 로컬 키 인증은 꺼져 있었습니다. 로그인 사용자는 새 계정에 `Cognitive Services OpenAI User` 역할을 받았습니다. 일반 Responses 요청이 완료됐습니다. 브리핑 실행 중 초기 100 단위 용량으로 HTTP 429가 발생하여 새 배포만 400으로 늘렸고 현재 프로비저너 기본값은 400입니다. 기존 `trentkim-foundry-resource` 배포는 500 단위를 유지했습니다.

400 단위로 다시 적용했을 때 리소스와 계정 범위 역할을 재사용했습니다. `--provisioned-config track3/foundry.provisioned.local.json --profile all`은 코드 `0`으로 종료했고 시나리오 8개 모두 응답 ID, 완료된 웹 검색, 유효한 인용을 반환했습니다. 보고서는 `outputs/track3/20261123T014006763222Z-workshop/`(Q1–Q3: 중복 제외 인용 4, 4, 4개), `outputs/track3/20261123T014006763222Z-demo/`(Q1–Q5: 8, 9, 7, 7, 5개)에 있습니다.

### 공유 Foundry 계정의 Track 3 재검증(2026-11-23 UTC)

ARM에서 기존 구독의 `Enabled` 상태와 승인된 `gpt-5.6-sol` 배포의 `Succeeded` 상태를 확인했습니다. 일반 추론이 처음에는 `401 PermissionDenied`를 반환했습니다. 실행 사용자는 추론 데이터 작업이 없는 `Owner` 역할만 보유했습니다. Foundry 계정 범위에 `Cognitive Services OpenAI User`를 부여한 뒤 같은 리소스의 `services.ai.azure.com`에서 일반 Responses 요청이 완료됐습니다. 당시 `openai.azure.com`은 계속 401을 반환했습니다. 독립 실행기는 하위 도메인이 선택한 리소스와 일치할 때만 명시적으로 구성한 Foundry 엔드포인트를 허용합니다.

최초 검색에서 워크숍 Q2와 Q3에 정책 외 인용이 있어 답변을 보류했습니다. 실행기는 검색 필터 및 검증기 외에 워크숍 프롬프트에도 정확한 호스트명 정책을 명시합니다. 인용 기준은 완화하지 않았습니다. 이후 `--profile all` 한 번의 실행으로 두 프로필을 모두 완료했습니다(종료 코드 `0`).

| 프로필 | 시나리오별 중복 제외 허용 인용 수 | 성공 보고서 디렉터리 |
| --- | --- | --- |
| 워크숍 | Q1: 4, Q2: 2, Q3: 6 | `outputs/track3/20261123T003115277099Z-workshop/` |
| 데모 | Q1: 6, Q2: 8, Q3: 7, Q4: 7, Q5: 7 | `outputs/track3/20261123T003115277099Z-demo/` |

표의 모든 시나리오가 응답 ID와 완료된 Web Search 요청 하나 이상을 반환했습니다. 인용 기준을 통과했다고 해서 장애가 있었다는 뜻은 아닙니다. 예를 들어 결제 서비스 워크숍 실행은 공식 상태 페이지를 인용했지만 장애 여부는 확인 불가로 표시했습니다. 캐시 결과를 사용하지 않았고 Track 2와 4는 실행하지 않았습니다.

### Track 3·4 순차 실행(2026-11-22 UTC)

`python3 -m tools.run_tracks_3_4`는 전용 Azure CLI 로그인을 재사용했습니다. Track 3 실행 후 Track 4를 실행했고 두 트랙 모두 모델을 호출하지 않고 `blocked`를 반환했습니다. ARM에서 선택한 구독이 `Disabled`이며 전용 프로필에 활성 구독이 없음을 확인했습니다. Track 4의 이전 데모 Lakehouse도 HTTP 401을 반환했습니다. 같은 토큰으로 Fabric 작업 영역을 나열할 수는 있었지만 해당 작업 영역은 로그인 사용자에게 보이지 않았습니다. 대체 결과를 사용하거나 접근 권한을 바꾸지 않았습니다. 재실행 전에 구독을 복구하고 준비된 Lakehouse의 읽기 접근 권한을 확인해야 합니다.

### 이전 통합 실행(2026-11-22 UTC)

이전 `tools.run_track34_demo` 명령은 `blocked`(종료 코드 `1`)를 반환하고 `outputs/track34/`에 JSON과 Markdown 보고서를 썼습니다. 현재는 [Track 3·4 독립 명령](DEMO.md#verification-commands)으로 대체했습니다. 카탈로그는 통과했으나 전용 로그인 프로필이 없어 서비스에 질의하지 않았습니다. 별도의 ARM 읽기에서 이전 Foundry 구독의 `Disabled` 상태도 확인했습니다.

기존 Fabric 데모 Lakehouse를 Track 2와 다른 과거 Fabric 계정으로 읽기 전용 검사했습니다. 지원되지 않는 연결 문자열 키워드 `Connection Timeout`이 발견돼 이제 SQL 어댑터는 드라이버의 `timeout` 인자로 로그인 시간 제한을 설정합니다. [macOS OpenSSL 설정](SETUP.md#runtime)을 적용하자 Lakehouse 쿼리 다섯 개가 기대한 행 수를 반환했습니다. 이 검사는 Fabric 입력만 확인했습니다. 웹 인용이나 Foundry 결합 답변은 만들지 않았고 Track 2에 접근하거나 변경하지 않았습니다.

<a name="track2-publisher-only-read-back-2026-11-23-kst"></a>

### Track 2 게시자 한정 읽기 검증(2026-11-23 KST)

`python3 -m tools.verify_m365 --interactive`는 다음과 같이 게시 샘플을 찾았습니다. Teams 열은 구성한 채널에서 직접 가져온 게시 메시지의 키워드 일치 건수이며 Teams 검색 인덱스 결과가 아닙니다.

| 시나리오 | SharePoint | OneDrive | Outlook | Teams 스레드 | Teams 메시지 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Q1 | 9 | 7 | 7 | 6 | 6 |
| Q2 | 9 | 7 | 8 | 4 | 4 |
| Q3 | 6 | 3 | 2 | 1 | 2 |
| Q4 | 6 | 5 | 7 | 5 | 7 |
| Q5 | 6 | 4 | 5 | 3 | 4 |

테넌트의 배포를 다시 만들거나 샘플을 재게시하거나 권한을 새로 부여하지 않았습니다. 등록, 동의, 프로비저닝, 게시 계획 명령은 별도로 쓰기 없이 검토했습니다.

## 발표 전 필수 검사

1. 실제 Lakehouse SQL 엔드포인트에서 Fabric Q1–Q5를 실행하고 행 수와 지표값을 정의와 비교합니다.
2. Graph 토큰의 `aud`, `scp`, 테넌트, 로그인 사용자를 확인하고 설정된 데모 사용자로 원천별 검색 기능을 확인합니다.
3. Outlook의 발송 수락과 게시자 사서함으로의 실제 배달을 확인합니다. SharePoint·OneDrive 업로드 URL과 Teams 스레드·메시지 ID를 검증하고 지정 범위 밖에 쓰기가 없었는지 확인합니다.
4. Web Search 인용 원문을 열어 검색 시간, 출처 범위, 지역, 질문에 적용되는지를 확인합니다.
5. 구성된 Ontology 및 Work IQ 지식 베이스로 Q1–Q5를 실행해 원천별 활동, 참조 ID, 본문, Work IQ `citationMetadataStatus`와 제공된 인용 링크, 로그인 사용자, 최종 발췌 인용을 확인합니다. SQL 지표와 고정 GQL 관계는 독립된 기대 결과와 비교합니다.
6. 정상 Work IQ 본문에서 구조화 인용 메타데이터만 없는 경우 `succeeded`와 `not-provided`가 유지되는지 확인합니다. 만료되거나 누락된 사용자 어설션, 원천 장애, 부분 응답, 빈 근거, 최종 발췌 인용 누락은 계속 차단합니다. SQL, Ontology, GQL, Work IQ, 웹 중 하나라도 없으면 합성하지 않으며 캐시 또는 로컬 결과로 대신하지 않습니다. 기존 M365 흐름에서는 사용자가 일치하지 않는 경우도 별도로 검사합니다. 접근 제어 기능·차단·보안 트리밍 검증은 현재 데모 범위에 없습니다.

## 이전 환경 참고

과거 세션 기록에는 Fabric 테이블 적재·질의 비교 성공 및 Graph 토큰 권한·네트워크 제약이 있습니다. 이 기록은 현재 서비스 가용성, 콘텐츠 상태 또는 그래프 적격성을 보장하지 않습니다. 기존의 지원되지 않는 원천 바인딩은 OneLake 직접 바인딩으로 교체했고 위의 Graph API 검사가 통과했습니다. 이 검토는 Ontology UI의 현재 적격성이나 구체화 화면을 별도로 확인하지 않았습니다.
