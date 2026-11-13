# CloudWatch Archive · 전용 권한과 실제 수집·보관 실행안

2026-11-13, LBT-60 / Draft PR #56. **설계·Terraform Mock 범위**다. 실제 AWS 조회·배포·업로드·삭제·Slack 전송은 하지 않았다.
[실행안 입력](../inputs/dr-cloudwatch-archive-execution.proposal.json)은 비실행 제안서이며 기존 수집 코어의 Plan이 아니다.
모든 실행 스위치는 false, 담당 Principal·승인·보관처·기한은 미확정 null이다. 이를 기존 CLI에 넘기거나 실제 실행 승인으로 사용하지 않는다.

## 근거와 현재 상태

- [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) 최신 댓글 #11217(11/13): **2A-03 PASS_SCOPED**.
  2A-06 자원·비용·보존 인수와 CloudWatch 원본 보존은 미완료다. 기존 Slack 수신 미확인 기록은 과거 상태다.
- [2A 인수 문서](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813) v7의 PM 지침과
  사용자가 공유한 11/13 희철님 QA 제안을 구분해 반영했다. QA 제안은 IAM 생성·조회·업로드 승인 자체가 아니다.
- 보관 범위는 [기존 scope Plan](../inputs/dr-cloudwatch-archive.plan.json)의 정확한 바이트 SHA256에 고정한다.
  Osaka, 해당 Lambda 로그 그룹, 11/12 **02:00 이상 02:30 UTC 미만**(KST 11:00–11:30), 네 Invocation과 전체 stream·주변 초기화/오류 기록이다.
  Invocation Tail 4KB와 CloudWatch 전체 원본은 다르다. 지난 실행 근거를 현재 RUN의 검증 PASS로 합산하지 않는다.

## Archive 전용 Terraform

기존 [2B root](../../aws/terraform/environments/osaka/dr-evidence-storage/README.md)에 별도 opt-in을 추가했다.
기본값은 `provision_storage=false`, `enable_archive=false`로 **0개**다. 저장소만 opt-in하면 기존 **10개**,
Archive까지 opt-in하면 동일 전용 저장소에 역할 3개·inline policy 3개를 더한 **16개**다.
기존 2A 버킷·Sender 역할·Secret·로그 그룹 및 retention은 변경하지 않는다.

| 주체 | 허용 범위 | 제한 |
| --- | --- | --- |
| Collector | 고정 로그 그룹 DescribeLogStreams, 해당 stream GetLogEvents | S3·Secret·Unmask·로그 쓰기·retention 변경 없음 |
| Archive Writer | `cloudwatch-archive/<archive_id>/<collection_id>/*` 조건부 PutObject 및 현재/지정 버전 재조회 | 삭제·타 prefix·목록·버킷/IAM 설정 변경 없음 |
| Archive QA Reader | 같은 경로 GetObjectVersion | VersionId 필수. 기본 현재 버전 읽기·쓰기·삭제·목록 없음 |
| QA inventory 옵션 | 명시적으로 켠 경우 같은 정확한 prefix의 ListBucketVersions | prefix 누락·다른 경로·전체 버킷 목록은 명시적 Deny |
| 배포/설정 확인 담당 | 별도 승인 범위의 backend·S3 설정·IAM 검토 및 저장된 실제 Plan 적용 | 위 runtime 역할에 배포·정리 권한을 넘기지 않음 |

합성 시험 경로 `dr-precheck/storage-trial/<trial_id>/`와 Archive 경로/역할/권한을 분리한다.
같은 전용 버킷의 SSE-S3·공개차단·소유권·Versioning·TLS·prevent_destroy를 공유하므로 물리 버킷 격리를 뜻하지 않는다.
기존 합성 역할에는 Archive 권한을 추가하지 않는다. 새 역할에 다른 Allow가 붙어도 범위 밖 action/resource를
거부하도록 명시적 Deny를 둔다. 실제 SCP·Boundary·resource policy·관리자 변경 효과는 Mock으로 검증되지 않는다.

Archive 쓰기는 bucket policy에서 `If-None-Match: *` 없는/다른 객체 생성 요청을 Deny한다.
작은 JSON의 단일 PutObject만 계획한다. CopyObject·멀티파트 지원은 제공하지 않는다.
버전 관리·조건부 생성·일반 역할의 삭제 차단은 **Object Lock/WORM·관리자 삭제 방지·30일 강제 보존이 아니다.**
SSE-S3 기본 암호화를 사용하며 신규 KMS 비용을 만들지 않는다. 실제 객체 AES256 Readback은 후속 시험이다.

신뢰 대상은 같은 계정의 정확한 IAM user/role ARN 집합이다. root·STS session·wildcard·타 계정·기존 Slack Sender는 거부한다.
QA 집합은 Collector/Writer와 겹치지 않아야 한다. Collector와 Writer는 같은 실행자가 **분리된 역할을 각각** 사용할 수 있다.
동일인이 다른 상위 역할도 맡거나 관리자 권한으로 정책을 바꾸는 상황까지 자동으로 막지 않는다.
승인 참조 문자열은 필수 입력 형식만 검사한다. 진짜 승인·Owner 수락·AssumeRole 허용 여부는 따로 확인한다.

### 수명주기

이 root는 한 합성 Trial과 한 Archive collection의 권한을 관리한다. `collection_id`는 역할 이름에도 들어간다.
역할 이름에는 archive_id가 없으므로 collection_id는 계정 내 관련 root 전체에서 중복되지 않게 정한다.
기존 collection의 prefix 보호 정책을 새 collection 값으로 덮어쓰지 않는다.
ID 변경·Archive opt-out은 역할/정책 제거 또는 교체와 기존 Archive 읽기 경로 상실을 유발할 수 있다.
평상시 종료 방법으로 false 전환·ID 회전·destroy를 사용하지 않는다. 기존 collection QA·보존 인수 후
별도 변경 승인을 받고 정확한 버전 읽기 경로를 유지한다. 병렬 collection 지원은 후속 설계다.
storage의 destroy guard는 IAM 제거까지 막는 기능이 아니다. backend/state·버킷 가용성과 실제 충돌은 미조회다.

## 실제 실행 순서와 단계별 중단 기준

아래는 **미래 승인된 작업의 실행안**이다. 현 CLI는 MemoryLogs 합성 전용이며 실계정 수집기를 제공하지 않는다.
별도 [Collector 라이브러리](aws-dr-cloudwatch-collector.md)에 SDK 연결·Windows 암호화 페이지 저장·중단 후 재개를 추가하고 모의 검증했다.
실제 호출은 하지 않았으며, Principal·보관처·승인 확정과 새 증분 독립 QA/실환경 검증이 먼저 필요하다.
별도 [Archive Writer/QA 라이브러리](aws-dr-cloudwatch-archive-storage.md)는 package·조건부 생성·지정 버전 재조회·메타데이터 저널의
모의 연결까지 추가했다. Collector에서 자동 호출하지 않으며 실제 업로드/독립 Readback은 미실행이다.
기존 `dr_storage_transport.py`는 합성 2B 시험 경로용이므로 Archive prefix로 입력만 바꾸어 사용하지 않는다.

| 순서 | 실행 전 조건 및 미래 작업 | 남길 Evidence / 중단 조건 |
| --- | --- | --- |
| 0. 확정 | Infra 배포자, Collector/Writer, 독립 QA Principal·RoleId·비서울 경로, 작업창, 제한 로컬 보관처, Owner·비용·보존 승인 확정 | 각 승인 참조·정확한 범위. null/충돌·독립 QA/실행 승인 미충족이면 HOLD |
| 1. 배포 | 별도 backend/key 소유권·잠금 확인. 기존 2B 입력 + Archive ID/collection/정확한 trust 입력. 승인된 실제 저장 Plan SHA 검토 후 별도 적용 승인 | 신규 root 예상16개, 기존2A/공유 자원 변경·삭제0. 기존 배포가 있다면 실제 diff만 재검토. 예상 밖 변경이면 중단 |
| 2. 읽기 검증 | 승인된 설정 조회자가 STS/계정/리전·로그 존재/retention·버킷 보호 설정·정확한 역할 trust 확인 | CW30일 적용은 실제 Readback 없으면 NV. Collector는 DescribeLogGroups·GetBucket 설정 권한이 없으므로 별도 담당이 확인 |
| 3. 수집 | 별도 read 승인 후 Collector identity 기록. scope SHA/작업창/상한 고정, 모든 stream과 모든 GetLogEvents 페이지 수집 | 요청 인수·UTC·RequestId·응답 형식·각 페이지 바이트/SHA·stream/페이지 목록·종료 근거. 오류·권한 부족·상한·부분 조회는 NV, 부분 결과 보존 |
| 4. 로컬 검증 | 페이지별 제한·암호화 저장 완료 후 외부 manifest SHA와 scope SHA에 묶어 재생 검증. 수집/무결성 완료 UTC 기록 | 원본 제공 형식(SDK 파생 JSON이면 명시), 누락 가능성·지연 유입·범위 한계. 정상 pagination도 완전성/진위 보증 아님 |
| 5. 원격 보관 | 별도 upload 승인 후 Writer로 고정 새 Key에 조건부 단일 PutObject. 반환 VersionId·UTC와 SHA를 receipt에 기록 | 응답 유실/UNKNOWN/충돌 시 자동 재업로드 금지. 정확한 Key/버전을 조회해 결과 확인 또는 HOLD. 동일 키 덮어쓰기 금지 |
| 6. Writer 재조회 | 반환된 지정 VersionId를 읽어 바이트/SHA·실제 암호화 확인. 닫힌 버전 manifest를 별도 전달 | 로컬 원본과 불일치·버전 미확정·필수 파일 누락이면 HOLD. 업로드 성공만으로 보관 완료 인정 안 함 |
| 7. 독립 QA | 승인된 QA가 서울 경로와 분리된 환경에서 STS 기록 후 manifest의 각 지정 버전 재조회 | Bucket/Key/VersionId/SHA 일치, 수집 한계·scope·전체 페이지·보존 UTC·담당·비용·승인 확인 후에만 보관 범위 PASS_SCOPED |
| 8. 종료 | 수집/쓰기 세션 종료·잔여 자원/버전/권한·비용 기록. 필요 원본은 확정 기한까지 유지 | 자동 삭제/권한 철회/retention 변경 금지. 12개2A 자원 처리와 별도 승인·인수 |

Collector/Writer/QA를 한 세션에서 체인 AssumeRole하는 방식을 전제하지 않는다. 각 승인된 source Principal에서
역할을 독립적으로 얻고 STS 신원을 기록한다. 새 역할의 Deny는 다른 역할을 다시 AssumeRole하는 권한도 허용하지 않는다.
SDK timeout/시도1회·신원/작업창·저장 실패·프로세스 중단의 페이지 복구는 모의/로컬 OS 시험으로 구분한다. 실환경 효과는 미검증이다.
기존 코어 한도는 32호출/20stream/1.2MB페이지/8MB원본이다. 상한 초과 때 범위를 조용히 줄이거나 자동 확대하지 않는다.
민감 원본·토큰·Webhook·로그 본문은 Git/Slack에 게시하지 않고 제한 보관처만 사용한다. Base64는 암호화가 아니다.

## 보존 기한·일정·비용

닫힌 보관 대상/VersionId 목록을 확정하고 `t_integrity`(수집·무결성 확인 완료 UTC)와
`t_version`(그 묶음의 최종 버전 생성 UTC) 중 **늦은 시각 + 30일**을 최소 `preserve_until_utc`로 기록한다.
추가 버전이 생기면 목록을 새로 닫고 다시 계산한다. 예: 11/15 03:00 UTC 검증 완료, 최종 버전 03:10이면
최소 12/15 03:10 UTC다. QA가 남으면 7일마다 필요성·비용을 재검토하고 자동 삭제하지 않는다.
CloudWatch retention 자체와 Archive 원본 보존 기간은 별개다.

최신 실제 retention은 미조회이며 마지막 알려진 값7일, 30일 적용은 NV다. 11/12 원본 만료 위험을 고려해
**11/18까지 필요한 원본 보존**을 목표로 한다. 2B가 늦어지면 이미 승인된 제한 보관처에 먼저 확보하는 대안을
검토하되, 아직 그런 보관처가 확인됐다고 가정하지 않는다. 실제 destination·ACL·암호화·Owner·승인·SHA 검증을
확정해야 하며 기존2A 버킷이나 개인 Downloads에 자동 대체 저장하지 않는다.

신규 Archive IAM6개와 기존2B 저장소를 사용하고 Lambda·KMS CMK·export task·추가 로그 그룹은 만들지 않는다.
기존 월5 USD는 2A/2B 합산 관리 목표이며 비용 승인/청구 차단이 아니다. 저장량·버전·요청·재조회 및 보존 연장 비용을
실행 담당이 기록하고 예상 초과 시 새 승인을 받는다. 신규 단가/실청구는 이번에 조회하지 않았다.

12개2A 자원은 KEEP7(기존S3 및 보호 설정6, 로그 그룹1) / HOLD1(Secret) / DELETE_PROPOSAL4
(Lambda·Event Invoke Config·IAM Role·Inline Policy) 제안만 유지한다. 필요 로그·코드/설정 보존·최종 비활성·향후 사용 계획과
팀 승인을 확인한 뒤 별도 정리한다. Secret 삭제와 실제 Slack Webhook 폐기는 별개이며 이번 Terraform은 어느 것도 하지 않는다.

## 검증 범위와 남은 결정

Terraform Mock42개(신규Archive20+기존22), fmt/validate 및 별도 reviewer의 audit를
[검토 기록](../evidence/2026-11-13-LBT-60-archive-terraform/audit.md)에 연결한다.
이 결과는 IAM JSON·입력 거부·opt-in 구조의 오프라인 검증이다. 실제 권한 거부/조건부 생성·Readback·원본 보존 인수는 미실행이다.
실제2B/Archive 미배포, Collector/durable 저장은 신규 코드·모의 검증만 수행했고 실제 연결 효과는 미검증이다.
실행 승인·역할 ARN/RoleId·보관처·backend·시간·보존 UTC·비용 담당은 미확정이다.
**네 가지 NOT_VERIFIED / 전체 HOLD / recovery_authorized=false**를 유지하며 전체 DR 승인을 뜻하지 않는다.

정책 의미의 기준은 AWS [CloudWatch Logs actions/resources](https://docs.aws.amazon.com/service-authorization/latest/reference/list_logs.html),
[조건부 쓰기 강제](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes-enforce.html),
[Deny/NotAction](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_elements_notaction.html),
[Deny/NotResource](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_policies_elements_notresource.html)다.
