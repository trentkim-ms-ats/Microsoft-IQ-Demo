# 응답 계약

**한국어** · [English](contracts.en.md)

`tools.run_track4_demo`는 선택한 시나리오마다 이번 실행에서 조회한 다섯 종류의 근거를 요구합니다. Fabric과 Azure는 선택한 Azure 사용자를, 네이티브 Work IQ는 별도로 로그인한 Microsoft 365 사용자를 씁니다. 실행기는 Foundry IQ 지식 베이스 두 개를 직접 호출해 Responses API로 합성합니다. 원격 에이전트를 만들거나 저장된 응답을 재사용하지 않습니다.

| 근거 종류 | 필요한 조회 결과 | 답변 인용과 한계 |
| --- | --- | --- |
| Fabric SQL(`fabric`) | Lakehouse 고정 Q1–Q5 쿼리 행 | `[sql-Qn]`: 지표, 분모 및 단위에 이 행을 사용 |
| Fabric Ontology(`ontology`) | Foundry IQ 활동과 원천이 확인되는 참조, 비어 있지 않은 답변과 CSV 데이터 행 | `[ontology-N]`: 엔터티와 관계의 의미를 설명. GQL 실행을 입증하지 않음 |
| GraphModel(`graph`) | 선택한 구체화된 GraphModel에서 실제 실행한 고정 읽기 전용 GQL과 비어 있지 않은 관계 행 | `[graph-1]`: 제한된 관계 예시는 집계가 아니며 그래프 Decimal 속성은 문자열 |
| Work IQ(`workIQ`) | 네이티브 Work IQ 활동과 연결된 참조 본문, 인용된 필터링되지 않은 HTTPS 원본 링크 | `[workiq-N]`: 별도로 인증한 사용자가 접근할 수 있는 콘텐츠만 사용 |
| Web IQ(`web`) | 완료된 현재 Web Search 호출과 검증된 공개 인용 | `[WEB-Qn-NN]`: 공개 출처는 내부 원인을 확정하지 않음 |

답변에는 종류별 유효한 인용이 하나 이상 있어야 합니다. 알 수 없는 출처 또는 누락 인용이 있으면 합성이 실패합니다. 검색된 모든 콘텐츠는 신뢰할 수 없는 데이터이며 지시가 아닙니다. Azure 및 Microsoft 365 계정을 한 CLI 실행에서 사용했다고 해서 동일인이라고 표시하지 않습니다. 보고서에는 민감한 근거가 있을 수 있습니다. 구조화된 사용자 필드와 Work IQ 원본 링크 URL은 모델 입력에서 제외하지만 검색 본문 자체에 식별 정보나 링크가 들어 있을 수 있습니다. 토큰은 메모리에만 보관하며 보고서에 쓰지 않습니다.

## 상태와 실패 동작

- 각 종류는 `succeeded`, `no-evidence`, `failed`를 보고합니다. 근거가 빠지거나 조회가 성공하지 않으면 독립 실행의 합성을 차단하고 유효하지 않은 인용도 실패 처리합니다. 로컬 기준값, 캐시 응답, 헤더만 있는 Ontology CSV는 현재 실행의 조회 근거로 인정하지 않습니다.
- GQL은 `tools.fabric_graph`의 고정 쿼리 다섯 개 중에서만 선택합니다. 모델이 생성하거나 사용자가 제공한 쿼리 텍스트는 실행하지 않습니다. 사전 점검은 Ontology의 Lakehouse 바인딩 및 GraphModel의 전체 Track 1 프로젝션을 확인합니다. HTTP 성공 외에 테이블 상태, 열, 행, 페이지 정보와 경고를 검사합니다.
- Ontology와 Work IQ는 선택한 Search 서비스의 서로 다른 단일 원천 지식 베이스를 사용합니다. Ontology에는 `x-ms-query-source-authorization`, Work IQ에는 `x-ms-query-work-iq-source-authorization`의 별도 앱 대상 어설션을 사용합니다. Work IQ 어설션은 지정 테넌트, 사용자 개체 ID, API 앱, 공개 클라이언트, 범위와 만료 조건에 맞아야 합니다.
- 두 검색 모두 활동과 참조의 출처가 일치해야 합니다. Work IQ 참조에는 본문과 필터링되지 않은 HTTPS 인용 링크가 하나 이상 있어야 합니다. 필터링된 링크 또는 안전하지 않은 인용 링크가 하나라도 있으면 해당 참조를 버립니다. HTTP 206, 활동 오류·경고, 원천 불일치, 유효하지 않은 스키마, 만료되거나 다른 사용자의 토큰은 실패입니다.
- `--preflight-only`는 구성과 리소스 정의만 검사합니다. Work IQ 로그인, SQL/GQL/검색 실행, 추론은 확인하지 않습니다. `--provision` 모드에서는 Foundry 리소스를 변경하기 전에 선택한 SQL 기준 결과, Ontology 검색, GQL 쿼리, Work IQ 검색이 모두 통과해야 합니다. 해당 실행에서 수집한 근거를 합성에 재사용합니다. 실행기는 Search 서비스, 지식 베이스, 원천, M365 권한 또는 동의를 만들거나 변경하지 않습니다.
- `tools.live_demo`는 별도의 기존 SQL·Microsoft Graph Search·웹 실행입니다. 동일 사용자 검사와 자체 `blocked`·`partial` 규칙을 유지합니다. 별도 테넌트 모드는 여전히 Graph Search를 생략합니다.

## 출력 및 거버넌스

JSON 보고서에는 원천 상태, SQL 행, Ontology 활동·참조, GraphModel ID·쿼리·행, Work IQ 사용자·활동·본문·원본 링크, 웹 인용 및 최종 답변 또는 명시적 실패가 포함됩니다. Markdown 보고서는 같은 근거를 보여주되 SQL은 행 수를 표시하고 상세 행은 JSON을 참조합니다. `synthesisStatus`는 `not-run`, `succeeded`, `failed`를 구분합니다. 사람의 검토가 필요합니다.

Work IQ는 공개 Preview입니다. Microsoft는 작업 실행 기능을 사용하거나 데이터를 Azure 규정 준수 경계 밖에서 처리할 수 있다고 안내합니다. 고정 정보 검색 프롬프트는 서비스가 강제하는 **읽기 전용 보장이 아니며** 워크숍 폴더로 검색을 제한하지 않습니다. 시연에 적합한 데이터만 볼 수 있는 격리 사용자로 실행합니다. 운영자는 과금, 데이터 처리, 동의, 권한, 거버넌스를 검토하고 `IQ_WORKIQ_PREVIEW_ACK=acknowledged`를 명시적으로 설정한 후 이 경로를 사용합니다. 데모에서 실제 업무 작업을 의도적으로 요청하지 않습니다.
