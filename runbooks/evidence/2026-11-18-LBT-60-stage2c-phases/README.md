# Stage 2C 실제 사전점검 · 기동 전/후/정리 후

**제한된 실환경 연결 시험을 실행했다. 제출 Evidence 정합성과 FAIL/HOLD 보존은 [독립 QA 댓글 #11235](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11235)에서 PASS_SCOPED로 인수됐다. 복제 정책 FAIL 및 DR HOLD는 유지한다.** `SUCCEEDED`는 Step Functions 흐름 완료이며 서비스 복구 승인이나 전체 PASS가 아니다. [PR #56](https://github.com/ktcloud4-SL/labbit-infra/pull/56), [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60).

## 실행 범위와 결과

- 실행일 2026-11-18, Windows `admin3`, 계정 `299311846289`, 리소스 리전 `ap-northeast-3`.
- tested source `208a11436afdc7b1f826a582537c39e3e3e8c7a9`. 배포 SDK ZIP SHA256 `a646673077e546d2e9ebf2b8b57af49c03b33933d43f88d34476b5fe2ef507b0`와 Lambda4 코드 해시가 일치하고, 로컬 runtime 파일12개도 ZIP manifest의 source SHA와 일치했다. `$LATEST`의 관측값으로 실행 시점 원자적 provenance를 보장하지 않는다.
- 고정 GitOps revision `cad804831e048d6c30e4fd923997c40e306aa226`, Backend/Web replica 계획 각1. prepared는 `git-source`, active는 `pinned-replica-override`.
- 공통 trial `s2c-phases-20261118T061225Z` 아래 RUN3개를 분리했다. 같은 RUN 재호출/기존 시험 결과 덮어쓰기를 하지 않았다.

| Phase / RUN 끝부분 | 실제 SFN 소요시간 | 메타데이터 | 실제 ReplicaLag / 판정 | Finalize |
| --- | --- | --- | --- | --- |
| pre-activation / `-pre` | 25.707초 | 제한10 PASS + 필수4 NOT_VERIFIED | 101초 / FAIL | HOLD |
| post-activation / `-active` | 8.130초 | 제한10 PASS + 필수4 NOT_VERIFIED | 221초 / FAIL | HOLD |
| post-cleanup / `-cleanup` | 7.437초 | 제한10 PASS + 필수4 NOT_VERIFIED | 41초 / FAIL | HOLD |

각 Phase는 실제 STS/RDS/CloudWatch 조회와 Argo/Deployment/Pod 읽기 전용 수집 → 판정 → S3 Evidence → DELIVERY_CONFIG → Finalize로 연결했다. 각12개 고정 버전 객체를 재조회했다(동일 Trial Anchor가 세 인덱스에 반복되므로 36행을 고유 객체36개로 계산하지 않는다). 지연 정책15초·지표TTL180초·공통TTL300초는 완화하지 않았다. Target Identity PASS, Replica FAIL, Delivery NOT_VERIFIED이며 기존 FAIL은 Finalize에도 보존됐다.

## 별도로 승인된 오사카 앱 시험과 정리

사용자가 허용한 “오사카만 변경되고 서울에 영향이 없으면 기동·정리” 범위로 수행했다. 기존 팀 공통 인증을 메모리에서 읽어 오사카에 누락된 시험 소유 인증2개만 등록했다. 서울 인증 원본을 변경하지 않았다. 기동 직전 새 조회로 실제 DSN의 오사카 대상·TLS·서울 대상 부재를 확인했다. 값은 저장/출력하지 않았으며 원본/VersionId와 boolean만 기록한다.

Application2개와 앱 자원7개(ServiceAccount2/ClusterIP Service3/Deployment2), Backend/Web Pod각1개를 수동 sync했다. Backend는 `api,realtime` 역할만 실행한다. Worker/Job·Ingress/LB·DNS·DB 승격·IAM·네트워크 설정을 변경하지 않았다. 기동 계획 server dry-run9개201을 확인한 뒤 실제 생성했다.

Backend/Web은 Synced/Healthy 및 Ready1을 관측했다. sync 요청부터 Ready 전이까지 각각 약27.2/29.7초다. 앱 생성부터의 시간·Pod Ready 시간·SFN 실행시간은 **공식 RTO가 아니다**. API서버 Pod proxy를 통한 `/livez`, `/readyz`, Web `/healthz` 추가 GET은 각각 응답을 확보하지 못해 **NOT_VERIFIED**다. Pod Ready가 직접 HTTP/인증/Connector 기능 검증을 대신하지 않는다. 원인이나 완전한 서울 비영향 계측을 주장하지 않는다.

active SFN 종료 후 UID·생성 시각·Argo 소유권·이미지를 대조해 Application2개/앱 자원7개만 삭제했다. 자원·Pod 부재와 기존 default ServiceAccount를 확인한 뒤 두 인증의 UID·trial marker·원본 Secret ARN/Version을 모두 사전 대조해 조건부 삭제했다. 기존 SecretProviderClass UID는 그대로다. **정리 후 Application/Deployment/업무Pod0, 시험 배포 인증0, 외부 라우팅 없음**을 새로 읽었다. EKS·노드·NAT·RDS 등 기존 기반 인프라는 유지하며 과금도 계속된다. 2A 보존8개와 2B Evidence는 정리 대상이 아니다.

## Evidence와 재검증

각 Phase의 `request.json`, `delivery.json`, `execution.json`, `history.json`, `artifact-index.json` 및 `objects/`를 대조한다. 인덱스에는 실제 Bucket Key·VersionId·SHA256·크기·AES256과 짧은 로컬 경로가 있다. `activation/`에는 값이 없는 인증 receipt, dry-run·DSN 판정·기동·정리 기록을 보관한다. `deployment/`에는 고정 원격 State의 민감 원문을 제외한 요약, Lambda/StateMachine readback 및 지연 관측을 연결한다.

`provider-readback-receipts.json`은 실제 CLI HEAD/지정버전GET 응답 record와 원본 로컬 receipt SHA를 묶은 JSON 재직렬화 자료다. 원본 S3 객체 바이트는 `objects/`에 그대로 보존하며 재직렬화하지 않는다. 두 종류의 SHA를 혼동하지 않는다.

오프라인 재검증: 이 폴더에서 `python validate.py`. AWS나 Slack을 호출하지 않는다. 게시 SHA와 RUN/Target/Plan/Trial, Finalize 참조·시간·FAIL/HOLD, 실제 정리 소유권 연결을 검사한다. 이 검사를 실제 기능시험 횟수에 합산하지 않는다. 원본 바이트 다운로드는 실행자 admin3의 관측이며 **희철 admin5 독립 Reader 검증을 대신하지 않는다**.

실제 재실행 시에는 새 trial/RUN/작업창·STS 계정·현재 EKS context와 Pod Identity/DSN/인증을 재확인하고, 저장된 plan/앱 이름을 그대로 재적용하지 않는다. collector는 저장소 `scripts/dr_delivery_phases.py`와 입력 request의 phase/profile을 사용한다. upload는 새 RUN 경로 조건부 생성, VersionId 지정 readback 후 읽기 전용 SFN을 시작한다. 로컬 운영 helper의 SHA는 `operational-source-hashes.json`에 있지만 인증·kubeconfig·Go DSN parser와 사용자 전용 준비물이 필요하므로 **이 폴더는 독립 실행 배포 번들이 아니다**. 공개된 plan·입력·SDK/source SHA·실행 ARN으로 제출 Evidence를 재검증할 수 있다. 운영 mutation 자동 재현은 승인/준비 없이 수행하지 않는다.

Windows 긴 경로로 첫 다운로드가 실패했고, 후속 phase의 공통 Anchor receipt 이름 중복도 로컬 기록 보호에 걸렸다. 모두 원본을 보존한 채 짧은 고유 경로의 새 읽기 전용 다운로드로 복구했다. 원격 재전송/덮어쓰기는 없었다. 세 HTTP 응답 미확보도 성공으로 숨기지 않는다.

## 남은 사항

별도 [후속 진단·HTTP 재검증](../2026-11-18-LBT-60-stage2c-followup/README.md)에서 현재 source SQL 두 시점의 LSN 차이 0바이트와 실제 `archive_timeout=5min`을 확인했다. 저쓰기 시간형 지표 특성이 유력하지만 과거 이 Phase의 원인·업무 RPO를 확정하지 않으며 15초 기준 FAIL을 보존한다. 새 RUN의 HTTP 3건은 loopback 터널에서 200이고 기존 Pod proxy는 여전히 timeout이다. 기존 Phase 원본이나 Finalize를 수정하지 않았다. 서울 쓰기/heartbeat/DB 설정 변경은 별도 영향 검토 후 진행한다.

희철의 **2B 지정 VersionId 독립 Reader**와 **2C 후속 관측의 추가 QA**가 남는다. 기존 제출 Evidence의 scoped 인수와 전체 2C 성공은 구분한다. 자동 Phase 순서 강제·Trial 정책 자동 고정은 후속 범위다. 이번 수동 시간 순서를 검증하더라도 Finalize의 `cross_phase_order_verified`, `cleanup_ownership_verified`, `provider_provenance_verified`를 true로 바꾸지 않는다. `REQUIRED_SETTINGS / RUNTIME_PROVENANCE / SERVICE_FUNCTIONS / SINGLE_WRITER = NOT_VERIFIED`, `execution_gate=HOLD`, `recovery_authorized=false`, `cloud_verified=false` 유지. 실제 failover/failback·Single Writer·RTO/RPO·완전/반자동 복구 실행의 인수 결과가 아니다.
