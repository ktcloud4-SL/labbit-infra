# LBT-57 final pre-merge audit — Draft 공유 범위

2026-10-29. 사용자 PRE_MERGE_AUDIT 전체를 읽고 아래 범위로 수행했다. **Draft PR 공유 가능 / merge·AWS 적용·LBT-57 전체 완료 판정 아님**. 사용자 승인 범위는 reply초안 + audit 후 DraftPR이며 채널메시지전송/AWS/DB/DNS/Argo 변경은 없다.

## 버전과 전체 범위

Repo ktcloud4-SL/labbit-infra, branch feat/LBT-57-osaka-pre-g5, base/HEAD/origin-main `2b494893bb13fe75f10442868e039739e15648bb` 일치(fetch확인). 이 base부터 전체 staged/unstaged/untracked 변경을 검토했다. 최종 실행 source는 source-manifest 각 SHA256으로 고정하며 commit은 이후 동일 source를 기록한다. gitignore된 `.local`의 실제 전체Mockplan과렌더, .terraform modulecache/provider, tools는 로컬실행 의존이며 민감 가능 원본 전체plan을 PR에 올리지 않는다. 필요한 root lockfile/Charts hashes 및 non-secret 재현소스는 포함한다. 전체 변경 파일별 hash·분류는 manifest를 따른다.

## 수정 전 findings / 재검증

- F1/P2 worker-code-audit.md:52가 repo외부 outputs/REPORT 및 동봉되지 않은 raw/harness를 참조해 PR만으로 재현/근거검토불가. 사용자 수정전보고후 `worker-local-20261029/`에 원본harness/runner/samples/log/exactofflineprofile/README/manifest를 포함하고 링크정정. 독립reviewer가6파일hash와raw수치재계산/재현절차를 검토해 해결확인.
- F2/P3 warm-standby/tests/{composition,standby}.tftest.hcl recursive fmt 실패. 사용자보고후 fmt로정리, 해당root fmt/validate/16Mock 재실행PASS. Windows diff바이너리부재로 `fmt -diff`표시도초기실패했으나 소스문법/테스트실패아님. 원래 실패를 숨기지 않음.
- 이전 R1/R2 Backend자원·RollingUpdate예산 위험은 workload1000m384/512/Recreate계약+annotatedfixture+별도localGitOps구현으로 검증. **실제GitOps수정은이InfraPR에포함안됨**; remote commonchart인수/수정과서울회귀는미완료,배포차단조건.
- 최종 staged diff에서 새 파일16개의 EOF 빈줄 경고(P3)를 추가 확인해 trailing blank line만 정리했다. AWS schema JSON 의미/원본 로그 메시지는 변경하지 않았으며 manifest는 정리후 bytes로 갱신했다.
- 새 P0/P1/P2 구현결함 미확인. 전체검증 범위/후속조건을 낮추지 않음.

## 최신 SSOT / 요구사항 추적

이번조회: Jira57본문/댓글0(updated10/29 09:35KST),56본문/댓글10824,59/60최신댓글(10923/10926 포함17:12KST),ConfluenceD24v13/152·153인계v29/보안v12. GitOps원격PR89최신인계436d532의설정차이는Jira최신댓글로확인,해당remote전체diff새리뷰는이번Infra범위아님. 기존localGitOps9d04649기반변경과원격반영을혼동하지않음.

| 요구/원문 | 구현·테스트 | 실행결과/남은공백 |
|---|---|---|
| [LBT57 G5전 준비/후 실행](https://samsunglions.atlassian.net/browse/LBT-57),[D24v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749) WarmStandby | Osaka prerequisites/foundation/bootstrap 및 runbooks, source-manifest 파일목록 | Mock27PASS/실제plan·apply·생성·Drill미실행 |
| 사용자 medium111/ODODSpot/network2AZcompute1AZ | foundation/main·variables·preflight/config·capacity,composition및sharedcompat | 16foundation+1compatMock; actualnode17Pods budget/AMIjoin/Spot확보미실측 |
| 안전 IAM/Secret/State 인계 | prerequisite/outputs,foundationidentity,bootstrap,osaka_prepare+unit | metadata only/foreign account·stale·SA·ARN·path차단24unitPASS; KMS/IAM/S3lock·실제CSA권한미검증 |
| [LBT56 #10824](https://samsunglions.atlassian.net/browse/LBT-56?focusedCommentId=10824) ReadReplica/SingleWriter | RDS서울backupoptin/Osaka sourcepreconditions·preventdestroy,outputs/runbooks | DB source metadataMock+negative; 실제Replica/Writer격리·승격·역복제미실행 |
| Backend 자원·Worker off/on/Recreate | capacity workload/activeoverride,outputs/fixture,capacity.py; worker evidence | standby/active+negativePASS; 72items24opsCPU936mRSS347Mi 로컬과거측정hash확인. LinuxOOM·실제rollout미검증 |
| [보안v12](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/19398776) Kyverno미채택PSA/VAP | hardening/NetworkPolicy선행기반유지,capacity제외근거 | policy/controller추가없음,실제Osakaadmission/NetworkPolicy검증후속 |
| [152·153인계v29](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/45842435),LBT59/60최신댓글10926 | 별도handoff/구성리뷰대기/정리절차 | 실제Output없음; GitOpsActivation/Backendphase/fencing와G5운영승인미완료 |

HTTP/WSS/Realtime/DBmigration 제품계약은 변경하지 않으며 app runtimev0.1.7의roles/DSNfile읽기와app동작/fixture를근거로 용량프로파일만작성했다. 앱SSOT검토는앞선worker감사의pinnedappcommit69a3893 기준이며최신main전체제품회귀를실행한주장아님. 제품API/Connector/Terminal기능변경은이PR에없어전체UI/실Provider기능회귀는해당없음,DR연결실증은후속필수.

## 최종 실행 (모두 AWS 미적용)

4roots fmt/validate PASS; Terraform Mock **prerequisites4/foundation16/bootstrap6/sharedEKScompat1 =27PASS,0fail,0error,0skip**. `command=plan` withmock/override이며실제AWSplan아님. 공유EKS기본인스턴스/기존addon/3moved주소회귀Mock,실제state이관plan아님.

Infra unit24PASS(실패/stale/foreign/secretAPI/atomicassemble/costmissing/수량검증). Bootstrap 10charts lint/render+8upstreamtgz SHA256 PASS, syntheticK8s1.36이며실제APIadmission아님. Capacity standby/active 각각4negativePASS: service peak12Pod/CPU1825m/memlimits2892Mi;request1620+여유256=1876Mi. 플랫폼15Pod/1425m/3082Mi,GitOps17Pod/765m/2892Mi. 노드예산17/1930m/3200Mi. managedaddon/sidecar/init는계획예산이며실측아님.

`final-test-results.json`과finalunit/render/capacity파일이이번실행. worker-local원본은앞선동일날실행이며이번원본hash/계산검토만했고부하를재실행하지않음(backend/자원코드변경없음). 이전GitOps204PASS는별도localrepo코드검증기록이며이InfraPR CI가아니다. CI는PR생성이후별도확인;현재repo워크플로없음. no skip외실환경항목은의도적미실행(사용자AWS금지).

## 실패·보안·수명주기

입력/범위: 계정·리전·CIDR중첩·ARN·안정역할·출력schema·SA교차state불일치검사; 외부망·quota는운영입력. 원문DSN/credential/token/state/wholegeneratedsecretmanifest커밋금지,Secretmetadata/reference만. EKS/ALB/CSI trust는cluster/ns/SA/태그경계검토,실권한테스트는후속.

실패/재시도: 같은state/release로실물대조,timeoutblindcreate/destroy금지. assembleratomicstaging/출력경로보호단위검증. RDS/KMS/Secret보호및snapshot/복원키보존,Ingress/실ALB정리후controller→EKS→network순서,CRD/ENI/NAT/EIP/로그잔존확인절차. 실제실패주입/cleanup미실행.

재시작/동시성: Recreate중API/WSS중단·종료Pod중첩가능,PodReady/readyz는DBWriter/서비스복구증거아님. Workeroff≠업무쓰기차단. accepted/UNKNOWN Provider실물/SingleWriter/Fencing/Reconciliation-only는Backend/Infra/Connector통합후속. DB승격후이root재apply금지및역복제/re-protection검토. 5분·10분수동대응안/OnDemandfallback/다른AZ복구는미확정·미구현;추가HA요구를임의도입하지않음.

## 두 번째 검토 / 담당자 대기 / 판정

독립reviewer `/root/audit_tf_draft`가 전체diff/source목록·주요consumer/sharedEKS/VPC/RDS/Seoulbackup/Osaka全roots/prepare·cost·capacity·원본evidence를읽고unit24별도실행/diffcheckPASS. P2자료누락을찾아수정후수용,rawsample수치와hash일치. 최신SSOT본문·댓글재조회는작성자가수행,reviewer는그정리와repo원문대조. AWS실환경·모든과거evidence재실행아님이라는한계명시.

대기: 진희Infra/DB·서울backup7일입력/현재데이터보존여부; 진욱공통Chart/서울회귀; 희철Delivery/Drill과실제Output인수; 광근Backendphase/fencing/reconciliation-only; 보안PSA/VAP/NetworkPolicy/권한·접근; 운영시험창·예산·CD조율/승인자.

**제안된 비배포 준비 범위는 Draft PR로 공유 가능. 담당자 리뷰 전 merge불가/실행승인없음. LBT57전체완료·G5/G6 PASS·실환경적합판정은유보.** 실제plan/Output은아직없어syntheticMock을실물인계로표시하지않는다. 현재데이터가불필요하면DB보존필수아니며삭제는별도승인범위. 추가AWS조회/변경없이이번audit수행.
