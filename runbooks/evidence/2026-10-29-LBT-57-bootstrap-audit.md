> 역사 기록: 현재 3개 root/보안 수정/최종 실행 판정은 [prelaunch audit](2026-10-29-LBT-57-prelaunch-audit.md)를 따른다. source manifest는 최종 소스로 갱신했으므로 이 문서의 과거 실행 소스 해시로 해석하지 않는다.

# LBT-57 bootstrap 및 전체 미커밋 변경 audit

실행일 2026-10-29 KST. Windows PowerShell, Terraform 1.15.8, Helm 3.18.6, Python 3/PyYAML 6.0.3. 저장소 ktcloud4-SL/labbit-infra, branch feat/LBT-57-osaka-pre-g5, base=HEAD=`2b494893bb13fe75f10442868e039739e15648bb`. staged 변경 없이 tracked diff + untracked 신규 파일 전체를 검토했다. tested source는 [SHA256 manifest](2026-10-29-LBT-57-source-manifest.json)의 두 Osaka root·공유모듈·운영문서다. [foundation audit](2026-10-29-LBT-57-pre-g5-audit.md)를 보완하며, 당시 bootstrap 미구현 표기는 이번 비배포 코드 준비로 대체한다.

## 요구사항과 SSOT

- 사용자: Warm Standby 기준, 진희님 코드의 ALB/Argo/CSI bootstrap 준비, **실제 AWS 적용 없이 검증**, 필요한 운영 입력 정리. 전략 재선택은 요구사항이 아니다.
- 직접 재조회: [LBT-57](https://samsunglions.atlassian.net/browse/LBT-57) updated 10/29 09:35:14, [D-24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749), [LBT-56 #10824](https://samsunglions.atlassian.net/browse/LBT-56?focusedCommentId=10824) updated 10/28 15:44, [LBT-152 #10895](https://samsunglions.atlassian.net/browse/LBT-152?focusedCommentId=10895) updated 10/29 09:45:26 및 LBT-153 #10875 updated 10/28 21:40:34. 과거 댓글의 전략 미확정은 D-24 v13으로 대체한다.
- 신규 인수 초안 직접 확인: [LBT-59 S0~S5 계약](https://github.com/ktcloud4-SL/labbit-gitops/blob/8f53ed9/environments/aws-osaka/proposals/LBT-59-osaka-delivery/handoff/warm-standby-phase-contract-20261029.md), blob `f9454804b01face76276cf2a9ac85226867988ea`. Proposal이며 승인된 실행 정책이 아니다. S0 상시 최소 서비스/업무 차단, S2 Control-only, S3 Reconciliation, S4 업무 개방 분리·Fencing 책임을 이 IaC가 대체하지 않음을 확인했다. PR89 0 replica sentinel은 Warm Standby 가동 증거가 아니다. 이번에도 GitOps/앱 코드·Root/Argo Sync는 변경하지 않았다.
- 진희 서울 코드: base의 seoul/02-cluster/helm.tf·alb.tf·secrets.tf, 서울 CSI runbook, shared VPC/EKS producer/output 및 호출자. CONTRIBUTING.md의 Secret 금지·담당자 리뷰·브랜치 규칙 확인. 추가 AGENTS/TESTING 없음(이전 전체 검색). 개인 PRE_MERGE_AUDIT.md 원문을 이번 pass에서 다시 읽었다.

HTTP/Connector/Realtime API·DB physical schema/App runtime 구현은 변경하지 않았다. 관련 App 안전 경계를 LBT56/새 인수 초안으로 대조했지만 App 전체 코드 감사/실행은 범위 밖이다. Notion/Pages는 owning SSOT가 아니어서 이번 pass에서 사용하지 않았다. Jira/Confluence는 읽기만 했고 상태·댓글·원문 수정이나 외부 메시지 전송은 없었다.

## 전체 변경 파일·목적·경계

| 파일 묶음 (개별 전체 목록은 source manifest) | 변경 목적과 영향 경계 |
| --- | --- |
| warm-standby versions/variables/network-validation/main/outputs, lockfile, tests 2개, README | 기존 VPC/EKS/Replica/Backend IAM 준비 전체 재대조. 이번 outputs에 cluster CA만 추가하여 bootstrap 인계. foundation 테스트 10건 재실행 |
| shared modules/vpc/main.tf·variables.tf, modules/eks/outputs.tf | NAT 입력(default=true로 기존 호출자 보존), node SG 출력. 기존 foundation audit finding 해결·호출자 영향 재확인 |
| bootstrap versions.tf·lockfile | 독립 Osaka S3 key, approved account, Helm provider 명시 Osaka token. 실제 backend 연결 미실행 |
| bootstrap variables.tf·routing.tf | cluster/Secret/namespace 입력 검증, default absent optional ALB entry. source/destination state의 값 일치 검사는 운영 인계 |
| bootstrap main.tf·iam.tf·outputs.tf | controller/Argo/CSI/ASCP/Istio 순서, LBC Pod Identity와 공식 IAM tag guard, file-only SPC 및 후속 Delivery 참조 |
| bootstrap policies/alb-v2.8.1.json | 공식 원본 vendoring. 해시로 식별. 원본 wildcard 권한의 잔여 범위를 README에 명시 |
| bootstrap charts/backend-contract 및 charts/alb-entry의 Chart.yaml·values.yaml·templates 각 3개 | Namespace 내 SA/SPC와 Istio 앞 optional Ingress. DNS·raw Secret·App 없음 |
| bootstrap tests/bootstrap.tftest.hcl·tests/render.py·charts.lock.json | Mock 경계·실패 입력 6 run, 실제 chart lint/render·다운로드 SHA 검사. 각 chart 자체 실행은 아님 |
| bootstrap README, warm-standby README, runbooks/operations/aws-osaka-pre-g5.md, runbooks/README.md | 운영 입력·생성/실패/정리·미구현 책임 정리. 인계 초안과 범위 대조 |
| foundation/bootstrap audit·validate/mock/render 로그·manifest | 실행 결과/소스/제한 연결. Evidence는 source manifest 대상에서 제외해 자기참조를 피함 |

ignored .terraform은 lockfile의 provider 및 foundation upstream module 다운로드 의존성이다. Helm zip은 workspace tmp/lbt57-tools에만 존재하며 공식 zip SHA256 검증 후 사용했다. 런타임 절대 경로는 개인 환경에만 해당하며 재현에는 PATH 도구와 PyYAML만 필요하다. 테스트는 임시 폴더에서 차트를 렌더한 뒤 제거하며 개인 helper·실제 credential·kubeconfig에 의존하지 않는다.

## 요구사항 → 구현 → 검증

| 요구사항·원문 | 구현 파일·라인 | 자동 검증 및 실행 결과 | 실환경 Evidence / 공백·판정 |
| --- | --- | --- | --- |
| LBT57/D24 Warm Standby Infra/Data | warm-standby/main.tf, network-validation.tf, outputs.tf | foundation fmt/validate·Mock plan 10 PASS | 실제 계정 plan/apply·복제/KMS/DB 연결 없음. G5 전 코드 준비 범위만 |
| 사용자 서울 bootstrap 재사용 | bootstrap/main.tf:1,24,41~83 | 서울 LBC1.8.1/Argo7.7.0/Istio1.30.6 보존. bootstrap_contract 및 10 chart lint/render PASS | 운영 버전 보안/호환 승인·API admission·controller webhook·실제 배치 미검증 |
| LBT56 Secret/SA/SPC 인계·원문 공유 금지 | variables.tf:36~59, main.tf:83, local backend-contract chart | ARN/namespace 전달 assertion, foreign Secret·shared namespace 반례, file-only SPC/credential material 부재 렌더 검사 PASS | foundation 참조와 실제 동일성, raw DSN 형식, IAM/KMS·CSI mount 미검증 |
| CSI Pod Identity·버전 고정 | main.tf:14~21 및 versions.tf:22 | token audience, ASCP install=false, CSIDriver 1개/node-wide DS 렌더 검사 PASS | Pod Identity Agent·EKS Auth 통신·rotation/앱 재시작 실환경 없음 |
| ALB cluster 소유권·TLS 진입로 준비 | iam.tf:4~37, routing.tf:1~30, alb-entry/templates/ingress.yaml | trust/tag guard assertion, default ingress 0, optional 1, 서울 cert 거부, ip/15021/Service 대상 렌더 PASS | ACM ISSUED/SAN·WAF/서브넷/VPC/AZ·AWS IAM authorization·ALB target/TLS 실측 없음 |
| LBT56/152 비배포·DNS/Argo Sync 금지 | ClusterIP values, optional ingress, no Application/DNS resource | 렌더에 public Service/Apps/external-dns 없고 SSA/raw token 없음. 코드 전체 no actual apply 확인 | LBT59의 GitOps credentials/Root/VS·앱 주입/injection/fencing은 후속. S0~S5 기능 제공 아님 |
| 사용자 운영 입력 정리 | bootstrap/README.md 입력표·수명주기 | 부모+독립 reviewer가 producer/consumer·Secret/SA/CA 출력·로그와 대조 | 실값·capacity/비용·G4/G5 승인 미확정. 전략은 확정 |

## 수정 전 findings와 해소

아래는 서울 소스를 Osaka로 그대로 복사하는 경우의 코드 분석 finding이며, 실제 운영 사고가 재현됐다는 주장이 아니다. 구현 전에 사용자에게 심각도/위치/조건/영향/회귀 방향을 보고했다.

| ID·심각도 | base 파일·라인 / 조건·영향 | 수정·회귀 및 상태 |
| --- | --- | --- |
| B01 High | seoul/02-cluster/secrets.tf:57~85 — raw GHCR/SSH credential을 읽어 K8s Secret으로 만들면 Terraform state에 값 저장 | 해당 resource/data 미복사. ARN-only SPC, out-of-band credential 인계. 원문 credential 부재 렌더 검사 PASS |
| B02 Medium | seoul/02-cluster/helm.tf:11 — token 명령에 region 없으면 AWS 기본 리전 영향 | bootstrap/versions.tf:22 Osaka 명시. provider 소스 대조, Seoul endpoint 반례 PASS. 실제 CLI token은 호출하지 않음 |
| B03 Medium | runbooks/operations/aws-seoul-runbook.md:82 — ASCP mutable main installer 재실행 시 내용 변동 | CSI/ASCP 버전 및 QA tgz hash 고정, duplicate CSI 차단/audience/DS 렌더 PASS. Helm apply의 digest 강제는 별도 한계 |
| B04 High | seoul/02-cluster/alb.tf:28 — allow_overwrite DNS validation 복사 시 공유 DNS 덮어쓰기 | DNS resource 미복사. 기존 승인 ACM/WAF 참조, optional Ingress만. 서울 cert 거부/기본 미생성/DNS 미포함 검증 PASS |

foundation F01~F05/F-R1 해소는 기존 audit와 10건 회귀 결과로 재확인했다. 이번 independent review에서 confirmed 추가 결함 없음. ALB webhook9443 SG 누락 의심은 upstream EKS recommended rule 존재로 기각했다. 구현 중 공식 Helm checksum 응답이 byte[]여서 문자열 Split이 실패한 초기 준비 오류가 있었으며, 파일 저장 후 SHA를 읽어 대조하여 해결한 뒤 Helm을 실행했다. 검증 PASS 기록은 수정 후 실행이다.

## 실패·보안·수명주기

- 입력: 승인 계정/Osaka endpoint/CA marker·namespace·Secret account 및 optional routing 참조 검증. 누락 필수 Terraform 변수는 입력 오류. CA 신뢰성·동일 VPC/다중 AZ·cert SAN/ISSUED는 실제 조회가 필요하며 형식 검사로 대체하지 않음.
- 소유권: foundation Backend association·DB/infra vs bootstrap LBC association·Helm SA/SPC 분리. Namespace는 create_namespace로 생성하고 Helm uninstall 후 남을 수 있음. 기존 namespace/release/SPC가 있으면 소유권을 확인하고 무조건 takeover하지 않음. 앱 SA create=false, 명시적 sidecar injection 인계.
- 실패/재시도/재시작: Helm atomic/timeout은 cluster-wide rollback 아님. CRD·namespace 및 controller가 만든 외부 ALB 잔존 가능. 동일 state/name으로 실제 release/Pod/state/AWS 상태를 대조한 뒤 재시도. 응답 유실은 성공으로 판정하지 않음. 실제 부분실패·retry·restart 주입은 미수행.
- 정리: Ingress 제거 → 실제 ALB/target/SG 정리 확인 → controller/Identity → foundation. finalizer·CRD/namespace·ENI/NAT/DB snapshot/KMS 보존을 별도 확인. 단일 destroy 성공을 과금 종료 증거로 삼지 않음. 이번 자원 생성·cleanup 자체는 없음.
- 보안: LBC trust와 기존 tag guard를 제한했지만 공식 IAM의 모든 mutation을 cluster tag로 막는 정책은 아님. broad read/일부 mutation IAM 검토 필요. Secret values와 repo SSH token은 IaC 제외. file-only SPC여도 kube-system CSI 권한과 운영 RBAC/rotation은 실환경 검토 대상. Argo 초기 admin credential 회전·접근 제한 후속.
- consumer/외부 정합성: 플랫폼 노드 nonzero와 배치 label 일치. actual Pod slots·CPU/memory·surge·chart compatibility·image pull/egress 미확인. Replica read-only는 앱 업무 차단/fencing 구현이 아님. ALB ingress는 Gateway/VirtualService·Backend 안전 관문을 생성하지 않는다. S0~S5 실행/accepted-inflight/단일 Writer/Mutation 재개는 별도 검증.
- 동시성: S3 state lock/단일 state 실행자·GitOps와 Helm 리소스 중복 관리 방지 필요. Argo Root/apps를 생성하지 않아 이 코드 자체의 auto-sync 경합 없음. PTY/session/채널 lifecycle은 이 IaC 변경에 해당 없음. Terraform 실제 locking·동시실행 검증은 미수행.

## 실제 실행과 제한

- foundation [validate](2026-10-29-LBT-57-validate.log), [Mock tests](2026-10-29-LBT-57-mock-tests.log): 10 PASS / 0 FAIL / 0 skip. 모듈 override 경계와 전체 VPC/EKS composition 경계를 구분. upstream EKS resolve_conflicts deprecation warning은 보존됨.
- bootstrap [validate](2026-10-29-LBT-57-bootstrap-validate.log), [Mock tests](2026-10-29-LBT-57-bootstrap-mock-tests.log): 6 PASS / 0 FAIL / 0 skip. 정상·기본 ingress0·optional ingress1·서울 endpoint/cert·타 계정 Secret·공유 namespace 반례 포함. 예상 validation rejection은 실패 테스트가 아닌 expect_failures PASS다.
- [Helm render](2026-10-29-LBT-57-bootstrap-render.log): 정상 checksum 검사 모드에서 upstream8+local2 lint --strict/template PASS. Mock plan의 values를 직접 사용. chart SHA를 임의 갱신하여 검사 생략하지 않음. Helm rendering은 실제 controller/Pod 기동 검증이 아니다. apply 시 immutable artifact 강제는 없음.
- fmt -check 두 root, 최종 diff --check PASS. tracked CRLF 변환 경고는 내용 결함 아님. 코드/문서의 절대 경로와 상대 링크·source manifest를 최종 대조.
- **실제 AWS/K8s API 호출 plan/apply/helm install/upgrade/kubectl apply 없음.** provider/chart 다운로드 HTTPS만 수행. 실제 backend/state·IAM simulation·EKS scheduler/admission·CSI mount·ALB/WAF/TLS·DB replica/promotion·App E2E/Drill/RTO/RPO/Fencing/비용·cleanup은 전부 미실행. 실행하지 않은 별도 테스트 suite를 존재하거나 PASS한다고 주장하지 않는다.

## 독립 리뷰와 판정

구현하지 않은 reviewer `/root/review_lbt57`가 동일 base·전체 diff·신규 bootstrap·foundation 교차 경계와 최종 문서/저장 로그를 두 차례 확인했다. confirmed 잔여 결함 없음. reviewer fingerprint: bootstrap main.tf `6D12918DCB8878B9841F257A3A9B2643FF04DBBAEDAA2024E6FC49AEA80C88B8`, iam.tf `E38967E3FBB0359BF26332C400269493C6B357E9E6DFDEDAE97361945A721126`, routing.tf `9C5E83010008F7BBFD1119B1B3B50B3D51555DF44F88665CD8D089CA828AC3B3`, 최종 README `FB06362FA651E0ACD04079483EAB1A003886F02EA644866D86B9F0799DF35DEC`. 실제 테스트를 독립 재수행하지 않은 한계가 있다. 부모가 원본 실행·최종 audit·manifest를 추가 대조했다.

**판정: 요청한 G5 전 비배포 bootstrap 구현·로컬/Mock 검증·운영 입력 정리 범위 준비됨.** LBT-57 전체 완료·실제 운영 적용 가능·G5 GO는 미판정/보완 필요다. 실제 실값·보안/호환/용량 검토·담당자 승인 및 실환경 검증이 남는다. 원격 push/PR/merge·배포·외부 메시지는 수행하지 않았다.
