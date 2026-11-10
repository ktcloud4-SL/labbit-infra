# Persistent Grafana administrator credential

LBT-51 재구축 자동 복구용. EKS/RDS의 일시적 `03-data` state와 분리한 보존용 root다.

- Secret 이름: `labbit/seoul/grafana-admin`, JSON key `admin-password`. 공용 사용자명은 `admin`.
- Terraform은 Secret 메타데이터만 만든다. 비밀번호 변수·version·random password·값 출력이 없고 state에 값을 저장하지 않는다.
- `prevent_destroy=true`, 30일 recovery window. 일반 Seoul/Osaka teardown 목록에 이 root를 넣지 않는다.
- 기존 Secret이 있으면 소유자와 state를 확인하고 승인된 import로 인수한다. 중복 생성·강제 삭제하지 않는다.
- AWS 기본 Secrets Manager 관리 KMS 키를 사용한다. 별도 CMK로 변경 시 Grafana role의 kms:Decrypt와 키 정책을 별도 검토한다.

## 최초 연결 순서

1. 승인된 AWS profile로 이 root의 init → plan을 검토하고 apply한다. 기존 state/root는 변경하지 않는다.
2. 로컬 터미널에서 `python3 bootstrap_grafana_secret.py --profile labbit`를 실행해 승인된 기존 AWS 비밀번호를 숨김 입력한다. 메모리/표준입력으로만 전달하고 새 AWSCURRENT 버전이 없는 Secret에만 기록한다.
3. `03-data`의 Grafana secret-read policy attachment를 plan/review/apply한다. 기존 Grafana Pod Identity role/SA/CloudWatch 권한은 유지한다.
4. GitOps PR의 root를 등록/갱신한다. CSI/ASCP·Pod Identity agent·EBS CSI와 노드 여유가 선행 조건이다.
5. Grafana Ready·실제 관리자 로그인·메트릭/로그/Trace 수집을 검증한다. 코드 렌더 PASS와 런타임 PASS는 구분한다.

이후 EKS를 재구축해도 이 state/Secret/AWSCURRENT를 보존하면 새 Grafana가 같은 비밀번호를 CSI 파일로 읽는다.
기존 Grafana PVC/DB가 있으면 bootstrap 환경변수는 DB 관리자 비밀번호를 회전하지 않는다. Secret rotation과 DB password reset은 별도 운영 작업이다.
스크립트는 rotation·기존 값 덮어쓰기를 거부한다. 원본 비밀번호를 Terraform 변수·tfvars·Git·로그·명령 인자에 넣지 않는다.

## Alertmanager Slack webhook (LBT-200)

- Secret 이름은 `labbit/seoul/alertmanager-slack`이고 JSON 키는 `critical-url`, `warning-url`이다. Grafana와 같은 규칙으로 Terraform은 메타데이터만 만든다. 값, version, output이 없고 `prevent_destroy`, 30일 recovery window를 둔다.
- URL은 운영자가 콘솔이나 CLI로 AWSCURRENT에 직접 입력한다. Git, tfvars, 명령 인자, 로그에 남기지 않는다.
- 읽기 권한은 `03-data/alertmanager-slack-secret.tf`의 전용 role(`labbit-seoul-alertmanager-slack`)과 SA `observability/kube-prometheus-stack-alertmanager`의 Pod Identity association만 가진다.
- 순서: 이 root apply → URL 입력 → `03-data` apply → labbit-gitops PR merge. merge가 먼저 되면 Alertmanager CSI 마운트가 실패한다.

## 검증

`python3 -m unittest discover -s . -p 'test_*.py' -v` (AWS 호출을 mock하며 실제 Secret 생성·권한 적용은 하지 않음).

## 외부 Grafana IP 설정 보존

`/labbit/seoul/grafana-access-cidrs` SSM String은 승인된 IPv4 /32 목록을 JSON 배열로 보관한다. 최초 값[]는 공개 경로 비활성이다. 이 값은 자격증명이 아니지만 실제 IP는 Git에 넣지 않는다. Terraform은 메타데이터/초기 빈 값만 만들며 value의 승인된 변경은 ignore_changes로 보존한다. EKS API whitelist와 별개이며 실제 접속 장비의 공인IP를 확인해 승인 목록에 넣는다.

`02-cluster`의 ALB Ingress는 이 값을 읽어 Grafana host에만 source-IP 조건을 추가한다. 최대3개(IP·host·path 합산 ALB 평가 한도), IPv4 /32만 허용한다. 값이 비었거나 형식이 잘못되면 공개 경로를 열지 않는다. 기존 팀원 항목을 임의로 덮어쓰지 말고 변경 전 버전/값을 확인한다. EKS teardown 시 이 SSM과 보존 state도 유지한다.
