# 인수 출처와 실행기 연결

사용자가 전달한 `Labbit_DR_Preflight_Handoff_20261110.zip`의 팀 적용 패치를 인수했다.
ZIP SHA256: `e3032d5337bbf4182e1964bd41b29608c189969235fb3ce07a45e3aa7ea5fc2a`.
인계 문서가 표시한 원본 commit은 `fd9532a3b082233f115c94e0d1bb83cf3c1231af`다.
원본 저장소 commit의 독립 서명/진위 확인을 뜻하지 않는다.

원본 manifest의 28개 파일 해시를 ZIP 내용과 모두 대조했고, 변경 전 합성 테스트
138개와 예제 4쌍을 실행했다. `handoff-source.sha256.json`은 인수 당시 manifest다.
현재 파일 해시는 최신 Adapter validation 기록을 따른다.

인수 후 변경:

- `read_only_verdict.py`, `preflight_contract.py`: EKS 이름에 밑줄과 최대 100자를 허용해
  기존 실행기·SDK 입력과 일치시켰다. 관련 회귀 시험은 `scripts/tests/test_identity_adapter.py`에 있다.
- `__init__.py`: Lambda에서 package로 import할 수 있게 추가했다.
- 이 문서·원본 해시 manifest를 추가했다. 기존 오프라인 README와 예제는 보존했다.
- `.github/workflows/dr-preflight-contract-offline.yml`: 실행기·Adapter 시험도 실행하도록 확장했다.
- `replica_verdict.py`: 신선하고 필수 메타데이터가 확인된 lag가 명시적 정책을 초과하면,
  RDS 조회가 실패했더라도 확인된 FAIL을 보존한다. 회귀 시험은 `test_replica_metadata.py`에 있다.

Lambda ZIP에는 이 폴더의 `__init__.py`, `read_only_verdict.py`, `replica_verdict.py`, `delivery_verdict.py`가 들어간다.
`dr_precheck.identity_adapter`가 `judge_target_identity(plan, observations)`를 호출하고,
공통 Target 7필드·RUN·관측 시각·Evidence를 별도로 연결한다. 4필드 Target을 만드는
기존 `build_target_identity_check`는 실행기에서 호출하지 않는다.
`dr_precheck.replica_metadata`는 `judge_osaka_replica`에 조회 결과와 명시적 replica_policy를 연결한다.
`dr_precheck.delivery_adapter`는 같은 RUN에 보관한 입력과 별도 기대 계획을 검사한 뒤
`judge_osaka_delivery`에 연결한다. source/repository 일치, 문맥·TTL은 Adapter에서 추가 확인한다.
원본 `delivery_verdict.py`는 변경하지 않았다. active Pod/Secret 결속 증명은 아직 없으므로 NOT_VERIFIED다.

나머지 모듈은 오프라인 참고·회귀 시험용이다. 형제 모듈의 기존 import를 유지했으므로
README처럼 이 디렉터리에서 실행한다. `preflight_contract.review`, `offline_runner`,
`evidence_bundle`을 배포 실행기의 판정/승인 경로로 사용하지 않는다. 특히 원본의
메타데이터 미충족 시 FAIL을 NOT_VERIFIED로 바꾸는 오프라인 종합 검토와 달리,
실행기의 `dr_precheck.contract` 및 Adapter는 확인된 FAIL을 보존한다.

실행기·실환경 경계와 재현 방법은
[운영 문서](../../runbooks/operations/aws-dr-precheck-executor.md)를 따른다.
모든 결과가 PASS여도 `execution_gate=HOLD`, `recovery_authorized=false`다.
