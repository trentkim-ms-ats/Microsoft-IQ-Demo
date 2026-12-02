# 검증 현황

**한국어** · [English](VALIDATION.en.md)

## 저장소 검사

로컬 테스트는 원본 데이터의 무결성, Fabric 배포 도구와 서비스 어댑터 계약을 검사합니다. Microsoft 서비스에 접속하지 않으므로 데모 실행의 성공을 입증하지는 않습니다.

```bash
python3 -m tools.run_demo check
python3 -m unittest discover -s tests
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
| 2 · Work IQ | **통과.** 기존 게시자 SSO로 재게시 없이 샘플 60개를 읽었습니다(SharePoint 15개, OneDrive 12개, Outlook 15개, Teams 스레드 18개·메시지 55개). Q1–Q5의 SharePoint·OneDrive·Outlook 검색과 Teams 채널 직접 조회를 확인했습니다. Teams 검색 인덱스와 제한 사용자 차단은 확인하지 않았습니다. |
| 3 · Web IQ | **통과.** 기존 Foundry 배포로 워크숍 3개와 데모 5개의 공개 웹 검색 및 인용 기준을 통과했습니다. 중복 제외 허용 인용 수는 워크숍 `4 / 2 / 6`, 데모 `7 / 6 / 9 / 7 / 5`입니다. |
| 4 · Foundry IQ | **부분 검증, 전체 트랙 차단.** 승인된 Search Basic과 계획 모델을 재사용했습니다. Ontology 원천과 단일 원천 지식 베이스를 자동 생성하고 다시 읽어 확인했습니다. Q1에서 원본 행을 포함한 네이티브 Ontology 참조 1건을 받았고, 답변 모델도 추론 요청을 완료했습니다. 네이티브 Work IQ 인증과 다섯 원천의 Q1–Q5 합성은 실행하지 않았습니다. `track4.json`에서 상세 보고서를 찾을 수 있습니다. |

격리 M365 테넌트의 관리자 세션에서 활성 Azure 구독은 보이지 않았고, 조회된 활성 청구 계약은 레거시 MOSP 한 건이었습니다. Graph 과금 정책 조회가 HTTP `403`을 반환해 정책 존재 여부는 확인하지 못했습니다. Work IQ Preview 확인과 조회 사용자·앱 설정도 없었습니다. 승인된 청구 대상, 사용자 할당, Preview 활성화와 별도 앱 동의가 확인되기 전에는 Track 4를 통과로 표시하지 않습니다. 이번 실행은 승인된 리소스의 재사용과 Ontology 정의 생성을 검증했으며, 빈 테넌트에 처음부터 배포하지는 않았습니다.

### `.env` 재구성 후 검증(2026-11-30 UTC)

`.env`가 없는 상태에서 README 순서대로 설정했습니다. 승인된 Fabric 작업 영역에서 Lakehouse·Ontology·GraphModel을 새로 만들고 항목 ID를 `.env`에 저장했습니다. 기존 M365 앱, 게시자 동의·게시물과 Foundry 모델은 검증 후 재사용했습니다. Fabric Notebook에서 Spark의 Q4 취소율이 이중 반올림으로 `17.14%`가 된 문제를, 취소 주문 수를 전체 주문 수로 나눈 뒤 한 번만 반올림하도록 수정했습니다(`17.13%`). Track 2의 Graph 프로비저닝·게시 클라이언트도 다른 데모 요청과 동일한 검증된 CA 설정을 사용하도록 수정했습니다.

`python3 -m tools.run_demo verify --m365-interactive --include-native-workiq` 결과는 **`incomplete`(종료 코드 `1`)**입니다. 비공개 보고서는 `outputs/verification/20261130T155932943372Z/verification.json`에 있습니다.

| 트랙 | 이번 실행 결과 |
| --- | --- |
| 1 · Fabric IQ | 원본 CSV 14개(23,009행)가 Lakehouse SQL과 일치했습니다(중복·null 포함, 불일치 0행). SQL Q1–Q5는 지표값과 행 수 `60 / 2 / 4 / 2 / 81`이 일치했습니다. 14개 Lakehouse 바인딩을 가진 Ontology와 노드 유형 14개·간선 유형 18개의 GraphModel을 검증했고, GQL은 질문별로 관계 행 5개를 반환했습니다. |
| 2 · Work IQ | 게시물 60개를 재게시하지 않고 읽어서 확인했습니다(SharePoint 15개, OneDrive 12개, Outlook 15개, Teams 스레드 18개·메시지 55개). Q1–Q5 모두 세 Graph 검색 인덱스와 Teams 채널 직접 조회에서 일치했습니다. Teams 검색 인덱스와 제한 사용자 차단은 확인하지 않았습니다. |
| 3 · Web IQ | 워크숍 3개와 데모 5개의 웹 검색 및 인용 검사를 모두 통과했습니다. 중복 제외 허용 인용 수는 워크숍 `4 / 4 / 8`, 데모 `8 / 6 / 9 / 7 / 6`입니다. |
| 4 · Foundry IQ | **차단.** Fabric, GraphModel, 답변 모델 메타데이터는 확인했습니다. 새 Ontology와 `gpt-5.6-sol` 검색 계획 모델로 Search 및 지식 베이스 계획을 확인했지만 Search 서비스를 만들지 않았습니다. 조회 사용자 로그인과 Q1–Q5는 실행하지 않았습니다. |

당시에는 Search Basic 승인과 [네이티브 Work IQ 설정](../track4/README.md#automatic-search-and-knowledge-base-setup)이 남아 있었습니다. 위의 재검증에서는 승인된 Search Basic을 사용했습니다. 기존 게시자 한정 Graph 동의로는 네이티브 Work IQ 요건을 충족할 수 없습니다.

### 이전 검증(2026-11-29 UTC)

`python3 -m tools.run_demo verify --m365-interactive`는 네 단계를 모두 실행하고 종료 코드 `1`을 반환했습니다. 비공개 종합 보고서 `outputs/verification/20261129T154041740775Z/verification.json`에 최초 실행을 보존했습니다. 아래 개별 재검증은 별도의 근거이며 종합 보고서의 `incomplete` 상태를 바꾸지 않습니다.

| 트랙 | 검증 결과 |
| --- | --- |
| 1 · Fabric IQ | Lakehouse SQL 테이블 14개가 중복과 null을 포함해 원본 CSV와 일치했습니다(23,009행, 불일치 0행). 고정 SQL Q1–Q5의 결과 행은 `60 / 2 / 4 / 2 / 81`개이며 지표값이 로컬 기준과 일치했습니다. 기존 Ontology 바인딩과 노드 유형 14개·간선 유형 18개의 GraphModel 프로젝션을 확인했고 GQL은 질문별로 관계 행 5개를 반환했습니다. 최초 실행은 Q5에서 SQL 연결이 끊겼습니다. 지표별 SQL 세션을 분리한 전체 Track 1 재검증 결과는 `track1-recheck.json`에 있습니다. Ontology UI나 그래프 전체 행은 검사하지 않았습니다. |
| 2 · Work IQ | 위임 권한 읽기 검증으로 게시 샘플 60개를 확인했습니다. SharePoint 파일 15개, OneDrive 파일 12개, 게시자 받은 편지함의 Outlook 샘플 15개, 공유 채널 7개의 Teams 스레드 18개(메시지 55개)입니다. Q1–Q5 모두 검사한 Graph 인덱스 세 곳과 채널 직접 조회에서 관련 콘텐츠를 찾았으며 실패가 없었습니다. Teams Microsoft Search와 제한 사용자 차단은 확인하지 않았습니다. 네이티브 Work IQ 검색도 아닙니다. |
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
2. Graph 토큰의 `aud`, `scp`, 테넌트, 로그인 사용자를 확인하고 원천별로 검사합니다. 두 계정 시연에서는 Search API 결과뿐 아니라 원천 직접 열기로 접근 권한을 확인합니다.
3. Outlook의 발송 수락과 게시자 사서함으로의 실제 배달을 확인합니다. SharePoint·OneDrive 업로드 URL과 Teams 스레드·메시지 ID를 검증하고 지정 범위 밖에 쓰기가 없었는지 확인합니다.
4. Web Search 인용 원문을 열어 검색 시간, 출처 범위, 지역, 질문에 적용되는지를 확인합니다.
5. 구성된 Ontology 및 Work IQ 지식 베이스로 Q1–Q5를 실행해 원천별 활동, 참조 ID, 접근 가능한 링크, 로그인 사용자, 최종 인용을 확인합니다. SQL 지표와 고정 GQL 관계는 독립된 기대 결과와 비교합니다.
6. 만료되거나 누락된 Work IQ 사용자 어설션, 제한 사용자, 원천 장애, 부분 응답, 누락 인용을 테스트합니다. SQL, Ontology, GQL, Work IQ, 웹 중 하나라도 없으면 독립 실행의 합성이 차단되는지 확인하고 캐시 또는 로컬 결과로 대신하지 않습니다. 기존 M365 흐름에서는 사용자가 일치하지 않는 경우도 별도로 검사합니다.

## 이전 환경 참고

과거 세션 기록에는 Fabric 테이블 적재·질의 비교 성공 및 Graph 토큰 권한·네트워크 제약이 있습니다. 이 기록은 현재 서비스 가용성, 콘텐츠 상태 또는 그래프 적격성을 보장하지 않습니다. 기존의 지원되지 않는 원천 바인딩은 OneLake 직접 바인딩으로 교체했고 위의 Graph API 검사가 통과했습니다. 이 검토는 Ontology UI의 현재 적격성이나 구체화 화면을 별도로 확인하지 않았습니다.
