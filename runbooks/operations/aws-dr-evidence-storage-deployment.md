# Stage 2B · Evidence 저장소 배포안

2026-11-12. 사용자 선택 기준을 [2B Plan](../inputs/dr-stage2b-storage.plan.json)에 반영한 **설계 검토안**이다.
후속 구현으로 [별도 Terraform root](../../aws/terraform/environments/osaka/dr-evidence-storage/README.md)와
오프라인 Mock22개를 연결했다. 기본 비생성0개·명시적 생성10개를 Mock Plan에서 확인했다.
실제 backend/계정 Plan·IAM 정책 배포·AWS 호출은 없으며, 생성·쓰기·부정 시험·정리는 각각 실행 전 승인 대상으로 남긴다.
4개 NOT_VERIFIED와 HOLD, recovery_authorized=false를 유지한다.

11/13 Archive 확장: 아래10개는 합성 저장소 기준이다. 별도 `enable_archive=true`는 전용 Collector/Writer/QA
역할·inline policy6개를 추가해 총16개를 계획한다. 기본false·합성 경로 정책은 유지한다.
별도 prefix·실행 승인·보존 기준은 [Archive 실행안](aws-dr-cloudwatch-archive-execution.md)을 따른다.
Archive 원본은 수집/무결성 완료와 최종 버전 생성 중 늦은 UTC부터 최소30일 보존하는 제안이며 실제 적용하지 않았다.

[보관 시험 도구](aws-dr-evidence-storage-tool.md)도 구현했다. CLI는 MemoryS3만 사용하며
원본/재조회 SHA256·VersionId·충돌·불명 결과를 모의 검증한다. 실제 SDK 실행기/배포 승인으로 해석하지 않는다.

## 변경할 대상과 영향

| 대상 | 제안 내용 | 영향·미확정 입력 |
| --- | --- | --- |
| 위치 | 계정 `299311846289`, Osaka `ap-northeast-3` | 실제 배포자의 identity·권한/SCP/Boundary는 미검증 |
| 전용 버킷 | 후보 `labbit-osaka-dr-evidence-299311846289`, S3 Standard | 이름 가용성·소유권 미조회. 기존 2A Slack 버킷 재사용/변경 없음 |
| Prefix | `dr-precheck/storage-trial/<new-trial-id>/` | 실제 새 trial_id·RUN_ID·UTC 작업창 확정 필요. 예시를 literal key로 사용하지 않음 |
| 격리 | 별도 storage root와 미사용 state key | `aws/terraform/environments/osaka/dr-evidence-storage` 구현·오프라인 Mock 검증. 실제 state 미사용 |
| State | 기존 승인된 backend의 새 key `osaka/dr-evidence-storage/terraform.tfstate` 후보 | backend 버킷·소유자·잠금 방식·기존 state 충돌 여부 확인 전 init/plan 금지 |
| Consumer | 기존 `dr-precheck`는 bucket/prefix를 받는 별도 root | 이번에 tfvars/env를 바꾸거나 Lambda/SFN을 배포하지 않음. 연결은 2C 승인 후 |

예상 신규 관리 객체는 S3 6개(버킷·공개차단·Ownership·Versioning·Encryption·Bucket policy)와
IAM 4개(writer/QA reader 역할 각 1개 + inline policy 각 1개), **총 10개 후보**다.
오프라인 Mock에서 이10개를 확인했다. 생성 승인 전 실제 계정의 저장된 Plan에서 신규 수와 기존 변경/삭제0을 재확인해야 한다.
신규 KMS·Secret·Lambda·SFN·로그 그룹·SNS·Budgets·NAT/EKS/RDS는 이 배포안에 포함하지 않는다.
독립 QA 수락을 기다리는 2A의 12개 잔여 리소스도 그대로 보존한다.

## 암호화·쓰기 보호

- SSE-S3(`AES256`)를 기본 암호화로 선택한다. 신규 CMK 비용·키 정책 의존성은 만들지 않는다.
  [SSE-S3 추가 암호화 요금 없음](https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingServerSideEncryption.html).
- 공개차단 4개 모두 true, BucketOwnerEnforced, TLS 필수, Versioning Enabled를 제안한다.
  버킷은 force_destroy=false, S3 관리 객체6개 모두 Terraform prevent_destroy를 사용한다.
- 전용 Trial 객체 범위에서 **If-None-Match가 없는 객체 생성 요청을 bucket policy의 명시적 Deny로 거부**한다.
  IAM의 Allow에만 조건을 붙이면 다른 Allow가 우회할 수 있으므로 별도 강제가 필요하다.
  [AWS 조건부 쓰기 정책](https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-writes-enforce.html)의
  `s3:if-none-match`, `s3:ObjectCreationOperation` 의미를 실제 정책·Mock·승인된 부정 시험에서 검증한다.
  이번 저장 경로는 작은 JSON의 단일 PutObject만 사용하며 CopyObject/멀티파트를 시험하지 않는다.
- 기존 S3Store는 조건부 header를 보내지만 암호화 header를 명시하지 않는다. 따라서 이번 제안은
  기본 SSE-S3를 사용하며, **암호화 header가 없다는 이유만으로 거부하는 정책을 추가하지 않는다.**
  새 객체의 실제 암호화 응답이 AES256인지 2B-07에서 확인한다. SSE-S3 전용 강제 정책을 추가하려면
  header/다른 암호화 요청 처리와 기존 producer 호환성을 별도로 구현·검증해야 한다.
- Versioning·조건부 쓰기·삭제 권한 분리는 관리자 변조 방지/WORM 보장이 아니다.
  Object Lock 및 자동 만료 Lifecycle은 이번에 도입하지 않는다. 실제 관리자 삭제·정책 변경 권한의 잔여 위험을 수용할지 검토한다.

## 권한 분리와 실제 승인 입력

| 주체 | 제안 권한 | 주지 않는 권한 |
| --- | --- | --- |
| 시험 writer | 정확한 `bucket/new-trial-prefix/*`의 PutObject·GetObject. 조건부 생성 및 읽기 재확인 | 타 prefix, DeleteObject/Version, IAM·bucket 설정, Secret 값, KMS |
| 독립 QA reader | 같은 prefix의 GetObject·GetObjectVersion. 필요한 경우에만 s3:prefix 조건의 ListBucketVersions | 쓰기·삭제·정책 변경·Secret 값 |
| 배포/정리 담당 | 승인된 리소스 생성과 설정, 정리 시 별도 승인된 정확한 버전 삭제 | runtime에 해당 권한 위임 금지. 일상 writer/QA role과 분리 |

두 역할의 trust는 **확인된 정확한 Principal ARN**만 허용한다. `*`, account-root trust,
기존 admin3를 기본 identity로 채택하지 않는다. ARN·양측 AssumeRole 권한·세션 조건/만료·Boundary/SCP는
실행 전 확인하며, 사람을 문서에 적었다는 이유로 IAM 권한이나 팀 담당 수락을 확정하지 않는다.
QA 경로는 서울 EKS/서울 Bastion/서울 단독 credential 저장에 의존하지 않도록 정하고 실제 독립 읽기로 입증한다.
계정 관리자 조회 성공을 최소권한 역할의 성공/거부 시험으로 대체하지 않는다.

## 보존·정리

**11/13 후속 지침:** 아래 기존 선택 설계와 별도로 PM은 서빈 실행·보관·비용·정리 / 희철 QA 역할을 수락하고,
필요한 Evidence만 30일 보존하는 방향을 제시했다. CloudWatch 30일 연장은 적용 미확인이다.
현재 알려진 7일 설정과 만료 전 보관 준비는 [CloudWatch 원본 보관 준비](aws-dr-cloudwatch-archive.md)를 따른다.
정확한 대상·보관처·UTC 기한·실행 승인은 여전히 별도이며 기존 Plan 입력을 자동 승인으로 채우지 않는다.

선택 기준은 **원본 최소 30일 + QA 미완료 시 연장**이다. Trial 종료 후 모든 버전 목록을 고정하고,
그 Trial의 가장 늦은 버전 생성 시각 + 30일을 최초 삭제 검토 가능 시점으로 계산한다.
QA가 남으면 7일마다 보존 여부·비용을 검토하되 자동으로 삭제하지 않는다.
정확한 UTC 기한과 수락한 Owner는 실제 실행 receipt에 기록한다. 추가 버전이 생기면 기한을 다시 계산한다.

CloudWatch 마지막 관측은 7일이며 PM의 30일 연장 방향은 아직 적용 미확인이다.
필요한 실행 로그는 만료 전에 승인된 제한 보관처로 내보내 SHA를 기록해야 한다(현재 미실행).
이번 저장소 배포 자체는 새 로그 그룹을 만들거나 기존 로그 보존 설정을 바꾸지 않는다.

PM 후속 회신 기준 서빈(실행·보관·비용·정리), 희철(독립 QA·원본 읽기) 역할은 수락됐다.
광근 PM의 예산 연장·최종 삭제 승인과 정확한 보존 대상·UTC 기한·시행 참조는 별도로 확정해야 한다.
다음 순서로 정리하며, 이번 작업에서 삭제하지 않는다.

1. Trial 종료·writer 쓰기 종료 및 관련 sender 비활성 확인. claim/result를 지워 재발송 가능한 상태로 만들지 않는다.
2. 최소 보존기한 경과, 독립 QA 인수, 미해결 보존 요청 없음, 최종 삭제 승인 및 정확한 대상/VersionId를 확인한다.
3. 제한 원본이 필요한 보존처와 Git의 비민감 요약·SHA 목록을 확보한다. 요약/해시는 원본 대체물이 아니다.
4. **전체 닫힌 Trial을 하나의 정리 단위**로 삼고 관련 manifest/notice보다 claim/result를 먼저 제거하지 않는다.
   실제 삭제 절차는 관련 실행 경로를 먼저 차단하고 전체 버전/삭제 마커 목록을 대상으로 별도 검토한다.
5. 삭제 readback·잔여 버전/리소스·계속 발생하는 비용·담당을 기록한다.
   Terraform false 전환/destroy는 종료 스위치가 아니며 prevent_destroy 해제도 별도 변경이다.

## 비용 기준

**월 5 USD는 2A+2B 전용 시험 자원의 관리 상한**이다. 기존 EKS/RDS·공용 인프라와 2C/실제 DR은 제외한다.
1 USD에서 사용량 확인, 3 USD에서 원인·예측 검토, 5 USD에서 **신규 시험 중단 및 추가 승인**을 적용한다.
보존 Evidence를 예산 때문에 자동 삭제하거나 운영 서비스/기존 복구 흐름을 중단하지 않는다.

소량 시험의 예시 추정은 S3 Standard 1 GB-month + PUT 10,000회 + GET 10,000회다.
[Osaka 공식 가격표](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonS3/current/ap-northeast-3/index.json)
(2026-11-09 발행 기준)의 0.025 USD/GB-month, PUT 0.0047 USD/1,000회, GET 0.0037 USD/10,000회로
**0.0757 USD/월**이다. 여기에 기존 2A Secret 1개를 유지하면
[0.40 USD/월](https://aws.amazon.com/secrets-manager/pricing/)을 더해 약 0.48 USD다.
이 값은 실제 청구액이나 승인된 실행량이 아니다. 버전 포함 저장량·요청·로그·Lambda·Secret API·전송·세금이
추가될 수 있으며 무료 티어/크레딧을 전제로 하지 않는다. 2B 신규 Secret/KMS는 만들지 않는다.

실제 버전 bytes/요청 수/잔여 자원·일별 사용량 대장을 먼저 기록하고 CE/Billing과 후속 대조한다.
현재 비용 태그 비활성·Estimated 0 USD를 실제 비용 0으로 처리하지 않는다.
태그 활성화·Budgets/SNS/이메일 알림 생성은 별도 billing 변경이다. 이번에는 실행하지 않는다.
[AWS Budgets는 갱신·통지 지연이 있으므로](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html)
이를 만들더라도 5 USD 초과를 기술적으로 막는 실시간 hard cap이 아니다.

## 배포 전 검토 순서와 중단 조건

1. 팀 Owner 수락·PM 비용/보존 승인, 정확한 bucket/prefix/새 trial_id, Principal, UTC 작업창 및 새 state 소유권을 확정한다.
2. 구현한 별도 storage IaC와 credentials 없는 Mock22개를 검토한다.
   default 비생성·명시적 생성·trust/prefix/conditional Deny 구조를 검증했지만 실제 IAM/S3 거부 효과는 아직 미검증이다.
3. 읽기/Plan 승인 후 identity·리전·이름 가용성·기존 state를 확인한다. 저장된 실제 Plan과 SHA를 검토하고
   신규 전용 자원만 존재하는지 확인한다. 기존 자원 변경·삭제가 있으면 중단한다.
4. **생성/정책 승인** 후 apply한다. 버킷 정책·암호화·버전·role/trust·실제 Principal을 재조회해 Evidence에 남긴다.
   생성 성공은 업로드/부정 시험 승인이 아니다.
5. **쓰기 승인** 후 Plan의 2B-01~04/07/11/12를 수행한다. 조건 없는 쓰기·타 prefix·reader 쓰기 거부는
   **별도 부정 시험 승인**과 전용 합성 객체로만 수행한다. 원본 훼손·삭제·응답 유실 주입은 하지 않는다.
6. 조회 불가/증거 부족은 NOT_VERIFIED, 확인된 불일치는 FAIL, 둘 다 HOLD다.
   부분 쓰기·응답 유실은 원본/버전을 확인하기 전 blind retry하지 않는다. 자동 권한 확대나 /tmp 우회도 하지 않는다.
7. 독립 QA 원본 대조 및 비용/보존 인수 후 2B 한정 결과를 판단한다. 2A 전체 인수·2C·DR 승인과 분리한다.

지금 남은 실제 결정은 **정확한 리소스/Principal/작업창·보관 기한·승인 참조**다.
선택한 설계(전용 S3/SSE-S3/30일/월 5 USD)와 실제 적용·인수 여부를 혼동하지 않는다.
기존 consumer/Slack 배포 입력은 바꾸지 않았다. 실제 보존·비용·부정 시험/독립 읽기 인수도 남아 있다.
