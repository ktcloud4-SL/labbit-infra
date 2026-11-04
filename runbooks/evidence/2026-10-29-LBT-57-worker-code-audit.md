# LBT-57 Backend 자원·업데이트 코드 반영 / 로컬 재검증

2026-10-29. AWS 변경·Argo Sync·helm install·push·PR·외부 메시지 없음.

## 버전·변경 범위

Infra branch feat/LBT-57-osaka-pre-g5 base=HEAD `2b494893bb13fe75f10442868e039739e15648bb`; GitOps branch codex/lbt57-worker-budget base=HEAD `9d04649df2176e11b61421c70860b96c2da41e89`(PR89). 두 저장소 전체 staged/unstaged/untracked 변경은 manifest로 고정한다. 기존 infra 전체 변경은 3-node/prelaunch/bootstrap 감사와 연속 범위이며 역사적 evidence는 새 코드 전체 재실행으로 취급하지 않는다. App 제품 소스는 main `69a3893ecba5168523be7cfd0de8976bd2aab6fe` 그대로, 로컬 integration harness만 추가했다.

개인 PRE_MERGE_AUDIT 전체, infra/GitOps/App AGENTS·CONTRIBUTING·TESTING 해당 범위, runtime contract v0.1.7과 Worker/Executor/auth/integration fixture 검토. HTTP/WSS/DB physical schema 변경 없음; 실제 auth/WSS와 migrations를 fixture에서 사용한다. UI·Terminal·Live payload 및 Reset/Cleanup의 제품 계약을 변경하지 않아 해당 전체 제품 회귀는 이번 설정 변경 범위에서 미실행이다.

## 수정 전 findings와 해결

- P2 R1: 이전 infra capacity/workloads.json:40/43의 Backend request128Mi/limit256Mi는 Worker+로그인32스트림에서 관측 Working Set326Mi에 비해 여유 부족. 이번 requests1000m/384Mi, limit512Mi로 조정하고 actual chart/profile/재측정으로 연결했다. Linux OOM은 미재현/미검증이다.
- P2 R2: 위 자원만 늘리고 기본 RollingUpdate를 유지하면 Service peakCPU2925m>1930m, memory3660Mi>3200Mi 계산. common-app template에 선택형 deploymentStrategy 구현, Osaka만 Recreate overlay로 해결. 기존 app 기본값은 비어 있어 원래 동작을 유지한다. chart render 회귀에서 전략과 기존 제안의 무변경을 확인했다.
- findings는 수정 전 사용자에게 보고했다. 확인된 추가 P0/P1/P2 없음. 문서의 과거 수치는 최종 README에서 수정했다. 독립 reviewer가 발견한 P3 문서 메모리 여유256Mi 포함/별도 표현 오류는 원본 코드/JSON과 대조해 별도 합산1876Mi로 정정했다.

## 요구사항·SSOT 추적

| 요구/AC | 원문·버전 | 구현·검증 | 판정/공백 |
|---|---|---|---|
| Warm Standby, G5 전 준비/후 실제 실행 | [LBT-57](https://samsunglions.atlassian.net/browse/LBT-57) updated2026-10-29 09:35KST; [D-24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749) 이번 재조회 | 기존 foundation/동일 RDS/VPC, TF outputs capacity_contract;16 Terraform Mock tests | 코드 준비 검증. 실제 생성/복구 경로/G5 미실행 |
| medium platform1/gitops1/service1, OD/OD/Spot 유지 | 사용자 최신 직접 결정(문서 옛 제안 대체) | nodegroups 변경 없음; foundation Mock16; standby/active actual render 예산 PASS | 스케줄링/Spot 확보/Linux allocatable 미실측 |
| Backend CPU/memory + Recreate | 사용자 승인, 이전 로컬 findings R1/R2 | infra capacity/workloads.json, scripts/osaka_capacity.py, warm-standby outputs/tests; GitOps common-app template/values와 proposal/capacity backend-values.json | actual strategy/roles assert, pytest regression, 로컬 child profile marker 일치 |
| 평시 Worker off, active on | runtime v0.1.7; [152·153 인계 v29](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/45842435) 이번 재조회 | infra worker-active-overrides.json, GitOps worker-active-values.json 전체env 보존; active capacity 동일예산; 실제 Worker72items/24operations | 배포·자동 활성화 없음; Fencing/Reconciliation-only/DBWriter 승인 남음 |
| Kyverno제외 PSA/VAP | [보안 SSOT v12](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/19398776) 이번 재조회, 사용자 선택 | 기존 chart hardening 유지, 추가 Controller Pod없음 | 실제 Osaka admission 미검증; 제품 보안정책 새구현 아님 |
| AWS 적용 금지, 제안 비활성 유지 | 사용자 +152/153 인계 | replicas0/invalidOrigin/Root미등록 원본 보존; 신규overlay는 Argo valueFiles에 미참조;204 pytest | AWS/Argo/DNS/Secret/Provider mutation 없음 |

인계 v29 상단의 확정 상태를 우선하며 하단 과거 PilotLight 미확정 이력을 현행결정으로 해석하지 않는다. Warm Standby가 실제 가동된 상태를 주장하지 않는다. 현재 overlays는 비배포 준비물이다. Jira 댓글 전체 신규 재조회는 하지 않았으며 이번 직접 요구와 원문 본문/인계 및 이전 감사의 댓글 근거를 연결했다.

## 실행 결과 / 환경

- Terraform foundation16 tests PASS: provider Mock, 실제 AWS plan이 아니다. 원본 worker-foundation.jsonl.
- Infra unittest24 PASS. reviewer도 별도24 PASS. GitOps full proposal/common-app pytest204 PASS+7 subtests. 초기 pytest 미설치 실패는 로컬 test dependency 설치 후 해결. 이후 테스트 failure/skip 보고 없음.
- 수정한 실제 GitOps Chart active + fixture standby 렌더와 capacity negative tests PASS. Node budget maxPods17/CPU1930m/memory3200Mi. Platform peak15Pod/1425m/3082Mi limits; GitOps17/765m/2892Mi; Service12/1825m/2892Mi. Service steady CPU1645m, memrequest1332Mi; peak memrequest1620Mi, 별도 보수 여유256Mi를 더한 검증값1876Mi. Worker는 같은 Backend 프로세스이므로 별도 Pod 없음.
- 실제 production cmd Backend child + local PostgreSQL16.15. Windows/amd64 Go1.27.1, GOMAXPROCS2/2logical CPU affinity, 100ms psutil. actual Helm Deployment의 Recreate/1000m/384Mi/512Mi/roles를 harness가 검사하고 roles를 child에 전달. **CPU/memory hard quota 미적용**.
- 로그인32스트림(각1/s closed loop)+GET4스트림(max100/s),60초. GET3497/login1888 성공, 오류0(종료contextcancel중 요청 제외),72items/24Operations 성공,maxWorker4. Worker 포화는 초기약27초이며60초지속포화 아님.
- Backend 평균CPU936.32m, 최대Working Set347.04Mi/Private Bytes377.21Mi. DB·부하발생기·Connector 시뮬레이터 비용은 Backend 프로세스 측정에서 제외한다. Provider결과는1.5초후 synthetic 성공; 실제 DB migration/claim/result·HTTP/auth·Connector HELLO/WSS 실행. Windows 메트릭은 Linux cgroup과 다르며100ms CPUpeak는 계측오차로 판정에 사용하지 않는다.

## 실패·보안·수명주기 / 남은 위험

- Recreate는 계획 API/WSS 중단과 reconnect를 수반한다. 실제 rollout/drain, 종료 Pod 자원 중첩, 기존 진행 중 RollingUpdate에서 전략을 바꿀 때의 이행은 미검증이다. hard-cap/무중단/작업안전 보장으로 표현하지 않는다.
- Worker off는 API DB write/Provider fencing이 아니다. 동시 Writer·기수락 Connector·UNKNOWN 작업을 안전하게 처리하는 G5 runbook/Backend 구현 검증 이후 별도 활성화해야 한다. readiness는 DB Writer 증거가 아니다.
- overlay env는 Helm array replacement라 전체 기존 env를 복사해 roles만 바꾼다. 원본 변경 시 drift tests 및 owner 검토 필요. 실제 DSN/secret/token은 결과에 저장하지 않았다. loopback disposable trust DB만 사용했다.
- 테스트 종료 child 정리 및 fixture DB count0 확인, pg_ctl fast stop 성공,55457 listen없음. 다른 공유 DB/프로세스 정리 없음.
- 실제 AWS/Linux512Mi OOM·CPU quota·T3 credits·OOM/restart/latency·Istio·다른 노드 Pod·실제 Provider·Terminal/Live·Reset/Cleanup/Failover/Failback 미실행. 메모리 limits 합은 실측 사용량이 아니며 init/managed addon/injection 예산의 기존 한계는 유지된다.
- medium3대 유지이므로 고정 EC2 수량·규격 비용 증가 없음. T3 CPU credit 추가비·트래픽·실측요금 보장은 별도다.

## 재현

Python3.12/PyYAML/jsonschema, Helm3, Terraform1.15.8, Go1.27.1, psutil7.2.2, PostgreSQL16.15가 필요하다. `capacity/README.md`의 TF/render/capacity 명령을 실행한다. actual GitOps chart는 capacity CLI `--chart <gitops>/charts/common-app --mode active`로 지정한다. GitOps 검사는 `python -m pytest -q environments/aws-osaka/proposals/LBT-59-osaka-delivery/tests charts/common-app/tests`.

로컬 runtime은 이 저장소 [재현 패키지](worker-local-20261029/README.md)의 PostgreSQL/seed/빌드 절차와 동봉 harness/measure.py를 사용한다. app archive에 harness 추가 후 `go test -c -tags=integration -o <resource-test.exe> ./internal/server/app`; production cmd 별도빌드. actual Backend render JSON(로컬에만 보관)을 `OSAKA_BACKEND_PROFILE`로 지정하고 `python measure.py worker-code-login32 32`. loopback 임시DB에만 LABBIT_TEST_DATABASE_DSN/OSAKA_SERVER_BINARY 설정하며 종료 후 fixture DB와postgres종료 확인. 현재 사용한 바이너리 hash는 worker-local-20261029/manifest.json에 기록한다. 원본로그·샘플은 같은 폴더의 json/log. 204/24 PASS는 tool output에서 확인한 요약이며 원본pytest 로그 파일은 별도 저장하지 않았다.

## 두 번째 검토 / 판정

구현하지 않은 reviewer `/root/review_worker_code_final`이 전체변경목록·현재코드 및 기존audit/manifest를 대조하고 shared EKS/VPC/RDS/foundation/bootstrap/prerequisites/preparation/cost 주요 경계를 재검토했다. reviewer unit24/diffcheck PASS, actual profile와 새 측정 원본 확인, 추가 P0/P1/P2 없음. 모든 과거 evidence 전체 재실행·독립SSOT신규조회는 하지 않았고 본문 작성자가 최신 본문4건을 재조회했다. 이전 reviewer검토와 연속이며 이번문서/manifest 갱신은 최종hashcheck로 확인한다.

**요청한 로컬 코드 준비와 오프라인 재검증은 수행했다. LBT-57 전체 완료/G5 PASS/실환경 충분성/전체 PR 가능 판정은 보류한다.** 실제 적용 전 owner 인수·운영 입력·Linux 자원·실제 rollout/Fencing/DR 검증이 남는다.
