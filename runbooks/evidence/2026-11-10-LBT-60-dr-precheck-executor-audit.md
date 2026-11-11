# LBT-60 DR 사전점검 실행기 골격 — Pre-merge Audit

2026-11-10 KST. 사용자의 `PRE_MERGE_AUDIT.md`에 따른 검토 기록.
**판정: 요청된 로컬 합성 골격 범위는 구현·검증됨. 실제 1차 운영 자동화 및 LBT-60 전체는 미완료.**
이 기록은 push/PR/merge/배포/외부 전송 승인이 아니다. 원격 변경은 수행하지 않았다.

## A. 검토 기준과 전체 변경

- 저장소: `ktcloud4-SL/labbit-infra`.
- 브랜치: `codex/feat/LBT-60-dr-precheck-executor`.
- 기준 base = HEAD = `ddb849a63f706b0bb6cceee5e8055a90165eb263` (origin/main에서 별도 worktree 생성).
- 커밋·staged·기존 tracked 파일 수정 없음. 아래 **신규 6개 파일 전체**를 검토한다.
- 실행 소스는 미커밋 상태다. 4개 구현/테스트/설계 파일의 SHA256은
  [실제 실행 기록](2026-11-10-LBT-60-dr-precheck-executor.validation.json)의 `source_sha256`에 고정했다.
  독립 리뷰어가 계산한 최종 해시와 일치한다. Audit·실행 기록은 실행 소스가 아닌 검토 산출물이다.

| 파일 | 목적·검토 경계 |
| --- | --- |
| `scripts/dr_precheck_executor.py` | 임시 3종 Probe, 결과 정규화/결속/신선도/해시, 로컬 저장, HOLD, CLI |
| `scripts/tests/test_dr_precheck_executor.py` | 실제 로컬 정상·실패·중단·위조·저장 실패·ASL 구조 검증 |
| `runbooks/automation/dr-precheck.asl.json` | 아직 Worker ARN이 연결되지 않은 Standard 흐름 템플릿, timeout/Catch/집계 분기 |
| `runbooks/operations/aws-dr-precheck-executor.md` | 실행 방법, 임시 계약·교체 경계, 후속 구현·운영 한계 |
| 본 Audit | 요구사항 추적·finding·독립 리뷰·검증 범위 기록 |
| `runbooks/evidence/2026-11-10-LBT-60-dr-precheck-executor.validation.json` | 실행 일시/소스 해시/원본 테스트 출력/합성 CLI 보고서 및 원본 바이트 |

ignored `.local/test-dependencies`는 기존 `scripts/requirements-capacity.txt`를 설치한 테스트 전용 경로다.
실행기 자체는 표준 라이브러리만 사용한다. `.local/dr-executor`는 재현 가능한 합성 실행 결과이며
클라우드 자원·고객 데이터·인증정보가 아니다. 테스트는 임시 디렉터리를 정리하고 Audit CLI 자료는 로컬에 남겨 둔다.
기존 Terraform/GitOps/DB/애플리케이션 파일은 변경하지 않았다.

읽은 지침: 사용자 AGENTS, `PRE_MERGE_AUDIT.md`, 저장소 `CONTRIBUTING.md`.
저장소 하위 AGENTS/TESTING은 검색 범위에 없었다. 기본 브랜치 직접 수정 대신 별도 `codex/` 브랜치를 사용했다.

## B. SSOT 추적성

최신 조회 원문:

- [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60), updated `2026-11-10T12:12:47.795+0900`,
  최신 댓글 #11166 포함. 실제 Fencing/전환/Failback/공식 RTO·RPO는 별도 수행·승인 경계다.
- [검증·Evidence 계약 60850179 v1](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179),
  `2026-11-10T03:10:39.396Z`. **협의 초안**이며 확정 API나 역할 분담으로 취급하지 않는다.
- [D-24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749),
  `2026-10-29T00:34:57.955Z`. 운영자 판단·Provider 실제 상태 기준·Mutation 무분별 재실행 금지.
- 사용자 대화의 최신 범위: **실행기 골격부터**, 임시 함수 연결, 이후 공통 형식/조회 함수로 확장.

다음 표의 테스트는 모두 최종 소스 SHA256 기준 실제 실행됐다. 실환경 조회는 전부 미실행이다.

| 요구사항/AC | 원문/버전 | 구현 위치 | 실제 자동 검증 | Evidence·공백/판정 |
| --- | --- | --- | --- | --- |
| 골격과 임시 세 점검 | 사용자 요청, 초안 §2 v1 | executor:17,46,59,153 | 기본 HOLD/세 필수 결과, 합성 PASS, CLI 5종 | 합성 범위 충족. 실제 계정·복제·배포 상태 NOT VERIFIED |
| 결과 3종과 HOLD 구분, 하나라도 미통과면 HOLD | 초안 §3~4 | executor:91,99,199 | FAIL/timeout/permission 상태 구분 | 로컬 충족. 운영 정책 미확정 |
| RUN/Plan/대상/check 결속, 과거 PASS 거부 | 초안 §3~5 | executor:46,104,169 | 다른 RUN/대상/Plan/schema/check, 중복 ID/경로 입력 거부 | 로컬 충족. 인증된 실행 권한·분산 잠금은 후속 |
| 관측/수집 시각·만료 재검증 | 초안 §3~5 | executor:118,188 | 누락·stale·미래·후속 단계 후 expiry | 합성 TTL만 검증. 운영 TTL/시계 신뢰 미합의 |
| 같은 판정과 원본 Evidence의 결속 | 초안 §3~4 | executor:128~141 | 해시 오류/임의 바이트/FAIL 원본을 PASS로 변조 | R1 해결·회귀 PASS. 원본 인증·원격 저장 후속 |
| 저장 불가·원본 유실/변조 시 성공 금지 | 초안 §4~5 | executor:144,177~198 | Evidence 쓰기 실패, 최종 게이트 전 삭제/변조 | 로컬 충족. 서울 장애 접근성 NOT VERIFIED |
| 중단·재실행 시 이전 결과 보존 | 초안 §4~5 | executor:163~174 | KeyboardInterrupt → HOLD/RUNNING, 같은 RUN 재사용 거부 | 자동 resume/retry 없음. 전원 장애/분산 복구 후속 |
| 전체 PASS도 실제 복구 승인과 구분 | 사용자 합의, D-24 v13, 초안 §4 | executor:168,199~226; ASL:50 | PRECHECK_COMPLETE여도 authorized/cloud_verified false | 충족. 복구 동작·Single Writer는 구현하지 않음 |
| Step Functions 단계·기록·HOLD 연결 자리 | 사용자 합의 | ASL:6~73; 운영문서:77 | JSON 파싱, check 순서/timeout/Catch/default/failure edge | 구조만 충족. Worker/서비스 validation/runtime NOT VERIFIED |
| 전체 LBT-60 DR 실증 | Jira 본문·최신 댓글 | 이번 범위 제외 | 없음 | Fencing/승격/DNS/Connector/Failback/재보호/RTO·RPO 미검증·미완료 |

HTTP/WSS/Connector/runtime/DB migration owning SSOT는 **이번 diff가 제품 요청·응답·작업·배포·DB schema를 변경하지 않으므로 적용 없음**.
실제 Probe/Delivery 함수 연결 때 해당 계약을 다시 읽어야 한다. 기존 `osaka_prepare.py`와 README 책임 경계를 확인했다.
그 도구는 인프라 메타데이터/조립 도구이며 Osaka replica/Argo 실제 PASS의 대체물로 연결하지 않았다.

## C. 실패·보안·수명주기

| 경계/위험 | 검토·검증 결과 |
| --- | --- |
| 입력/상태 | CLI scenario allowlist, 제한된 RUN_ID, 알려진 결과 status만 수용. malformed/누락/알 수 없는 값은 NOT_VERIFIED 또는 오류 |
| 예외/timeout | 예상 조회 오류를 NOT_VERIFIED로 기록. raw 예외 미보존. 현재 timeout은 합성 예외이며 실제 blocking timeout이 아님 |
| 결과 변조 | target/Plan/RUN 결속, 원본 바이트 sha, 합성 원본의 예상 verdict와 상태 대조. 기록 후 최종 재검증 |
| Evidence 실패 | 쓰기 실패는 성공 반환 불가. 기존 HOLD 체크포인트 유지. 처음 저장부터 실패하면 내구 HOLD 기록은 없으므로 CLI 오류로 표시 |
| 중복/동시성 | mkdir로 같은 로컬 RUN_ID 독점 예약. 기존 기록 덮어쓰기·자동 retry/resume 없음. 실제 다중 프로세스 경합은 직접 부하 시험하지 않음 |
| 중단/재시작 | KeyboardInterrupt 이후 HOLD/RUNNING 유지·ID 재사용 거부. OS crash/fsync/분산 lease는 이번 범위에서 보장하지 않음 |
| 리소스/정리 | 로컬 파일만 생성, Cloud/VM/DB/연결 자원 생성·삭제 없음. 비동기 thread/timer/socket 없음 |
| 민감정보 | 고정 합성 대상·검토된 합성 바이트만 수용, 알 수 없는 추가 필드/예외 원문 제외. 임의 live provider 응답 저장 경로 없음 |
| 권한/신뢰 | 로컬 사용자 파일시스템은 신뢰 경계. symlink 공격/악의적 로컬 파일시스템 변경/authentication·IAM은 검증·보장하지 않음 |
| 외부 정합성 | 실제 AWS/DB/OpenStack 조회 없음. Available/Lag0/PodReady를 Single Writer·복구 성공으로 판정하지 않음 |
| ASL 오류 | 예상 밖 Task 오류는 HOLD 기록 시도. 기록 실패면 Fail. Runtime/상위 timeout/payload 한도는 별도 관측·재조정 후속. AWS Succeed와 검증 PASS 구분 명시 |

## D. 실제 테스트와 Evidence

[기계 판독 실행 원본](2026-11-10-LBT-60-dr-precheck-executor.validation.json)에
실제 UTC·Windows/Python 3.12.14 환경, 테스트 stdout/stderr, 4파일 SHA256, 합성 CLI 기록을 보존했다.
환경 버전의 최종 값은 JSON `environment`를 따른다.

- 새 테스트 **15/15 PASS, skip 0**; 독립 리뷰어도 최종 수정본 15/15 재실행.
- 전체 `python -m unittest discover -s scripts/tests -p 'test_*.py' -v`: **102/102 PASS, skip 0**.
- 실제 CLI: 기본 NOT_VERIFIED/FAIL/timeout/permission → HOLD·exit1, 합성 all-pass → PRECHECK_COMPLETE·exit0,
  같은 RUN 재실행 → exit2. 모두 복구 승인 false. 원본 파일 바이트 해시를 별도로 대조했다.
- 초기 전체 시험: jsonschema 누락으로 98 discovery 중 97 PASS + 1 import ERROR.
  기존 requirements를 ignored 로컬 경로에 설치 후 재실행했다. 실패 이력을 JSON에 보존했다.
- 로컬 통합: 프로세스 실행→파일 기록→재조회/해시→exit code까지 검증.
- Mock: 모든 세 점검, timeout/권한 부족, 클라우드 관련 PASS/FAIL. **실제 Provider·Network 통합이 아님**.
- 미실행: AWS ValidateStateMachineDefinition/TestState/Standard 배포, Lambda/IAM/SSM/S3,
  실제 STS/RDS/Argo/Pod 조회, SaaS Browser/Connector E2E, DR 및 공식 RTO/RPO.
- Terraform/PowerShell/제품 전체 E2E는 해당 파일 변경이 없고 실행기와 호출 관계도 없으므로 재실행하지 않았다.

재현은 운영 문서의 Python 명령을 따른다. 전체 기존 테스트만 `scripts/requirements-capacity.txt` 설치가 추가 필요하다.
실제 사용한 실행 파일은 Codex 번들 Python이다. Windows `python` App Execution Alias가 동작하지 않아 번들 경로로 호출했다.
실제 계정·환경 입력, 개인 credential/helper 파일 없이 합성 시험 재현 가능하다.

## E. 수정 전 Findings와 조치

| ID·심각도 | 위치(수정 전) | 재현/영향·근거 | 조치·회귀 검증 |
| --- | --- | --- | --- |
| R1 / Medium(P2) | executor:132~135 | 합성 fail/not-verified 원본의 status/reason/failure_class만 PASS로 바꾸면 PRECHECK_COMPLETE. 동일 판정·Evidence 및 실패시 HOLD 요구 위반. 독립 리뷰어 로컬 재현 | 사용자에게 수정 전 보고 후 원본별 expected verdict 결속. `test_failure_or_unverified_original_cannot_be_relabelled_pass` 추가. NOT_VERIFIED/HOLD 재현 확인·독립 재검증 PASS |

초기 누락 패키지는 기존 테스트 환경 준비 문제이며 새 실행기의 런타임 dependency 결함과 구분한다.
해결되지 않은 confirmed finding 없음. 운영 미검증 영역은 위 표의 제한으로 남긴다.

## F. 독립 두 번째 리뷰와 판단

구현을 하지 않은 reviewer sub-agent가 PRE_MERGE_AUDIT/CONTRIBUTING,
동일 base/HEAD·4개 전체 구현 파일과 최신 Confluence 초안 v1을 직접 확인했다.
원본 R1을 재현했고 수정 후 동일 재현 및 추가 회귀 테스트를 다시 실행했다.
최종 소스 hash executor `2b152896d2404369de87033340c900ff17d7e754768fa0699b83939fbc52cd7e`,
test `b2f4cb57b9237b20bd5df801ec22032b5b664ce5d78376aad46cd29761facc47`.
검토 범위 내 추가 confirmed defect 없음. Audit·실행 JSON은 작성자와 독립 리뷰어가 원본 로그·코드/해시와 대조했다.
독립 리뷰어는 4/4 소스 해시, 15/102개 테스트 로그, 5종 CLI의 실제 로컬 보고서·원본 바이트·SHA256,
전체 6파일 목록을 재확인했다. 독립적으로 재실행한 테스트는 신규 15개이며 전체 102개는 로그 대조다.

**골격 범위 PR 가능**: 현재 요청인 임시 점검·HOLD·Evidence 연결 골격의 테스트와 독립 검토가 충족됐다.
단, 실제 Query/판정 합의/운영 내구 저장·권한·Worker 및 Cloud 통합 시험이 남아 있으므로
전체 1차 자동화 완료, DR 안전 PASS, LBT-60 완료로 표시할 수 없다.
