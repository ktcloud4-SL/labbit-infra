# Archive storage · pre-merge audit

2026-11-13 KST, LBT-60 / Draft PR #56. 개인 PRE_MERGE_AUDIT.md 전체 절차와 CONTRIBUTING.md를 적용했다.
최신 사용자 범위는 희철님 응답 없이 가능한 오프라인 구현이다. 실제 AWS 조회·변경·업로드·삭제·Slack 전송은 이번 증분 **0회**다.

## 기준과 전체 변경

PR base `78a48c9b27a55128e6fc25e34087d44f11987cb2`, 증분 parent `a93838a21ebdc8365058c7e5808acd7840e73242`,
main `eab14c79b7b8fbc63f3c19831eafde4e78c61dc4`. HEAD는 이 기록을 포함한 commit이다.
[validation](validation.json)은 전체 누적 파일별 목적·SHA/bytes·정확한 테스트 소스·정의 라인을 기록한다. 자기 파일만 hash inventory에서 제외한다.
parent 누적152개는 이전 inventory151+self와 현재 bytes를 대조했다. 바뀌지 않은 파일의 심층 검토는
[직전 audit](../2026-11-13-LBT-60-collector-windows-acl/audit.md) 및 선행 audit에 의존한다. 모든 누적 파일을 이번에 새로 심층 검토했다고 주장하지 않는다.
main-only 변경과 누적/현재 파일의 겹침, 과거 Slack 실측36개·합성 보관4개 Artifact hash를 별도로 대조한다.

신규 런타임은 `scripts/dr_archive_storage.py`와 테스트다. CI Windows 전용 Storage step, 비활성 Writer/QA 요청2개,
실행 제안서와 Collector/실행안/Storage runbook, LF·Evidence byte보존 attribute, 이번 audit/log만 변경한다.
TF·기존 Collector/core/journal/합성 storage transport·SDK pin·판정 계약·과거 Evidence는 그대로다.
HTTP/OpenAPI·Connector·Terminal/Realtime·DB physical/runtime/backend 제품 계약은 이 누적 Infra 증분의 producer/consumer가 아니다.
앱 기능·Single Writer·VM reconciliation·DNS·DB 승격·failback 구현/실증으로 확대하지 않는다.

## 최신 SSOT와 추적성

이번 turn에서 Jira LBT-60 본문/AC/댓글과 Confluence 원문·footer를 직접 읽었다.
Jira updated `2026-11-13T11:58:53.263+0900`, 댓글11218 updated `11:11:09.775+0900`,
Confluence62881813 v7 본문과 최신 footer64782338(created `2026-11-13T02:08:19.747Z`)를 구분한다.
실제 실행 승인·Principal/보관처/비용/보존 담당은 새로 확정되지 않았다.

| 요구사항·원문 | 구현·경계 | 실행한 자동 검증 | 실환경·공백 |
| --- | --- | --- | --- |
| [LBT-60 AC](https://samsunglions.atlassian.net/browse/LBT-60): 안전한 DR·Evidence·역할 경계 | Storage는 보관 보조 라이브러리. 판정/4NV/HOLD 불변 | writer/qa e2e, 손상/신원/대상 거부, disabled entry | 실제 DR·RTO/RPO·fencing·failback 미실증, 이 증분 인수 범위 아님 |
| [댓글11218](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11218): c3d411e 설계 PASS_SCOPED, 실실행 별도 | prepare_package/validate_request/ArchiveTransport/store_live, 명시 opt-in만 | 원본scope/request/source/SHA·역할/RoleId·합성→live승격 거부 | 진짜 승인 문자열/비서울 경로 인증 아님. 희철님 새 QA 아님 |
| [footer64782338](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813?focusedCommentId=64782338): 지정 VersionId·SHA 독립 Readback | Writer 조건부PUT·GET, QA 별도manifest SHA+version, exact Archive key | Stubber+real SDK serialization/in-process HTTP, body/length/type/AES/version/hash 거부 | 실제 IAM/S3 버전/암호화/권한허용·거부 미실행 |
| 같은 QA 검토안: 중단 후 재개와 UNKNOWN 보존 | durable INTENT/RESULT, encrypted metadata journal, noautoPUT | subprocess exit, intent/response loss, commit/disk failure, local replay API0 | 실제 S3 성공+프로세스종료/네트워크 실패 미실증 |
| 같은 검토안: 늦은 시각+30일·기존 원본 불변 | manifest retention·future gate·source binding | 미래integrity/QA version거부, 두 보존 시작점, manifest/read replay 정합성 | 30일 강제보존/WORM 아님. 담당·정확 UTC·CWretention30 readback 미확정 |
| 사용자: AWS/Slack 실행 없이 준비 | noCLI/noautoCollectorUpload, DISABLED templates, no TF change | 비활성 입력 OS/SDK0, S3host/prefix/version/조건부생성 guard, retry/redirect1attempt | 실제 환경 전체 미실행. 2A03 과거 PASS_SCOPED는 이번 신규 실측 아님 |

## 수정 전 findings와 처리

초기 두 source snapshot과 raw 실패 로그를 보존했다. 사용자에게 수정 전 심각도·위치·재현·영향·회귀 방향을 보고했다.
아래 라인은 [initial-source.json](initial-source.json)의 초안 기준이다. 후속 SDK fixture는 [second-source.json](second-source.json)에 고정한다.

| ID·위험 | 초안 위치·재현 | 영향·처리·회귀 |
| --- | --- | --- |
| F-AS-01 / P2 | storage.py:91,341,347; integrity2099-01-01인 합성package도 PUT1·manifest2099 생성 | 미래 관측을 현재 증거로 취급. mutation/QA 전과 read/replay에 현재시각 gate. 미래writer/QA 거부·API0 시험 |
| F-AS-02 / P3 | storage.py:323; 신규 IDENTITY_INTENT 증가 누락, 최초0/재생1 | receipt 재현성 불일치. 증가/8회상한, 최초·재생 동일1 및9번째시도API0 시험 |
| F-AS-03 / P3 | storage.py:246–252; 신뢰 SHA에 맞춘 manifest의 서로다른 ARN/UserId session·개행RequestId | 신뢰해시가 의미 정합성 보장하지 않음. session동일/RequestIdallowlist/canonical JSON 검사 |
| F-AS-04 / P3 | storage.py:320–321; 완료replay가 common readbinding을 건너뜀 | 정상 암호체인 합성journal의 READ metadata를 바꾸면 불일치receipt 반환. 실제sealed bytes변조/현재 정상producer 장애 재현은 아님. 공통검증을 replay 앞에 이동해 방어 후 reviewer 합성 재현 확인, version/SHA/bytes불일치 회귀 |
| F-AS-T01 / P3 | tests:160; mockBody 교체 뒤 버린 이전Body를 closed검사 | 초기26 중1FAIL은 fixture. 폐기Body닫고 실제반환Body추적; metadata·body거부 시close 회귀 |
| F-AS-T02 / P3 | second tests:328; SDK HTTP 대역이 rawbody만 예상 | 두번째32 중1ERROR. SDK checksum aws-chunked를 대역에서 해석해 exactpayload검증. 생산runtime 변경 없음 |

최종 신규34개와 전체504개에 failure/error/skip0인 원본 로그를 연결한다. 초기 실패는 최종 성공으로 덮지 않는다.
F-AS-04는 선제적 방어 재배치와 독립 reviewer의 확정 재현 확인이 교차한 작업이며 sealed journal 취약점으로 과장하지 않는다.

## 실패·보안·수명주기 검토

- 입력·대상: exactschema·크기·해시·고정 Osaka/계정/버킷·exactkey·RoleId·요청상태·작업창을 검사한다.
  외부 전달manifest의 trusted SHA가 필요하다. 같은 문서의 selfhash만으로 신뢰하지 않는다.
- 실패/UNKNOWN: intent를 먼저FULLcommit. PUT 응답유실·결과commit 실패·409/412/429/timeout은 자동쓰기 재시도 없이HOLD.
  알려진 PUT VersionId가 commit되면 새 STS 후GET만. readresult/final 후 재개는 로컬 검증API0이다.
- 동시성/재시작: 공유 Journal의 단일 OS잠금·request/payload context·record chain·순서·상한을 재사용한다.
  subprocess 강제 종료를 실제 OS에서 실행했다. 물리전원장애·악성동일사용자·관리자·전체DBrollback 보증 아님.
- 보안: credentials는 메모리명시인수, ambientprofile/endpoint/proxy/CA/refresh/AssumeRole없음. raw providererrors 숨김.
  STS 최소 metadata만저장, 원본package는 메모리만, separate Writer/QA저널은 메타데이터만 DPAPI암호화한다.
  body는 예외에도닫고clientsetup실패/종료시client를닫는다. DPAPI 사용자/장비·승인된 고정디스크 제약 유지.
- 리소스수명: 클라우드자원 생성·정리 API없음. 실보관 후에도 자동삭제/enable_archive회전/IAM철회 없음.
  관리자 삭제까지막는WORM아님. 승인된 non-Seoul reader/보존담당/권한유지·정확종료UTC는 후속실증.
- 외부정합성: mockHTTP200·version/hash일치는 코드검증만이며 실제계정/IAM/SCP·동시S3충돌·독립접근 성공 아님.
  로그지연유입·완전성·wire진위·민감원본승인/취급·폐기절차는 사람 검토가 남는다.

## 실행·독립 검토·판정 한계

Windows Python3.12.14, pinnedSDK1.43.127. [신규34](tests.log), [전체504](runtime-all.log).
모든 AWS/S3/STS는 fake credentials·Memory·Stubber·in-process HTTP이며 실제네트워크0이다.
로컬nativeWindows는 기존Collector3+Storage1 합성자료 OS DPAPI/ACL 실제 실행이다. Linux CI는 이4개 skip;
Windows CI는 별도Collector41/Storage34에서skip0을 요구한다. CI 결과는 publication HEAD로 별도 확인하고 이 로컬결과로 대체하지 않는다.
TF 코드 불변이므로 로컬Terraform 재실행은 안 했다. parentMock6+8+42는 과거 결과이며 새CI에서 다시 실행한다.

구현과 분리된 `/root/review_archive_writer`가 신규 코드·producer/consumer·TF권한 경계·문서/CI/입력·failure/replay를 검토했다.
초기26 실패와 수정32 PASS, 최종34 PASS(skip0·5.955초)를 직접 독립 실행했다.
inventory164+self=165·tested source11개·초기snapshot4/4·원본/게시log SHA를 독립 대조했고 추가 차단결함은 발견하지 못했다.
이후 변경은 이 최종 검토 결과를 audit/validation 메타데이터에 닫는 작업뿐이다.
전체504는 source-bound 원본 로그 검토이며 독립 전체 재실행이라고 하지 않는다.
ignored SDK/dependency는 저장소pin으로 재현 가능하며 `.local` audit helper는 inventory생성 보조다. 제품실행의 필수미추적코드는 없다.

실제 라이브러리 호출·원본수집·업로드·독립Readback·실환경권한·보존·2A06인수·반자동복구실행은 미완료다.
오프라인증분은 요구사항·회귀·독립검토·누적추적성을 충족한 **Draft PR 반영 가능** 범위로 판단한다.
실실행/merge·희철QA 인수 승인을 부여하지 않는다. QA STS 신원은 제한저널에 있으므로 실제 인수 시 안전한 참조와 연결해야 한다.
네 가지 NOT_VERIFIED·전체HOLD·recovery_authorized=false를 유지한다.
