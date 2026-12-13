# Track 3 · Web IQ

**한국어** · [English](README.en.md)

Track 3은 Microsoft Foundry Responses API의 `web_search`로 공개 웹 근거를 찾습니다. Fabric 행이나 Microsoft Graph 결과를 읽지 않고, 내부 식별자를 보내거나 저장된 답변으로 대체하지 않습니다.

| 프로필 | 시나리오 | 출처 정책 |
| --- | --- | --- |
| `workshop`(기본값) | 원본 Q1 결제 서비스 상태, Q2 미국 기상·교통 공지, Q3 전자제품 안전·보안 | [워크숍 기반 카탈로그](data/source_catalog.json), 정확한 공식 호스트 허용 목록 및 시나리오당 서로 다른 인용 두 개 이상 |
| `demo` | Track 1·4에 대응하는 기존 Q1–Q5 | [공개 안내 질의](data/queries.json), 시나리오당 공개 HTTPS 출처를 하나 이상 인용 |
| `all` | 두 프로필 모두 | 프로필을 각각 실행하고 보고서 두 개를 작성 |

프로필마다 Q3의 의미를 다르게 유지합니다. 워크숍 Q3는 제품 안전·보안이며 통합 데모의 프로모션 지표가 아닙니다. 원본 테스트용 응답과 시뮬레이션 실행기는 데모에 포함하지 않습니다. [출처](../SOURCES.md)를 참고하세요.

## Azure 전용 배포 준비

활성 Azure 구독 및 [별도의 Azure CLI 로그인](../docs/SETUP.md#separate-azure-identity-for-tracks-1-3-and-4)을 사용합니다. `.env`에 `AZURE_OPENAI_SUBSCRIPTION`, `IQ_TRACK3_RESOURCE_GROUP`, `IQ_TRACK3_ACCOUNT`를 설정합니다. 리소스 그룹, Foundry 계정, 모델 배포, 계정 범위 역할을 만드는 권한이 필요합니다. 계획을 검토한 뒤 `--apply`로 실행하고 표시된 테넌트를 확인하세요.

```bash
python3 -m tools.run_demo setup track3-model
python3 -m tools.run_demo setup track3-model --apply
```

`IQ_TRACK3_ACCOUNT`에는 전역에서 고유한 이름을 지정하세요. `--apply`는 지역 카탈로그와 구독 할당량을 확인하고 태그가 있는 그룹, 키 인증을 쓰지 않는 Foundry 계정, `gpt-5.6-sol` 배포(기본 `2026-07-09`, `GlobalStandard`, 용량 400 단위)를 만듭니다. 버전은 고정됩니다. 사용 종료 전에 새 버전을 검토하고 명시적으로 배포하세요. 실행 사용자는 **해당 계정에만** `Cognitive Services OpenAI User` 역할을 받습니다. 공개 HTTPS 엔드포인트는 Entra 인증을 요구하고 로컬 API 키 인증은 꺼져 있습니다. 모델 추론과 Web Search는 사용량에 따라 과금됩니다.

같은 명령과 옵션으로 일치하는 배포의 설정을 재개하거나 재사용합니다. 스크립트는 태그 없는 그룹, 관련 없는 리소스, 일치하지 않는 계정이나 배포를 거부합니다. 용량을 바꾸거나 삭제하거나 새 구독을 만들지 않습니다. 생성된 `track3/foundry.provisioned.local.json`에는 대상 메타데이터만 있으며 Git에서 제외합니다. 다른 트랙의 설정을 그대로 두려면 브리핑에서 이 파일을 명시적으로 선택합니다.

```bash
python3 -m tools.run_track3_daily_briefing \
  --provisioned-config track3/foundry.provisioned.local.json --profile all
```

전용 대상 경로는 응답 출력 크기를 제한합니다. HTTP 429에는 요청당 두 번까지 재시도하며 한 번에 최대 2분 대기합니다. 인용 기준을 바꾸거나 요청 제한 시 다른 배포를 쓰지 않습니다.

## 브리핑 실행

Python 3.10 이상, Responses 및 Web Search를 지원하는 기존 Azure OpenAI 배포, 해당 리소스의 읽기 권한과 `Cognitive Services OpenAI User` 역할이 있는 승인된 Azure 사용자가 필요합니다. [고정된 Azure 인증 컨텍스트](../docs/SETUP.md#separate-azure-identity-for-tracks-1-3-and-4)를 사용하세요. Azure 운영자와 Track 2 게시자는 같은 테넌트·계정일 수 있지만 로그인 캐시는 분리합니다. 별도 테넌트도 지원하며 Work IQ 조회 사용자는 별도의 비관리자로 유지합니다. 조직에서 Web Search, 공개 데이터 처리 및 사용 비용을 허용하는지 확인하고 저장소 루트에서 실행합니다.

구독의 `Enabled` 상태와 배포의 `Succeeded` 상태만으로 추론 접근 권한이 입증되지는 않습니다. Web Search가 없는 일반 Responses 요청도 `401 PermissionDenied`를 반환하면 로그인 사용자 또는 페더레이션 사용자의 해당 Foundry 계정 역할을 확인합니다. Azure `Owner`는 추론 데이터 작업 권한이 없습니다. 승인된 계정에만 `Cognitive Services OpenAI User`를 배정하고 전파 후 다시 실행합니다. 브리핑 실행기는 역할을 할당하거나 자격 증명을 전환하지 않습니다.

```bash
python3 -m tools.run_track3_daily_briefing --profile all --check-config

python3 -m tools.run_track3_daily_briefing --profile all
```

`--provisioned-config`를 지정하지 않으면 `.env`의 Foundry 그룹·계정·구독·배포를 읽습니다. 기존 전용 CLI 로그인을 쓰거나 [별도 로그인 안내](../docs/SETUP.md#separate-azure-identity-for-tracks-1-3-and-4)에 따라 로그인합니다. 스크립트는 선택한 리소스를 읽어 배포 상태를 확인할 뿐 리소스나 Azure 설정을 변경하지 않습니다.

Track 3의 기본 엔드포인트는 `https://<custom-subdomain>.openai.azure.com`입니다. 같은 계정의 Foundry 엔드포인트를 쓰려면 `AZURE_OPENAI_ENDPOINT=https://<custom-subdomain>.services.ai.azure.com`을 명시합니다. CLI 인자 또는 환경 변수 어느 쪽을 사용해도 이 설정을 적용합니다. 실행기는 하위 도메인을 승인된 Azure 리소스와 대조하고 엔드포인트를 자동 전환하지 않습니다. API 키나 Bearer 토큰 재정의 없이 검증된 Azure CLI 계정만 사용합니다. Python TLS 검증이 실패하면 승인된 CA 번들을 지정하고 인증서 검증은 유지합니다.

```bash
python3 -m tools.run_track3_daily_briefing --scenario Q1 --days 14
python3 -m tools.run_track3_daily_briefing --profile demo
```

`--days`는 워크숍 프로필의 공개 조회 기간(UTC, 기본 7일, 범위 1–90일)을 지정합니다. `--scenario`는 단일 프로필일 때만 사용합니다. 이 스크립트는 Track 4를 실행하지 않습니다. [Track 4](../track4/README.md)는 자체 최신 웹 근거를 찾습니다.

[통합 검증기](../README.md#4-verify-and-review-the-evidence)는 기본적으로 Track 3 전용 대상 파일을 사용합니다. Track 4는 자체 환경에 구성된 대상을 유지합니다.

검색이 완료됐지만 워크숍 응답이 인용 기준을 통과하지 못하면 공식 사이트 제한을 명시해 공개 질의를 한 번 새로 실행합니다. 두 요청 모두 도메인과 인용 기준은 같습니다. 두 번째도 실패하면 답변을 보류합니다.

응답 미완료·형식 오류는 `responseDiagnostics`에 응답 ID·상태·미완료 사유·오류 코드·토큰 사용량을 남기며 부분 출력이나 추론 원문은 저장하지 않습니다. 응답 상태가 `failed`이고 코드가 `server_error`/`rate_limit_exceeded`일 때만 같은 요청을 최대 한 번 추가 실행하며, `responseAttempts`에 내역을 보존하고 추가 사용료가 발생할 수 있습니다. `content_filter`·인증 오류·원인 불명·`max_output_tokens`는 이 재시도 대상이 아닙니다. 콘텐츠 필터 오류는 Foundry 관리자가 기록된 응답 ID와 배포의 콘텐츠 정책을 검토해야 하며, 실행기는 필터를 자동으로 변경하지 않습니다. 토큰 한도는 추론과 답변을 모두 포함하고([Microsoft 안내](https://learn.microsoft.com/azure/foundry/openai/how-to/reasoning#how-reasoning-works)), 자동으로 증액하지 않습니다. 기록된 원인을 검토한 뒤 해당 시나리오만 재실행합니다.

```bash
python3 -m tools.run_track3_daily_briefing --profile workshop --scenario Q2 \
  --provisioned-config track3/foundry.provisioned.local.json
```

기대 결과는 단순 HTTP 성공이나 부분 답변이 아니라 `scenarios.Q2 = succeeded`와 허용된 공식 출처 두 개 이상의 인용입니다.

### 콘텐츠 정책과 Q2 차단 검토

**현재 전용 Track 3 배포에는 사용자 요청으로 `Microsoft.Default`가 적용되어 있으며 배포 상태는 `Succeeded`입니다.** 2026-12-04 사용 가능한 정책을 조회하고 먼저 임시 적용해 워크숍 Q2를 실행했습니다. 모델·버전·용량·출력 한도·질의·공식 출처 인용 기준은 유지했습니다. 정책 이름만으로 보호 수준이 같다고 판단하지 말고 해당 계정의 실제 설정을 확인하세요.

| 정책 | 조회된 보호 설정 | Q2 실측 결과 |
| --- | --- | --- |
| `Microsoft.DefaultV2` | 혐오·성적 콘텐츠·폭력·자해의 입력/출력 중간 심각도 이상 차단, 입력 프롬프트 공격 차단, 보호된 텍스트 출력 차단 | 이전 실행에서 `content_filter`로 미완료 |
| `Microsoft.Default` | 같은 네 가지 유해 콘텐츠 차단은 유지하지만 프롬프트 공격·보호된 콘텐츠 필터 항목이 없음 | 적용 상태 `Succeeded` 확인 후 Q2 성공. 유효한 공식 출처 인용 3개, 거부 0개 |
| `Microsoft.MAIDefault` | 네 가지 유해 콘텐츠 및 프롬프트 공격의 차단이 꺼져 있음. 보호된 텍스트 출력 차단은 유지 | 목록 조회만 수행. 핵심 유해 콘텐츠 차단이 꺼져 있어 이번 비교에서 제외 |

성공한 로컬 보고서는 `outputs/track3/20261204T083313067140Z-workshop/briefing.json`이며 `deploymentPolicy=Microsoft.Default`, `status=succeeded`를 기록합니다. 비교 시험 직후에는 `Microsoft.DefaultV2`로 복원했으나, 이후 사용자의 별도 요청에 따라 `Microsoft.Default`로 최종 변경했습니다. 모델·버전·SKU·용량·자동 업그레이드 설정은 유지했습니다. 현재 프로비저닝 코드는 **새 전용 Track 3 배포에도 `raiPolicyName=Microsoft.Default`를 명시**하고 계획에 표시합니다. 기존 배포를 재사용할 때 모델·버전·SKU·용량과 정책을 대조하며, 정책이 다르거나 확인되지 않으면 자동 변경 없이 중단합니다. 관리자가 보호 수준과 대상을 검토한 뒤 기존 배포를 명시적으로 조정해야 합니다. 공유 프로비저너를 사용하는 Track 4 답변 모델과 Search 계획 모델에는 이 정책을 적용하지 않습니다. Q2 한 차례의 성공은 전체 데모 검증 성공을 의미하지 않습니다.

이전 Q2 실패 기록은 `status=incomplete`, `incompleteReason=content_filter`였지만 차단 범주·심각도·해당 문구는 없었습니다. 정책 변경 후 한 차례 성공한 사실만으로 특정 필터가 원인이었다거나 오탐이었다고 단정할 수 없습니다. `Microsoft.Default`의 추가 보호 항목 부재도 검토해야 하며, 네 가지 유해 콘텐츠 차단을 유지한다는 이유만으로 두 정책이 동등한 것은 아닙니다.

관리자는 정책 비교 시 실행 보고서의 응답 ID·시각·질의·실제 적용 정책을 기록하고, 시험 후 원래 배포 구성을 복원해야 합니다. Foundry에서 상세 판정을 확인할 수 없다면 콘텐츠 필터 피드백 또는 Azure 지원에 해당 정보를 제공해 조사합니다. 실행기는 정책·배포를 자동 전환하지 않습니다. 정책 구성과 변경 승인 요건은 [Microsoft 콘텐츠 필터 안내](https://learn.microsoft.com/azure/ai-foundry/openai/how-to/content-filters)를 참고하세요.

## 출력 및 자동화

매 실행은 `outputs/track3/` 하위 새 디렉터리에 `briefing.json`과 `briefing.md`를 저장합니다. 완료된 `web_search_call`과 제목이 있는 유효한 URL 인용이 필요합니다. 참고만 하고 인용하지 않은 사이트는 인정하지 않습니다. 보고서에는 URL, 조회 시각, 범위, 해석의 한계를 남깁니다. 실패한 시나리오는 성공으로 표시하지 않고 답변을 내놓지 않으며 종료 코드는 0이 아닙니다. 다른 시나리오는 계속 실행합니다. 링크 검증만으로 이벤트 날짜, 지역 관련성, 출처 독립성, 내부 지표와의 관계를 입증하지 못하므로 사람의 검토가 필요합니다.

[GitHub Actions 워크플로](../.github/workflows/track3-webiq-briefing.yml)는 같은 명령을 실행해 실패 기록을 포함한 브리핑을 업로드합니다. 승인된 `webiq` GitHub 환경에 `AZURE_TENANT_ID`, `AZURE_CLIENT_ID`, `AZURE_SUBSCRIPTION_ID`, `AZURE_RESOURCE_GROUP`, `AZURE_AI_ACCOUNT_NAME`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_MODEL`, `IQ_M365_TENANT_ID` 변수를 구성합니다. 마지막 값은 인증 검증에 쓰는 Track 2 테넌트 UUID이며 `AZURE_TENANT_ID`와 같아도 됩니다. `repo:OWNER/REPO:environment:webiq`에 Azure OIDC 페더레이션을 구성하고 환경을 보호하며 승인 리소스에만 읽기와 추론 권한을 부여합니다. API 키는 필요 없습니다. 워크플로를 수동 실행하거나 별도로 승인된 스케줄러에서 `id-token: write`로 호출할 수 있습니다. 기본 반복 일정은 없습니다.

최신 결과는 [검증 결과](../docs/VALIDATION.md#acceptance-criteria)를 참고하세요.
