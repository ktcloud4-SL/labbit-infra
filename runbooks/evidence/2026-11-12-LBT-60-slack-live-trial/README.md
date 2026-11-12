# 2026-11-12 · LBT-60 Stage 2A Slack 단독 시험 Evidence

독립 Osaka sender에서 **SIMULATION/HOLD 알림 1건을 관측**했다. 같은 키 재호출 후 채널 메시지 증가 0건,
claim/result의 바이트·S3 VersionId 불변을 확인했고, 전송 비활성화 후 DISABLED 응답을 받았다.
**희철 독립 QA 및 종료·보존·비용 인수는 대기 중이다. 2A 전체 PASS나 DR 승인으로 해석하지 않는다.**

- Trial: `slack-2a-20261112-f37f853a` / RUN: `s2-live-20261112-f37f853a`.
- 실행 소스: `da2dfb994d675b25f61b3f5d11ed39a0749298b9` (시험 후 이 PR에는 문서·Evidence만 추가).
- 계정/리전: `299311846289` / `ap-northeast-3`. 함수: `labbit-dr-slack-trial-sender`.
- SDK ZIP SHA256: `a021dd7e0aea64ee7e3bb7e4f72e910f406e157676cae65f5d08e3563857987a`.
- 범위: 합성 manifest/notice → 실제 시험 S3 → 실제 Lambda/Secret/Webhook → 시험 채널.
  manifest의 DB/클러스터 대상은 합성 값이며 실제 DB/EKS 조회 결과가 아니다.
- 전체 `execution_gate=HOLD`, `recovery_authorized=false`, 런타임 `delivery_verified=false` 유지.

## 실행 순서와 관측

시각은 UTC다. 한국 시각은 +09:00이며 실제 Slack 표시 시각은 11:11:20 KST다.
동기 Invoke는 최초 비활성 시험을 포함해 총 4회였다.

| 순서 | 요청 시작 → 완료 | 결과 | Request ID / 원본 |
| --- | --- | --- | --- |
| 최초 비활성 | 02:02:32.677 → 02:02:34.759 | DISABLED | `ec243981-e3be-43fa-9333-784539f4183d` · [receipt](raw/disabled-probe.receipt.json) |
| 최초 전송 | 02:11:12.273 → 02:11:21.486 | SLACK_ACCEPTED, HTTP 200 | `93d910bf-f1f1-49b6-bec0-e353ef33ba24` · [receipt](raw/first.receipt.json) |
| 같은 notice_key | 02:11:55.320 → 02:11:57.222 | 저장된 SLACK_ACCEPTED 결과 동일 | `9fa037f0-3c3b-4c43-a42c-bb3c3647a7d6` · [receipt](raw/duplicate.receipt.json) |
| 종료 후 비활성 | 02:12:46.007 → 02:12:48.103 | DISABLED | `7a843b86-e2d7-488f-9e12-f8a468fc0694` · [receipt](raw/stopped.receipt.json) |

첫 비활성 receipt의 `secret_registration=NOT_RUN_POLICY_BLOCKED`는 그 시점의 기록이다.
결합 명령이 차단된 뒤 등록 작업을 분리해 완료했으며 [등록 metadata](raw/secret-registration.receipt.json)와
[배포 단계 receipt](raw/deployment.receipt.json)에 후속 상태를 보존했다. 배포 단계의 전송 0건/미실행 값은
최초 전송 **이전** 기록이다. 임시 비밀 입력 파일은 사용자 수동 삭제 후 부재를 확인했다.

HTTP 수락과 채널 수신을 구분한다. [채널 관측 기록](channel-receipt.json)은 인증된 브라우저를 통한
**assistant 관측**이며, 지정 수신자나 희철의 독립 인수 확인은 아니다.
Samsung Lions `labbit-dr-trial` (`C0CHUAWL6F2`)에서 해당 RUN 메시지 수를 0 → 1 → 1로 확인했다.
메시지 timestamp는 `1794449480.179019`, 수신 시각은 `2026-11-12T02:11:20.179019Z`다.
제한된 수신 permalink는 Git에 게시하지 않으며 증거 ID `SLACK-2A-20261112-CHANNEL-01`로 연결한다.
채널 권한을 가진 QA 확인자는 RUN과 timestamp로 원본을 대조하고 확인자·확인 시각을 별도 기록해야 한다.

![시험 채널의 SIMULATION/HOLD 메시지 1건](slack-received-once.png)

## 인수 기준별 근거와 남은 확인

기준: [독립 QA 인수 기준 62881813 v2](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/62881813).
아래는 실행자 측 근거 목록이며 독립 QA 판정을 대신하지 않는다.

| 기준 | 제출한 근거 | 한계·QA 확인 |
| --- | --- | --- |
| 2A-01 비활성 | 최초 DISABLED receipt, 배포/Invoke metadata, 기존 disabled 무접근 자동 테스트 | 실환경 S3/Secret/HTTP 무접근의 별도 네트워크·감사 추적은 수집하지 않음. 응답만으로 입증하지 않음 |
| 2A-02 최초 전송 | manifest/notice 및 S3 재조회 bytes, 업로드 VersionId/SHA, 최초 Invoke, claim/result | 런타임 SLACK_ACCEPTED는 전송 수락. delivery_verified=false 유지 |
| 2A-03 실제 수신 | screenshot, 별도 channel receipt의 채널·timestamp·RUN·수신 시각 | assistant 관측이며 지정 수신자/독립 QA 인수 대기 |
| 2A-04 중복 | 동일 키의 두 Invoke, 전후 claim/result bytes와 VersionId 동일, 채널 증가 0건 | 직접 HTTP POST 계수는 계측하지 않음. 코드·모의 테스트의 저장 결과 재사용 근거와 실측 채널 증가 0건을 구분. 전역 exactly-once 주장 없음 |
| 2A-05 종료 | final Lambda readback DeliveryEnabled=false, 후속 DISABLED, 최종 plan No changes | 실제 조회 수집 UTC 미기록. LastModified는 설정 변경 시각이며 조회 시각이 아님. 당시 상태만 확인했고 무접근 계측 한계는 2A-01과 동일 |
| 2A-06 종료·보존 | 생성 12개/기존 변경·삭제 0, state 리소스 목록, Secret metadata, S3 버전, 로그 7일·비활성 Lambda 유지 | 실제 비용 미조회, 정량 비용 상한·보존/폐기 담당·기한·Webhook 관리 인수 미확정 |

사용자 채팅에서 생성·Secret 등록과 후속 활성화/1건 전송·중복 시험·종료가 승인되었다.
조직의 PM 승인서나 비용·보존 인수서를 이 묶음에 첨부한 것은 아니다. 해당 승인 근거가 필요한 경우
독립 QA/PM 인수 과정에서 별도 대조해야 하며, 준비 Plan의 null 값을 사후 승인으로 채우지 않는다.

Timeout/429/응답 유실/Secret 접근 실패는 기존 **모의 시험** 범위이며 이번에 실환경 장애를 주입하지 않았다.
`REQUIRED_SETTINGS`, `RUNTIME_PROVENANCE`, `SERVICE_FUNCTIONS`, `SINGLE_WRITER`는 NOT_VERIFIED다.
2B 정식 Evidence/KMS 보관, 2C Step Functions 실조회→판정→Finalize, Fencing/승격/DNS/Failback,
Single Writer·공식 RTO/RPO는 이번 시험으로 검증하지 않았다.

## 원본·공유본 구분과 오프라인 재검증

- [artifact-index.json](artifact-index.json): 공유한 36개 파일의 bytes/SHA와 원본/변환 구분.
- `raw/`: 원본 바이트 복사. manifest/notice는 S3 재조회본과도 비교 가능하다.
  claim의 `token`은 인증정보가 아닌 임의의 멱등성 nonce로, 권한을 부여하지 않는다.
- [trial-receipt.json](trial-receipt.json), [channel-receipt.json](channel-receipt.json): 개인 경로/제한 permalink를
  제거한 **파생 공유본**. 원본 SHA와 변환 내용을 index에 기록했다. 원본 그대로라고 주장하지 않는다.
- [tested-source.json](tested-source.json): ZIP SHA, SDK 버전, 패키지 내 12개 런타임 소스 SHA 추출본.
  전체 ZIP/SDK inventory는 게시하지 않았다. Lambda readback의 CodeSha256과 ZIP SHA의 base64 표현이 일치한다.
- 비밀 Webhook URL·Secret 원문·credential·tfstate·binary plan·ZIP은 Git에 추가하지 않았다.
  원본 SHA는 바이트 무결성 확인용이며 AWS 서명이나 독립 진위 증명을 뜻하지 않는다.

Python 3.12로 저장소 루트에서 아래를 실행하면 **AWS/Slack 접근 없이** 공유 파일의 무결성을 확인한다.
검증할 SHA 기준 자체의 신뢰는 검토한 Git commit에 둔다.

```python
from pathlib import Path
import hashlib, json
p = Path('runbooks/evidence/2026-11-12-LBT-60-slack-live-trial')
index = json.loads((p/'artifact-index.json').read_bytes())
for item in index['artifacts']:
    data = (p/item['path']).read_bytes()
    assert len(data) == item['bytes'], item['path']
    assert hashlib.sha256(data).hexdigest() == item['sha256'], item['path']
for a, b in [('manifest.json', 'source-1.readback.json'),
             ('notice.json', 'source-2.readback.json'),
             ('claim.before-duplicate.json', 'claim.after-duplicate.json'),
             ('result.before-duplicate.json', 'result.after-duplicate.json')]:
    assert (p/'raw'/a).read_bytes() == (p/'raw'/b).read_bytes()
print('36 artifacts and 4 byte pairs verified; independent QA still pending')
```

QA에서는 추가로 RUN/owner/Notice semantic hash, 요청 ID·UTC 순서, S3 key/VersionId,
소스 HEAD/ZIP SHA, 런타임 결과와 별도 채널 확인, 종료·보존 인수 공백을 대조한다.
재검증을 위해 전송을 켜거나 동일 notice를 다시 Invoke할 필요는 없다. 후속 실환경 작업은 별도 범위다.
