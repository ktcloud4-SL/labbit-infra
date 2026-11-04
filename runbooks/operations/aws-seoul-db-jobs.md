# LBT-57 · 기존 Seoul EKS Job으로 Migration·Synthetic 실행 준비

2026-11-04. 사용자 선택은 기존 서울 EKS Job 방식이다. **이 문서와 생성기는 offline 준비이며 AWS/DB 실행·GitOps 변경 승인이 아니다.** 초기 Job 자체는 중계 노드를 사용하지 않는다. 별도 Fencing 관리를 위해 전용 사설 EC2+SSM을 Terraform에 준비하며 Tailscale/별도 Source VPC는 사용하지 않는다. 대상은 11/05 기존 Terraform으로 재생성할 Seoul RDS다. Fencing 이후 관리 접속은 [별도 전용 관리 EC2·SSM 경로](aws-seoul-db-management.md)를 사용하고, 아래 service 노드 Job을 격리 후 관리 경로로 간주하지 않는다.

기존 근거는 진욱님의 [10/21 서울 G4 배포 가이드 Step 3·8](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/44269569) 및 GitOps의 `environments/aws-seoul/apps/migration-job.yaml`이다. App `runtime/contract.yaml`의 migration-before-rollout·DSN FILE 계약, `db/migrations/`의 전체 version/name/checksum을 유지한다. GitOps 소유 `backend` SA와 기존 `labbit-db-secret-provider` CSI를 참조하고 새 SA/Secret/Namespace를 생성하지 않는다. GitOps 저장소의 원본 Job이나 이미지 태그를 이 준비에서 수정하지 않는다.

## 배포 전 인수

- 계정299311846289, Seoul EKS `labbit-seoul-cluster`, 실제 RDS ARN/resource ID/Endpoint·DB `labbit_db` 확인. 실제 Endpoint가 생기기 전 최종 실행 패키지를 만들었다고 하지 않는다.
- 확인된 [제품 배포 후보 입력](../inputs/seoul-dr-product-candidate.json)을 사용한다. App `4d74a4a83307a9b55d7c1d644ee440da06b696b9`, Backend `ghcr.io/ktcloud4-sl/backend@sha256:4af8640bd65076de65348bba7f53ec92fcd189575f29ee51a80a08b262869c65`, Migration **000001~000010 전체 파일명·Git blob SHA256**를 연결했다. `/app/labbit-migrate up`은 같은 Backend 이미지에서 실행한다. 미병합 #172의 000011은 포함하지 않는다. [실제 build/push Job](https://github.com/ktcloud4-SL/labbit-app/actions/runs/41768655703/job/126372921760)의 OCI index digest이며 플랫폼 child digest와 구분한다. 입력 동일성 검사는 registry attestation·PM 최종 freeze/G5 GO를 뜻하지 않는다. 해당 App revision의 Security Scan 실패와 GitOps #96의 구버전/충돌은 담당 Owner의 별도 인수 대상이다.
- 별도 Python3.12-alpine init 이미지와 PostgreSQL16-alpine client 이미지도 실제 registry digest로 고정한다. 승인된 이미지 Pull·내부 도구 허용 여부를 확인한다. 런타임 `apk`/`pip` 설치, 새로운 자체 이미지 push는 없다.
- AWS [공식 RDS CA bundle](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/UsingWithRDS.SSL.html)을 검증·다운로드하고 hash를 기록한다. generator는 실제 CA 파싱을 확인하고 Job에 `verify-full`을 강제한다. CA 파싱 성공은 실제 RDS TLS 성공이 아니다.
- 진욱님이 **기존 자동 Migration hook과 이 수동 Job의 중복 실행을 막고**, Backend rollout/업무 쓰기를 보류한다. SA/SPC/CSI/Pull Secret은 먼저 준비하고, migration 완료 및 seed readback 인수 후 rollout한다. 기존 hooks를 임의 삭제하거나 Argo를 자동 Sync하지 않는다.
- `backend` SA·Pod Identity·SPC·CSI node plugin, service 노드 Ready·자원 여유·실제 NetworkPolicy/DNS/RDS5432 경로·PSA admission 확인. Token automount=false여도 Pod Identity의 전용 projected token 주입·CSI mount가 실제로 동작하는지는 별도 인수한다. Job labels가 기존 backend 정책에 자동 매칭된다고 가정하지 않는다.

## 지금: credential 없는 JSON 패키지 생성

저장소 루트에서 아래를 실행한다. App checkout은 후보의 정확한 commit으로 준비하고 SQL 파일을 수정하지 않는다. 먼저 현재 후보를 사용한 Fixture를 생성한다. 기존 다른 revision의 Fixture는 재사용하지 않는다. 제품 기준선 변경 시 후보 JSON 리뷰 후 **새 RUN_ID·새 출력 폴더**로 재생성한다. 후보 JSON은 Windows/Linux에서 byte 변환을 금지한다.

```powershell
$baseline = 'runbooks/inputs/seoul-dr-product-candidate.json'
python scripts/generate_osaka_synthetic.py --app-root '<App 4d74a4a checkout>' --product-baseline $baseline --run-id '<새 UUID>' --output '.local/synthetic/<RUN_ID>'
```

실제 Endpoint·공식 CA·도구 이미지 digest는 구축/인수 후 채운다. 후보 입력이 있다는 것과 실제 실행용 Job 패키지가 준비됐다는 것을 구분한다. JSON은 Kubernetes가 받는 manifest이며 폴더 전체를 한 번에 apply하지 않는다.

```powershell
python scripts/prepare_seoul_db_jobs.py --product-baseline $baseline --fixture-dir '.local/synthetic/<RUN_ID>' --output '.local/seoul-db-jobs/<RUN_ID>' --expected-host '<실제 Seoul RDS Endpoint>' --rds-ca '<공식 CA 파일>' --python-image 'docker.io/library/python:3.12-alpine@sha256:<실제64hex>' --postgres-image 'docker.io/library/postgres:16-alpine@sha256:<실제64hex>'
```

출력은 ConfigMap, Migration Job, seed Job, read-only verify Job, package metadata 5파일이다. 두 생성기에서 App revision·Backend digest·전체 Migration 이름/번호/checksum을 후보와 대조한다. Job 생성기는 독립적으로 후보를 다시 읽고 Fixture의 후보 파일 SHA256까지 확인한다. `package.json`에 후보 SHA256·전체 Migration·명령을 남기며 Job에도 후보 SHA256 annotation을 연결한다. SQL bytes hash와 canonical generator 내용을 모두 검사하고 잘못된 host/region·기준선·CA·mutable image·기존 출력 덮어쓰기를 거부한다. ConfigMap에는 합성 SQL·CA·helper만 들어가며 실제 DSN/비밀번호는 생성 단계에 읽지 않는다. Init container가 CSI URI의 host/port/user/DB를 대조한 뒤 메모리 volume에만 mode0600 libpq 서비스·passfile·migration DSN을 만든다. DSN 원문은 argv/env/일반 로그에 넣지 않는다. 비루트 UID100/GID101, cap ALL drop, seccomp RuntimeDefault, read-only rootfs 및 제한 자원을 사용한다.

## 11/05 실제 실행 — 순서별 수동 확인

실제 실행 승인 및 preflight 후에만 실행한다. 모든 명령에 실제 서울 context를 고정한다. 아래 명령은 준비 예시이며 지금 실행하지 않는다.

```powershell
$context = 'arn:aws:eks:ap-northeast-2:299311846289:cluster/labbit-seoul-cluster'
$package = '<검토한 Job 패키지 폴더>'
$metadata = Get-Content "$package/package.json" -Raw | ConvertFrom-Json
$stem = 'dr57-' + ([guid]$metadata.run_id).ToString('N')

kubectl --context $context apply -f "$package/00-config.json"
# 매 native 명령 exit!=0이면 중단. init/admission/CSI 실패를 성공으로 취급하지 않는다.
kubectl --context $context create -f "$package/10-migration-job.json"
kubectl --context $context -n labbit wait --for=condition=complete "job/$stem-migration" --timeout=600s
kubectl --context $context -n labbit logs "job/$stem-migration" -c migration
# Complete/exit0와 고정된 이미지·기준선 확인 후에만 다음 단계.
kubectl --context $context create -f "$package/20-seed-job.json"
kubectl --context $context -n labbit wait --for=condition=complete "job/$stem-seed" --timeout=600s
kubectl --context $context -n labbit logs "job/$stem-seed" -c seed
```

`parallelism=1/completions=1/backoffLimit=0/restartPolicy=Never`는 자동 재시도를 줄이지만 Kubernetes 중복 실행을 완전히 보장하지 않는다. 기존 SQL migration advisory lock·transaction·중복 Run 거부·exact readback을 유지한다. timeout/노드 손실/응답 불명은 **UNKNOWN**이며 seed Job 삭제/재생성·다른 Run 재입력으로 회피하지 않는다. 실제 DB/기존 Run을 먼저 read-only verify Job으로 대조한다. strict verify는 Ledger marker가 추가된 뒤에는 정상적으로 거절하므로 이후에는 기존 marker-aware Ledger 도구를 사용한다.

## 결과 반출과 정리

완료된 Pod에서는 `kubectl cp`/exec가 불가능할 수 있다. 따라서 seed/verify 컨테이너 로그는 **canonical `PERSISTED_FIXTURE_READBACK` JSON 한 건과 종료 상태만** 출력한다. DSN/target metadata를 포함할 수 있는 `set_config` 전체 출력·stderr는 내보내지 않는다. Migration도 raw log 대신 종료코드만 출력하며 seed의 실제 schema 대조로 후속 확인한다. 로그 수신은 실제 `kubectl logs` exit code와 JSON kind/Run ID/상태를 확인하고 EOF까지 성공했는지 검증한다. stdout 리다이렉션 자체를 성공 증거로 취급하지 않는다.

PowerShell에서 받은 로그는 .NET UTF8Encoding(false)로 **새 파일에만** 저장한다. 외부 PC의 `Labbit-DR-Evidence/LBT-60/<RUN_ID>/internal/`에서 우선 인수하고, 검토한 합성 readback·이미지/Job 상태·hash만 기존 data/공유 계약에 연결한다. 이미 `seal`된 data를 바꾸거나 KST/PC 수신시각을 실제 DB COMMIT ACK로 사용하지 않는다. 이 Job의 seed readback은 정적 Fixture 증거이며 지속 쓰기 ACK/RPO를 대체하지 않는다. [Ledger 원본·공유 기준](aws-osaka-dr-ledger.md)을 유지한다.

Job에는 TTL 자동 삭제를 설정하지 않았다. 그래도 노드 장애·Pod GC로 로그가 사라질 수 있으므로 즉시 PC 반출한다. `/evidence/private-raw.txt`는 Pod 내부 임시파일이며 공유하지 않는다. 결과 인수 후 해당 RUN의 Job3개와 ConfigMap만 별도 승인된 정리 단계에서 삭제한다. DB 데이터 cleanup은 기존 정확한 Run 범위 SQL을 사용하며 Kubernetes 객체 삭제와 구분한다. Backend SA/SPC/Namespace·다른 Job을 삭제하지 않는다.

## 검증 경계

생성·입력 거부·URI/비밀번호 인코딩·TLS 설정·쉘 결과 필터는 로컬 자동 시험 대상이다. 실제 EKS admission/CSI/PodIdentity/Pull/Job Scheduling·RDS TLS/Migration/seed·Fencing·G5/G6는 아직 미실행이다. Backend 이미지에는 실제 `/app/labbit-migrate`·`/bin/sh`와 UID100의 파일 읽기 권한이 있어야 하며 최종 digest에서 확인한다. 현재 App Dockerfile은 Alpine 기반 runner에 해당 executable을 복사하지만 이것만으로 최종 registry image 내용을 검증했다고 하지 않는다.
