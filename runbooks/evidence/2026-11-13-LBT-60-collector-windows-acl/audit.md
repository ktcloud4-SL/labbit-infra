# Collector Windows CI · ACL 호환성 보완 audit

2026-11-13 KST. 사용자 요청과 개인 PRE_MERGE_AUDIT.md를 적용한 후속 검토다.
기존 [Collector audit](../2026-11-13-LBT-60-archive-collector/audit.md)의 최신 Jira11218·Confluence64782338,
요구사항 추적성·8개 findings·초기/최종 로그를 그대로 보존한다. 실제 AWS 조회/변경/업로드/삭제·Slack 전송은 이번에도 0회다.

## 기준 및 수정 전 finding

- base `78a48c9b27a55128e6fc25e34087d44f11987cb2`, parent `51ef0871e8e67a045fa73c3706e9952750ad789d`, main `eab14c79b7b8fbc63f3c19831eafde4e78c61dc4`.
  HEAD는 이 기록을 포함한 commit이며 [validation](validation.json)의 최종 tested SHA로 연결한다.
- parent [CI43353042056](https://github.com/ktcloud4-SL/labbit-infra/actions/runs/43353042056)는 **전체 실패**다.
  Linux job131648425966은 runtime469(Windows2 skip)·contract138·예제4·합성CLI·패키징/readiness·TF Mock6+8+42를 통과했지만,
  Windows job131648426181은 신규40 중 native2가 `PRIVATE_DACL_REQUIRED`로 ERROR였다. parent 로컬40/469 PASS와 구분한다.
- F-COL-09 / P2: parent `scripts/dr_archive_journal.py:110`의 SDDL 전체 문자열 비교.
  새 protected user-only DACL 설정 직후 CI Windows에서 문자열이 허용 집합과 일치하지 않아 정상 수집 준비도 거부했다.
  실제 CI의 구체적인 SDDL 값은 당시 출력하지 않았으므로 AI flag/SID 별칭 중 정확한 원인은 미확인이다.
  다만 문자열 직렬화에 의존하는 false rejection은 CI에서 재현됐다. 수정 전에 사용자에게 심각도·위치·영향·회귀 방향을 보고했다.
  [최초 Windows CI 로그](windows-ci-initial.redacted.log)는 ANSI·runner 절대 경로·줄 끝 공백을 정리한 전체 기록이다.

## 요구사항 → 구현 → 검증

| 기준 | 구현 | 검증 및 남은 한계 |
| --- | --- | --- |
| Windows 표기와 무관한 동일 최소권한 | Journal WindowsProtection._verify_acl: 실제 DACL/ACE/SID 구조 확인 | native D:PAI 디렉터리/파일 생성·재조회와 AI를 유지하는 직접 descriptor·SID 별칭 변환 검사. 실제 CI 확인은 새 HEAD에 한정 |
| 사용자 외 접근·상속 확대 금지 | present/non-null/non-defaulted DACL, single Allow ACE, FILE_ALL_ACCESS, EqualSid 현재 사용자 | 다른 SID/추가 ACE/읽기 전용 mask/Deny/잘못된 flag/보호 없는 root/빈 ACL 거부 |
| 폴더·파일의 기존 보호 조건 보존 | root OI/CI+protected, explicit file protected 또는 단일 inherited ID | 기존 broad child 거부·DPAPI 문맥·hardlink/sidecar·잠금·재개 회귀 유지 |
| 구조 해석 경계 | ACL revision/count, ACE 포인터/길이, IsValidSid/GetLengthSid, LocalFree | OS 반환/변환 descriptor만 처리. 악성 호스트·동일 사용자/관리자 침해 방어 아님 |
| 기존 페이지/UNKNOWN/HOLD 계약 | Collector/core/request/TF 불변 | 전체470 회귀·신규41. 실제 AWS/S3·remote QA 인수 아님 |

AI 같은 DACL control 표기는 ACE의 실제 권한을 추가하지 않으므로 문자열이 달라도 위 조건을 만족할 때만 통과한다.
로컬 SetFileSecurity는 AI를 지울 수 있어 직접 descriptor 검사도 포함했다. 합성 SY/S-1-5-18 비교는 SID 별칭 동등성 시험이며 실제 파일을 SYSTEM에 허용하지 않는다.
권한 기준을 Everyone/관리자로 넓히거나 native 테스트를 skip하는 방법은 사용하지 않았다.
근거는 Microsoft [control flags](https://learn.microsoft.com/en-us/windows/win32/secauthz/security-descriptor-control),
[GetSecurityDescriptorDacl](https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-getsecuritydescriptordacl),
[ACCESS_ALLOWED_ACE](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-access_allowed_ace)다.

## 실행 및 독립 검토

[신규41 로그](tests.log)·[전체470 로그](runtime-all.log)는 Windows Python3.12.14에서 failure/error/skip0이다.
SDK/CloudWatch는 fake credentials·Stubber·합성 자료이며 native Windows3개만 합성 자료로 실제 OS 권한/DPAPI를 호출했다.
전체 suite의 가격 JSON은 기존 모의 fixture 출력이다. 실제 AWS API/업로드/삭제/Slack은 0회다.
새 CI에서는 Linux470 중 Windows3 skip, Windows 신규41의 0skip을 별도로 확인한다. parent 실패는 새 CI로 소급 수정하지 않는다.

분리 reviewer `/root/review_archive_collector`가 semantic 권한 보존과 새 회귀를 직접 검토하고 신규41을 독립 실행했다(0fail/error/skip).
전체470는 원본 로그 검토이며 독립 전체 재실행으로 표시하지 않는다. 최종 누적 inventory·staged 바이트 검토는 validation에 기록한다.
누적 parent147개는 이전 audit/inventory146+self와 전체 바이트 대조하며, 불변 parent의 심층 검토는 이전 audit에 의존한다.
이번 변경은 journal/test/runbook/attributes와 이 후속 Evidence뿐이다. Terraform·SDK Collector·scope/request·과거 Evidence는 불변이다.

실제 Principal·승인·보관처·비서울 독립 경로·원격 Writer 연결·IAM 실효·retention30·정확 UTC 보존 기한은 미완료다.
DPAPI 로컬 보관은 원격 독립 Archive가 아니며 SQLite FULL/프로세스 종료 시험은 물리 전원 장애·전체 DB rollback 보장을 뜻하지 않는다.
네 가지 NOT_VERIFIED·전체 HOLD·recovery_authorized=false·Draft를 유지한다. audit는 실제 실행/merge·희철 QA 인수를 부여하지 않는다.

재현은 [Collector runbook](../../operations/aws-dr-cloudwatch-collector.md)의 pinned 설치와 신규 suite 명령,
`python -m unittest discover -s scripts/tests -p test_*.py -v`다. 개인 audit helper는 inventory/hash 생성용이며 제품 실행 의존이 아니다.

게시 검사에서 변환 CI 로그의 줄 끝 공백(P3, F-COL-10)을 확인해 게시본만 정리했다. 원본 다운로드 사본은 로컬에 보존하고 SHA와 변환 범위를 validation에 기록한다. 코드 변경은 없다.
