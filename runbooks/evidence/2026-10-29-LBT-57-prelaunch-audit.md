> 후속 사용자 확정: service Spot/관측 제외 반영과 최신 검증은 [Spot audit](2026-10-29-LBT-57-spot-audit.md)를 따른다. 아래는 이전 패스의 기록이며 현재 manifest는 후속 수정까지 포함한다.

# LBT-57 — AWS 적용 전 최종 준비 audit

2026-10-29 KST. 사용자 `PRE_MERGE_AUDIT.md` 전체 절차와 최신 Warm Standby 확정 요구에 대한 추가 검토. Base/HEAD/origin-main `2b494893bb13fe75f10442868e039739e15648bb`, branch `feat/LBT-57-osaka-pre-g5`, 실행 소스는 **미커밋**. [최종 SHA256 manifest](2026-10-29-LBT-57-source-manifest.json)가 tracked/unstaged/untracked 소스를 식별한다. staged/push/PR/배포 없음. ignored `.terraform`은 module/provider 캐시, `.local/osaka/pre-g5-final-20261029`는 미승인 로컬 입력 묶음이며 원문 비밀값 없음. 캐시는 lockfile/init로 재현한다. Helm 3.18.6은 공식 SHA 확인한 로컬 도구 경로를 사용했다.

## SSOT와 전체 변경 검토 범위

[D-24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749) **Warm Standby 확정**, [LBT-57](https://samsunglions.atlassian.net/browse/LBT-57)의 10/29 description, [LBT-56 인계](https://samsunglions.atlassian.net/browse/LBT-56?focusedCommentId=10824), [LBT-152/153 인계](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/45842435)를 기준으로 한다. 이번 패스는 LBT57/D24 원문 최신값을 직접 재조회했고 56/152/153은 앞선 직접 조회 인계와 연결했다. LBT59의 `8f53ed9` phase-contract proposal(S0/2/3/4/5)은 Review Draft이며 구현 완료나 확정 운영 정책으로 승격하지 않았다. 152/153 Done은 57의 준비 작업 전체를 막는 직접 선행으로 취급하지 않는다. Confluence/Jira 쓰기는 이번 패스에서 하지 않았다.

전체 diff는 Osaka foundation/bootstrap/prerequisites/preflight, shared VPC/EKS/RDS, Seoul03 backup opt-in, preparation/cost scripts와 테스트, runbooks 및 신규 evidence까지 포함한다. 앞선 foundation/bootstrap audit의 좁은 검토에서는 upstream EKS 관리자 접근 누락과 보안 버전을 놓쳤다. 이번 패스에서 실제 upstream module 구성과 공식 advisory까지 범위를 넓혀 수정했다. 과거 audit/log는 역사 기록이며 현재 3개 root의 성공 근거는 아래 **prelaunch** 로그다. 기존 manifest는 이번 소스로 갱신했다.

## 수정 전 findings와 조치

아래 항목은 수정 전에 사용자 commentary/독립 reviewer로 먼저 보고했다. 줄 번호는 발견 시점이며 최종 manifest로 수정 소스를 구분한다.

| ID/심각도·발견 위치 | 재현 조건 / 영향 | 수정과 필요한 회귀 검증 |
| --- | --- | --- |
| F-G1 High, modules/eks/main.tf:1–7 | upstream module의 implicit creator admin=false, access entries 비어 있음 → cluster 생성 후 Helm Unauthorized | stable same-account role access entry + AmazonEKSClusterAdminPolicy, bootstrap exec `--role-arn`; 실제 upstream composition의 principal/policy/scope와 empty/foreign/STS 실패 Mock 검사 |
| F-G2 Medium, modules/eks/main.tf:100–111 | EBS role trust에 cluster/ns/SA 제한 없음 → 다른 Pod Identity 연결로 권한 범위 확대 | 실제 cluster ARN/kube-system/ebs-csi-controller-sa 조건, composition assertion |
| F-G3 Low, warm-standby/variables.tf:8 | 긴 name으로 생성 role이 IAM 64자 초과 | name≤43, 43 통과/44 거절 Mock |
| F-S1 High, bootstrap/main.tf Istio pin | 1.30.6은 [ISTIO-SECURITY-2026-008](https://istio.io/latest/news/security/istio-security-2026-008/) 영향 | 1.30.7로 4개 chart pin/체크섬 갱신 후 정상 모드 lint/render |
| F-S2 Critical, bootstrap/main.tf Argo pin | chart7.7.0/app2.13.0은 [credential 노출 advisory](https://github.com/argoproj/argo-cd/security/advisories/GHSA-786q-9hcg-v9ff) 영향 | chart10.11.6/app3.5.6 고정, upstream tgz lock 갱신 및 실제 chart lint/render. 전체 container/transitive CVE 검사는 미수행 |
| F-RDS High, 실제 서울 source metadata / modules/rds/main.tf | source backup=0 → cross-region replica 생성 불가 | backup retention 입력을 shared RDS와 Seoul03에 추가. 기본0 보존, 승인 후7 opt-in만 준비. **실환경 blocker 미해결**, source=0 거절 테스트와 실제 metadata 기록 |
| F-P1 Medium, scripts/osaka_prepare.py:113 | 오래되거나 다른 DB/region/class 조회를 재사용하면 준비 상태 오판 | request binding, source ID/ARN, offering class/version, 1시간 freshness 및 반례 테스트 |
| F-P2 Low, scripts/osaka_prepare.py:148–176 | 잘못된 handoff를 늦게 발견하면 partial tfvars가 남고 재시도 차단 | 메모리에서 전부 검증 후 같은 부모 staging→rename, 경로 확인 cleanup; mismatch 후 목적지 미생성/정정 재시도 테스트 |

독립 reviewer `/root/review_lbt57`가 코드 수정 없이 전체 tracked/untracked 코드 재검토: 위 수정 확인, **추가 P0/P1/P2 없음**. 발견한 trailing whitespace/EOF 빈 줄은 부모가 정리하고 `git diff --check` 재통과했다. reviewer는 테스트/AWS 호출을 하지 않았으며 실행 증거·최종 문서/manifest 연결은 부모가 별도 검토했다. reviewer가 검토한 prepare/cost SHA는 각각 `8E2714AC7EDC78770CF143F50A5BFF0DBA2912D63998D50039783CCD70A82EAD`, `EA318C8DD1D1664371020C91D5342ADE324CDA6CB796FCDD0370ABEB14A24A8C`이다.

## 요구 → 구현 → 테스트 → 실제 evidence

| 요구와 구현 | 자동 실행 / evidence | 실환경/잔여 범위 |
| --- | --- | --- |
| Warm Standby VPC/EKS/encrypted private cross-region replica, shared-module 재사용 | foundation main/guard/variables/outputs; [15개 Mock plan](2026-10-29-LBT-57-prelaunch-tests.log) 전체 composition 포함 | 실제 AWS plan/apply 없음, 복제/lag/장애/Single Writer/PITR 검증 없음 |
| 별도 state/account/region, 정확한 Secret/KMS/Pod Identity | 세 root provider/account allowlist와 고유 key, source Seoul alias, Secret ARN 한정 및 ViaService/context 조건; foundation/ bootstrap 실패 조건 tests | bucket metadata는 조회, 실제 state read/write/lock·IAM/KMS authorization·quota/launch capacity는 미검증 |
| 운영 prerequisite 참조 준비 | 전용 role, KMS2개, Secret metadata, ACM DNS 요청, WAF count/block; [4개 Mock plan](2026-10-29-LBT-57-prelaunch-tests.log) | Secret version 없음, DNS record/ACM ISSUED·WAFassociation 실제 검증 없음 |
| ALB/Argo/Istio/CSI bootstrap | [6개 Mock plan](2026-10-29-LBT-57-prelaunch-tests.log), [10 chart strict lint/render](2026-10-29-LBT-57-prelaunch-render.log), upstream8개 tgz 기존 lock 대조 PASS | 실제 API/admission/Pod scheduling/CSI mount/TLS/ALB health 없음. Helm apply 자체는 이 SHA lock 강제 안 함; 실행 직전 재검증 필요 |
| source backup 활성화 준비와 Seoul default 보존 | shared RDS backup0 default + Seoul03 explicit opt-in; [Seoul validate 및 3개 Osaka validate](2026-10-29-LBT-57-prelaunch-validation.log) | source 변경 plan/실제 update 없음. opt-in7 승인 시 후속 Seoul 실행에도 입력을 유지해야 하며 default0로 되돌리지 않도록 변경 관리 필요 |
| metadata 조회·입력 단계 일치·실패/재시도 안전성 | [15개 Python unittest](2026-10-29-LBT-57-prelaunch-preparation-tests.log); full-state/foreign identity/권한API/Secret값API/SA불일치/동일폴더덮어쓰기/경로탈출/오래된조회 거절 | subprocess AWS 호출은 unit test에서 Mock; 별도 실제 metadata 조회는 아래 JSON. 테스트 fixture를 실제 운영 검증으로 쓰지 않음 |
| 입력 미승인/실제 backup0 차단 | [blockers JSON](2026-10-29-LBT-57-prelaunch-blockers.json): 예상 exit1, deployment_authorized=false; ignored 로컬 package 생성 | allowlist/4개 결정 미승인 및 backup0를 남겨 거짓 PASS 방지. flag는 배포 승인 아님 |
| 비용/운영 결정·생성/정리 절차 | [Pricing read-only subtotal](2026-10-29-LBT-57-cost-subtotal.json), 세 root README, [사용자 결정 목록](../operations/aws-osaka-user-decisions.md) | 부분 소계만 조회, 전체 예산·기간·중단/정리 책임 승인 전 |

최종 환경 Windows PowerShell, Terraform1.15.8/AWS5.100/Helm provider2.17/Helm CLI3.18.6/Python3+PyYAML6.0.3. Osaka fmt-check3개 및 git diff-check 통과. Mock **25개(4+15+6)**, preparation unit **15개**, chart **10개** 각각 통과. chart runner 내부에서도 bootstrap6 Mock을 재실행했다(별도의 새 테스트 수로 중복 집계하지 않음). skip 없음. 개발 중 HCL 구문 오류와 plan-unknown assertion을 수정했고, Windows slash filter가 0개를 실행한 시도는 evidence로 인정하지 않았다. 이후 무필터 전체 테스트를 통과했다.

## 실제 읽기 전용 조회

[metadata JSON](2026-10-29-LBT-57-readonly-inventory.json), UTC 01:41:22(10:41 KST): account299311846289, profile labbit-admin3. 실패 조회0. source PostgreSQL16.9/암호화/MultiAZ/backup0, Osaka EKS cluster 없음·1.36 STANDARD_SUPPORT, AZ/instance/replica offering, VPC CIDR, ACM/WAF/Secret metadata 목록, 팀 state bucket 위치/ap-northeast-2·AES256·versioning Enabled를 확인했다. DSN/Secret value/password/state는 조회하지 않았다. 신규 자원 생성/변경/삭제, real backend init, 실제 Terraform plan/apply, helm install/upgrade, kubectl mutation은 **0회**. metadata는 관측 시점 증거로만 보관하며 실행 전 다시 조회한다.

## 실패·보안·수명주기와 판정

기본 Ingress=null, Argo ClusterIP·앱 auto-sync 없음, Secret file-only 계약, node-wide CSI/ASCP, CNI→istiod→gateway 의존성을 유지한다. WAF Count는 업무 차단이 아니다. LBT59가 앱 mount/injection/SA create=false, backend file DSN, Web1/Backend1/WorkerOff, 업무API·WSS·Mutation 차단과 control-only/reconciliation 경계를 연결해야 한다. 이 코드는 Fencing/앱 제품 동작을 제공하지 않는다. Argo/Istio의 알려진 결함 수정은 전체 보안 인증이 아니다. LBC 공식 policy의 wildcard 조회/일부 광범위 변경, admin role·source KMS 권한은 IAM owner 실환경 검토가 남는다.

동시 상태 변경은 backend lock 적용 후에만 실행하며 현재는 write/lock 검증하지 않았다. timeout/부분 apply는 같은 state/실제 자원 대조 후 처리한다. Helm atomic은 전체 rollback이 아니다. Ingress/실제 ALB·target·SG 정리 확인 후 controller를 제거한다. CRD/namespace, ENI/EIP/NAT/EBS/snapshot/log 잔존과 비용을 확인한다. KMS/Secret/replica prevent_destroy·RDS deletion protection/최종snapshot 때문에 무조건 destroy하지 않으며 보존/폐기는 별도 승인한다. Promote/failback 이후 기존 Terraform을 blind reapply하지 않는다. 고객망 비중첩·capacity/Pod slots·egress·source backup update·실제 secret mount·회전·복제·재해 복구는 승인된 실환경 검증 대상이다.

**판정:** 사용자 입력 없이 가능한 조회·코드·Mock/렌더·입력 조립·운영 인계 준비 범위를 마쳤다. source backup0 및 [사용자 결정/제공 항목](../operations/aws-osaka-user-decisions.md)은 열린 외부 조건이다. **배포 가능/PR 가능/G5 통과/LBT-57 전체 완료를 판정하지 않는다.** 실제 실행 승인도 받지 않았고 실행하지 않았다. 사용자 답 이후 입력 반영·최신 metadata/실제 plan 검토가 필요하다.
