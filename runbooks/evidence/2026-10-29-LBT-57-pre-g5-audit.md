> 역사 기록: 현재 3개 root/보안 수정/최종 실행 판정은 [prelaunch audit](2026-10-29-LBT-57-prelaunch-audit.md)를 따른다. source manifest는 최종 소스로 갱신했으므로 이 문서의 과거 실행 소스 해시로 해석하지 않는다.

# LBT-57 Warm Standby IaC 최종 audit

이 문서는 foundation 구현 패스 기록이다. 후속 ALB/Argo/CSI bootstrap 추가와 전체 diff 최종 판정은 [bootstrap audit](2026-10-29-LBT-57-bootstrap-audit.md)가 보완한다. 아래 당시의 bootstrap 미구현 항목은 후속 코드 준비로 대체됐지만 실제 적용·실환경 검증은 계속 미수행이다. source manifest는 두 root의 최종 실행 소스를 함께 식별한다.

2026-10-29 KST, Windows PowerShell / Terraform 1.15.8. Base/HEAD = 2b494893bb13fe75f10442868e039739e15648bb, branch feat/LBT-57-osaka-pre-g5. fetch 후 origin/main 일치. 미커밋 실행 소스는 [SHA256 manifest](2026-10-29-LBT-57-source-manifest.json)로 식별한다. 초기 문서-only 검토를 대체하며 D-24 v13과 사용자 Warm Standby IaC 구현 지시를 반영한다.

## 전체 변경 범위

- osaka/warm-standby: versions.tf/provider·S3 key, lockfile, variables.tf 입력, network-validation.tf guard, main.tf Infra/Data/IAM, outputs.tf 인수 참조, README와 tests 2개 전체.
- shared modules/vpc/main.tf·variables.tf: NAT 선택 입력(default=true 보존). modules/eks/outputs.tf: node SG 출력만 추가.
- runbooks README/operations 준비안: Warm Standby 확정 및 구현 현황 정합화.
- audit·validate/mock-tests 로그·source manifest. staged 변경 없음. tracked diff와 untracked 신규 파일 전체 검토. ignored .terraform은 provider/module 다운로드 의존성으로 lockfile과 아래 버전으로 재현한다.

## SSOT 추적성

| 요구사항 원문 | 구현 위치 | 자동 테스트 및 실제 결과 | 실환경 공백·판정 |
| --- | --- | --- | --- |
| [LBT-57](https://samsunglions.atlassian.net/browse/LBT-57) Warm Standby VPC/EKS/Data | root main.tf:1,12,39, variables.tf | init/fmt/validate PASS, full_module_composition Mock plan PASS | 실제 AWS plan/apply 미수행. 필수 운영 입력·bootstrap 남음 |
| [D-24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749) Cross-Region Replica/PITR | main.tf:23,39 source ARN·암호화·백업 보호 | replica_and_least_privilege 및 소스 backup/encryption 반례 PASS | 실제 복제/KMS/지원 조건 미확인, PITR 대체 자동화 미구현 |
| LBT-57 validate/plan·생성/정리 순서 | network guard와 resource dependencies, root README | validate 및 Mock plan 10/10 PASS | Mock을 실제 계정 plan으로 대체 판정하지 않음 |
| LBT-57 비용·Cleanup | main.tf:50-57, README 수명주기 | DB 보호 assertion PASS | 자원 생성 없음. 실제 비용·시험창·승인·잔존 자원 검증 미실행 |
| [LBT-56 #10824](https://samsunglions.atlassian.net/browse/LBT-56?focusedCommentId=10824) Secret/SA/Data 인계 | outputs.tf:1, main.tf:72-106 | exact Secret/KMS·cluster trust assertion, foreign Secret 반례 PASS | DSN Secret 내용/SPC·CSI 준비/실제 마운트 미검증 |
| [LBT-152/153 인계](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/45842435) Capacity·복구 경계 | root README와 operations 준비안 | 기존 본문·반환 댓글/인계 원문, 이번 최신 LBT57/D24/AWS Gate 직접 대조 | 앱 배포·Drill·RTO/RPO·Fencing 미실행 |
| 입력/권한 실패 | variables.tf:16,40,54,69,91, network-validation.tf:12 | overlap/outside/API /0/wrong key region/cold capacity 반례 PASS | 실제 AZ/class/quota·외부망 중첩·Pod capacity·IAM authorization 미검증 |

HTTP/Connector/Realtime API·DB migration·App runtime 구현은 변경 없음. owning App 계약 전체 재검토는 제외했고 App 차단/Reconciliation-only 기능을 이 root가 제공한다고 주장하지 않는다. 실제 지원/검증은 후속 경계다.

## 수정 전 findings와 처리

- F-01 High: base 03-data/main.tf:95, modules/rds/main.tf:1 신규 Primary 경로를 Osaka에 복사할 경우 Replica 요구 위반(코드 분석). 선보고 후 Replica 전용 main.tf:39로 분리, source/backup/encryption 테스트 PASS. 실제 API는 미확인.
- F-02 High: base 01-network/backend.tf:4, 02-cluster/main.tf:6, 03-data/main.tf:5 서울 state 고정. 선보고 후 Osaka 고유 key·단일 root 의존성으로 분리. 서울 remote-state 접근 없음.
- F-03 Medium: base VPC NAT 상시 생성과 RDS 삭제보호/최종 snapshot 생략의 무분별한 복제 위험. NAT 명시 입력, DB deletion_protection/prevent_destroy/final snapshot 보호 적용. 실제 비용 승인 별도.
- F-04/F-R1 Medium: 신규 main.tf:79 주변 trust가 namespace/SA만 제한해 타 cluster 동명 SA까지 범위 허용 가능(부모·독립 reviewer 코드 분석). 선보고 후 main.tf:81 cluster ARN 조건과 assertion 추가. 재검토 해결.
- F-05 Medium: 신규 CIDR 검사가 내부 중첩/범위 이탈을 거부하지 못함. 선보고 후 network_guard와 반례 2건으로 해결.

## 실패·보안·수명주기

network_guard가 VPC보다 먼저 실패한다. 공개 EKS API /0 및 공개 DB 차단, DB ingress는 node SG/5432. Secret은 단일 ARN·같은 계정/리전, KMS는 ViaService/SecretARN 조건이다. 소스 metadata만 읽고 password/DSN 값을 조회·출력하지 않는다.

부분 apply/timeout 후 동일 state와 AWS 실상태 조회, blind mutation 재시도 금지를 기록했다. Promote/PITR/역복제 후 이 root를 그대로 apply하지 않으며 Writer/state 재조정·lineage·기수락/UNKNOWN·Reconciliation을 확인한다. DNS만 되돌리는 rollback 금지. 활성 Writer/Replica/공유 DNS/state/KMS는 일괄 destroy하지 않고 snapshot/key 보존과 잔존 과금을 확인한다. 이는 운영 설계이며 실제 fencing 성공 증거가 아니다.

기존 EKS service SPOT/t3.small과 addon defaults는 유지돼 Osaka Capacity 적합성은 미실증. LBC/ALB·ACM·Istio·Argo·Secrets Store CSI/ASCP/SPC·Namespace·image pull Secret 설치는 root 범위 밖이며 Infra/Delivery가 별도 bootstrap 주체/revision을 확정해야 한다. PITR/역복제 자동화도 후속이다.

## 실제 실행 Evidence와 재현

- init -backend=false -input=false PASS. VPC 5.21.0/EKS 20.37.2/KMS 2.1.0, AWS provider 5.100.0 및 나머지 provider는 lockfile 참조. registry 다운로드만 수행, AWS 자원 생성 없음.
- fmt -check -recursive PASS, [validate PASS](2026-10-29-LBT-57-validate.log), [전체 Mock test](2026-10-29-LBT-57-mock-tests.log) **10 passed, 0 failed, 최종 skip 0**. README 명령으로 재현.
- composition 1건은 실제 local/upstream VPC/EKS graph를 mock AWS로 계획. standby 9건은 network/cluster outputs override로 DB/IAM·반례 분리. 실제 AWS IAM·quota·가격·KMS/DB/앱 검증이 아님.
- 초기 CIDR validation 구현 중 var 직접 참조 누락, 이어 locals 참조 순환으로 validate 실패와 0 pass/1 fail/8 skip 발생. resource precondition으로 수정 후 최종 10 PASS. 중간 Windows filter 경로 실행은 0건으로 근거에서 제외.
- upstream EKS resolve_conflicts deprecated 경고 3건 유지. 현재 validate/test 실패는 아니며 provider/module 업그레이드 시 재검토.
- 실제 AWS plan/apply, DB/네트워크/IAM simulation, Browser/SaaS Integration/E2E/Drill/RTO/RPO·과금 Cleanup은 모두 미실행. Mock을 실환경 증거로 확대하지 않음.

## 독립 리뷰와 판정

구현하지 않은 reviewer가 전체 diff·신규 root/test/README와 정확한 provider 5.100.0 공식 source schema를 대조했다. F-R1 수정 후 잔여 확인된 동작 결함 없음. reviewer main.tf SHA256 ACD0E7CC89C692D1B0C60B21EC3F1FDE3F46B5016996ED15F9612A854BE9C6D3, network-validation.tf 2A71087787AC43E68E7ADC217FEA4F033C77B85291810A952055A6E5D87DA3CD는 최종 실행 소스와 일치. EOF 빈줄 3건은 정리 후 diff --check PASS. reviewer가 실제 AWS/테스트를 독립 재실행하지 않은 한계가 있다. 부모가 원본 실행 출력·manifest·최종 diff를 별도 대조했다.

**판정: 비배포 Infra/Data IaC·로컬/Mock 검증 준비됨. LBT-57 전체/G5 실행 준비는 보완 필요.** 실제 운영 입력·AWS plan·bootstrap 구현/소유·비용 승인·실환경 증거가 남는다. 원격 push/PR/merge/배포/외부 메시지 없음.
