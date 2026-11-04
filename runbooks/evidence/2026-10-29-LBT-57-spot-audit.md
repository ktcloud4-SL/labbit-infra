# LBT-57 — service Spot / 전용 관측 제외 반영 audit

2026-10-29, Windows PowerShell / Terraform1.15.8 / Python3. 사용자 `PRE_MERGE_AUDIT.md`를 다시 전체 읽고 적용했다. Base/HEAD=2b494893bb13fe75f10442868e039739e15648bb, feat/LBT-57-osaka-pre-g5, 전체 변경은 미커밋. 이전 [prelaunch audit](2026-10-29-LBT-57-prelaunch-audit.md)의 3개 root/shared module/보안/수명주기 검토를 유지하며 이번 delta를 전체 diff의 producer/consumer와 다시 대조했다. 최종 [source manifest](2026-10-29-LBT-57-source-manifest.json)는 현재 파일 해시를 식별한다. 과거 실행 로그를 현재 수정 소스의 재실행으로 주장하지 않는다.

## 최신 요구·범위

직접 사용자 확정: Osaka service Spot, 전용 관측 노드/스택 제외, 실제 AWS 적용 금지. 직전 합의한 platform2*t3.medium On-Demand/service1*t3.medium과 Argo platform통합을 반영한다. [D-24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749)은 Warm Standby 확정, 실제 상시 자원 규격은 별도 결정이므로 충돌 없음. 최신 D24/LBT57 및 플랫폼 문서는 같은 대화에서 직접 조회했으며 이번은 그 위의 직접 사용자 구성 결정 반영이다. 공개 HTTP/WSS/DB schema/runtime 계약 변경 없음. CONTRIBUTING을 재확인했고 관련 소유자 리뷰·push/PR/merge/배포 승인은 수행하지 않았다.

검토 범위는 tracked/unstaged/untracked 전체 source 목록(최종 manifest), foundation/bootstrap/prerequisites/preflight/shared VPC/EKS/RDS/Seoul03, preparation/cost 도구·테스트·문서다. 이번 실제 수정은 foundation main+composition fixture+capacity 검증기, preflight 선택 기록, inventory instance type 조회, cost 도구/테스트와 인계 문서다. 공유 EKS의 기존 Seoul 인스턴스/Spot 기본값은 변경하지 않았다. bootstrap/prerequisites 구현은 변경하지 않았으므로 동일 source의 기존6+4 Mock/10 chart 로그를 재사용하며 새 실행 수로 집계하지 않는다. ignored 캐시 역할과 lock 재현은 기존 audit와 동일, 새 ignored `.local/osaka/spot-selected-20261029`는 미승인 참조 패키지이며 Secret 값 없음.

## 수정 전 findings

| 심각도/위치 | 재현·영향 | 수정/회귀 |
| --- | --- | --- |
| F-SP1 Medium warm-standby/main.tf:23–24 | 새 선택에도 service t3.small/ON_DEMAND 유지 → 잘못된 사양/구매방식 | 사용자에게 먼저 보고 후 t3.medium/SPOT로 수정. 실제 upstream nodegroup Mock plan resource 검사 |
| F-SP2 Medium scripts/osaka_cost.py 기존 specifications service 항목 | 실제 선택과 다른 small On-Demand로 비용 계산 | Spot 실제 API와 선택 AZ 최신 단가 범위, 사양 명시·미래보장 아님 표시, 가격 누락 거절 |
| F-C1 Medium scripts/osaka_cost.py:34–48(발견 시점) | 같은2/1/0/0 수량에서 --config의 NAT/DB class/MultiAZ를 바꾸면 고정 저가 요금 출력 | reviewer finding을 사용자에게 보고 후 singleNAT/dbmicro/SingleAZ 일치 guard. 3개 반례에서 가격 API 호출 전 실패 검사 |

## 추적성과 실제 실행

| 요구 | 구현/자동 검사 | 실제 evidence·한계 |
| --- | --- | --- |
| platform2 medium OD/service1 medium Spot | foundationmain, composition fixture와 tests/capacity.py: `aws_eks_node_group` 실제 planned resource의 instance_types/capacity_type/scaling_config 검사 | [capacity 로그](2026-10-29-LBT-57-spot-capacity-tests.log) PASS. 내부 foundation 전체15 Mock plan PASS. 실제 노드 생성/Spot 확보는 미검증 |
| 관측0/gitops0, Argo platform통합 | example desired0와 실제 planned nodegroup 일치 검사, bootstrap 기존 platform selector·관측 helm_release 없음 | 실행 노드0이나 group 정의는 유지(max1). 관측 chart/새 모니터링 자원 생성 없음. 실제 scheduling은 미검증 |
| 정확한 선택 단가·거짓 저가 방지 | cost guard, 선택AZ 최신가격, 미조회 가격 실패; tests/test_osaka_cost.py 4개(하위 모델변경3반례 포함) | [19 unit tests](2026-10-29-LBT-57-spot-unit-tests.log) PASS = 기존 preparation15 + cost4, skip0. unit subprocess 가격 조회는 Mock |
| 실제 가격 재조회 | Pricing GetProducts + EC2 DescribeSpotPriceHistory read-only | [Spot 단가 JSON](2026-10-29-LBT-57-spot-cost.json), 3a/3c .0225/.0208 USD/h. 선택소계 .3439~.3456/h; forecast/fullbill/상한 아님 |
| 기존 역할/Secret/state 경계 유지 | preparation 기존15 반례 재실행, 새 ignored 입력 묶음 생성 | tfvars 생성만, deployment_authorized=false 유지. actual prerequisite/Foundation output 없으므로 가짜 입력으로 다음 root 채우지 않음 |
| Terraform 유효성 | fmt-check + validate | [validate 로그](2026-10-29-LBT-57-spot-validate.log) PASS. git diff-check도 최종 확인. real backend init/real plan/apply 없음 |

독립 reviewer `/root/review_lbt57`는 파일 수정·AWS 호출 없이 전체 코드 delta와 기존 경계를 읽고 F-C1을 찾았다. 부모가 수정·회귀 테스트를 실행하고 reviewer에게 재확인을 요청했다. 재확인 결과 F-C1 해결, 추가 P0/P1/P2 없음. reviewer는 테스트/API 실행 없이 코드를 검토했고 실행 검증은 부모가 수행했다. 실행 evidence 및 문서/manifest 연결은 부모 두 번째 패스에서 확인했다.

## 실패/보안/수명주기·잔여 조건

Spot은 전체 회수 및 대체 용량 부재 시 service 중단이 가능하며 자동 On-Demand fallback 없음. min=1은 실제 Spot 확보 보장이 아니다. 플랫폼 통합으로 Argo 자원 사용·Pod slots·Istio/CSI/controller rollout·DaemonSet 부하를 실제 검증해야 한다. 전용 관측 제외는 DB replica lag/Health 판정 생략을 뜻하지 않는다. 더 높은 부하/장애 후 확장은 현재 desired3대만으로 보장하지 않는다.

Pricing 코드는 AWS 읽기 API만 호출하며 실패·누락 시 보고서를 생성하지 않는다. Spot rate는 관측 시점으로 한정하며 월 환산을 고정 청구액으로 표시하지 않는다. 현재 model 외 NAT/DB/노드 수 변경은 재검토 요구. 기본 Ingress null/ACM DNS·Secret 원문·앱 sync 미생성, KMS/Secret/RDS 보존, ALB finalizer/CRD 잔존·Promote 후 blind apply 금지 등 기존 audit 경계는 그대로다. state lock/write, 권한/KMS grant, quota/실제 Spot 수용량, CSI/앱/API/WSS/복제/DR 등 실환경 검증은 하지 않았다.

사용자는 서울 철거 후 다음 생성에 backup7일 반영을 선택했지만 이번 서울 코드 default0는 보존했고 실제 DB 변경도 없음. 재생성 전7일 입력·삭제 데이터/snapshot 보존 확인을 총정리에서 다시 안내한다. capacity 선택이 예산·기간·접근CIDR·DNS/credential·G5/apply 승인을 뜻하지 않는다. 외부 메시지·push·PR 없음.

**판정:** 요청한 비배포 구성 변경 및 로컬 검증 범위만 판정한다. 실제 AWS 배포 가능/전체 LBT57 완료를 판정하지 않는다. 독립 재검토에서 F-C1 해결을 확인했고, 최종 manifest/source hash 및 전체 diff-check를 확인했다. 요청한 코드 구성·로컬 검증 범위는 충족했으며 실제 배포 승인은 계속 보류한다.
