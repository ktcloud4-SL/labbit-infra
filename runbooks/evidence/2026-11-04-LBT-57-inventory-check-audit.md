# LBT-57 · Inventory 없는 사전점검 성공 차단 감사

2026-11-04. PR38 광근 PM의 [Request Changes 5763721077](https://github.com/ktcloud4-SL/labbit-infra/pull/38#pullrequestreview-5763721077)에 대한 최소 보완이다. 사용자 PRE_MERGE_AUDIT 및 저장소 CONTRIBUTING을 읽고 적용했다. 별도 프레임워크나 Terraform 변경은 추가하지 않는다.

## 검토 버전·전체 변경 범위

- Base `2b494893bb13fe75f10442868e039739e15648bb`, 시작 HEAD `a7e421347eccad51af3deb305bcbdb26db8c5457`, 작업 브랜치 `codex/LBT-57-seoul-redeploy`, 원격 게시 대상 `feat/LBT-57-osaka-pre-g5`/PR38. 원격 main `ca66c4de14d9f66d9b14a99b0a8416005cdf4a82`와 PR HEAD를 재확인했다. 최종 게시 SHA는 PR 본문에서 확인한다.
- 기존 전체203파일 검토는 [직전 감사](2026-11-04-LBT-57-product-baseline-audit.md)와 [파일별 해시](2026-11-04-LBT-57-product-baseline-results.json)를 승계한다. 기존201개 해시 중199개는 bytes 일치, 이번 수정은 `scripts/osaka_prepare.py`, `scripts/tests/test_osaka_prepare.py` 2개뿐이다. 이전 감사의 자기참조 제외2개도 변경하지 않았다. ALB 원본 보존과 이전 SA·Source·SSM·Product 계약은 유지한다.
- 이번 코드2파일과 감사/결과2파일을 포함한 전체205파일 목록·SHA256은 [현재 결과](2026-11-04-LBT-57-inventory-check-results.json)에 기록한다. 이전203파일을 전부 새로 구현 검토·실환경 실행했다는 뜻은 아니다. 변경된 코드·호출자·소비자와 상속 범위를 독립 검토한다.
- 파일별 목적: `osaka_prepare.py`는 check CLI의 Inventory 필수 경계, 테스트는 실제 CLI 성공/실패 회귀1개, 감사와 JSON은 SSOT·실행 범위·소스 식별 근거다. ignored `.local/inventory-review-fix/`는 로컬 테스트 로그와 추가 경계 결과만 보관하며 제품 입력·실행 필수 의존성이 아니다. 기존 ignored credential/state/plan/개인 IP를 stage하지 않는다.

## 최신 SSOT·추적성

현재 PM 리뷰와 사용자 요청이 이번 수정의 AC다. LBT-57 본문/관련 댓글(updated `2026-11-04T11:39:15.428+0900`)과 공동 준비 패킷 [53149698 v26](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/53149698)을 읽기 조회했다. 기존 서울 RDS를 재생성해 새 합성 데이터를 넣는 Source 결정과 G5/G6 실행 분리를 유지한다. 패킷의 과거 Infra HEAD/검증 수치는 당시 이력으로만 취급한다. Jira/Confluence는 수정하지 않았다.

| 요구사항·AC | 원문·버전 | 구현·영향 경계 | 실행한 자동 검증 | 실환경 Evidence·공백 |
|---|---|---|---|---|
| Inventory 생략/빈 값으로 check 성공 금지 | PM 리뷰5763721077, 사용자 최신 요청 | `scripts/osaka_prepare.py:247` nonempty dict guard, CLI exit1+blocker | 신규 `test_check_requires_nonempty_inventory_even_with_approved_config` 1개: 승인·설정 충족 상태에서 omitted/{} /null/[]/빈 문자열 거부 | 실제 AWS Inventory 조회 아님. 임시 합성 JSON으로 CLI 실행 |
| 유효한 최신 Inventory의 기존 검증 유지 | 같은 리뷰, preflight README | nonempty dict는 기존 blockers의 request/account/time/Source/backup/engine/offering/state/AZ 검사로 전달 | 같은 신규 테스트의 valid metadata exit0, 기존 stale/다른 Source/다른 요청/실패 조회 거부 회귀 통과 | 유효 합성 Fixture PASS이며 현재 Source 존재 증거 아님 |
| assemble 오프라인 동작 유지 | 같은 리뷰의 명시적 제외 범위 | blockers(config) 및 assemble 호출자 변경 없음 | 기존 생성/namespace·SA 경계/잘못된 handoff/덮어쓰기 거부 테스트 통과; deployment_authorized=false 유지 | package 생성은 실행·유료 비용·G5 승인 아님 |
| 빈 CLI 인자·빈 파일·없는 파일도 실패 | Inventory 입력 경계 | 빈 arg는 guard exit1; 파일 읽기/JSON 오류는 기존 exit2 | 추가 CLI 실행: 빈 인자1 / 빈 파일2 / 없는 파일2, 모두 nonzero | 로컬 파일 경계만 검증, 원격 API 사용 없음 |

HTTP/Connector/Realtime·DB migration·runtime 계약은 이번 변경이 제품 요청/DB schema/실행 이미지를 바꾸지 않아 신규 변경 대상이 아니다. 전체 PR에 대한 해당 계약 검토는 직전 감사의 범위·한계를 승계한다.

## 수정 전 finding·회귀

| ID·심각도 | 시작 revision 위치 | 재현·영향 | 보완·검증 |
|---|---|---|---|
| INV-01 / P1 | a7e4213 `scripts/osaka_prepare.py:124,247` | 모든 approval=true와 허용 IP를 채운 합성 설정으로 check 실행 시 --inventory 생략/{} 모두 blockers=[] / exit0. 실제 Source를 확인하지 않고 사전점검 성공으로 해석될 수 있음. 사용자에게 수정 전에 재현 결과 보고 | check에 nonempty dict 필수 guard만 추가. blockers의 config-only 동작과 assemble 유지. 신규 테스트1개를 먼저 실행했을 때 누락·빈 입력5개 모두 실패(red); 수정 후 정상 입력 포함 전체 통과(green) |

## 실패·보안·수명주기 검토

- omitted/JSON null/{} /[]/빈 문자열 및 잘못된 top-level type은 Inventory 필수 blocker를 반환한다. 비어 있지 않은 Inventory는 기존 최신성·계정·Source 식별 검사를 우회하지 않는다. 완전한 JSON schema 검증 확장은 이번 최소 요청 범위가 아니다. 형식이 잘못된 nonempty 객체는 기존 예외 처리/오류로 nonzero이며 PASS로 승격하지 않는다.
- config-only blockers는 assemble에서 계속 필요하므로 함수 자체에 Inventory 필수 조건을 추가하지 않았다. 기본 예제의 미승인·허용 IP 누락도 계속 blocker다. 테스트는 설정의 다른 blocker 때문에 우연히 실패하지 않도록 모두 충족시킨 뒤 CLI 결과를 확인한다.
- check는 로컬 JSON 읽기와 결과 출력만 수행한다. Inventory 자동 조회·AWS write·DB 연결·자격증명 조회·재시도·외부 리소스 생성/삭제·새 상태 저장 없음. 반복 실행은 리소스 수명주기를 바꾸지 않는다. 동시성·재시작·generation/소유권 변경은 이 guard에 적용되지 않는다.
- CLI exit0이어도 deployment_authorized=false를 유지한다. Inventory는 기존 read-only collector 결과를 신뢰하는 로컬 파일이며 서명/실시간 존재 증명이 아니다. Source가 아직 없거나 backup이 꺼졌으면 최신 Inventory와 기존 검증으로 계속 실패해야 한다. AWS 실제 결과·승격/Fencing·SSM 연결·예산/실행 승인과 구분한다.
- fixture의 account/ARN/IP는 문서용 합성값이다. 실credential/DSN/State/plan/개인 IP를 추가하지 않는다. provider/Terraform/네트워크·IAM·실행 스크립트는 변경하지 않는다.

## 실행·Evidence·독립 검토

- Windows PowerShell7 / Python3.12.14에서 `python -m unittest discover -s scripts/tests -v`: **87 PASS / 실패0 / skip0**. 기존86개+실제 CLI 회귀1개(6 subcases)다. 기존 YAML 의존성은 PYTHONPATH `.local/synthetic/python-deps`로 제공했다. Git/Git Bash가 필요한 기존 Fake psql 경계도 실행했다.
- 테스트의 Inventory는 합성 메타데이터이며 AWS CLI를 실행하지 않는다. 전체 suite의 Fake/Mock·임시 Git/파일·shell stub 경계는 직전 감사와 같다. 추가 입력 경계3개도 실제 CLI로 확인했다. `.local/inventory-review-fix/python-tests.log`, `boundaries.json`이 로컬 원본이며 공유 결과 JSON은 비민감 요약과 실행 소스 해시를 포함한다. 이전 red 실패5개를 green 결과로 숨기지 않는다.
- Terraform 코드가 그대로이므로 과거 validate/Mock·렌더 결과는 기존 해시 일치 범위로 승계하고 이번에 재실행했다고 하지 않는다. 원격 CI PASS·실AWS·DB migration·RTO/RPO 실측은 이번 증거가 아니다.
- 독립 reviewer `/root/pr38_fencing_readiness_review`는 코드2파일·호출자·기존201해시 중199일치/2변경과 이전 감사2개 불변을 별도로 확인했다. 전체 Python87 PASS/skip0 및 추가 CLI 경계3개도 독립 실행했다. 확인된 신규 미해결 finding 없음. 구현과 분리된 read-only 검토이며 최신 외부 원문은 부모 조회 범위를 승계한다.
- 최종 stage는 명시한4파일로 한정하고 전체 후보 해시/staged blob·whitespace·ALB 원본·main 합성 병합 가능 여부를 대조한다. 감사 자체는 새 승인 수단이 아니다.

## 판정·잔여 경계

**판정: PM이 요청한 check 경계 보완은 재리뷰 가능.** 재현된 INV-01은 해결됐고 회귀·전체 Python·독립 검토를 통과했다. 최종 staged 검증 결과는 결과 JSON 및 PR 게시 기록에 남긴다. 이 판정은 이 최소 보완 범위다. 실제 새 Seoul Source의 존재·backup·replica 지원, AWS locked plan/apply·SSM·DB·Fencing·Failback·Cleanup, 비용/실행 승인 및 G5/G6는 담당 Owner의 후속 검증이다. 다른 팀원 리뷰와 최종 main 병합을 자동 완료 처리하지 않는다.
