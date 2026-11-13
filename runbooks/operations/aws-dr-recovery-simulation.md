# 반자동 복구 · 승인·중단·재개 모의 실행기

2026-11-13, LBT-60. **합성 데이터 전용 오프라인 상태기계**다. 실제 AWS 작업·조회·Slack 전송은 없다.
기존 사전점검의 네 가지 NOT_VERIFIED·execution_gate=HOLD·recovery_authorized=false를 변경하지 않는다.
이 코드는 기존 Finalize를 호출/해제하거나 실제 승인 callback을 연결하지 않는다.

## 범위와 연결 위치

`scripts/dr_recovery_simulator.py`는 승인 → 모의 작업 → 별도 모의 관측 검증 → 다음 승인 흐름을 SQLite에 기록한다.
`scripts/dr_recovery_rehearsal.py`는 7개 고정 합성 시나리오를 재현하는 드라이버이며 **승인을 직접 생성하는 시험 코드**다.
실제 사용자의 인증·권한·승인을 구현한 것이 아니다. Lambda·Step Functions·SSM·Argo·DB·DNS API adapter는 추가하지 않았다.
import만으로 파일/클라이언트/통신을 생성하지 않는다. SDK·HTTP·shell command·callback module 입력을 받지 않는다.
PR #56의 Collector/Archive Writer와도 독립적인 `main` 기반 브랜치다.

| 모의 단계 | 별도 검증을 나타내는 합성 조건 |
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
