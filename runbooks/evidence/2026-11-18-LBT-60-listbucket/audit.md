# LBT-60 · ListBucket 인계 변경 통합 및 오프라인 회귀 검토

2026-11-18 KST / 기존 Draft PR #56. 사용자 요청은 인계 diff 반영·테스트·동일 PR 업데이트이며 실제 AWS 조회·변경은 제외한다.
개인 PRE_MERGE_AUDIT.md 전체와 CONTRIBUTING.md를 읽고 적용했다. 이 기록은 실제 배포·DR 인수 승인이 아니다.

## 검토 기준과 전체 범위

- 작업 시작 HEAD: `e9b764248f5a68d1c3e2f23f0ce896f3657a90fb`.
- 초기 main: `fdc0d7d1f45e8e48aa04a666310350c79464d2d4`.
- 작업 중 전달받은 최신 main: `ddc130df440562db3ea3bfd8173b2abdb77ff2b7` ([PR #60](https://github.com/ktcloud4-SL/labbit-infra/pull/60)).
- 통합 commit: `21155b4afbb886258e16761ac9d58542ae119a61`. main의 ListBucket·S3 backend를 그대로 통합했으며 별도 권한 변경을 중복 생성하지 않았다.
- 현재 추가 변경은 README, Terraform Mock, 저장소 읽기 준비 문서, 실행기 회귀 테스트 및 이 검증 기록이다.
  `.gitattributes`는 새 검증 기록의 바이트/해시가 checkout에서 변환되지 않도록 기존 Evidence 규칙을 확장한다.
- 전체 PR diff의 파일별 SHA/목적·parent inventory 대조는 [validation.json](validation.json)에 기록한다.
  선행 inventory 164개 중 162개는 동일하며 `aws-dr-first-read.md`와 `.gitattributes`만 의도적으로 보완했다.
  선행 validation 자기 파일도 별도로 보존한다. 기존 165개 누적 변경의 심층 검토는
  [직전 audit](../2026-11-13-LBT-60-archive-storage/audit.md)와 연쇄 선행 audit에 의존한다.
  과거 모든 파일을 이번에 다시 심층 검토했다고 주장하지 않는다.
- 최신 main의 Seoul/합성 Seed 변경은 PR base 쪽 변경이다. 이 증분의 실행 경로로 호출하지 않았다.
  HTTP/Connector/Realtime/DB migration/runtime/backend 제품 계약을 변경하지 않으며 해당 제품 동작을 실증하지 않는다.

## 최신 SSOT 추적성

Jira LBT-60 본문·댓글, Confluence 60850179 v10 및 62881813 v8(11/18 최상단 판정)을 직접 읽었다.
사용자가 전달한 원격 State 이관 보고와 Git 설정은 실제 AWS 재조회와 구분한다.

| 요구사항·원문 | 구현·consumer | 실행 검증 | 실환경·잔여 공백 |
| --- | --- | --- | --- |
| 사용자 인계 ListBucket diff / main PR #60 | main.tf:90–95,117–126; Task 4개 정책 | `task_list_is_bucket_and_nested_prefix_scoped` | 실제 IAM 효과·GET 403/404 변화 미검증 |
| 전용 Prefix·최소권한·선택 KMS 보존 | 기존 GET/PUT와 별도 조건부 List Allow, KMS ViaService | 중첩 Prefix·4개 역할·정확 ARN·선택 KMS, wildcard/traversal 거부 | 다른 정책/SCP/bucket policy 포함 허용·거부 미검증 |
| [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) 안전한 Evidence·오류 처리 | S3Store.get, begin_handler | 404/NoSuchKey만 부재, 403/AccessDenied 실패·쓰기 0 | Fake 응답이며 AWS 첫 RUN 실측 아님 |
| [공통 계약 v10](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179) Task 성공과 Gate 분리 | 기존 workflow/Finalize/ASL 불변 | Python 506, 별도 계약 138, 예제 4쌍 | 네 NOT_VERIFIED·HOLD 유지, 실제 복구 권한 없음 |
| [2A QA v8](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813) 실환경 독립 인수 분리 | README 및 첫 조회 문서 | 문서/producer/consumer 정적 대조 | 2B 지정 버전 독립 Reader는 희철 담당의 후속 QA; 본 시험으로 인수하지 않음 |
| 사용자 원격 State 인계 / backend.hcl.example | main.tf backend s3; 서울 backend / 오사카 리소스 구분 | main 파일 일치·backend=false init/validate/Mock | 실제 State·lineage·serial·잠금·이관 완료 미검증 |

## 수정 전 findings 및 처리

| ID·심각도 | revision·위치 / 재현·영향 | 수정 및 회귀 |
| --- | --- | --- |
| F-LB-01 / P2 | e9b7642 main.tf:86–125, 인계 diff 대비 ListBucket 누락. 소스와 전달된 배포 구성 불일치 | 작업 중 PR #60 main 반영을 확인하여 통합. 별도 IAM 변경 없이 네 역할 정책 Mock 추가 |
| F-LB-02 / P3 | e9b7642 README.md:51,60 및 first-read.md:68, GET/PUT만 설명하여 새 권한 누락 | Task 4개 조건부 List Allow·실제 효과 미검증·다른 정책 영향 명시 |
| F-LB-03 / P3 | 초안 README 로컬 명령은 TF_DATA_DIR 설정 없이 본문만 분리 디렉터리를 설명 | reviewer가 지적, 셸·PowerShell 설정 예시 추가. backend=false와 별도 데이터 디렉터리로 로컬 Mock 검증 |

초기 Terraform 실행 두 번은 같은 오래된 ignored SDK fixture(2222 members, Slack 모듈 없음)를 사용하여
기존 opt-in Slack precondition에서 각각 **5 PASS / 1 FAIL / 4 SKIP**했다.
[첫 로그](initial-stale-package.log), [두 번째 로그](second-stale-package.log)를 보존한다.
두 번째 CLI `-var`는 tftest 전역 variables를 덮지 못했다. 코드 결함으로 해석하지 않는다.
기존 fixture를 별도 ignored 사본으로 보존하고 현재 packaging script·고정 SDK로 새 fixture를 만들어 기본 경로에 배치했다.
최종 **10 PASS / FAIL 0 / SKIP 0**. 배포 ZIP 교체나 업로드는 하지 않았다.

## 실행·실패·보안·수명주기

- Windows Python 3.12.14 / Terraform 1.15.8 / AWS provider 5.100.0. 전체 Python [506](runtime-all.log),
  별도 공통 판정 [138](contract-tests.log), [예제 4쌍](examples.log) PASS. [실행기 29](executor-tests.log)는 전체 506의 부분집합이다.
  Windows native 합성 OS 테스트를 포함해 이 로컬 실행의 failure/error/skip은 0이다.
- [Terraform 10](terraform-test.log)은 mock provider + command=plan만 사용한다.
  fmt-check, [backend=false init](terraform-init.log), [validate](terraform-validate.log)도 통과했다. init은 provider 설치만 수행했다.
  backend 데이터 경로는 `.local/listbucket-20261118/terraform-data-main`으로 격리했다.
- 실제 AWS 리소스/State 조회·원격 backend 연결/이관/잠금·apply·업로드·삭제·Slack 전송은 **0회**다.
  Mock/Stubber/in-process HTTP와 로컬 Windows 합성 자료를 실제 AWS 시험으로 확대하지 않는다.
- 입력 wildcard/traversal 거부, 정확 bucket/prefix, 선택 KMS와 로그 보존을 검사했다.
  List Allow는 명시 Deny가 아니며 다른 IAM 정책까지 포함한 전역 거부를 보증하지 않는다.
- GetObject에는 목록 요청의 Prefix 인수가 없다. 이번 조건부 Allow가 실제 없는 객체 GET의 403을 404로 바꾼다는 보장은 하지 않는다.
  AccessDenied를 부재로 바꾸거나 자동 PUT/재시도하는 런타임 수정은 없다.
- 동시성·재시작·멱등성·UNKNOWN·원본 보존은 기존 런타임을 유지하고 전체 회귀로 확인했다.
  새로운 클라우드 자원/삭제 경로/DR 실행 승인은 없다. State/자격증명/ZIP 원본은 Git에 추가하지 않았다.
- 전체 Python 실행 중 main 통합이 있었으나 테스트/런타임 Python producer·consumer 바이트는 동일하다.
  통합 후 Terraform 10 및 별도 reviewer 실행기 29가 통과했다. 최종 tested source SHA는 validation에 고정한다.

## 독립 검토와 판정 한계

구현과 분리된 `/root/review_listbucket`가 diff·S3Store/handler·TF/IAM·문서·main 통합을 검토했고,
실행기 29개를 통합 전·후 각각 독립 실행하여 PASS했다. 전체 506/TF 10은 제출 로그 검토이며 reviewer 독립 전체 재실행은 아니다.
F-LB-03 보완 이후 reviewer가 source/기록 정합성을 재확인했다. 예제 출력 누락 권고도 로그를 추가해 보완했다.
전체 inventory와 tested source의 바이트/SHA 및 Git index 바이트까지 대조했다. 누적 변경의 과거 심층 audit 상속 한계는 위에 명시했다.

이 범위는 **Draft PR 업데이트 대상인 코드 통합·오프라인 회귀**다. 실제 배포 확인·State 인수·2B 독립 QA·2C 실조회·DR 완료는 아니다.
네 가지 NOT_VERIFIED, 전체 HOLD, recovery_authorized=false를 유지하며 실제 실행은 별도 승인·검증을 따른다.
