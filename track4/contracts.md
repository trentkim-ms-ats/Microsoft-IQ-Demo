# 응답 계약

**한국어** · [English](contracts.en.md)

`tools.run_track4_demo`는 원격 Foundry Prompt Agent의 이름·버전을 고정해 호출하고 **5원천 KB의 네이티브 MCP를 직접 연결**합니다. 최종 답변도 같은 에이전트가 생성합니다. CLI는 허용된 시나리오만 승인하고 반환 출력만 검증·저장하며 KB 조회·`function_call_output`·직접 SQL/GQL·별도 모델 합성·저장 응답으로 우회하지 않습니다. [구조와 사용법](README.md#foundry-에이전트-구조와-사용법)을 참고하세요.

## 기본 네이티브 MCP 계약

- 도구 입력은 `{"query_variants":["Q1: <전체 시나리오 질문>"]}` 하나이며 최대 400자입니다. 실제 Q1–Q5 질문과 정확히 일치해야 합니다. 재작성·추가 인자·다른 도구/서버·다중 호출·로컬 함수 대체는 거부합니다.
- 에이전트에 정확히 `scenarioId`, 비어 있지 않은 `answer` 두 필드의 JSON을 지시하고 CLI가 실제 JSON·필드·질문 일치를 엄격히 검사합니다. 출력 모드는 서비스가 허용하는 `text`이며 서비스 강제 스키마가 아닙니다. 현재 프로젝트 Responses 경로가 거부하는 `json_schema`나 입력에 `json`을 요구하는 `json_object`를 사용하지 않습니다. 같은 모델의 계정 경로는 `json_schema`를 지원하므로 모델 자체의 기능 제한으로 해석하지 않습니다. 네이티브 grounding의 인용을 보존하도록 지시하지만 형식 검사만으로 값·인용·원본 문서의 진실성을 증명하지 않습니다.
- MCP는 grounding을 반환하며 Retrieve API의 전체 `activity`·`references`·원천별 표·어댑터 봉투를 보장하지 않습니다. 반환된 문자열/JSON을 `nativeGrounding`에 그대로 보존하고 존재하지 않는 행·원천 성공 상태·관측 시각은 만들지 않습니다.
- `agentResponseStatus=completed`는 실제 완료 응답입니다. HTTP/SSE의 `completed`·양수 토큰·성공 MCP만으로는 유효한 최종 JSON 답변을 대신할 수 없으며 reasoning만 있는 응답은 실패입니다. `agentExecutionStatus=succeeded`는 해당 승인과 연결된 성공 MCP 호출이 반환된 경우에만 표시합니다. 기록이 없으면 `unverified`입니다. `nativeGroundingStatus`는 `provided`/`not-returned`입니다.
- 원천별 실행 기록·전체 표를 독립 검증하지 못하므로 `status`/`synthesisStatus=unverified`, `acceptanceEligible=false`, `metricValidation=unverified-no-independent-source-tables`로 표시합니다. 이는 Work IQ 실패가 아닙니다. 실제 MCP 오류·잘못된 최종 JSON·대화 정리 실패는 계속 실패입니다.
- 5원천 연결 메타데이터는 모두 실행됐다는 증거가 아닙니다. 네이티브 입력에 `alwaysQuerySource`·`failOnError`를 추가하지 않습니다. SQL과 Graph는 서로 다른 Data Agent를 통해 **같은 KB에** 연결됩니다.
- `ProjectManagedIdentity` 연결로 Search 작업을 인증합니다. Agent Service의 Search 사용자 문맥 전달과 Work IQ 고객 앱 assertion은 별개이며 현재 CLI는 Work IQ assertion을 전달하지 않습니다. 자동 지원은 미검증입니다. 토큰을 structured inputs·공유 연결 자격 증명·모델 입력·보고서에 넣지 않습니다.
- 승인된 `track4-agent` 적용은 기존 답변 계정 아래 프로젝트/시스템 ID·최소 역할·네이티브 연결을 준비합니다. App Service·OAuth 앱·사용자 할당 ID·새 모델·용량·과금은 만들지 않습니다. 기본 시나리오 실행은 리소스를 변경하지 않습니다.

## 보존한 엄격한 진단/어댑터 계약

**아래 표·수치/발췌 검증·원천별 상태 계약은 전체 Retrieve API 결과를 보는 명시적 어댑터/이전 진단 경로의 계약입니다. 기본 네이티브 MCP가 이 자료를 반환하거나 해당 검증을 통과한다고 주장하지 않습니다.**

| 근거 종류 | 필요한 조회 결과 | 답변 인용과 한계 |
| --- | --- | --- |
| Fabric SQL(`fabric`) | Lakehouse 하나에 바인딩한 네이티브 Data Agent의 전체 JSON/CSV 표, 고정 Q1–Q5 수치 계약 통과 | `[sql-Qn]`: 지표, 분모 및 단위에 이 행을 사용. 예제 쿼리는 실행 추적이 아님 |
| Fabric Ontology(`ontology`) | Foundry IQ 활동과 원천이 확인되는 참조, 비어 있지 않은 답변과 CSV 데이터 행 | `[ontology-N]`: 엔터티와 관계의 의미를 설명. GQL 실행을 입증하지 않음 |
| GraphModel(`graph`) | 선택한 GraphModel 하나에 바인딩한 네이티브 Data Agent 표, 올바른 열·자료형·중복 없는 최대 5행 | `[graph-1]`: 관계 예시이며 집계가 아님. Data Agent가 생성한 실제 GQL의 고정 템플릿 일치까지 입증하지 않음 |
| Work IQ(`workIQ`) | 네이티브 Work IQ 활동과 연결된 비어 있지 않은 참조 본문. 구조화된 인용 메타데이터는 선택적 | `[workiq-N]`: 반환된 Work IQ 본문의 발췌이며 원본 문서를 독립 검증한 인용은 아님 |
| Web IQ(`web`) | 단일 KB의 네이티브 Web 활동·참조별 구조화된 요약 근거·안전한 공개 URL (과거 설정만 별도 Web Search) | `[WEB-Qn-NN]`: 자기 참조의 근거만 인용. 웹 원문이나 내부 원인 확정 근거가 아님 |

근거가 반환되면 답변에 종류별 유효한 인용이 있어야 하며 잘못되거나 누락된 인용은 합성이 실패합니다. 검색 콘텐츠는 신뢰할 수 없는 데이터입니다. 운영자와 쿼리 사용자는 구분합니다. 보고서·MCP 결과의 민감한 원천 메타데이터·링크·본문은 Foundry 모델 컨텍스트에 들어갑니다. 토큰은 모델 입력·보고서에 쓰지 않으며 Foundry가 사용자별 OAuth 세션을 관리합니다.

## 값과 근거에 고정된 출력

SQL의 성공 상태·질문 ID·전체 스키마·중복 없는 키·전체 행 수·모든 지표값을 고정 워크숍 기준과 비교합니다. Q1–Q5 행 수는 `60 / 2 / 4 / 2 / 81`입니다. 로컬 기준은 검증용이며 현재 결과를 대체하지 않습니다. Data Agent의 네이티브 JSON/CSV 표만 허용하고 서술에서 값을 추정하지 않습니다. CSV 숫자 열을 변환하고 nullable SQL 열의 빈 셀은 NULL로 해석합니다. 네이티브 Web은 현재 활동·참조에 연결된 비어 있지 않은 `sourceData`와 공개 URL을 요구합니다.

모델은 자유 서술 대신 `metricRows`(행 인덱스와 모든 열의 실제 값), `observations`(허용 인용 ID와 1–1,200자의 연속 원문 발췌)만 있는 JSON을 반환합니다. 실행기는 변경된 값·새 계산·추가 필드·임의 인용·만든 문구·원천 누락을 거부하고 검증된 SQL 행, 원천별 발췌, 고정 지표 해석 한계만 렌더링합니다. Ontology·Work IQ·웹 발췌는 원본 페이지 자체가 아닌 해당 서비스의 조회 응답에서 고른 것이며, 참조의 진실성·질문 관련성·모순 해소까지 자동 증명하지 않습니다. 인용을 붙인 임의 주장을 최종 서술로 통과시키지 않으며 원본 링크에 대한 사람의 검토는 필수입니다. 이는 기존 자유형 합성에서 의도적으로 제한한 출력 형식입니다.

## 상태와 실패 동작

- 각 종류는 `succeeded`, `no-evidence`, `failed`를 보고합니다. 근거가 빠지거나 조회가 성공하지 않으면 독립 실행의 합성을 차단하고 유효하지 않은 인용도 실패 처리합니다. 로컬 기준값, 캐시 응답, 헤더만 있는 Ontology CSV는 현재 실행의 조회 근거로 인정하지 않습니다.
- 에이전트 도구는 `scenarioId` Q1–Q5 하나만 받습니다. 임의 SQL/GQL·다른 시나리오·추가 인자·다른 도구·중복 호출은 거부합니다. Data Agent 내부의 쿼리 생성은 예제·지침 기반이며 서비스가 강제하는 고정 쿼리/읽기 전용 보장이 아닙니다. 보고서는 `queryTemplate`과 `data-agent-template-not-execution-trace`를 구분합니다. 사전 점검은 원천의 단일 Lakehouse/GraphModel 바인딩과 Track 1 프로젝션을 확인합니다.
- 다섯 원천 모두 `alwaysQuerySource`·`failOnError`와 `low` 검색 계획을 사용합니다. SQL·Graph는 같은 네이티브 `fabricDataAgent` 종류이므로 원천 이름과 활동 ID로 구분하고 workspace/Data Agent ID를 각각 검사합니다. `x-ms-query-source-authorization`에는 Search 대상 위임 토큰, 별도 헤더에는 지정 Work IQ 어설션을 전달합니다. 모델 입력·설정에 토큰을 넣지 않습니다.
- 모든 활동·참조의 출처가 일치해야 하고 통합 응답의 활동/참조 ID가 중복되면 실패합니다. Work IQ는 정상 활동에 연결된 비어 있지 않은 본문이 있으면 `succeeded`입니다. `citationMetadataStatus`는 `provided`, `partial`, `not-provided`로 별도 기록하며 메타데이터 미제공만으로 실패하지 않습니다. `application/vnd.ms-workiq-reference`가 제공되면 기존의 인용·필터링·안전한 HTTPS 링크 검사를 유지하고, 명시적으로 부적격인 인용을 Markdown 링크로 우회하지 않습니다. 링크가 본문에 있다는 이유로 `isCitedInResponse`·`isSourceFiltered`를 만들어 넣지 않습니다.
- HTTP 206, 활동 오류·알 수 없는 경고, 원천 불일치, 유효하지 않은 스키마, 만료되거나 다른 사용자의 토큰은 계속 차단합니다. 문서별 제목·내용 길이 제한만 알리는 정확한 네이티브 경고는 보고서에 보존하며 차단하지 않습니다. 빈 Work IQ 본문·참조는 여전히 `no-evidence`이고 개별 검색으로 대체하지 않습니다.
- 실행 기록 또는 MCP 출력이 반환되지 않은 완료 답변은 `unverified`이며 원천 서비스 실패가 아닙니다. 엄격한 통과에서는 제외하며 로컬 조회나 모델 복사로 근거를 만들지 않습니다. 실제 MCP 오류는 계속 실패입니다.
- `--preflight-only`는 구성·정의만 검사하며 OAuth 동의·조회·추론을 입증하지 않습니다. `tools.provision_track4_remote`는 별도 승인된 인프라·위임·호스팅 경로입니다. `tools.provision_track4_agent`는 프로젝트·연결을 재사용하며 호스팅·권한을 생성하지 않습니다. 기본 시나리오 실행은 리소스를 변경하지 않습니다.
- `--legacy-direct`만 과거 직접 쿼리·KB/별도 웹 경로를 유지하며 `acceptanceEligible: false`로 전체 검증에서 제외합니다. 과거 `--provision`·`--prepare-knowledge`는 이 모드에서만 허용합니다. 새 스택이 없으면 차단하며 자동 대체하지 않습니다. 합성 실패 때 수집 근거를 보존하고, 대화 정리 실패도 보고합니다.
- `tools.live_demo`는 별도의 기존 SQL·Microsoft Graph Search·웹 실행입니다. 동일 사용자 검사와 자체 `blocked`·`partial` 규칙을 유지합니다. 고정 Azure 컨텍스트 모드는 테넌트 공유 여부와 무관하게 Graph Search를 생략하며 네이티브 조회 사용자 근거를 게시자 근거로 대체하지 않습니다.

## 출력 및 거버넌스

JSON 보고서에는 원격 에이전트 이름·버전·응답/도구 호출 ID, 원천 상태, SQL 행, Ontology 활동·참조, GraphModel ID·예제 템플릿·추적 한계·행, Work IQ 사용자·활동·본문·`citationMetadataStatus`·제공된 구조화 인용 링크, 웹 인용 및 최종 답변 또는 명시적 실패가 포함됩니다. 메타데이터가 없는 참조의 `links`는 빈 배열이며 본문의 Markdown 링크는 본문에 그대로 남습니다. Markdown 보고서와 최종 발췌는 인용 메타데이터 미제공 및 원본 문서 검증의 한계를 표시합니다. SQL 상세 행은 JSON을 참조합니다. `synthesisStatus`는 `not-run`, `succeeded`, `failed`를 구분합니다. 사람의 검토가 필요합니다.

[공식 안내의 인용 형식](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-work-iq#work-iq-specific-response-fields)은 실제 제공되는 메타데이터의 예시이며 모든 정상 응답의 필수 성공 조건으로 적용하지 않습니다. [SDK 계약](https://learn.microsoft.com/python/api/azure-search-documents/azure.search.documents.knowledgebases.models.knowledgebaseworkiqreference?view=azure-python-preview)은 `source_data`를 선택적 사전으로 정의합니다. 서비스 조회 성공과 원본 문서 인용 검증은 별개입니다.

Work IQ는 공개 Preview입니다. Microsoft는 작업 실행 기능을 사용하거나 데이터를 Azure 규정 준수 경계 밖에서 처리할 수 있다고 안내합니다. 고정 정보 검색 프롬프트는 서비스가 강제하는 **읽기 전용 보장이 아니며** 워크숍 폴더로 검색을 제한하지 않습니다. 시연에 적합한 데이터만 볼 수 있는 격리 사용자로 실행합니다. 운영자는 과금, 데이터 처리, 동의, 권한, 거버넌스를 검토하고 `IQ_WORKIQ_PREVIEW_ACK=acknowledged`를 명시적으로 설정한 후 이 경로를 사용합니다. 데모에서 실제 업무 작업을 의도적으로 요청하지 않습니다.
