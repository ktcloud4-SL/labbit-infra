# 반자동 복구 · 승인·중단·재개 모의 실행기

2026-11-19 증분, LBT-60. **합성 데이터 전용 오프라인 상태기계**와 로컬 Finalize 인계 검사기다. 실제 AWS 작업·조회·Slack 전송은 없다.
기존 사전점검의 네 가지 NOT_VERIFIED·execution_gate=HOLD·recovery_authorized=false를 변경하지 않는다.
이 코드는 기존 Finalize를 호출/해제하거나 실제 승인 callback을 연결하지 않는다.

## 전체 복구 모형 v2 — Worker 포함 Failover / Failback

`dr-recovery-full-simulation.plan.json`은 고정 22단계 제안 모형이다. 기존 v1 5단계 Plan·저널은
단계 수·결과 형식을 유지하며, 자동 변환하거나 과거 Evidence를 덮어쓰지 않는다.
v2의 `fixtures`는 명령/결과, `recheck_fixtures`는 각 작업 직전 조건 관측을 고정하는 **합성 입력**이다.
실제 AWS 응답, 코드 실행 문자열, 자격증명, 승인 토큰은 입력할 수 없다.

| 순서 | 모의 단계 | 통과해야 하는 안전 조건과 모의 변화 |
| --- | --- | --- |
| 1 | PRECHECK | 합성 Target·Plan·Evidence 및 오사카 admission/claim/dispatch 차단 |
| 2 | FENCING | 서울 API·Worker·Job·Connector/provider 쓰기와 재시작 차단, 기수락/UNKNOWN 보류 |
| 3 | DB_PROMOTION | 서울 Writer 배제·승인된 계보/손실 정책 재확인 후 오사카만 Writer |
| 4 | APPLICATION_RECOVERY | 고정 Revision·필수 설정·앱 준비, 업무 접수/Worker는 계속 차단 |
| 5 | WORK_RECONCILIATION | DB·Connector·provider 상태 대조, 기수락/UNKNOWN 정산·중복 방지 |
| 6 | WORKER_ACTIVATION | 동일 epoch·단일 Writer·정산 확인 후 Worker claim/dispatch, 신규 API 접수는 차단 |
| 7 | FUNCTIONAL_VERIFICATION | 통제된 합성 작업 완료·API/인증/Terminal/Live/Connector 검증 |
| 8 | TRAFFIC_SWITCH | 건강점검 재확인 후 오사카 라우팅·클라이언트 재연결 |
| 9 | MUTATION_REOPEN | Writer·작업 정산·Worker·라우팅 재확인 후 신규 작업 접수 재개 |
| 10 | OSAKA_SERVICE_VERIFICATION | Provision/Reset/Cleanup 완료·Client ACK·데이터 확인 |
| 11 | FAILBACK_PRECHECK | 별도 단계 승인, 서울 복귀 후보 DB 재구성·Writer 차단 유지 |
| 12 | REVERSE_REPLICATION | 오사카→서울 복제 계보·catch-up 확인 |
| 13 | FAILBACK_FENCING | 오사카 API/Worker/Job/Connector/provider 쓰기·재시작 차단 |
| 14 | FAILBACK_RECONCILIATION | 기수락/UNKNOWN 정산·최종 delta 및 ACK 정합성 확인 |
| 15 | SEOUL_DB_ACTIVATION | 오사카 Writer 배제·최종 동기화 후 서울만 Writer |
| 16 | SEOUL_APPLICATION_RECOVERY | 서울 앱 준비, 신규 접수·Worker 차단 유지 |
| 17 | SEOUL_WORKER_ACTIVATION | 단일 Writer·정산·epoch 확인 후 서울 Worker 활성화 |
| 18 | SEOUL_FUNCTIONAL_VERIFICATION | 통제된 합성 작업과 API/Terminal/Live/Connector 확인 |
| 19 | FAILBACK_TRAFFIC_SWITCH | 서울 건강점검·라우팅·재연결 확인 |
| 20 | SEOUL_MUTATION_REOPEN | 서울 신규 작업 접수 재개, 오사카 쓰기 차단 유지 |
| 21 | REPROTECTION | 오사카를 서울의 복제본으로 재구성, 앱 준비·Worker 대기 상태 확인 |
| 22 | FINAL_VERIFICATION | 서울 업무 완료·오사카 재보호·최종 Evidence 연결 |

모든 단계는 새 합성 승인이 필요하다. Failback은 앞선 Failover 승인으로 진행할 수 없다.
승인 후 `advance`는 해당 generation/Plan/Target/시각/현재 모의 상태의 **새 RECHECK**를 기록하고,
통과한 경우에만 INTENT → 모의 실행 → RESULT로 진행한다. 중단·만료 후 재개도 새 승인과 새 점검이 필요하다.
옛 PASS를 재사용하거나 알려진 실패를 새 승인으로 우회하지 않는다.

FAIL·NOT_VERIFIED·COMMAND_ONLY는 HOLD, UNKNOWN·TIMEOUT 및 INTENT 이후 결과 저장 유실은
UNKNOWN/HOLD로 유지한다. 다음 단계·자동 재시도·자동 Failback·자동 쓰기 재개는 없다.
STOP은 단계 경계 중단이고 CANCEL은 실행 기록 종료다. 이미 수행한 단계의 rollback이나
불명확한 외부 결과 해소를 뜻하지 않는다. 불명 결과는 수동 조정과 새 계획이 필요하며, 이 모형은 실제 조정을 구현하지 않는다.

`simulated_world`는 마지막으로 저장된 합성 상태다. 실제 서비스/DB 상태가 아니다.
결과가 불명인 INTENT는 `unresolved_intent`와 `manual_reconciliation_required=true`로 남고,
CANCEL 후에도 `simulated_world_certainty=UNKNOWN_AFTER_INTENT`를 유지한다.
모든 과정을 통과해도 `SIMULATION_COMPLETE`와 실제 `execution_gate=HOLD`를 함께 반환한다.
공식 RTO/RPO·Worker pause 계약·Backend admission 차단·전역 fencing·실제 승인 신원/adapter는 미구현이다.
현재 2C ReplicaLag 정책 FAIL을 입력받거나 재판정하지 않는다.

이 순서는 Worker 포함 B안을 모델링했다. 최신 [LBT-59 #11242](https://samsunglions.atlassian.net/browse/LBT-59?focusedCommentId=11242)에서
**PM의 B안 개발 진행 승인은 확인됐지만 Worker 대기·신규 작업 접수 차단 기능은 아직 없다.**
서빈 Owner의 결정권 위임 확인과 확정 구현 방향은 아래 계약 문서 §0에 기록했다.
Backend·GitOps 세부 구현 계약과 비용·작업창·실제 실행 범위는 구체화가 필요하다.
실제 Warm Standby가 구현됐다는 근거가 아니다. controlled probe와 epoch 차단의 실제 계약도 담당자 협의가 필요하다.

접수 차단·Worker 제어의 [확정 구현 방향과 입출력·실패 처리 초안](aws-dr-backend-controls-proposal.md)을 별도로 정리했다.
기술 방향의 추가 승인을 기다리는 상태가 아니다. 함수·필드·HTTP 세부 계약은 초안이며,
합성 JSON을 실제 Adapter로 구현하거나 이 모형에 연결한 것은 아니다.

## 로컬 Finalize 인계 검토 — 실제 복구 연결 전

`scripts/dr_recovery_readiness.py`는 고정 SHA256의 로컬 Plan·Manifest·Finalize 원본을 읽어
RUN/Target/Plan/Phase 참조를 비교하고 기존 FAIL·네 가지 NOT_VERIFIED를 보존한다.
항상 `readiness_status=BLOCKED`, `execution_gate=HOLD`, `recovery_authorized=false`다.
SQLite RUN 생성·승인·진행, AWS 조회, S3 원본 다운로드, Slack 전송은 수행하지 않는다.
Backend admission/Worker pause, 전역 fencing·정산, 실제 승인 신원·복구 adapter·실행 작업창을 미충족 의존성으로 표시한다.

```powershell
$reviewPlan = 'runbooks/inputs/dr-recovery-readiness/plan.json'
$reviewHash = (Get-FileHash -LiteralPath $reviewPlan -Algorithm SHA256).Hash.ToLowerInvariant()
python -S scripts/dr_recovery_readiness.py --plan $reviewPlan --plan-sha256 $reviewHash --manifest runbooks/inputs/dr-recovery-readiness/manifest.json --finalize runbooks/inputs/dr-recovery-readiness/finalize.json --output .local/recovery-readiness.json
```

위 예제는 합성 입력이며 출력은 덮어쓰지 않는다. 종료 코드 0은 **차단 보고서 작성 성공**을 뜻한다.
TTL은 Finalize에 기록된 관측 시각만 비교한다(복제180초/공통최대300초, 경계 포함).
CloudWatch 원본 Timestamp/Period/SampleCount, 서명·실제 신원·provider provenance를 재검증하지 않는다.
만료된 FAIL도 그대로 보존하며 새 PASS나 DR GO로 전환하지 않는다. 과거 AWS 원본을 이용한 로컬 호환 확인은
새 AWS 실측과 구분하고, 기존 11/18 봉인 Evidence의 당시 결정·해시·결과는 수정하지 않는다.

희철님께는 이번 오프라인 결과와 미구현 의존성을 공유하면 된다. 실제 구현 연결 전에는 Backend·GitOps와
pause/admission·대기/활성 프로필·성공/중단 계약을 정하고, 실제 작업 전에는 별도 실행 승인을 받아야 한다.

```powershell
python -S -m unittest discover -s scripts/tests -p 'test_dr_recovery*.py' -v
New-Item -ItemType Directory -Path .local -Force | Out-Null
python -S scripts/dr_recovery_rehearsal.py --scope full --output .local/recovery-full-demo.json
```

전체 리허설은 정상 왕복·Failback 직전 중단/재개·Failback 반려·승격 실패·Worker 명령만 성공·
트래픽 전환 timeout·복귀 응답 유실·재보호 미검증·재개 후 점검 실패의 9개다.
각 명령의 revision·저널 head와 마지막 보고서를 보관하며, 출력 파일은 덮어쓰지 않는다.
CLI는 아래 기존 사용법에서 Plan을 `runbooks/inputs/dr-recovery-full-simulation.plan.json`,
simulation-id를 `sim-full-recovery-demo`로 바꾸면 된다.

## 범위와 연결 위치

`scripts/dr_recovery_simulator.py`는 승인 → 모의 작업 → 별도 모의 관측 검증 → 다음 승인 흐름을 SQLite에 기록한다.
`scripts/dr_recovery_rehearsal.py`는 7개 고정 합성 시나리오를 재현하는 드라이버이며 **승인을 직접 생성하는 시험 코드**다.
실제 사용자의 인증·권한·승인을 구현한 것이 아니다. Lambda·Step Functions·SSM·Argo·DB·DNS API adapter는 추가하지 않았다.
import만으로 파일/클라이언트/통신을 생성하지 않는다. SDK·HTTP·shell command·callback module 입력을 받지 않는다.
PR #56의 Collector/Archive Writer와도 독립적인 `main` 기반 브랜치다.

아래는 호환 유지하는 **기존 v1 5단계**의 범위다. v2 전체 단계와 구분한다.

| v1 모의 단계 | 별도 검증을 나타내는 합성 조건 |
| --- | --- |
| FENCING | API 쓰기·Claim/Dispatch·Worker/Job 쓰기 Freeze, 기존 DB 세션 배제, 이전 Writer 재시작 차단, 기수락/UNKNOWN 작업 HOLD |
| DB_PROMOTION | Fencing 재검사·lineage/손실 정책·새 DB 쓰기·Single Writer 확인 |
| APPLICATION_RECOVERY | 고정 Revision·앱 준비·Mutation Freeze 유지 |
| FUNCTIONAL_VERIFICATION | API/인증 Health·Connector 재연결·Mutation Freeze 유지 |
| TRAFFIC_SWITCH | Health 재검사·라우팅 확인·Reconciliation 전 Mutation Freeze 유지 |

이 표는 **고정된 fake 결과의 조건 이름**이다. 실제 Freeze/DB 쓰기/Single Writer·Connector 정상·데이터 정합성을 입증하지 않는다.
기존 네 항목은 실제 결과와 합산하지 않고 계속 NOT_VERIFIED다. `SIMULATION_COMPLETE`는 이5단계 모형만 끝났다는 뜻이다.
Connector/OpenStack 대상별 Reconciliation·Mutation 재개·안정화·Failback·재보호·공식 RTO/RPO는 deferred로 매번 명시한다.

## 승인과 안전한 전이

Plan은 simulation_id/trial_id·source commit 참조·정확한 합성 Target·5단계 fixture·TTL·실행 false를 고정한다.
canonical JSON 원본과 명시 SHA가 일치해야 하며 계정은000000000000·DNS는synthetic.invalid만 허용한다.
이는 원본 바이트 연결 검사이며 실제 서명/승인 provenance가 아니다. 예제의 source `aaaa…`도 합성 참조다.

각 단계의 승인 요청은 RUN/Plan SHA/Target SHA/단계/generation/nonce/발급·만료 UTC를 묶은 challenge SHA를 갖는다.
`SIM_OPERATOR_A/B`와 `SIMULATION_ONLY_NOT_DR_GO`는 **합성 입력 확인용 label**이며 운영자 인증이 아니다.
운영용 승인 UI·IAM/IdP·callback token·권한·감사/승인 소유권 구현은 실제 실행 연결 전 별도 필요하다.
단순 approved=true나 기존 사전점검 PASS로 이 모형의 승인을 대신하지 않는다.

| 상태·사건 | 처리 |
| --- | --- |
| AWAITING_APPROVAL | 해당 challenge의 명시 APPROVE/REJECT만 허용. 승인 전 advance 거부 |
| APPROVED | TTL 내 해당 단계만 실행. INTENT를 먼저 commit하고 합성 작업 수행 |
| 검증 성공 | command 성공과 모든 조건의 SIM_VERIFIED를 각각 확인. 다음 단계는 새 challenge·새 승인 필요 |
| 명령만 성공/검증 누락/조건 실패 | HOLD. 기존 관측 보존, 다음 단계·resume 차단 |
| STOPPED | 단계 경계에서 중단. 승인 무효화. resume는 같은 미실행 단계에 새 generation/challenge만 발급 |
| EXPIRED | 만료 시각부터 이전 승인 사용 불가. 전체 RUN 기한 내 resume 후 재승인 필요 |
| INTENT만 있고 RESULT 없음 | 결과 UNKNOWN/HOLD. 자동 재실행·resume 금지. 이번 모형은 cancel만 허용하고 실제 상태 확인/해소는 후속 설계 |
| REJECTED/CANCELLED/SIMULATION_COMPLETE | 종료 상태. 재활성화/새 단계/rollback 금지. 같은 명령 중복은 현재 종료 상태를 반환 |
| 전체 RUN 기한 만료 | 새 단계·재개 차단. UNKNOWN/확인된 실패 사유는 만료로 덮지 않음. cancel은 가능 |

승인 TTL 기본120초/상한300초, RUN기한 기본3600초는 모의 시험용 제한이며 운영 정책 합의가 아니다.
반개구간 `[발급, 만료)`를 적용한다. 중단/재승인으로 RUN 전체 기한을 연장하지 않는다.
명령마다 command_id와 expected_revision을 요구한다. 동일 ID/동일 입력은 재생(API0), 같은 ID/다른 입력은 충돌,
오래된 revision은 거부한다. 이전 approve의 중복 수신이 STOPPED 상태를 다시 활성화하지 않는다.

## 저장·중단·동시성 한계

한 simulation_id에 한 로컬 SQLite 파일을 사용한다. 새 파일은 O_EXCL로 생성하고 기존 파일/Plan을 덮어쓰지 않는다.
BEGIN IMMEDIATE·synchronous FULL·DELETE journal·temp memory·hash chain으로 이벤트 순서와 중복 실행을 검사한다.
완료 기록도 의미 검증을 재생하며 hash 일치만으로 신뢰하지 않는다. commit 실패/프로세스 종료 후 INTENT만 남으면 UNKNOWN이다.
중복 승인 race는 하나만 기록되고 다른 요청은 busy/충돌로 거부된다. 명령을 자동 재전송하지 않는다.

INTENT와 RESULT는 별도 transaction이다. 그 사이 cancel이 먼저 저장되면 원래 실행은 ownership 확인에서 중단한다.
합성 작업/RESULT transaction 중에는 SQLite write lock 때문에 **즉시 강제 취소가 아니라 단계 경계 중단**이다.
실제 장시간 DB 승격 등을 취소·롤백할 수 있다고 주장하지 않는다. 이미 완료한 모의 단계는 stop/cancel로 되돌리지 않는다.
이는 로컬 한 RUN의 잠금이며 전역 Failover/Failback 동시 실행 잠금이나 기존 DB Writer Fencing이 아니다.

최대128 이벤트/2MB DB, 입력16KB를 적용한다. 저널에는 합성 Plan/승인 label/관측만 평문 저장한다.
실제 credentials·DB응답·Webhook·개인 정보·승인 token·실제 로그를 넣지 않는다. 암호화 보관소/불변 저장소가 아니다.
동일 사용자/관리자의 전체 저널 재작성·삭제·과거본 rollback·hostile filesystem·물리 전원 장애 내구성을 보장하지 않는다.
실제 보관·독립 접근은 기존2B/Archive 승인 Gate를 따른다. CLI 경로는 저장소 `.local/dr-recovery-simulation/`이며 실제 운영 보관처가 아니다.
모든 출력은 실제 gate HOLD·4NV·recovery false·실제 작업0·Slack0을 유지한다.

## 재현

Python3.12 표준 라이브러리만 사용한다. AWS 인증·서비스·추가 pip 설치가 필요하지 않다.

```powershell
python -S -m unittest discover -s scripts/tests -p test_dr_recovery_simulator.py -v
New-Item -ItemType Directory -Path .local -Force | Out-Null
python -S scripts/dr_recovery_rehearsal.py --output .local/recovery-demo.json
```

리허설은 정상·중단재개·반려·만료재승인·응답유실·명령만성공·취소의7개 시나리오다.
고정 **합성 시각**과 합성 승인자를 사용하므로 사용자 실제 승인·복구 시간/RTO 실측이 아니다.
동일 출력 파일은 덮어쓰지 않으며 새 파일명을 선택한다.

수동 모의 CLI는 다음처럼 사용한다. 모든 명령에서 최신 report의 revision/challenge를 다시 확인한다.

```powershell
$simPlan = 'runbooks/inputs/dr-recovery-simulation.plan.json'
$simHash = (Get-FileHash -LiteralPath $simPlan -Algorithm SHA256).Hash.ToLowerInvariant()
python -S scripts/dr_recovery_simulator.py create --plan $simPlan --plan-sha256 $simHash
python -S scripts/dr_recovery_simulator.py show --simulation-id sim-recovery-demo
# 출력의 revision과 challenge.sha256을 아래 값에 입력한다.
python -S scripts/dr_recovery_simulator.py approve --simulation-id sim-recovery-demo --command-id sim-approve-1 --expected-revision 1 --challenge-sha256 <SHA> --decision APPROVE --actor SIM_OPERATOR_A --confirmation SIMULATION_ONLY_NOT_DR_GO
python -S scripts/dr_recovery_simulator.py advance --simulation-id sim-recovery-demo --command-id sim-advance-1 --expected-revision 2
# 이후 show → 해당 단계 승인 → advance. stop/resume/cancel도 command-id와 최신 revision이 필요하다.
```

동일 simulation_id로 create를 반복하면 기존 저널을 보존하고 거부한다. 새 시나리오는 합성 Plan의 ID를 바꾸고 정확한 SHA를 다시 계산한다.
`plan`의 다른 대상·실행 true·READ_ONLY/AUTO 등은 거부한다. Lambda 배포 패키지나 기존 Step Functions ASL은 변경하지 않는다.

근거: [LBT-60 AC/최신 QA11222](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11222),
[공통 계약60850179](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179),
[DR 실행기 제안60260353](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60260353),
[D-24](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749).
제안 문서의 단계별 승인 세부 정책/도구 선택까지 운영 확정으로 취급하지 않는다.
