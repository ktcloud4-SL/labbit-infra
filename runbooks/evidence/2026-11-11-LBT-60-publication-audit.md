# LBT-60 · Draft PR #51 누적 반영 Audit

2026-11-11 / Windows / 사용자 요청: 지금까지 작업을 기존 Draft PR #51에 반영하고 메시지는 사용자에게 초안만 제공.
이번 발행 과정에서는 클라우드 조회·기동·배포·Slack 전송을 다시 실행하지 않는다. main merge도 하지 않는다.

## 기준·전체 범위

- 저장소 `ktcloud4-SL/labbit-infra`, 브랜치 `codex/feat/LBT-60-dr-precheck-executor`.
- PR merge-base `f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd`, 발행 전 HEAD `d6c7dfaceec45d96e3adf158840ca1f82d1205a2`.
- 최신 fetch main `f28d8565f8e5b58a45a4a3889241f6c1d66258b3`; merge-base 동일. 원격 작업 브랜치 HEAD도 발행 전 HEAD와 일치했다.
- 누적 base→HEAD 93개와 staged/unstaged/untracked 증분 전부를 검토 대상으로 삼았다. 파일별 목적·경계·reviewer·정확한 바이트 SHA는 옆의 `publication.validation.json`에 기록한다. 그 JSON 자체는 자기 해시 순환을 피하려고 inventory에서 제외한다.
- 과거 audit는 당시 snapshot이다. 당시 HEAD·테스트 수·실환경 미실행 주장을 현재 결과로 소급 변경하지 않았다. 기존 21개 역사 Evidence와 내장 참조 SHA148건이 보존되었음을 독립 검토했다.
- ignored `.local` 원본·시험 helper·SDK·도구는 시험 재현 의존성으로 확인했다. 인증정보·kubeconfig·환경 원본·바이너리를 Git에 추가하지 않는다. 사용자 승인된 수동 기동 helper는 production 자동 복구 구현이 아니다.

## 최신 SSOT·적용 경계

이번 발행 때 직접 확인한 원문:

- [LBT-60 본문·AC 및 최신 댓글11192](https://samsunglions.atlassian.net/browse/LBT-60).
- [공통 검증 계약60850179 v10](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179).
- [DR 고도화 제안60260353 v3](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60260353).
- [D-24 6815749 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749).
- [첫 실조회 인수61276178 v9](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/61276178).
- 사용자 `PRE_MERGE_AUDIT.md`, 저장소 `CONTRIBUTING.md`. 하위 AGENTS/TESTING 파일은 없음.

팀에 인수된 판정 코드 시험은 138개다. 최신 댓글의 개인 PR24·181개(e04967a…)는 팀 채택/연결 완료로 간주하지 않는다.
공개 AWS 샘플의 `replica_policy`(lag0·age3600)는 수집 API 입력용 placeholder이며 운영 합의값이 아니다.
샘플의 `NOT_VERIFIED_POLICY_REQUIRED`는 이 값을 판정기에 적용해 얻은 PASS/FAIL이 아니라, 정책을 합의하지 않아 판정을 보류한 실행 드라이버 표기다. 관측 lag9를 정책 충족으로 해석하지 않는다.
첫 인수 문서의 A1–A7 인수·운영 승인과 이번 사용자 승인 범위의 제한된 실조회는 구분한다. 수신자의 Finalize/Evidence 인수 완료를 주장하지 않는다.
D-24 전략 명칭은 확정되어 있지만 최소 상시 앱 범위·비용·복구시간·정식 RTO/RPO 목표는 이 PR에서 확정하지 않는다.

제품 HTTP/Connector/Realtime/DB migration/runtime 경계는 변경 파일 목록과 대조했다.
해당 계약·API·DB 쓰기·업무 로직은 변경하지 않는다. 기존 public GET `/`200·`/api/v1/me`401은 기준선 비교이며 로그인·권한·업무 E2E가 아니다.
GitOps 기대 상태는 고정 원문 4파일 및 chart/이미지 선언에서 읽는다. prepared Git 선언과 실제 오사카 앱 등록 여부를 동일시하지 않는다.

## 요구사항 → 구현 → 테스트 → 실제 Evidence

| 요구사항·SSOT | 구현·영향 경계 | 자동 테스트·분기 | 실제 실행·증거 | 공백·판정 |
| --- | --- | --- | --- | --- |
| 동일 RUN/Target·계정 검증, 계약§2·11 | target_identity.py:117, identity_adapter.py, workflow.py:35/112 | 정상·계정 불일치→대상 조회 중단·권한/timeout·누락·Adapter | 09:05 실제 STS/RDS/EKS→판정→로컬 FileStore. 공개 aws-read-sanitized.json은 식별자를 치환한 사본 | TARGET_IDENTITY snapshot PASS. Lambda 역할/네트워크까지 검증한 것은 아님 |
| 복제 관계·상태·지연·관측 시각, 계약·LBT-60 | replica_metadata.py:97/183 | source/status 불일치·최신값/음수/중복/오래된 값·조회 실패 | 09:06 실제 RDS available·서울 source ARN·CW ReplicaLag 9초(00:04Z). 공개 비민감 사본 | 수집 성공. 운영 정책 미합의로 판정 NOT_VERIFIED. RPO/정합성/Single Writer 아님 |
| 현재 앱-off와 기동 후 분리, 사용자·계약§2 | dr_delivery_phases.py:105, dr_delivery_inputs.py, Git4파일; supplemental only | phase28: 부재/권한 실패/namespace/API/pagination·잘못된 중첩형·FAIL 보존·Ready Unknown | RUN03 pre/post/pre 각9GET. pre-before/post/pre-after.json | 10개 scoped PASS +4 NV. 기존 DELIVERY_CONFIG Adapter/공통 Finalize 통합 아님 |
| 선언과 실제 pinned source·replica·image·generation 일치 | phase profile/metadata 비교 | 명시 profile·다른 revision/repo/path/helm 값·multi-source 거부·count/image mismatch | RUN03 post, workload-observation.json. 동일 collector SHA652ae0bd… | provenance·mount·업무 기능은 별도 NV. metadata로 승격하지 않음 |
| PASS도 HOLD, 확인된 FAIL 유지·관측 부족 NV, 계약§4 | workflow.py:218/284·contract·ASL·phase 출력 | 264개 suite: 최종 보고서 재독출·TTL/해시·다른 RUN·변조·부분 저장·synthetic allPASS | 로컬 실제 조회 보고서 및 공개 phase 원본 모두 HOLD/false. 초기 실패도 보존 | DR 승인·cloud_verified는 항상 false |
| 비민감 Evidence·RUN/Target·원본 해시·재시도/소유권 | storage.py·workflow·notifications·공개 manifest | create-only·동일 실행 재시도·다른 실행 거부·삭제/변조·저장 실패 | 8개 정확한 사본+1개 curated summary 및 manifest. summary는 raw 증거 아님 | 원격 진위/서명/S3/KMS 불변 보관·서울 장애 독립 접근 미검증 |
| 안전한 수동 시험/중단/정리, LBT-60 AC5 | production 조회 GET-only; 별도 승인된 local helper | helper Fake5: fresh UID/RUN/spec/RV·409/422 상한·다른 오류 중단 | RUN02 Sync422→App1 정리; RUN03→소유9개 삭제·잔여Pod0, 공개 cleanup 기록 | 422 원인 미확정. 실제 retry 분기는 미실행(03 첫시도 성공). helper를 자동 복구로 주장 안 함 |
| 최소 권한·SDK·상태기계·알림 구성 | TF main/notifications·ASL·4handlers·package/readiness·outbox | TF mock4·SDK/code ZIP·offline prepare/verify; mock 알림 UNKNOWN/중복/429 | 새 실배포/전송 없음 | S3/KMS·Lambda Linux·ASL deployed execution·Slack 전달 미검증 |
| LBT-60 AC1~5 전체 DR·기능·RTO/RPO·Failback/재보호 | 이번 1차 검증 기반 이후 | 자동 전환 시험 없음 | 실제 DB 승격/DNS/Fencing/Worker/Connector/Terminal·Failback 미실행 | 전체 Jira 완료 아님. 반자동/완전 자동화 공통 복구 실행 연결은 후속 |

## 수정 전 findings 및 재검증

이번 발행 independent reviewer가 먼저 보고했고, 사용자에게 수정 전 전달했다.

| ID·심각도 | 수정 전 파일·라인 | 재현·영향 | 수정·회귀 |
| --- | --- | --- | --- |
| PUB-D1/P2 | aws-dr-precheck-executor.md:410–412; 201/286/306/349, first-read.md:75 | 실조회 후에도 현재 상태가 '세션 미갱신·전체 미실행'으로 남아 handoff 오해 | 역사 baseline/현재 실측 구분·공개 Evidence 연결. S3/ASL/E2E 미검증 유지, 문서 대조 |
| PUB-D2/P2 | .gitattributes:36–38 | core.autocrlf=true + 새 LF 파일 속성 없음→Windows checkout시 SHA 달라짐 | phase 코드/시험/문서 LF, 11/11 validation·공개 raw JSON 바이트 보호. index/object 및 새 checkout 해시 대조 |
| PUB-D3/P3 | .github/workflows/dr-preflight-contract-offline.yml:14–15 | wire fixture만 변경하면 소비 테스트가 CI 경로 필터에 안 걸림 | dr-*.json/target-identity-request 경로 포함; wire 소비 시험 포함264 PASS·필터 정적 대조 |
| PUB-D4/P3 | TF dr-precheck/README.md:25 | mock 실제4개인데3개 표기 | optional 종료 감시 포함4개로 수정·TF mock4 결과 대조 |

앞선 phase/profile/runtime findings와 RUN02 422는 각 역사 audit에 남겼다. 수정된 바이트로 phase28·전체264를 새로 실행했으며 현재 code SHA가 실제 RUN03의 tested source와 동일하다.
위 문서/속성/CI 필터 수정은 production Python/TF 동작을 바꾸지 않는다. 독립 reviewer가 수정 diff를 재검토했다.

## 실패·보안·리소스 수명주기 분석

- 입력·시간: 누락/이상형/크기/중복/잘못된 Ready·pagination은 부재/PASS로 간주하지 않는다. 명백한 mismatch FAIL은 다른 조회 실패로 지우지 않는다. TTL·시계 오차 운영 정책은 이 보조 도구에서 확정하지 않는다.
- 상태·동시성·재시작: 실행 소유자/Plan/RUN/hash를 고정하고 create-only·재독출로 다른 실행의 상태를 덮어쓰지 않는다. 응답 유실 후 Slack claim은 UNKNOWN으로 남으며 무제한 재전송하지 않는다. Fake/fixture 경계이며 실제 S3 경쟁·Lambda 재시작은 미검증이다.
- 클라우드·보안: 대상 STS·region·cluster 결속, TLS 확인, allowlisted GET·선택 필드만 보고한다. raw provider error/Pod env/Secret 값은 보고하지 않는다. 패키지·IAM에는 DB/DNS/SSM/Argo mutation 권한이 없다.
- cleanup: production collector는 자원을 생성하지 않는다. 별도 시험 helper는 UID/RUN/spec를 확인하고 자기 시험 자원만 정리했다. 기존 DNS/서울 원본의 Osaka replica/노드3/인증 Secret metadata2개/공용 config는 최종 재관측했다. Secret 값은 공개하지 않는다. 인증2개는 앞선 승인으로 생성 후 유지된 자원이며 삭제했다고 하지 않는다.
- 채널/VM lifecycle: 이 PR은 PTY/SFTP/socket·VM 생성·Connector claim/reconciliation을 구현/수정하지 않는다. Single Writer·기수락 작업/중복 리전 작업 방지는 후속 DR 안전조건이지 metadata PASS에서 유도하지 않는다.
- 외부 정합성: HTTP 성공/404·Pod Ready·ReplicaLag값을 전체 서비스 복구/DB 정합성/DR GO로 해석하지 않는다. phase는 exact Git source와 유효 관측 범위를 벗어나면 NV/FAIL이다.

## 실행·재현·독립 검토

이번 발행용 새 실행: 전체 scripts/tests **264/264**, 계약 **138/138**, 예제 **4/4**, Terraform fmt/init(-backend=false)/validate 및 mock **4/4** PASS. skip 없음.
부모와 별도 runtime reviewer가 264/138/예제4를 각각 실행했고, phase reviewer가28개를 독립 실행했다. Deployment reviewer는 충돌 방지를 위해 부모 TF 로그를 검토했다.
SDK ZIP·code-only ZIP 생성 및 offline readiness prepare→verify 성공. 실제 cloud_verified=false인 준비 결과다. 생성 ZIP/SDK·로그는 ignored 상태이며 manifest 해시는 validation에 기록한다.
독립 검토 분담: runtime(10모듈·ASL·driver·인수30파일/8test·fixture·연결 tests), deployment(속성·CI·TF5·패키지/readiness/mock·의존성·입력5·운영문서), phase(새 코드/시험/문서·역사 Evidence21개+새 audit·공개 사본).
각 reviewer가 최신 SSOT와 producer/consumer·실패·보안 경계를 확인했다. 이번 발행에서 새 live call은 하지 않았다.

공개 manifest는 원본과 바이트 일치하는 사본8개(그중 AWS 샘플은 이미 식별자 치환된 사본)와 curated summary1개를 구분한다. 원격 인증·서명을 주장하지 않는다.
공개 summary는 내부 노드 주소·개인 설정 경로를 제외하며 original raw 환경 SHA만 참조한다. local helper/승인 입력/자격증명은 clone 단독 재현 대상이 아니다.
읽기 도구·실제 보고서·실행 소스 SHA·운영 절차는 PR에서 볼 수 있다. 실제 재실행에는 신선한 RUN/검토된 Plan/적절한 권한·환경과 별도 실행 승인이 필요하다.

## 판정·남은 작업

제한된 1차 검증 기반과 관측 Evidence를 **Draft PR에 추가 검토용으로 반영 가능한 범위**다. 미해결 확인 결함은 없으며 merge/배포/DR GO 판정은 아니다.
모든 결과는 HOLD/recovery_authorized=false/cloud_verified=false를 유지한다.
후속: 공통 판정 계약에 phase 조건·지원 profile/Evidence 참조를 합의하고 필수 설정·owner chain/digest/mount·서비스 기능·Single Writer 자동 점검을 별도 구현한다.
운영 lag/TTL 정책, A1–A7 인수·원격 Evidence, 실제 Lambda/ASL/Slack, Fencing·복구 연결·공식 RTO/RPO·Failback/재보호는 미완료다.
CI·원격 Draft/commit 반영 여부는 push 후 PR에서 별도로 확인한다. 이 audit가 외부 메시지 전송 승인을 뜻하지 않는다.
