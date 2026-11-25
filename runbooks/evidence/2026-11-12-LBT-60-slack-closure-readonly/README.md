# 2026-11-12 · Slack 종료 후 읽기 전용 확인

독립 QA와 분리해 실행자가 확인할 수 있는 현재 상태를 추가 수집했다.
[원본 API 응답의 비민감 필드 추출 snapshot](snapshot.json)에 API별 요청 ID·시작/종료 UTC를 기록했다.
전체 SDK 응답 원문이 아닌 allowlist 추출본이다. 과거 trial receipt를 덮어쓰거나 희철 인수 판정을 대신하지 않는다.
성공18건은 request ID가 있고, 미설정 응답2건은 code·시각만 수집해 request ID가 미기록이다.

조회 시간: **2026-11-12 02:28:58~02:29:02 UTC (11:28:58~11:29:02 KST)**.
계정299311846289 / Osaka. 성공18개, 미설정 응답2개를 포함한 읽기 요청20개.
Lambda Invoke·Slack 전송·Secret 값 조회·리소스/권한/설정 변경은 모두0이다.

| 항목 | 현재 관측 | 판단 범위 |
| --- | --- | --- |
| sender | DeliveryEnabled=false, State=Active, LastUpdateStatus=Successful | 함수 자원은 존재하지만 전송 기능은 비활성. 과거 stop 시각을 재작성하지 않음 |
| retry/concurrency | reserved concurrency1, async retry0, event age60초 | 현재 설정만 확인. 별도 Invoke 없음 |
| S3 | Osaka, versioning Enabled, 공개차단4종 true, SSE-S3 AES256 | 정식2B 보관·WORM/독립 접근성 인수 아님 |
| 원본 | manifest/notice/claim/result 총4버전·1,672bytes, delete marker0 | 이 시험 prefix의 목록이 완전함을 확인. 전체 계정/버킷 모든 객체에 관한 판단 아님 |
| 원본 재조회 | VersionId 지정 읽기4건, SHA256 모두 기존 공유본과 일치 | 새 쓰기·버전 추가 없음 |
| Lifecycle/Object Lock | NoSuchLifecycleConfiguration / ObjectLockConfigurationNotFoundError | 권한 부족을 미설정으로 추정한 것이 아니라 각 API의 명시적 미설정 응답. snapshot의 공통 QUERY_UNAVAILABLE 표기와 code를 함께 읽음 |
| Secret | 동일 ARN/버전 AWSCURRENT, DeletedDate 없음 | metadata만 확인. 값·Webhook 유효성·삭제 일정은 확인하지 않음 |
| Logs | 보존7일, storedBytes 응답0 | 로그 데이터나 청구액이0임을 보장하지 않음 |
| 비용 태그 | Jira/Purpose 둘 다 Inactive | billing tag 활성화는 하지 않음 |
| CE 조회 | Osaka + Purpose=standalone-slack-trial, 11/12 일별 UnblendedCost=0USD, Estimated=true | 비활성 태그·당일 집계·조회 scope 한계로 실제 시험 비용은 NOT_VERIFIED. 0원 주장 금지 |

AWS는 [사용자 정의 비용 태그 활성화](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/activating-tags.html)를
별도 단계로 안내한다. 현재 조회값을 확정 청구액이나 비용 상한 충족으로 대체하지 않는다.
활성화/배분 방식 변경은 계정 설정 변경이므로 사용자·billing 담당 검토 후 진행한다.

## 보존·담당·후속 사항

- S3/Secret/Lambda/IAM/로그/Webhook은 기존 보존 상태다. 자동 만료·destroy·Webhook 폐기는 하지 않았다.
- 독립 QA가 끝나기 전에 claim/result를 지우거나 2A bucket/prefix를 새 쓰기 시험에 재사용하지 않는다.
- 보존/폐기 Owner·기한·비용 상한과 정식 조직 승인 근거는 여전히 미확정이다. 조회자가 이를 임의 확정하지 않는다.
- 현재 source HEAD는 d0cd965이며 이 후속 작업은 문서/Evidence/정적 Plan만 추가한다.
- readback 조회 수집 시각은 **오늘 새 조회의 시각**이다. 과거 trial의 정확한 stop readback 수집 UTC가 없던 한계는 유지한다.
- 4개 NOT_VERIFIED와 HOLD, recovery_authorized=false, 희철 독립 QA PENDING을 유지한다.

[2B 준비 Plan·권한·실패 기준](../../operations/aws-dr-evidence-storage-trial.md)을 다음 검토 입력으로 사용한다.

[누적 검토와 제한](audit.md) / [파일별 SHA·검증 결과](validation.json).
검토한 Git commit에서 Python3.12로 아래를 실행하면 AWS 접근 없이 누적 게시 파일을 검증할 수 있다.

```python
from pathlib import Path
import hashlib, json
p = Path('runbooks/evidence/2026-11-12-LBT-60-slack-closure-readonly/validation.json')
report = json.loads(p.read_bytes())
for item in report['inventory']:
    raw = Path(item['path']).read_bytes()
    assert len(raw) == item['bytes'], item['path']
    assert hashlib.sha256(raw).hexdigest() == item['sha256'], item['path']
print('All publication hashes match; independent QA remains pending')
```
