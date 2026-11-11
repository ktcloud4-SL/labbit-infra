# TARGET_IDENTITY 읽기 전용 AWS 조회 함수 — Pre-merge Audit

2026-11-10 KST. 사용자 AGENTS 및 `PRE_MERGE_AUDIT.md` 전체 절차 적용.
요청 범위는 실제 STS/RDS/EKS를 호출하는 조회 함수와 독립 Lambda 진입점이다.
판정기 재구현, 기존 실행기에 임시 PASS 연결, 운영 배포, DR 전환은 포함하지 않는다.

## A. 기준과 전체 변경 범위

- 저장소 `ktcloud4-SL/labbit-infra`, 브랜치 `codex/feat/LBT-60-dr-precheck-executor`.
- base = HEAD = 최신 origin/main `f346e4432c32edfa3c2c6b47f9dfc3bf46e16fbd`.
  이 세션에서 fetch 후 fast-forward했다. 추가 main 변경은 서울 WAF 및 WAF 문서뿐이다.
  TARGET_IDENTITY/Lambda/공통 계약과 호출 관계가 없고, 기존 추적 파일의 로컬 수정은 없다.
- 실행 코드는 미커밋 상태. staged/unstaged tracked diff는 없고 **untracked 21개 전체**를 검토한다.
  source SHA256, 원본 실행 로그, ZIP 바이트 검증은 동명의 `.validation.json`에 고정한다.
- 이전 두 Audit/validation 쌍은 과거 ddb849a/641d41e 시점 기록이다.
  파일을 보존하고 현재 코드 테스트 근거로 재사용하지 않는다.

| 전체 파일 | 목적·영향 경계 |
| --- | --- |
| `aws/lambda/dr_precheck/__init__.py` | 패키지 import; 기존 계약 v8 시점 주석은 역사 정보 |
| `aws/lambda/dr_precheck/contract.py` | 기존 §11 wire/RUN/target/시각/TTL/안전 사유 코드. 조회 판정기를 대신하지 않음 |
| `aws/lambda/dr_precheck/storage.py` | 기존 S3/FileStore 생성 전용·크기 제한·재조회 경계 |
| `aws/lambda/dr_precheck/workflow.py` | 기존 합성 Begin/Check/Finalize/HOLD, 소유권·원본 결속 유지 |
| `aws/lambda/dr_precheck/handlers.py` | 기존 네 Handler + 신규 독립 읽기 조회 Handler, 예외 비노출 |
| `aws/lambda/dr_precheck/target_identity.py` | 신규 STS/RDS/EKS 관측 수집, 계정 조회 가드·선별 응답·오류 매핑·client close |
| `scripts/dr_precheck_executor.py` | 기존 합성 로컬 드라이버, AWS 호출 없음 |
| `scripts/package_dr_precheck.py` | ZIP allowlist에 조회 모듈 추가, 기존 덮어쓰기 금지 유지 |
| `scripts/requirements-dr-precheck.txt` | 시험 SDK 두 패키지 버전 고정; ZIP/runtime SDK와 구분 |
| `scripts/tests/test_dr_precheck_executor.py` | 기존 27개, 공유 Handler/import/ZIP/ASL/Fake S3/원본 무결성 경계 |
| `scripts/tests/test_target_identity.py` | 신규 16개, 실제 SDK 모델 Stubber + Fake 실패 시나리오 |
| `runbooks/automation/dr-precheck.asl.json` | 기존 SIMULATION 템플릿 그대로, 새 조회 Handler에 연결 안 됨 |
| `runbooks/inputs/dr-precheck-wire.example.json` | 기존 §11 판정 후 최소 예시. v9 §11 내용과 같은 구조 |
| `runbooks/inputs/target-identity-request.example.json` | 신규 판정 전 조회 요청, 가상 ID/계정만 사용 |
| `runbooks/operations/aws-dr-precheck-executor.md` | 실제 함수/입력/실행/오류/후속 Adapter/SDK/실환경 제한 설명 |
| `runbooks/evidence/2026-11-10-LBT-60-dr-precheck-executor-audit.md` | 과거 골격 Audit, 현재 구현과 구분해 검토 |
| `runbooks/evidence/2026-11-10-LBT-60-dr-precheck-executor.validation.json` | 과거 합성 실행 원본, 변경 안 함 |
| `runbooks/evidence/2026-11-10-LBT-60-dr-precheck-lambda-audit.md` | 과거 Lambda 골격 Audit, 변경 안 함 |
| `runbooks/evidence/2026-11-10-LBT-60-dr-precheck-lambda.validation.json` | 과거 Lambda 골격 실행 원본, 변경 안 함 |
| 본 Audit | 전체 추적성/실패/보안/수명주기/독립 검토 기록 |
| `runbooks/evidence/2026-11-10-LBT-60-target-identity.validation.json` | 이번 소스·실제 시험 원본·합성 관측 샘플·ZIP 검증 |

저장소 CONTRIBUTING을 직접 읽었고 aws/scripts/runbooks 하위 AGENTS/TESTING은 없었다.
ignored `.local/test-dependencies`는 기존 capacity 시험 의존성과 새 SDK를 로컬 설치한 경로다.
`.local/target-identity-*.log`와 ZIP은 비민감 재현 산출물이며 인증 파일이 아니다.
로컬 AWS CLI 프로필 존재는 확인했으나 credential 파일을 읽거나 인증정보를 출력하지 않았다.
현재 승인된 실행 계획의 실리소스 입력을 불러오지 않았으므로 실계정 조회를 실행하지 않았다.
미검토 실행 소스 파일은 없다. HTTP/WSS/Connector/runtime/DB migration은 제품 계약·작업·DB schema·배포를
변경하거나 호출하지 않는 별도 인프라 관측 함수여서 이번 diff 적용 대상이 아니다.
실제 Connector·앱 기능 검증을 연결하는 후속 작업에서는 해당 SSOT를 다시 확인한다.

## B. 최신 SSOT와 추적성

- [계약 60850179 v9](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/60850179),
  `2026-11-10T05:46:27.622Z`, §2/8.2/11~15. **협의 초안**이며 운영 채택·업무 배정 확정으로 해석하지 않음.
- [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60), updated `2026-11-10T14:50:36.833+0900`,
  최신 댓글 #11174. process success와 business verdict/GO 구분. 전체 DR AC는 후속이다.
- [D-24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749),
  `2026-10-29T00:34:57.955Z`, 운영자 판단·Provider 실제 상태 대조·Mutation 재실행 통제.
- 공식 SDK STS/RDS/EKS API 및 Botocore Config를 직접 조회했다. 링크는 운영 문서 말미.
- 기존 `scripts/osaka_prepare.py:54`의 STS 계정 확인 후 추가 읽기 원칙을 재확인했다.
- 희철님 개인 PR #24의 코드 인수/상호 연동은 이번에 하지 않았으며 이전 404 제한이 남는다.

| 요구사항·AC | 원문·버전 | 구현 파일·라인 | 실제 자동 시험·실행 Evidence | 실환경·공백·판정 |
| --- | --- | --- | --- | --- |
| 실제 계정·DB ID/ARN·EKS name/ARN 수집 | 사용자 요청, 계약 v9 §2 | target_identity:23,90,117 | `test_three_scoped_reads_only...`, `test_real_sdk_models...` PASS; validation 원본 로그 | 코드/SDK 모델 충족, 실 AWS 응답 NOT RUN |
| 정확한 리전·특정 DB/클러스터만 조회 | 공식 API, v9 §2 | target_identity:23,143 | exact params·region/endpoint/config 시험 PASS | Lambda IAM/네트워크 미검증 |
| STS만으로 PASS 금지, 잘못된 계정 추가 조회 방지 | v9 §8.2, 기존 prepare | target_identity:138 | wrong Account/ARN·STS 실패·ARN 누락 시험 PASS | mismatch 사실은 보존, 최종 판정은 후속 |
| 부분 오류 시 다른 관측/확인된 불일치 보존 | v9 §8.2/13 | target_identity:71,90,143 | RDS 오류+EKS 수집, ARN/name mismatch 원래 값 보존 PASS | 최종 FAIL/NV 변환은 희철님 Adapter 후속 |
| 권한·timeout·없음·인증·throttle를 안전하게 구분 | v9 §12/13, SDK | target_identity:38 | provider code/SDK 예외·client 생성 실패·raw secret 차단 PASS | 실제 각 IAM/오류 응답 미실행 |
| 실제 수집 시각·동일 RUN/target/plan 연결 | v9 §11/13 | target_identity:117,153 | 재호출 6회 조회·UTC 증가·요청 복제 시험 PASS | 응답 수신 시각, 원자 snapshot/승인 Plan 신원 아님 |
| 관측 입력과 판정 후 Wire 분리 | v9 §11~15 | target_identity:1,153; handlers:44 | `collection_complete` true+실제 mismatch 반례도 HOLD, status/PASS 없음 PASS | observation schema는 제안, 희철님 매핑 미합의 |
| Task 성공·수집 완료가 GO 아님 | v9 §15, D-24 | target_identity:153; workflow:151; ASL | 독립 Handler 항상 HOLD·승인 false, 기존 전체 합성 gate 회귀 PASS | 복구 실행 기능 없음, 공통 판정 미연동 |
| Lambda import/패키징 가능 | 사용자 기존 Lambda 요청 | handlers:44; package:9 | Handler Fake 시험 + 기존 ZIP 격리 프로세스 import/호출 PASS, 새 ZIP 6파일 해시 대조 | Lambda Linux/runtime/실배포 미검증 |
| 기존 RUN·Evidence·HOLD 동작 보존 | 계약 v9 §11~15 | contract/workflow/storage/ASL | 기존 27개 포함 전체 130개 PASS | 기존 S3도 Fake, 실 S3/서명/Seal/원본 출처 미검증 |
| 전체 FO/FB·Single Writer·RTO/RPO | LBT-60·D-24 | 제외 | 실제 전환·DB·DNS 호출 없음 | 전체 Jira 미완료, 후속 실증 필요 |

모든 시험은 아래 validation에 고정한 현재 미커밋 소스에서 실행했다.
희철님 개인 136개 합성 시험은 이 저장소의 130개 실행 결과와 별개이며 합산하지 않는다.

## C. 실패·보안·수명주기 검토

| 경계 | 검토·검증·남은 한계 |
| --- | --- |
| 입력 | 정확히 run_id/target/plan_ref, 공통 target 형식/Osaka 리전·크기 제한, 잘못된 입력은 client 생성 전 거부. 개인 token/endpoint/profile 추가 필드 거부 |
| Provider 응답 | allowlist 식별 필드만 보존. 잘못된 자료형/누락/다중 DB 응답은 INVALID_RESPONSE, 확인한 정상 필드는 유지. 실제 ARN의 다른 계정·리전·이름은 제거하지 않음 |
| 보안·권한 | role/provider chain 사용, 고정 HTTPS regional endpoint, 요청에서 credentials/endpoint 선택 불가. 원본 오류 메시지·사용하지 않는 API 응답 필드 출력 안 함. 입력 Plan의 승인·Invoke IAM은 코드가 증명하지 않음 |
| 순서·부분 실패 | STS scope 불명확하면 RDS/EKS 미호출. 이후 RDS 오류에도 EKS 수집. STS mismatch를 지우거나 무조건 NOT_VERIFIED verdict로 바꾸지 않음 |
| timeout·늦은 응답 | API connect3/read5·시도1, 엄격한 전체 deadline 아님. credential refresh/DNS/SDK 처리 및 Lambda 강제 종료 미시험. 중도 종료면 반환값 자체가 없을 수 있어 후속 실행기 HOLD 필요 |
| 재시도·재시작 | 조회는 매번 새로 실행, 캐시/자동 재시도/자원 Mutation 없음. retryable은 힌트. 이전 RUN 결과를 재사용하거나 저장한 PASS로 반환하지 않음 |
| 동시성·ID 재사용 | 독립 함수는 공유 상태·저장·RUN 잠금을 사용하지 않아 병렬 관측 간 overwrite가 없음. 현재 RUN 인증/manifest 연결은 후속. 기존 workflow 소유권/생성 전용 저장 시험은 별도로 PASS |
| 외부 정합성 | collection_complete는 필요한 식별값 수집만 의미. mismatch가 있어도 true 가능하다는 반례 시험·문서 명시. 데이터 정합성/복제·Single Writer/서비스 정상은 판단 안 함 |
| 연결 정리 | 각 조회의 client를 finally에서 close, 실패 시도도 close 시험. close 오류 원문은 버리고 이미 얻은 사실 보존. 생성한 Cloud 자원·thread/timer 없음, Cloud Cleanup 해당 없음 |
| 저장·Evidence | 독립 Handler는 관측 JSON만 반환. 기존 S3/manifest/Seal·원본 인증과 통합 안 됨. §11 최종 status/Evidence를 허위 생성하지 않음. 후기 Adapter·저장 실패 시험 필요 |
| 공유 소비자 | 기존 check_handler/ASL은 합성 전용 비교를 그대로 유지. 새 모듈 lazy SDK import로 기존 ZIP/로컬 무인증 시험 가능. 기존 27개 회귀 PASS |
| 운영 설정 | 실제 Lambda는 IAM·네트워크·timeout·SDK 호환/고정 추가 확인. 로컬 requirements 고정과 런타임 SDK vendoring은 다르며 문서에서 분리 |

## D. 실제 시험·Evidence와 재현

- Windows, Python 3.12.14. SDK Boto3/Botocore **1.43.127**.
- 신규 테스트 **16/16 PASS, skip 0**. 14개는 Fake/로컬 Handler 행동, 2개는 SDK Config/Stubber 경계.
- 전체 Python 테스트 **130/130 PASS, skip 0**. 기존 실행기 27개, 기존 저장소 87개 포함.
- 독립 리뷰어도 신규 16개와 전체 130개를 각각 직접 실행하여 PASS했다 (전체 8.031초, skip 0).
  실제 production factory도 합성 환경 인증값으로 세 SDK client를 생성해 리전/endpoint/재시도 설정을 확인했다.
  이 추가 시험은 client 생성까지만이며 AWS API 요청은 없었다.
- ZIP은 여섯 모듈만 포함하며 소스 바이트와 대조했다. 기존 전체 시험에서 변경된 packager로 생성한 ZIP을
  격리 Python 프로세스에서 import하고 기존 begin Handler까지 호출했다. 새 Handler는 checkout에서 Fake로 호출했다.
  생성한 새 ZIP도 SDK가 없는 격리 프로세스에서 새 Handler import/잘못된 입력 거부를 별도 확인했다.
- validation에 정상·부분 오류·계정 불일치의 **가상 관측 샘플**을 보존한다. 실제 AWS Evidence가 아니다.
- 실 AWS STS/RDS/EKS 호출, 실 IAM·인증·네트워크, Lambda Linux/runtime/Step Functions/S3 배포 및 E2E는 **NOT RUN**.
  로컬 profile 목록만 확인했으며 실제 세션 유효성·리소스 존재를 검증하지 않았다.
- 새 테스트의 최초 실행부터 모두 PASS. 독립 리뷰어의 추가 SDK 생성용 scratch harness 첫 시도는
  OS 환경을 모두 비워 Windows SSL 초기화가 실패했다(SystemRoot 누락). OS 환경을 유지한 harness로
  수정 후 세 client 생성 PASS. 제품 코드 문제/제품 수정이나 suite 실패는 아니며 해당 시도를 구분해 기록한다.
  과거 환경 준비 실패는 보존한 두 역사 validation 기록을 따른다.
- Terraform/PowerShell/제품 Browser·Connector E2E는 관련 코드·호출 변경이 없으므로 이번에 실행하지 않았다.

재현: 운영 문서 명령 + 전체 시험에 기존 `scripts/requirements-capacity.txt`를 설치한다.
로컬 테스트 의존성 경로를 PYTHONPATH에 지정하고 번들 Python으로
`-m unittest discover -s scripts/tests -p test_*.py -v` 실행.
일반 Python 환경은 pip로 두 requirements 파일을 설치하면 되며 AWS 인증정보 없이 시험 가능하다.
패키지 생성은 `scripts/package_dr_precheck.py --output .local/<새이름>.zip`.
ZIP·로그·샘플은 로컬에서 보존하며 Cloud 자원 생성/정리 내역은 해당 없음이다.

## E. Findings와 수정 이력

현재 요청 범위의 작성자 전체 검토 및 독립 코드 리뷰에서 **확인된 결함 없음**.
따라서 이번 구현에서 finding을 숨긴 채 수정하거나 미해결 confirmed finding을 완료 처리한 항목이 없다.
이전 골격 R1/F1/R2는 이전 Audit에 보고 후 수정된 이력이며 관련 회귀는 이번 전체 시험에도 통과했다.
실환경·판정기·저장소/신원·상위 timeout 미검증은 결함이 확인된 것과 구분해 위 제한으로 유지한다.

## F. 독립 리뷰·최종 판단

구현하지 않은 reviewer sub-agent `review_target_identity`가 사용자 Audit/CONTRIBUTING,
전체 변경과 영향받는 공유 코드, 최신 Confluence v9/Jira #11174를 직접 확인했다.
SDK 모델/Fake 신규 16개 및 전체 130개 독립 실행 PASS, 추가 confirmed code finding 없음.
최종 산출물도 독립 대조했다. 현재 소스 해시 15개·과거 Evidence 4개·전체 21파일 목록,
원본 16/130 시험 로그, ZIP 여섯 모듈과 소스 바이트, 합성 관측 세 시나리오 재실행 및 해시가 모두 일치했다.
검토한 범위에서 추가 confirmed finding 없음. 최종 문구 수정 후 Audit 해시를 갱신한다.

**판정: 요청한 조회 함수 구현·오프라인 검증 범위는 PR 가능.** 실제 PR은 생성하지 않았다.
이는 코드 검토 범위 판정이며 운영 준비도·실 AWS 동작 확인·실제 1차 자동화 완료 판정은 아니다.
실환경 및 통합 운영 준비도는 미검증으로 판정 불가다. 다영역 DR 변경의 담당자 리뷰는 실제 PR에서 별도 필요하다.

**현재 실환경과 전체 DR 상태:** 운영 미검증. 기존 ASL은 합성, 새 조회 함수는 독립 callable/Handler이며
희철님 판정·Evidence 저장·실행기 Adapter·IAM/네트워크·실 AWS 샘플 시험이 남아 있다.
LBT-60 완료, 공식 RTO/RPO 확인, DR 전환 자동화 완료로 표시할 수 없다.
원격 push·PR·merge·배포·외부 메시지 전송은 수행하지 않았다.
