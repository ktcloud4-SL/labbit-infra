# DR 접수 차단·Worker 제어 — 확정 구현 방향과 세부 계약 초안

2026-11-19 / LBT-59·LBT-60 / **DIRECTION CONFIRMED · INTERFACE DRAFT · NOT IMPLEMENTED**

서빈 Infra/Data Owner가 확정한 구현 방향과 향후 연결할 입력·출력 및 실패 기대사항이다.
함수명·필드·HTTP 코드 등 세부 인터페이스는 초안이며, 방향 확정을 구현 완료로 해석하지 않는다.
실행 함수, HTTP endpoint, 승인 시스템, Worker pause, 배포 설정을 구현하지 않는다.
이 문서와 합성 JSON은 현재 실행기에 입력하는 Plan이나 운영 승인 자료가 아니다.
현재 `execution_gate=HOLD`, `recovery_authorized=false`, `cloud_verified=false`,
기존 ReplicaLag 정책 FAIL과 네 가지 NOT_VERIFIED를 유지한다.

## 0. 결정권 위임과 확정 사항

### 결정 근거와 범위

- **2026-11-19 사용자 보고:** 서빈님이 이 작업 대화에서 “광근님은 모든 결정은 내가 내려도 된다고 했음”이라고 전달했다.
  이는 서빈님의 위임 확인을 근거로 기록하며, PM 원문을 직접 조회한 기록이나 별도 메시지 링크로 표현하지 않는다.
  원문 링크·정확한 발언 시각은 이 대화에서 제공되지 않았고 임의로 만들지 않는다.
- **사용자 확정·게시 지시:** 이 방향을 결정사항으로 전달할 문구를 요청한 뒤, 결정권 위임과 확정 구현 방향을
  문서에 반영하고 기존 Draft PR57에 게시하도록 지시했다. 이번 변경·게시의 직접 근거는 이 사용자 지시다.
- 서빈 Owner가 기술 방향·구현 범위·우선순위를 결정한다. 담당자 회신은 기존 branch/PR/미푸시 변경과의
  중복·충돌 및 연계 세부사항 확인용이며, 광근님의 추가 방향 승인을 기다리는 선행조건으로 두지 않는다.
- **이번 실행 범위는 문서·합성 예제·검토·Draft PR 갱신이다.** 사용자의 “실제 환경은 건드리지 말고”를 따른다.
  권한 위임을 근거로 AWS/DB/Argo/Worker/Slack 호출을 추가하지 않는다.

### 확정 구현 방향

| 결정 | 확정 내용 | 아직 구현되지 않은 경계 |
| --- | --- | --- |
| D01 신규 접수 차단 | 대기·전환 중 Provision/Reset/Cleanup 신규 접수 차단, 이미 접수된 작업은 정산 대상으로 보존 | HTTP/서비스 내부 경로의 실제 차단·원자성·응답 계약 |
| D02 Worker 제어 | 현재 API와 같은 프로세스의 Router 구조를 유지하며 신규 claim/dispatch 중단, 정산 전용, 활성 모드를 구분 | barrier·전체 instance 전파·진행 중 작업/lease 처리 |
| D03 안전한 활성 순서 | 서울 Writer 격리 → 오사카 DB 승격·Single Writer 확인 → 기존 작업 정산 → Worker 활성화 → 기능·라우팅 검증 → 신규 접수 재개 | 실제 fencing·승격·조회·정산·기능 검증 Adapter |
| D04 Failback·재보호 | 서울 복귀에도 새 승인·반대 리전 격리·정산·단일 Writer 검증을 적용하고 오사카 재보호까지 포함 | 역복제와 Writer=NONE 구간의 DB 기록 주체·시점 |
| D05 실패 처리 | 명령 성공과 실제 검증 분리, timeout/응답 유실은 UNKNOWN/HOLD 보존, 자동 mutation 재전송·자동 쓰기 재개 금지 | 실제 영속 저널·상태 재조회·동시성 제어 |
| D06 구현 순서 | 입출력 계약·오프라인 회귀 → GitOps 대기/활성 프로필 → 실제 복구 실행기 연계 | 배포 규모·세부 인터페이스·운영 입력은 후속 설계 |

결정 상태는 `IMPLEMENTATION_DIRECTION_CONFIRMED_BY_INFRA_OWNER`다. 아래 합성 예제의 `proposal_only=true`는
운영 입력·구현된 API가 아니라는 표시로 유지하며, 방향 확정 여부를 취소하는 값이 아니다.
기술 방향 확정은 실제 상태 검증이나 기존 Gate의 FAIL/NOT_VERIFIED 해소를 대신하지 않는다.

## 1. 근거와 현재 경계

| 근거 | 확인한 내용 / 설계 영향 |
| --- | --- |
| [LBT-59 #11242](https://samsunglions.atlassian.net/browse/LBT-59?focusedCommentId=11242) | B안 개발 방향 승인. 신규 접수 차단·Worker 제어는 미구현. 실제 실행 GO와 구분 |
| [현재 Gate 인수표](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/63275012) | 제한 인수와 실제 DR Gate를 분리하고 기존 FAIL·4NV·HOLD 보존. 이번 위임·방향 확정은 §0 사용자 보고·지시로 별도 기록 |
| App main `2bccdbb9264749251f65e710d9acd2ebf3bc7d8c`, [HTTP 핸들러](https://github.com/ktcloud4-SL/labbit-app/blob/2bccdbb9264749251f65e710d9acd2ebf3bc7d8c/internal/server/httpapi/labexecution.go#L75-L145) | Provision/Reset/Cleanup 접수는 Worker 활성화와 별개. 차단 전 정상 권한·멱등성 계약도 유지 필요 |
| 같은 App의 [runtime 계약](https://github.com/ktcloud4-SL/labbit-app/blob/2bccdbb9264749251f65e710d9acd2ebf3bc7d8c/runtime/contract.yaml#L299-L320) | Worker는 같은 프로세스 API의 Connector Router 사용. Worker 전용 독립 Pod를 전제하지 않음 |
| 같은 App의 [Executor](https://github.com/ktcloud4-SL/labbit-app/blob/2bccdbb9264749251f65e710d9acd2ebf3bc7d8c/internal/server/provision/executor.go#L125-L162), app.go:290-328 | 실행 루프의 Ready는 DB 연결·스키마 확인에 연결됨. DR 실행 권한·Single Writer 확인을 대체하지 않음 |
| 같은 App의 internal/server/provision/reconciliation.go 및 internal/postgres/reconciliation.go | 기존 lease·generation·정확한 자원 식별과 불명 상태 HOLD 재사용. DR 전용 제어·복제 누락 작업 복원을 이미 제공한다고 해석하지 않음 |
| GitOps main `abef663ef41b12265b107b05cf61896f5b72c4fa` | 오사카 Backend/Web replica 0, Backend api,realtime. 기동하면서 작업만 대기시키는 프로필은 별도 필요 |
| Infra main `2f34902b2c805bd39429ff0e49fd8f725a4f83f5` / PR57 HEAD `77c4a55218b6d487ab5ed034a7248c54056eb5fb` | main은 사전점검, PR57은 22단계 합성 모형. 아래 이름·필드를 구현된 제어로 등록하지 않음 |

검토 중 확인된 설계 공백: (1) 접수 차단 없음, (2) DR용 claim/dispatch 제어 없음,
(3) 기존 Reconciliation과 실제 전환 제어의 연결 없음. 운영 장애 재현 결과는 아니다.
HTTP OpenAPI·runtime·Connector 계약의 변경은 해당 저장소 담당자 검토 후 별도로 한다.

## 2. 확정 방향에 따른 내부 함수 경계 초안

아래는 역할을 설명하는 가칭이다. HTTP 경로·Go 시그니처·전송 방식·실제 인증은 미정이다.

| 함수 | 주요 입력 | 확인할 출력 |
| --- | --- | --- |
| `observe_controls(context, target)` | RUN·Plan·Target·조회 요청 ID | 적용 revision, 접수 상태, Worker claim/dispatch 상태, 조회한 instance 목록과 전체 범위 확인, 진행 중·UNKNOWN 작업 수, 관측 시각·Evidence |
| `set_admission(context, target, desired)` | `BLOCK_NEW` 또는 `OPEN`, 세 operation 전체 범위, expected revision, 승인·선행조건 참조 | 명령 처리 상태와 **별도** 실제 적용/거절 동작 검증 결과 |
| `set_worker_control(context, target, desired)` | `PAUSE_NEW` / `RECONCILE_ONLY` / `ACTIVE`, expected revision, 승인·선행조건 참조 | 신규 mutation claim·dispatch 허용 여부, reconciliation 허용 여부, 이미 수락한 작업 상태, 실제 관측 결과 |

`observe_controls` 자체는 DB/Provider 변경이나 claim을 하지 않는다. 조회 권한도 인증한다.
제어 함수는 향후 실제 변경 함수이므로 승인·감사·전역 실행 소유권 검증이 필요하다.
현재 초안에서는 호출하지 않는다.

## 3. 공통 요청

| 필드 | 의미 / 검증 요구 |
| --- | --- |
| `schema`, `proposal_only` | 제안 버전과 실행 불가 표시. 운영 함수가 이 합성 예제를 받아 실행하면 안 됨 |
| `request_id`, `command_id` | 조회/명령 식별. 같은 command_id의 다른 payload는 충돌로 거부 |
| `trial_id`, `run_id`, `phase` | 시험·단계별 RUN 연결. Failover/Failback 승인 범위 구분 |
| `plan_sha256`, `target` | 고정 Plan 바이트와 account/region/cluster/namespace/workload/DB. 실제 인증·배포 대상과 대조 |
| `expected_control_revision` | 낙관적 동시성 검사. 일치하지 않으면 변경하지 않음. 원자적 저장·모든 instance 반영 방식은 Backend 설계 대상 |
| `fencing_epoch` | 전환 실행 세대 참조 제안. 숫자 전달만으로 fencing 효력을 인정하지 않음. 실제 검증·저장·구 epoch 차단 구현 필요 |
| `approval_ref`, `precondition_refs` | 승인·상태 근거 참조. 승인자의 실제 신원/권한·작업창·RUN/Plan/Target/단계 binding을 서버가 별도 검증. 참조 문자열이나 approved=true를 신뢰하지 않음 |
| `requested_at`, `valid_until` | UTC 작업 요청 유효기간. 시간 경계·시계 허용 오차·관측 TTL은 별도 합의. 복제 180초/공통 300초 정책을 제어 승인 TTL로 재사용하지 않음 |
| `desired`, `operations` | 함수별 정확한 목표. 세 operation 중 일부 누락, 알 수 없는 값, 범위 확대는 거부 |

인증 토큰·Webhook·DB DSN·SQL 본문·사용자 데이터는 샘플과 공개 Evidence에 저장하지 않는다.
실제 인증정보는 향후 별도 보호된 호출 계층에서 전달한다.
JSON의 `common_request` → `requests[function]` → 각 `request_overrides` 순서로 객체를 재귀 병합하고 배열은 교체한다.
각 사례의 `expected`에는 `common_expected`와 `common_safety`를 함께 적용한다.
예제 출력은 검토할 핵심 필드의 부분 기대값이다. 실제 반환 전체에 필요한 Target·RUN·관측 시각·원본 Evidence를
이 합성 조건문에서 만들어 채우면 안 된다. 해당 값은 향후 독립 관측 결과에서 생성해야 한다.
예제의 120초 요청 창은 합성 값이며 운영 승인 TTL 제안이나 확정 정책이 아니다.

## 4. 접수·Worker 상태의 의미

### 접수

- `BLOCK_NEW`: Provision/Reset/Cleanup 신규 요청은 명시적으로 거절하고 새 Operation/Item을 만들지 않는다.
  handler만이 아니라 service/internal 호출 우회와 경쟁 중 요청의 차단 기준 시점을 정한다.
  이미 커밋된 작업은 삭제하지 않고 정산 대상으로 남긴다. 기존 멱등 키 replay 응답 정책과 HTTP Status/Problem code는 미정이다.
- `OPEN`: 해당 리전이 유일한 서비스 Writer이고, 상대 Writer 격리·작업 정산·Worker 준비·기능/라우팅 검증이
  동일 실행 세대의 신선한 증거로 확인된 뒤 별도 승인으로 허용한다. API만 먼저 열지 않는다.
- 이 세 API 차단은 인증 세션·Terminal/Live·File/Preview·migration·Job 등 **전체 쓰기 차단의 증거가 아니다**.

### Worker

| 목표 | 신규 mutation claim | 신규 mutation dispatch | Reconciliation | 이미 수락·전송한 작업 |
| --- | --- | --- | --- | --- |
| `PAUSE_NEW` | 차단 | 차단 | 기본 차단; 별도 모드로 전환 | 자동 취소/삭제하지 않음. 진행 상태·lease 갱신·결과 수집은 소유 DB가 허용하는 동안 추적 |
| `RECONCILE_ONLY` | 차단 | 차단 | 승인된 원본과 정확한 ID·generation으로 조회 | UNKNOWN 보존; 신규 Create/Delete/Reset을 보내지 않음 |
| `ACTIVE` | 허용 | 허용 | 기존 안전 계약 적용 | 기존 작업 정산·단일 Writer 확인 후 처리 |

PAUSE 전 claim했지만 아직 전송하지 않은 작업도 dispatch 차단 대상이다. barrier와 dispatch의 경쟁,
명령 전파 중인 다른 Pod, 새로 시작한 instance, 구 epoch 명령을 검증해야 한다.
전역 revision/epoch 통제를 실제로 구현하기 전에는 전역 차단 PASS를 반환할 수 없다.
pause 실패·재시작·제어 상태 조회 불가는 신규 mutation을 허용하는 기본값으로 복귀시키지 않도록 구현한다.
실패한 pause 요청이 실제로 차단을 적용했다고 주장하지 않는다.

`RECONCILE_ONLY`의 **Provider 조회**는 읽기 전용이나 DB lease·관측 결과 저장은 쓰기일 수 있다.
복제본 DB에서 그대로 실행하지 않는다. 승인된 Writer·기존 쓰기 주체 통제·정확한 계보 확인이 선행된다.
DB 기록이 복제되지 않은 작업은 기존 Reconciliation만으로 완전 복원된다고 판단하지 않는다.
Provider가 이미 수락한 작업은 계속될 수 있으므로 pause PASS와 Provider 정산 완료를 분리한다.

## 5. 공통 결과와 검증

| 필드 | 기대 의미 |
| --- | --- |
| `command_status` | `NOT_ATTEMPTED` / `REJECTED` / `SUCCEEDED` / `UNKNOWN`. 명령 응답과 실제 상태 검증을 분리 |
| `verification.result` | `PASS` / `FAIL` / `NOT_VERIFIED`. 확인한 조건 불충족은 FAIL, 조회 불가·부분 범위·증거 누락/만료는 NOT_VERIFIED |
| `reason_code` | 비민감 코드. 원본 오류/Secret을 공개하지 않고 제한된 진단 Evidence 참조 제공 |
| `observed` | actual revision/epoch/적용 instance·접수·claim·dispatch 상태. 관측 불가 값은 null/UNKNOWN; 0건으로 치환하지 않음 |
| `inflight` | accepted/running/unknown 수와 조회 범위. 작업 내용·개인 정보는 제외. 0건도 전체 조회·시각·대상 증명 필요 |
| `observed_at`, `evidence` | UTC 관측 시각, 대상·RUN·원본 참조·SHA256. 원격 저장 시 해당 VersionId도 연결 |
| `next_step_allowed` | 이 초안의 모든 예제는 false. 향후 제어 PASS는 해당 조건만의 PASS이며 전체 DR 진행 승인은 별도 |
| `retry_policy` | 예제는 `NO_AUTOMATIC_MUTATION_RETRY`. 명령 결과 불명이면 상태 조회·수동 판정 후 별도 명령 결정 |
| 안전 필드 | HOLD/false/false 및 네 가지 NOT_VERIFIED 보존. 기존 ReplicaLag FAIL도 새 제어 PASS로 지우지 않음 |

명령만 성공하거나 한 Pod에만 적용됐으면 검증 PASS가 아니다. 이미 확인된 FAIL은 조회 실패/TTL 만료로 지우지 않고
기존 실패 이력과 현재 신선도 문제를 함께 보존한다. 제어 기능이 없는 배포는 NOT_VERIFIED/HOLD다.
중복 명령은 확인된 기존 결과만 재생하며 관측 시각을 갱신하지 않는다. 다음 단계에는 새 조회가 필요하다.
UNKNOWN 명령은 중복 재수신해도 mutation을 반복하지 않는다. 다른 RUN의 결과 재사용·재시작 후 기본 OPEN은 금지 방향이다.

## 6. 실패 시 기대 결과 / 향후 회귀 시험

아래는 **테스트 사양**이며 Backend 함수 테스트를 실행한 결과가 아니다.

| ID | 조건 | 기대 결과 / 부작용 경계 |
| --- | --- | --- |
| C01 | 세 API 차단·전체 instance 검증 | SUCCEEDED/PASS. 신규 Operation·Item·Provider mutation 0. 기존 작업 보존 |
| C02 | Worker pause, 이미 수락한 Provider 작업 존재 | claim/dispatch 차단 조건만 PASS. accepted/UNKNOWN 보존, 전체 HOLD |
| C03 | 단일 Writer·계보 확인 후 정산 모드 | mutation claim/dispatch 0, Provider 조회와 승인된 DB 결과 기록만 허용 |
| C04 | 선행조건 확인 후 Worker ACTIVE | Worker 제어만 PASS. API 접수는 BLOCK_NEW 유지 |
| C05 | 기능·라우팅·Worker·Writer 재확인 후 접수 OPEN | 접수 제어만 PASS. 전체 DR 승인으로 승격하지 않음 |
| C06 | Target 불일치 | REJECTED/FAIL, mutation 0 |
| C07 | 승인 조회 실패 | NOT_ATTEMPTED/NOT_VERIFIED, mutation 0 |
| C08 | 다른 단계 승인 또는 만료 승인 | REJECTED/FAIL, mutation 0 |
| C09 | revision 충돌 | REJECTED/FAIL, mutation 0; 과거 revision으로 덮지 않음 |
| C10 | 명령 전송 후 timeout/응답 유실 | UNKNOWN/NOT_VERIFIED, 효과 불명 보존; 자동 재전송 0 |
| C11 | 명령 성공 응답만 있고 실제 관측 없음 | SUCCEEDED/NOT_VERIFIED, HOLD |
| C12 | 일부 instance에서만 차단 확인 | SUCCEEDED/NOT_VERIFIED, 전체 차단으로 판정하지 않음 |
| C13 | 차단 후 신규 dispatch가 실제 관측됨 | SUCCEEDED/FAIL; Provider 정산 필요, 자동 개방·재전송 금지 |
| C14 | 같은 command_id·같은 입력·확정 결과 | mutation 0, 기존 결과 재생; 기존 시각 보존·후속 새 조회 필요 |
| C15 | 같은 command_id·다른 입력 | REJECTED/FAIL, mutation 0 |
| C16 | 이미 UNKNOWN인 명령 재수신 | UNKNOWN/NOT_VERIFIED 유지, 자동 mutation 0 |
| C17 | 상대 Writer 격리 증거 없음 | 활성화/개방 NOT_ATTEMPTED/NOT_VERIFIED, mutation 0 |
| C18 | 승격 전 복제본에 정산 모드 요청 | REJECTED/FAIL, claim·DB 결과 기록·Provider mutation 0 |
| C19 | 현재 관측 만료·미래 시각·해시 불일치 | NOT_VERIFIED/HOLD; 기존 FAIL 별도 보존 |
| C20 | Worker 제어 기능 미지원/Workload 미존재 | NOT_ATTEMPTED/NOT_VERIFIED; Pod 0을 차단 실증으로 대체하지 않음 |

추가 동시성·수명주기 시험: 차단 중 유입 요청/기존 idempotency replay, PAUSE와 claim/dispatch 경쟁,
다중 Pod·revision 충돌·구 epoch·재시작, 제어 상태 저장 유실, lease 갱신과 DB fencing 순서,
취소 후 이미 진행한 Provider 작업 보존, Failback 별도 승인, 증거 불일치·권한 부족·부분 조회.
인증/조회/기존 Terminal·Live 회귀와 이 기능 외 쓰기 경로의 fencing은 별도 시험한다.

## 7. 22단계 모형과 연결할 위치

| 모형 단계 | 향후 연결 / 아직 구현하지 않는 부분 |
| --- | --- |
| PRECHECK | 오사카 차단 상태 신선한 조회. 준비 프로필에 앱이 없다면 실제 Worker pause 검증과 구분 |
| FENCING / FAILBACK_FENCING | 해당 source 리전 BLOCK_NEW → PAUSE_NEW → 기존 작업 파악. DB/Provider fencing은 별도 단계 조건 |
| WORK_RECONCILIATION | 승격된 승인 Writer에서 RECONCILE_ONLY. 기존 모형의 PAUSED는 mutation 차단 의미; 별도 runtime 구현이 필요 |
| WORKER_ACTIVATION / SEOUL_WORKER_ACTIVATION | ACTIVE 전환, API는 차단 유지 |
| FUNCTIONAL_VERIFICATION / SEOUL_FUNCTIONAL_VERIFICATION | 통제된 합성 업무를 어떤 안전한 시험 경로로 실행할지 미정. 임의 API 우회·헤더를 만들지 않음 |
| MUTATION_REOPEN / SEOUL_MUTATION_REOPEN | 같은 세대의 Writer·정산·Worker·서비스·라우팅 확인 후 OPEN |
| REPROTECTION | 오사카 BLOCK_NEW·PAUSE_NEW, 서울 Writer 및 오사카 복제 재구성 검증은 별도 |

이번 변경은 모형의 단계·boolean·기존 Plan·Finalize 형식을 수정하지 않는다.
특히 `FAILBACK_RECONCILIATION` 모형은 서비스 Writer가 NONE인 구간을 포함한다.
이를 기존 DB 쓰기형 Reconciliation에 곧바로 연결하지 않는다. Provider 조회 결과의 별도 Evidence 보관과
DB 기록을 허용할 주체·시점·최종 복제 경계를 정해야 하며, 미확정이면 HOLD한다.

## 8. 후속 설계와 기존 변경 확인 항목

1. main 외 작업 branch/PR·미푸시 변경 존재 여부를 확인해 재사용·충돌 회피. 작업 분담과 전송 방식·함수명/형식 정리.
2. 제어 상태의 저장소·원자성·전파 완료 판정·재시작 기본값·epoch 검증 위치.
3. 신규 접수의 차단 기준 시점, HTTP/Problem code, idempotency replay와 내부 호출 차단 정책.
4. Worker pause의 진행 중 작업·lease·dispatch 경계 및 reconciliation-only 구현 가능성.
5. 최소 Backend/Web 규모와 API+Worker 조합, standby/active GitOps 프로필·고정 Revision.
6. 실제 승인 신원·권한·작업창·신선도 정책과 통제된 기능 시험 경로.

§0의 구현 방향은 확정했고, 위 항목은 그 방향을 구현하기 위한 세부 설계다. 담당자 추가 방향 승인을 기다릴 필요는 없다.
HTTP/runtime/Connector의 owning SSOT에 영향을 주는 세부 계약은 실제 구현 PR에서 함께 정합화하고 담당자에게 공유한다.
이번 요청은 문서·예제 게시까지이므로 실제 Adapter 구현·운영 입력·실환경 실행은 추가하지 않는다.
합성 예제: [backend-control-proposal.examples.json](../inputs/backend-control-proposal.examples.json).
