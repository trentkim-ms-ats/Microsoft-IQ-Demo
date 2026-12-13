# 데모 시연 절차

**한국어** · [English](DEMO.en.md)

네 트랙의 구성·설정·검증은 [루트 README](../README.md)에서 시작합니다. 아래에는 트랙별 검증 명령과 시연 방법을 정리했습니다. 로컬 CSV 계산, 저장된 응답, 테스트 모의 데이터를 데모 결과로 제시하지 않습니다.

## 시연 전 준비

1. [환경 설정](SETUP.md)과 [실행 검증](VALIDATION.md)을 마칩니다.
2. Track 1 원본 CSV 14개가 데모 Lakehouse에 적재되고 SQL 엔드포인트에서 Q1–Q5가 실행되는지 확인합니다.
3. 라이선스가 있는 게시자를 준비하고 Entra 앱을 등록한 뒤 해당 게시자 동의를 승인합니다. 적용 전에 Track 2 프로비저닝·게시 계획을 검토합니다. 설정된 AdilE의 동의·샘플 공유는 [Track 2 위저드](../track2/README.md#3-게시-및-검색-검증)로 준비하며 추가 테스트 계정은 필요 없습니다.
4. 인덱싱 후 `python3 -m tools.verify_m365 --interactive`로 게시와 Q1–Q5 검색을 확인합니다. 접근 제어 기능·차단·보안 트리밍 검증은 데모에 없습니다. Track 4는 네이티브 Work IQ 원천을 별도 구성하고 같은 데모 사용자를 인증합니다.
5. Foundry Web Search와 모델 접근 권한을 설정하고 [Ontology와 Work IQ 전용 지식 베이스](../track4/README.md#configure-the-sources)를 준비합니다. Work IQ를 켜기 전에 Preview 거버넌스, 과금, 작업 실행 가능성을 검토하세요. 공개 검색 질의에는 내부 레코드 값을 넣지 않습니다.

하나의 흐름으로 설명하려면 Q1을 사용하세요. 캠페인 결제 승인 지표를 비교하고 GraphModel 직접 질의와 결과 행을 확인합니다. Work IQ 원본 링크를 연 다음 Track 4의 Ontology 참조, 공개 결제 서비스 정보, 통합 답변을 봅니다. GQL 결과 행은 제한된 관계 예시이지 집계 지표가 아닙니다. Ontology 활동만으로 GQL 실행을 입증할 수 없습니다. 나머지 시나리오의 지표별 주의점은 [Track 1](../track1/README.md#metric-definitions-and-caveats)에 있습니다.

Q1에는 재시도와 미확인 결제가 포함되므로 최초 승인율로 제시하지 않습니다. Q2는 배송 기록이 있는 주문만 포함합니다. Q3의 반복 구매 지표는 주문 기준이며 고유 고객 비율이 아닙니다. 기존 M365 워크숍 문서의 마진 대리 지표가 다르면 SQL 결과로 인용하지 말고 차이를 설명합니다. Q4는 주문과 스냅샷 날짜를 맞추지 않고 이력상 한 번이라도 품절된 상품을 봅니다. Q5는 세그먼트별 고유 고객을 세며 반품 후 구매를 측정하지 않습니다. 저장소를 변경해도 M365에 게시된 Work IQ 콘텐츠는 자동으로 갱신되지 않습니다.

<a name="live-commands"></a>
<a name="verification-commands"></a>

## 검증 명령

```bash
# 전체 실행 후 개별 재검사
python3 -m tools.verify_fabric
python3 -m tools.verify_m365 --interactive
python3 -m tools.run_track4_demo --preflight-only
```

각 호출은 서비스에 새로 요청하며 로컬 기준값으로 대체하지 않습니다. 발표 전 상태, 실제 사용자, 조회한 원본 ID·URL, 인용, 경고 및 한계를 확인하세요.

### Track 3 Web IQ

[별도의 Azure 환경](SETUP.md#track-3-and-track-4-settings)에서 공개 웹 브리핑만 실행합니다.

```bash
python3 -m tools.run_track3_daily_briefing --profile all --check-config
python3 -m tools.run_track3_daily_briefing --profile all \
  --provisioned-config track3/foundry.provisioned.local.json
```

`all`은 워크숍 Q1–Q3(기본 최근 7일, UTC) 및 데모 Q1–Q5를 각각 실행하고 `outputs/track3/`에 별도 보고서를 씁니다. 프로필 하나만 실행하려면 `--profile workshop` 또는 `--profile demo`를 사용합니다. 이 명령은 Fabric과 Work IQ에 접근하지 않습니다.

### Track 4 Foundry IQ

```bash
# 승인 및 구성된 기존 배포에서 실행합니다.
python3 -m tools.run_track4_demo --preflight-only
python3 -m tools.run_track4_demo --scenario Q1
python3 -m tools.run_track4_demo
```

`--preflight-only`는 기존 배포, 두 전용 지식 베이스, Fabric 대상의 메타데이터를 확인합니다. `ready`는 사용자 로그인, 검색, SQL/GQL 실행, Web Search 또는 추론을 증명하지 않습니다. Work IQ Preview 승인 후 시나리오를 실행하면 M365 사용자를 따로 인증하고, 다섯 가지 근거가 모두 검증된 경우에만 답변을 합성합니다. 한 시나리오만 실행하려면 `--scenario Q1`을 사용합니다.

최종 출력은 자유 서술이 아니라 [강화한 응답 계약](../track4/contracts.md)에 따라 검증된 SQL 행과 원천별 원문 발췌를 보여줍니다. 선택한 행의 모든 값과 인용 발췌를 검사하며 임의 계산·인과 결론은 렌더링하지 않습니다. 발췌 자체의 진실성과 질문 관련성은 원본 자료로 검토하세요. 새 계정 준비에는 [전체 설정 실행기](SETUP.md#scripted-new-account-setup)를 사용합니다.

Track 4는 `outputs/track4/<UTC-run-id>/`에 `demo.json`과 `demo.md`를 쓰고 `blocked` 또는 `incomplete`이면 0이 아닌 코드로 종료합니다. 추론은 HTTP 429/503에서 최대 두 번 재시도하며, 한 번에 최대 30초를 기다립니다(프로비저닝 모드의 HTTP 429는 최대 120초). 프로비저닝 모드의 초기 추론 접근 확인은 역할 전파를 위해 일부 권한 오류에서 최대 90초까지 재시도합니다. 다른 구성 오류는 해결한 후 다시 실행합니다. 현재 실행에서 조회하고 검토한 근거만 시연하세요.

### Track 3 실행 후 Track 4 실행

Foundry 리소스와 Fabric ID를 구성한 뒤 저장소 루트에서 `python3 -m tools.run_tracks_3_4`를 실행합니다. 전용 Azure CLI 프로필(기본값 `$HOME/.azure-iq-demo`)에 이미 선택된 계정과 구독을 재사용합니다. 다시 로그인하거나 다른 구독을 선택하지 않습니다. 명시된 계정, 테넌트, 구독이 해당 프로필과 다르면 어느 트랙도 실행하지 않습니다.

Track 3 전용 배포를 사용하면서 Track 4는 환경에 설정된 대상을 유지하려면 `python3 -m tools.run_tracks_3_4 --track3-provisioned-config track3/foundry.provisioned.local.json`을 실행하세요. 이 옵션을 생략하면 두 명령 모두 구성된 Foundry 환경 변수를 사용합니다. 이 실행기는 Track 1·2를 실행하거나 리소스를 프로비저닝하지 않습니다.

두 스크립트를 순서대로 실행합니다. Track 3이 실패해도 Track 4가 자체 검사를 수행하며 두 트랙 중 하나라도 실패하면 0이 아닌 코드로 종료합니다. 과금 설정이나 Fabric 접근 권한은 변경하지 않습니다. Fabric REST가 401 또는 403을 반환하면 Track 4를 다시 실행하기 전에 로그인한 데모 계정으로 지정 작업 영역과 Lakehouse를 열 수 있는지 확인하세요.

## 시연 순서

1. Fabric 지표, 분모 및 데이터 품질 주의 사항을 보여줍니다.
2. 현재 사용자의 권한 범위에서 M365 근거를 찾고 원본 링크를 엽니다.
3. Web IQ의 공개 출처를 별도로 제시하고 무엇을 확인할 수 있는지, 무엇은 확인할 수 없는지 설명합니다.
4. Track 4 답변과 SQL 행, Ontology 활동·참조, 실행된 GQL 및 결과 행, Work IQ 활동·원본 링크, 공개 웹 근거를 함께 보여줍니다. 각 인용이 현재 근거를 참조하는지 확인합니다.
5. 이용할 수 없는 원천의 상태를 명확히 표시합니다. 독립 Track 4는 다섯 종류를 모두 요구합니다. 기존 통합 실행은 Fabric과 Work IQ가 모두 없으면 차단됩니다.

예상하지 못한 사용자, 접근 권한 노출, 지원하지 않는 API나 원천, 설명할 수 없는 응답이 있으면 중단합니다. 환불, 캠페인 변경, 고객 연락 등 업무 작업을 요청하지 않습니다. 조회 전용 프롬프트를 사용해도 Work IQ Preview에서 작업이 가능할 수 있으므로 활성화 전에 거버넌스 승인을 받으세요.

## 시연 후 정리

보존 규칙에 따라 이번 시연을 위해 만든 콘텐츠와 권한만 제거합니다. 테스트 토큰은 폐기하고 사용하지 않는 Foundry/Fabric 리소스는 중지합니다.

`python3 -m tools.demo_environment inventory`로 로컬 상태 기반 정리 점검표를 확인하세요. 이 명령은 소유권을 확인하거나 리소스를 삭제하지 않습니다.
