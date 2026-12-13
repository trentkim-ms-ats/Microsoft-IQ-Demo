# Track 1 · Fabric IQ

**한국어** · [English](README.en.md)

Track 1은 Lakehouse SQL 분석 엔드포인트에서 지표를 조회합니다. 원본 워크숍의 CSV 14개와 고정 쿼리 5개를 사용합니다. 로컬 다운로드와 분석 명령은 원본 무결성과 쿼리 정의를 검증하며 Fabric 조회를 대신하지 않습니다.

설정은 [통합 README](../README.md)에서 시작합니다. `setup fabric` 단계는 승인된 Fabric 사용자(기본값은 Azure 사용자)로 대상을 고정하고 생성된 항목 ID를 `.env`에 채웁니다. `python3 -m tools.verify_fabric`는 행, 지표, GraphModel을 읽기 전용으로 따로 검사합니다.

<a name="complete-track1-automatically"></a>

## Track 1 전체 자동 실행

저장소 루트에서 `.env`에 설정된 Fabric 데모 사용자와 작업 영역을 사용합니다. 계획을 검토한 뒤 승인된 테넌트를 확인하고 적용하세요.

```bash
python3 -m tools.run_demo login azure
python3 -m tools.run_demo setup fabric
python3 -m tools.run_demo setup fabric --apply
```

Fabric만 다른 계정이면 먼저 [Fabric 전용 로그인](../docs/SETUP.md#separate-fabric-login)을 실행하고, 위의 `login azure` 대신 `login fabric`으로 저장한 Fabric 로그인을 갱신합니다. 적용 확인에는 Fabric 테넌트를 사용합니다. Azure 구독·M365 계정은 바꾸지 않습니다.

명령은 저장소의 Notebook과 버전이 지정된 런타임 모듈을 게시하고, Fabric 주문형 작업 API로 Notebook을 실행해 Q1–Q5와 2세대 Ontology 검증이 끝날 때까지 기다립니다. 이후 Fabric REST API로 Ontology와 연결된 GraphModel을 구성·구체화하고 그래프 유형과 쿼리 두 개를 확인합니다. 선택 사항인 Lakehouse ID가 이름으로 찾은 항목과 다르면 쓰기 전에 중단합니다. Notebook은 원본 CSV 기반 테이블을 보존하고, 형식이 지정된 `_ontology_v4` 지원 테이블을 별도로 만든 뒤 `IQ_Workshop_Track1_Ontology` 전체 정의를 갱신합니다. Ontology는 SQL 분석 엔드포인트가 아니라 OneLake를 통해 Lakehouse Delta 테이블에 직접 바인딩합니다. 표준 Decimal 컬럼은 Ontology 속성의 정밀도와 소수점 자릿수에 맞춰 `decimal(38,6)`으로 저장합니다. Fabric Graph는 Decimal 속성을 지원하지 않아 그래프에서만 `_raw` 문자열 열의 원본 값을 그대로 노출합니다. Ontology의 숫자형 Decimal 속성은 그대로 유지됩니다. 기존 Ontology 정의를 교체하므로 수동으로 추가한 정의를 먼저 백업하세요. 원본 테이블과 기존 `_ontology` 테이블을 덮어쓰거나 삭제하지 않습니다. 변경 없이 계획을 확인하려면 `--apply`를 생략합니다.

Ontology가 이미 구성되어 있고 Notebook을 다시 실행하지 않고 그래프만 구체화하려면 `.env`에 작업 영역, Lakehouse, Ontology ID를 설정합니다. `FABRIC_GRAPH_MODEL_ID`도 설정되어 있으면 연결된 그래프의 ID가 일치할 때만 진행합니다. 계획을 검토한 뒤 적용하세요.

```bash
python3 track1/materialize_graph.py
python3 track1/materialize_graph.py --apply
```

`--apply` 대신 `--verify-only`를 지정하면 새로 고침이나 변경 없이 기존 정의, 쿼리 가능한 그래프 유형, Product 노드 1,200개, Order→Customer 간선 2,003개를 확인합니다. 이는 기본 동작 확인이며 그래프의 모든 행을 검증하지 않습니다. Graph API 결과만으로 Ontology UI 표시 상태를 확인한 것도 아닙니다.

상태 표준화 매핑과 형식 변환은 [standardization.py](standardization.py)에 정의합니다. 기본 설정과 독립 Ontology Notebook 실행법은 [Fabric 환경 설정](FABRIC_SETUP.md) 및 [Ontology 자동 생성](ONTOLOGY_AUTO_CREATE.md)에 있습니다.

로컬 원본 검증만 할 때:

```bash
python3 track1/workshop.py download
python3 track1/workshop.py analyze
```

`analyze`는 로컬 CSV를 읽고 `outputs/workshop-track1.json`에 결과를 씁니다. 이 결과를 Fabric에서 조회한 응답으로 제시하지 않습니다.

<a name="notebook-languages"></a>

## Notebook 언어

| 용도 | 한국어 | English |
| --- | --- | --- |
| CSV 적재, Q1–Q5 및 Ontology | [한국어 Notebook](IQ_Workshop_Track1_KO.ipynb) | [English notebook](IQ_Workshop_Track1_KO.en.ipynb) |
| 별도 Ontology 설정·진단 | [한국어 Notebook](IQ_Workshop_Ontology_AutoCreate.ipynb) | [English notebook](IQ_Workshop_Ontology_AutoCreate.en.ipynb) |

자동 배포는 기존 한국어 Notebook 두 개를 사용합니다. 영어판은 같은 절차를 영어로 읽거나 수동으로 가져올 때 사용합니다.

## Fabric SQL 조회

[`requirements.txt`](../requirements.txt)의 패키지를 설치하고 Lakehouse SQL 엔드포인트를 읽을 수 있는 [별도 Azure 데모 사용자](../docs/SETUP.md#separate-azure-identity-for-tracks-1-3-and-4)로 로그인합니다. 단일 쿼리를 실행하려면 `.env`에 다음 값을 설정합니다.

- `FABRIC_SQL_SERVER`: Lakehouse SQL 분석 엔드포인트 호스트명.
- `FABRIC_SQL_DATABASE`: Lakehouse SQL 데이터베이스 이름.

SQL 엔드포인트에서 고정 쿼리 하나를 실행합니다.

```bash
python3 -m tools.live_demo --track fabric --scenario Q1
```

실행기는 [queries.sql](queries.sql)의 승인된 Q1–Q5 문을 읽어 SQL 사용자와 결과 행을 보고합니다. 전용 Fabric 프로필이 있으면 해당 사용자·캐시를 사용하며, 없으면 기존 Azure CLI 또는 레거시 `ActiveDirectoryDefault` 동작을 유지합니다. 이전 통합 실행은 내부 근거를 결합하기 전에 SQL과 Graph 토큰 사용자가 같은지 확인합니다.

<a name="metric-definitions-and-caveats"></a>

## 지표 정의 및 주의 사항

| 질문 | 지표 | 한계 |
| --- | --- | --- |
| Q1 | 유효한 캠페인 귀속 주문 중 성공 결제 기록이 있는 주문의 비율. 분모에 미확인 결제 포함 | `Success` 또는 `RetrySuccess`가 한 건이라도 있으면 성공으로 셉니다. 최종 상태, 최초 승인, 재시도 성공 또는 방문 전환 지표가 아닙니다. |
| Q2 | 배송 기록이 있는 주문을 지연과 기타로 나누어 반품 주문 및 Complaint 티켓이 있는 주문의 비율을 각각 비교 | `InTransit`은 지연이 아닙니다. 인과관계는 알 수 없습니다. |
| Q3 | 프로모션 유형별 순액/총액 대리 지표와 반복 고객이 한 주문의 비율 | 반복 비율은 주문 기준이지 고유 고객 기준이 아닙니다. 원가 기반 마진이나 프로모션 후 재구매 지표도 아닙니다. |
| Q4 | 주문 항목이 있는 주문을 이력상 품절된 상품 포함 여부로 나누어 취소율 및 주문당 티켓 수 계산 | 스냅샷 시각을 주문 시각과 맞추지 않습니다. |
| Q5 | 채널·등급·반품 사유별 고유 반품 고객 중 반복 고객의 비율 | 전체 주문 이력상 2회 이상이 반복의 기준입니다. 고객이 여러 세그먼트에 나타날 수 있으며 누락된 등급·사유는 그대로 둡니다. |

원본의 데이터 품질 이슈는 드러내어 설명합니다. 누락 또는 고아 레코드를 몰래 수정하거나 상관관계를 원인으로 설명하지 않습니다.
