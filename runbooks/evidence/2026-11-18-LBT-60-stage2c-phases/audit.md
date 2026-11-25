# 2A 인수 반영 · 2C 실환경 증분 검토

## 기준과 전체 범위

사용자 요청은 Jira LBT-60 2A 최종 QA 인수를 기존 Draft #56에 기록하고 2B 독립 Reader 대기 중 2C를 계속하는 것이다. 앞서 허용한 오사카 한정 Backend/Web각1 기동·정리와 배포 인증 재사용 범위를 유지했다. 서울 변경·DB 승격·DNS·Worker/Job·Slack 전송·공유 권한 변경은 범위 밖이다. 실행 전 영향 및 현재 ReplicaLag FAIL을 사용자에게 고지했다.

저장소 `ktcloud4-SL/labbit-infra`, branch `codex/docs/LBT-60-dr-stage2-preparation`, base `ddc130df440562db3ea3bfd8173b2abdb77ff2b7`, 실행/tested HEAD `208a11436afdc7b1f826a582537c39e3e3e8c7a9`. 시작 tracked clean/원격 일치. 새 증분은 현재 운영 Runbook·바이트 보존 속성·2A 인수/2C 실제 제출 자료·오프라인 validator다. 프로덕션 Lambda·Terraform·정책·SSM·ASL 코드는 변경하지 않는다. 실제 운영 helper는 ignored 파일이며 SHA·역할·재현 의존성/한계를 operational-source-hashes와 README에 기록한다.

PRE_MERGE_AUDIT.md 전문과 CONTRIBUTING, Jira LBT-60 최신 댓글11234, Confluence62881813 **v11**, 공통계약60850179 **v10**을 직접 재조회했다. 앞선 실제 배포 준비 때 D24 6815749 v13 및 고정 GitOps/Backend runtime 역할·startup 코드를 읽었다. 이번 Delta는 HTTP/Connector/Realtime/DB schema 계약을 바꾸지 않는다. 앱 계획의 API/realtime만 실행·health 경로·DSN 외부파일/TLS는 기존 소스 및 별도 reviewer가 확인한 경계이며, 서비스 기능/SingleWriter/원자 runtime provenance를 인수하지 않는다.

전체 PR의 기존258개 변경은 직전 final-readiness audit·validation 및 정확208a114 CI를 상속하고, 새 inventory로 현재 바이트를 대조한다. 이전 코드를 이번 문서 증분에서 전부 새로 심층 검토·실환경 재실행했다고 주장하지 않는다. 새 파일·수정·ignored 운영 의존성과 영향받는 Phase Adapter/Finalize/공유 Trial/보관 경계는 별도 검토한다. 최종 inventory에는 파일별 SHA·크기·목적/검토 범주를 남긴다.

게시 전 fetch에서 최신 main은 `2f34902b2c805bd39429ff0e49fd8f725a4f83f5`로 갱신됐다. merge-base는 위 ddc130d다. 신규 main diff2개(common EKS `node_instance_types.platform` 기본값을 t3.medium만으로 제한, Seoul배치문서)를 직접 확인했다. Osaka warm-standby/main.tf:23은 전체타입을명시하므로이번실측과DRruntime에기본값변경영향없다. merge/rebase/apply하지않으며최신targetbase와testedsource를구분한다.

## 수정 전 findings 및 관측 제한

| ID/심각도 | 위치·조건 | 근거/영향 | 조치·검증 |
| --- | --- | --- | --- |
| F-2C-DOC-01 / P3 | 시작208a114 `runbooks/operations/aws-dr-slack-retention.md:5,88-90` | Jira11234 최종 인수 후에도 현재2A-06을 BLOCKED로 표시. 과거 Evidence 자체는 당시 상태로 적절하다. | 수정 전 사용자에게 불일치 보고. 현재 Runbook과 별도 accepted 기록만 갱신, 기존 원본 불변 검사. |
| F-2C-VAL-01 / P2 | 초안 `validate.py:105-106`, cleanup.deleted의 UID를 타실행UID로 교체 | 삭제개수9개만검사해 소유권연결변조를놓칠수있음. 실제운영삭제UID9개는 독립대조에서정확했으며 제출검사누락이다. | 수정전사용자보고. started app2+관측7 kind/name/UID집합과 정확결속, resource_receipts도대조. UID/명칭/receiptUID변조3개를거부하는오프라인회귀추가. |
| F-BOOT-001 / P2 (기존 미해결) | `aws/terraform/environments/osaka/bootstrap/main.tf:86`의 istiod 초기설치 | 이전 재가동 첫 apply에서 ALB webhook endpoint 부재로 실패. 준비상태 확인 후 missing3개 resume 성공. Helm완료만으로 endpoint serving 보장 안 됨. | 이번 범위에서 코드 수정/우회 없음. 기존 ignored reactivation audit 근거. readiness gate·실패창 회귀는 후속, 현재 앱 시험의 신규 차단 사유는 아님. |

새 제품 코드 결함은 확인하지 못했다. 운영 helper의 Windows 긴 경로/공통 Anchor 로컬 receipt 충돌은 로컬 수집 제한이며 짧은 별도 읽기 경로로 회복했다. 기존 실패 파일은 유지, 원격 overwrite 없음. API서버 Pod proxy 건강점검3개는 응답 미확보로 NOT_VERIFIED이며 네트워크 원인은 미확정이다. ReplicaLag가 기준을 넘는 것은 실제 시험 정책 FAIL이며 데이터 손실/공식RPO/복제고장 확정은 아니다.

## SSOT 추적성

| 요구사항/원문 | 구현·자료 | 자동 검증 | 실제 결과/미검증 |
| --- | --- | --- | --- |
| 2A 최종 인수 / Jira11234, Confluencev11 | accepted/acceptance.json, 현재retentionRunbook | 정확208a114·scope·후속 조건 연결 및 과거 SHA불변 | 게시 자료/CI 독립 대조 인수. 추가 AWS변경·독립재실행 승인 아님 |
| common trial + phase RUN / 기존60850179v10, #51 인수계약 | 실제 request3, anchor/manifest/report, phase_delivery.py | RUN유일·Target(stage별)·Plan·input/anchorSHA·VersionId·동일Anchor | 실제 phase3 실행. 자동순서강제는 미구현, 수동순서만 별도 검증 |
| prepared/active/cleanup / 고정 GitOps 및 사용자 한정승인 | delivery3, pinned revision, active replica1override | metadata각10PASS + 필수4NV, profile일치 | 실제Argo/EKS읽기 및 승인된기동·정리. 전체앱기능 아님 |
| Replica15/TTL180/common300 / 합의한 제한시험 정책 | request정책, 실제CW/RDS evidence, Finalize | metric시각/TTL·실값101/221/41·FAIL보존·freshness | 실제원본조회. 기준위반FAIL유지, 원인SQL/LSN미확인 |
| 안전한 실 대상 / 기존 DSN·PodIdentity contract | DSNboolean receipt, SPC/association, runtime-source12 | DSN부정8변형/실startPOST0·sync변경거부 Mock | 실제DSN/TLS/Osaka대상 확인; 값을게시하지않음. SingleWriter아님 |
| API/realtime한정·trial소유정리 / 사용자범위 | plan/dry-run9, started/cleanup/credential-cleanup, freshbaseline | UID/marker/source/version·unknown후중단 Mock, 실제UID집합대조 | Application2/앱7/인증2정리, sharedSPC유지. 새IAM/서울mutation없음 |
| State/배포연결 / 진희remoteState인계 | state-pinned-summary, Lambda4hash, SFNdefinition/history3 | SDK ZIP/현재runtime12SHA일치·allowlist | 실제S3StateGET메모리요약. 전체State비게시/$LATEST원자provenance미검증 |
| 독립 QA·Gate분리 / Jira11234 | summary/README/Finalize | 2B NOT_VERIFIED·2C QA pending·4NV/HOLD/false | admin3readback은 희철admin5 독립Reader아님 |

## 실패·보안·수명주기

- 사전대상·Git/태그·역할·namespace·외부route부재·SPC/PodIdentity·신선한DSN을 확인한 뒤 새RUN만 실행했다. 거짓/불완전DSN이면 첫ApplicationPOST전에 차단한다. Fresh Replica FAIL을 DR 승인으로 우회하지 않으며 앱시험은 사전 승인된 독립 기동/정리 범위다.
- 임시 인증은 exactARN/AWSCURRENT를 RAM에서만 읽고 missing2개만 생성한다. 기존인증overwrite/Seoul원본변경/IAM확대없음. 공개receipt에는 ARN/Version/UID/boolean만 남긴다. Secret/토큰/개인키/State원문/plan바이너리/kubeconfig를 Git에 포함하지 않는다.
- Application은 수동sync/fixedrevision/replicaoverride, automatic/prune/finalizer없음. UID/resourceVersion/spec/marker를 새조회한 뒤 sync하며 transport불명은 자동재시도하지 않는다. 조건부409/422만 freshread후 bounded retry하며 Mock5개로 해당분기를 구분했다.
- Cleanup은 actualUID/Argo추적/생성시각/이미지/selector를 검증한 시험자원만 controller부터삭제했다. 앱자원·Pod부재를 새확인한 뒤 인증2개의UID/marker/sourceARN/version을 모두검증한다. DELETE INTENT를 로컬영속화하고 UNKNOWN/기존cleanup파일이면 재호출하지 않는다. 외부소비자존재·변조·동시변경시중단한다. helper만의보장과 caller전체자원부재검사를 구분했다. 별도권한거부Mock은 실행하지 않았다.
- 기존defaultSA·SPC·PodIdentity·EKS/노드/NAT/RDS는 유지한다. 실제Start후앱mutationdriver를 수정하지 않았고, 소스해시를기록했다. 읽기전용artifact helper는 긴경로/receipt충돌해결을위해변경했으며 게시SHA는최종버전이다. 기반인프라과금은계속되며 유지8개USD1목표에합산하지않는다.
- SFN은READ_ONLY/check흐름으로만동작한다. S3input은새RUN IfNoneMatch조건부PUT/VersionGET동일bytes검증후시작, 결과불명시mutation자동반복없음. Buckettrigger{}이며Sender4는기삭제상태다. 생성된notice PENDING은SlackPOST가아니다.
- TTL은Finalize당시로 검증한다. 현재시각이지났다고 당시PASS/FAIL을소급변경하지않으며 다음작업에는fresh조회필요하다. S3버전/해시는바이트결속이고 관리자삭제불변성·provider원자attestation증명은아니다.
- 무제한모니터링·장애주입·업무요청·DBmigration/쓰기·포트개방·schema수정·DNS/승격은실행하지않았다. API서버proxy미응답을수정하려고공유네트워크를변경하지않았다. 서울비영향은mutation범위/대상검증으로제한하며완전성능무영향실측은아니다.

## 테스트·Evidence 범위

- 실환경: STS, EKS/PodIdentity/Kubernetesmetadata, RDS/CW, DSN값RAM검사, 기존공통credential검증/임시2개등록, dry-run9, 실제Application2/sync 및PodReady, 실제SFN3·S3고정버전GET, UID소유정리/새baseline. SQL/LSN·HTTP기능·WSS/Connector·SingleWriter·DR전환/RTO/RPO는미검증.
- 모의: 별도운영guard5개(DSN8부정subcases/startPOST0·소유권/consumer·UNKNOWN삭제중단), syncguard5개(동시UID/spec변경·freshconditionalretry·bound·다른오류재시도금지). 10개는런타임제품테스트에합산하지않는다. NativeAWS권한거부/응답유실장애주입은없다.
- 오프라인: validate.py는제출고정버전SHA/크기·참조·관측시각/TTL·실행순서·정리/Gate를검사하며AWS0call이다. 별도기존Phase/Adapter/Executor 회귀와 그skip/범위는 validation결과에기록한다. 문서/자료변경이라Terraform apply/Mock전체를새로실행하지않는다.
- 기존CI: 정확208a114 Linux/WindowsSUCCESS를상속한다. 제품소스무변경을증명하고새HEAD의문서변경을동일CI가직접시험했다고표현하지않는다.
- 이번 실제 실행한 기존회귀는 Phase28·Trial/Adapter20·Executor29 = 77개 PASS, skip0/fail0/error0이다. 결과와개별log는 regression-tests.json 및 test_*.log에 있다. 모두Fake/in-process·오프라인으로실제AWS3회와별도다. validate.py 제출자료258검사 및운영guard10개와합산하지않는다.
- F-2C-VAL-01 수정후 제출자료검사는 **263개 PASS**, 변조회귀 **3개 PASS**다. 앞선258개는수정전검사수이며최종값에합산하지않는다. 같은관측바이트를오프라인으로재검증했고AWS를다시실행하지않았다.
- 재현: 공개raw바이트/계획/입력/실행ARN/SourceSHA로독립제출자료검증가능. 인증/SDK/GoDSNparser/로컬helper환경이필요한운영자동재실행번들은아니다. 원본아카이브/독립Reader보존인수는별도2B이며원본과요약의혼합금지.

## 독립 두 번째 검토 및 최종 판정

Reviewer `/root/review_activation_impact`가 실행전계획/DSNgate/정리guard와mock소스를 읽어 범위내 신규차단없음으로판정했다. caller의전체앱자원부재확인·영속INTENT/기존파일재호출차단권고를실제실행에반영했다. reviewer는AWS를독립재조회하거나운영변경을하지않았다.

제출후독립검토에서실제36index행의바이트/로컬원본·report/Task입출력·수동시간순서·정리9UID·runtime12SHA를별도검사했다(250개,불일치0). F-2C-VAL-01을발견해보고한뒤수정본263검사와음성회귀3개를독립실행했고, 다른실행UID의거부를별도메모리변조로도확인했다. provider-readback-receipts 추가3개의72 HEAD/GET record는로컬원본JSON/원본SHA·정확key·Version·크기·SSE와일치했다(추가438검사). 두독립검사범위는중첩되므로합산하지않는다. 공개비밀값패턴/민감필드일치0, 최신main의Osaka명시설정영향없음도독립대조했다. **finding해결후신규차단없음/PASS_SCOPED**로검토됐다.

최종판정은 **이증분을기존Draft PR #56에게시가능**이다. 기존258개감사상속의한계·새delta검토·원문/실환경/Mock/오프라인분리·민감정보비게시·잔여위험을기록했다. 전체PRmerge/DR완료승인으로확대하지않는다. **2A 인수PASS_SCOPED, 2B독립Reader미검증, 2C실제3Phase연결·FAIL/HOLD 관측/최종QA미인수.** ReplicaLag원인/공식RPO/RTO 및기존네DR미검증은남는다. 실제복구실행기/반자동DR전체완료가아니다.
