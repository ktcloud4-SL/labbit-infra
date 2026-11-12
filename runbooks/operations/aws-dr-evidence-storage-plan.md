# Stage 2B · Plan 입력 오프라인 검토

2026-11-12. `scripts/dr_storage_plan.py`는 [2B 검토 Plan](../inputs/dr-stage2b-storage.plan.json)의
미확정 입력과 선택적 probe 요청의 결합을 확인한다. 로컬 파일만 읽으며 SDK·profile·AWS·Slack·Git/API를 호출하지 않는다.
읽은 Plan이나 참조 문서를 변경하지 않고, 승인 참조를 열거나 조회하지 않는다.
고정 Python 표준 라이브러리와 기존 probe/verifier의 입력·로컬 읽기 함수를 사용한다.

## 확인하는 것

| 입력/검사 | 결과 의미 |
| --- | --- |
| 외부에서 지정한 Plan SHA256 | 파싱/재직렬화한 JSON이 아니라 읽은 원본 bytes와 대조 |
| 검토용 schema/kind·HOLD·실행 false·4NV | 실행 스위치 활성화, 승인/QA PASS 재라벨, 안전 조건 삭제는 FAIL |
| 계정·Osaka·합성/Slack 비활성 및 선택설계 일부 | SSE-S3·공개 차단·TLS·Versioning·별도 writer/QA·30일/QA hold·월5 USD 관리목표 등 POLICY에 열거한 값과 strict type 비교 |
| 기존 필수 결정9개 + team acceptance1개 | null=MISSING, 알려진 임시 문구=UNRESOLVED_PLACEHOLDER, 문자열 기록=RECORDED_NOT_AUTHENTICATED |
| baseline Trial/prefix | 현재 미정 상태는 그대로 표시. 기입 시 Trial 문자열·그 Trial의 prefix 일치 확인 |
| 선택적 probe request | 기존 schema·정확한 Plan SHA·별도 source 라벨·candidate bucket·Trial 대조. Plan Trial 미정이면 요청이 대신 확정하지 못함 |

필수 결정 중 암호화 설계/SSE-S3에서의 KMS 제외2개는 승인 참조가 아니므로 위9개에 합산하지 않는다.
현재10개 참조는 모두 미기입이고 Trial/prefix도 미정이다. 요청 파일은 아직 생성/실행하지 않는다.
필드별 상태는 참조 문자열의 **존재만** 뜻한다. 내부 승인 양식·Principal ARN·승인권자·권한·유효기간·
원본 Evidence 진위는 검사하지 않으며, 자유 형식 결정 payload나 팀 공통 승인 계약을 새로 정의하지 않는다.
이 도구에 기입하는 값은 비민감 문서/결정 참조 문자열(1~1024자)이며 실제 credential·웹훅·토큰을 넣지 않는다.
도구는 참조값 자체를 출력하지 않고 고정 필드명·상태·전체 입력 SHA만 반환한다. 완전한 secret 탐지기는 아니다.

## 실행과 출력

검토자가 별도 신뢰 경로에서 확보한 Plan SHA를 전달한다. PowerShell 예시의 `<...>`는 치환할 자리다.

```powershell
python -S scripts/dr_storage_plan.py --plan runbooks/inputs/dr-stage2b-storage.plan.json --plan-sha256 <reviewed-plan-sha256>
```

합성 또는 별도 검토된 요청을 대조할 때만 다음 인자를 추가한다.

```powershell
python -S scripts/dr_storage_plan.py --plan <local-plan.json> --plan-sha256 <reviewed-plan-sha256> --request <local-request.json> --expected-source-commit <reviewed-40hex-source-label>
```

CI는 현재 Plan에서 직접 SHA를 계산해 같은 검사를 실행한다. 이는 내부 일관성 회귀이며
발신자/승인 진위의 독립 확인이 아니다. source 라벨 역시 실행 코드/실제 Git commit 인증이 아니다.
임의 URL·UNC·symlink/reparse 입력 경로는 지원하지 않는다. 네트워크에 매핑된 드라이브를 자동 탐지하는 기능은 없으므로
안정된 로컬 디스크 copy에서 실행한다.
파일은 최대64KiB·중복 JSON key/NaN/Infinity 거부·읽기 전후 inode/크기를 확인한다.
같은 권한의 악성 프로세스가 파일/코드를 동시 교체하는 상황을 격리하는 OS sandbox는 아니다.

- 일관적인 검토안은 `status=NOT_VERIFIED`, `reason_code=HUMAN_AND_CLOUD_REVIEW_REQUIRED`, exit0이다.
  **exit0은 입력 검사가 끝났다는 뜻이며 승인/실행가능/전체 Plan PASS가 아니다.**
- 확인된 해시/입력/선택설계 불일치나 읽기 불가는 FAIL·exit2다. 앞서 확인한 정적 항목은 구분해서 남긴다.
- 모든 경우 HOLD, execution_authorized/approval_verified/recovery_authorized/cloud_verified/independent_qa_verified=false,
  기존4개 NOT_VERIFIED를 유지한다. `--live`·쓰기/배포 스위치는 없다.

## 범위와 후속 작업

이는 **full Plan schema/policy·실행 사전점검·승인 유효성 검증기**가 아니다.
POLICY에 없는 다른 Plan 필드·배포 state·저장소 보호 설정·test_cases 실측 결과를 검증하지 않는다.
request가 없으면 candidate bucket 이름 형식도 별도로 검사하지 않으며 bucket 소유권은 어느 모드에서도 조회하지 않는다.
request가 있으면 이름 형식은 기존 probe schema로 확인하고 candidate 이름과 대조한다. candidate는 승인된 실제 bucket을 뜻하지 않는다.
참조값 기록과 request의 정적 일치는 실제 승인·역할 발급·실행 identity·원본 보관/독립 QA를 대신하지 않는다.

기존 Plan 실행 스위치를 false로 유지하고 [배포안](aws-dr-evidence-storage-deployment.md)의
정확한 리소스/Principal/작업창·Owner/보존/비용 수락·생성/쓰기/부정 시험 승인을 별도로 확정한다.
실제 조회·전송은 이 변경에서 실행하지 않는다. SDK transport·실행 gate·승인 시스템에 자동 연결하지 않는다.
상태를 파일/클라우드에 기록하거나 예약/claim·자원 생성·retry·cleanup도 하지 않으므로 실행 재시작 문제를 해결하지 않는다.

재현: `python -m unittest discover -s scripts/tests -p test_dr_storage_plan.py -v`.
정상 검토안·모든 참조 기입 후에도 HOLD, 해시 원본 bytes·잘못된 요청·미정 Trial·설계/스위치 변조·JSON/경로·
참조값 비출력·참조 조회/네트워크/파일 변경 부재를 시험한다.
