# LBT-57 Infra 보안 준비 audit

2026-10-30 KST. 사용자 PRE_MERGE_AUDIT.md 전체 적용. Warm Standby, medium 3대, AWS 적용 보류를 유지한다. 이번 범위는 Infra 보안 코드/오프라인 검증 및 Draft PR #38 반영이다.

## 버전·전체 diff·계약 경계

Repo ktcloud4-SL/labbit-infra, branch feat/LBT-57-osaka-pre-g5. PR base `2b494893bb13fe75f10442868e039739e15648bb`, 작업 전 HEAD `630f5dfc7f851492f16a9278dd0bae04f71ffcf4`. 최신 확인 main `452501b`의 budgets root는 변경 겹침 없음. 전체 PR 파일 목록과 실행 source의 정규화 SHA256은 security-results.json에 기록한다. 신규 delta 외 기존 전체 파일별 검토는 final-file-review.md·final-draft-audit.md 및 DB transition/final/owner-review/fence audit를 승계하며 이번 신규 실행으로 과거 모든 경로를 재검증했다고 표시하지 않는다. 영향받는 EKS public/private endpoint, Backend IAM/Pod Identity, RDS key/SG, CSI chart/소비 SPC, assembler와 capacity 소비 경계를 다시 확인했다.

| 이번 파일 | 요구·목적·consumer |
|---|---|
| warm-standby/variables.tf | 관리자 CIDR 주소합 상한, Secret/RDS CMK 분리, 전용 namespace |
| warm-standby/tests/standby.tftest.hcl | /1조합·동일키·시스템 namespace 거절, Backend Secret-only 권한/context/SA 일치 |
| prerequisites/main.tf + tests/prerequisites.tftest.hcl | 기본 Count, Block 승인참조 입력과 누락 거절 |
| prerequisites/README.md | 기본값·실제 권한/승인 검증과 Mock 범위 구분 |
| bootstrap/main.tf + variables.tf | Secret sync 비활성, 파일 rotation 유지, namespace 경계 정합 |
| bootstrap/tests/bootstrap.tftest.hcl + render.py | 값 계약과 실제 고정 chart RBAC 렌더 검사 |
| scripts/osaka_prepare.py + tests/test_osaka_prepare.py | 동일 입력 경계, WAF 승인참조 전달, 패키지 생성 거부/비배포 상태 유지 |
| security/aws-osaka-security-handoff.md | Infra/GitOps/Backend/보안 책임 및 운영 입력·미검증 구분 |
| 본 audit + security-results.json | 실행·실패·source hash·전체 변경 inventory·독립 리뷰 기록 |

별도 저장소 HTTP/Connector/Realtime/DB migration/runtime 구현은 변경하지 않았다. 영향은 기존 DSN 파일·namespace/SA·SecretProviderClass·Worker 역할/배포 자원 계약이며 기존 계약을 유지한다. GitOps 앱 PSA/VAP/NetworkPolicy 구현을 이 PR의 충족 범위로 바꾸지 않는다. 새로운 Backend 시스템이나 KMS Multi-Region Key 복제는 만들지 않는다.

## 수정 전 finding / 수정 결과

F-S1 / P2, 작업 전 HEAD의 `warm-standby/variables.tf:50`, `scripts/osaka_prepare.py:98`: `/0`만 거부하므로 `0.0.0.0/1` + `128.0.0.0/1`이 통과해 public EKS endpoint 전체 인터넷 허용 가능. 보안 담당의 승인 관리자 CIDR 기준 위반. 수정 전에 사용자에게 파일/조건/영향/회귀 검증 방향을 보고했다. 주소수 합계가 IPv4 전체 규모 이상이면 거절하는 방어 및 Terraform/Python 회귀 테스트로 해결했다. 중첩 목록도 보수적으로 거절한다. 승인되지 않은 작은 CIDR의 소유권까지 자동 판단하지 않는다.

별도 키 강제는 기존 임의 RDS 복호화 취약점의 수정이 아니다. 기존 Secret Decrypt는 ViaService/SecretARN context 제한이 있었고 유지한다. WAF Block도 기존에 명시 선택이었으며 별도 승인참조는 운영 방어 강화다. CSI syncSecret은 현재 file-only 계약에 불필요한 권한이어서 제거했다.

## 최신 SSOT·AC 추적

이번 Jira LBT-57 최신 본문, LBT-59 최신 댓글10931(10/30), D-24 v13을 확인했다. 보안 기준은 사용자가 전달한 담당자 검토 원문이며 별도 보안 Confluence 최신 버전을 재확인했다고 주장하지 않는다. 저장소 CONTRIBUTING과 하위 지침 유무를 확인했다.

| 요구·원문 | 구현·자동 검증 | 실제 실행·판정 / 실환경 공백 |
|---|---|---|
| [LBT-57](https://samsunglions.atlassian.net/browse/LBT-57), [D-24 v13](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6815749): Warm Standby / G5 승인 후 실행 | 3개 Osaka root, composition·standby/active capacity | validate3, Mock34, 두 profile 정적 예산 PASS. G4/G5·plan/apply·Drill 미실행 |
| 보안 원문: Secret/KMS 최소권한과 RDS 분리 | 정확한 Secret/key resources·Decrypt context·Pod trust, 별도 CMK validation | Terraform 권한/action/context/association 회귀 PASS. 실제 IAM deny/assume/KMS grant/복제 미검증 |
| 보안 원문: 관리자 전체 공개 금지 | EKS allowlist 검증·Argo private service 기존 유지 | /0·/1조합 거절 PASS. 실제 CIDR 입력/네트워크 접속 미확인 |
| 보안 원문: 초기 WAF Count | default count + block approvalref + assembler 전달 | 기본 Count·승인참조 누락 거절 PASS. WAF/ALB 실물/공격 및 정상 트래픽 미검증 |
| Delivery 계약: Secret 파일 마운트 | syncSecret=false, rotation=true, SPC secretObjects 없음 | 고정 차트 10 release lint/render, Secret write RBAC 없음 PASS. 실제 DSN/rotation·앱 읽기 미검증 |
| 보안 원문 PSA Restricted1.36/VAP·Osaka NP | 전용namespace guard / GitOps 인수 문서 | admission/NP는 희철·진욱 소유, Infra에서 구현 완료 판정하지 않음 |
| 보안 원문: Worker fencing·SingleWriter 이후 승인 | 기존 DB 격리/점검 및 handoff에 gate 유지 | 이번 DB/Provider 변경 없음. 실제 격리·승격·reconciliation·Worker 재개 미검증, 광근 확인 대기 |

공식 근거: [Pod Identity trust](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-role.html), [Secret encryption context](https://docs.aws.amazon.com/en_en/secretsmanager/latest/userguide/security-encryption.html), [RDS KMS grants](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Overview.Encryption.Keys.html), [EKS endpoint](https://docs.aws.amazon.com/eks/latest/userguide/config-cluster-endpoint.html), [WAF override Count](https://docs.aws.amazon.com/waf/latest/developerguide/web-acl-rule-group-override-options.html), [CSI optional Secret sync](https://secrets-store-csi-driver.sigs.k8s.io/topics/sync-as-kubernetes-secret). Group return Count는 각 개별 규칙을 모두 Count로 바꾸는 것과 다르며 이 변경이 모든 규칙 평가/공격 차단을 보장하지 않는다.

## 실행·실패·재현

Windows PowerShell, Terraform1.15.8/AWS5.100.0/Helm2.17 provider, Helm3 및 Python3/PyYAML/jsonschema. 3개 root `terraform validate` PASS; `terraform test` prerequisite6/foundation20/bootstrap8, 합계34 PASS/0fail/0skip. Python unittest34 PASS/0skip. Helm8 upstream checksum 변경 없이 전체10 release lint/template PASS, CSI1개·Pod Identity·SPC file-only·Secret write RBAC 부재·외부 Service/앱 auto-sync 부재 확인. standby/active capacity 각각 negative4개 포함 PASS. GitOps peak17pods/Service peak1825m, 메모리 한도 예산 내이나 실제 RSS/부하/Linux OOM·스케줄링·termination overlap 입증은 아니다.

초기 foundation은 19PASS/1FAIL: 새 테스트가 JSON object와 map을 직접 비교한 타입 차이였다. 양쪽 map 정규화 후 전체20PASS로 재실행. 잘못된 Windows filter 명령은 0test 결과여서 증거로 인정하지 않고 전체 root 재실행했다. capacity 두 초기 실행은 PYTHONPATH 누락/jsonschema import 실패; 의존 경로 설정 후 두 profile 재실행 PASS. 초기 실패를 제품/실환경 실패로 과대 해석하거나 숨기지 않는다.

재현(저장소 root, AWS credential 필요 없음): 각 root에서 `terraform init -backend=false` 후 validate/test. foundation `terraform test -json -verbose`를 ignored 로컬 파일로 저장한다. `python -m unittest discover -s scripts/tests -v`; `python aws/terraform/environments/osaka/bootstrap/tests/render.py --helm <Helm3> --output-json <ignored-render.json>`; `python scripts/osaka_capacity.py --plan <foundation.jsonl> --rendered <render.json> --helm <Helm3> --mode standby|active --negative-tests --output <ignored-capacity.json>`. Python에 PyYAML/jsonschema를 설치하거나 해당 PYTHONPATH를 제공한다. 테스트는 provider Mock이며 공개 chart 다운로드만 한다. 전체 JSONL/render는 합성 Secret 포함 가능해 PR에 올리지 않고 안전한 추출 결과만 results에 기록한다.

## 실패·보안·수명주기 검토

- 잘못된 입력은 Terraform validation/prepare blocker로 fail-closed. assembler의 보류 패키지는 deployment_authorized=false이며 실행기가 아니다. 동일키 오류 시 패키지 미생성, 기존 패키지 덮어쓰기 거절 유지.
- WAF 승인 문자열은 권한 부여기가 아니고 실제 review 필요. 작은 CIDR의 승인 여부, 다른 identity policy의 권한 합집합은 실제 IAM 검토 필요. Secret 값/새 version을 Terraform에서 다루지 않는다.
- 키/Secret/Replica 삭제 보호·복구 window·private DB·단일 SG 계약은 변경 없음. 부분 성공/응답 유실 시 실제 state 대조 후 재시도하는 기존 런북 유지. 이번 수정은 key replacement나 DB promote를 실행하지 않음.
- CSI 파일 rotation 유지하나 앱 재로딩/Secret lifetime/실제 mount는 미검증. Secret sync가 필요한 외부 consumer를 새로 허용하지 않으며 DSN file-only 인수 계약을 유지.
- 재시작/동시성/오래된 generation의 업무 Mutation·Provider reconciliation은 기존 Backend gate 소유이고 이번 IaC 입력 변경에서 새 상태기를 만들지 않음. PTY/socket/channel은 변경 경로가 아니므로 해당 없음.
- 비용·Pod/노드 수 변화 없음. 정적 예산 통과를 runtime 가용성/Spot 확보/성능 보장으로 해석하지 않음. 자동 Spot fallback은 없음.

## 독립 검토·판정

독립 read-only reviewer `infra_security_review`가 신규14파일 전체 delta, 관련 기존 경계 및 결과를 검토했다. 추가 P1/P2 결함 없음, F-S1 해결 확인. Python34개를 별도 재실행해 PASS/0skip을 확인했으며 141개 inventory/해시, foundation 원본20PASS·prerequisite6/bootstrap8·차트10release/8checksum과 diff-check를 대조했다. 과거 전체 PR 전수검토를 이번 reviewer가 새로 수행했다고 표시하지 않는다. 결과 기록 후 변경되는 본 audit의 hash는 다시 생성한다.

**최종 판정: 이번 Infra 보안 준비 범위 audit 통과 / 기존 Draft PR 업데이트 가능. merge·AWS 적용·LBT-57/G5 완료 판정은 아니다.** 남은 owner 확인은 handoff 표와 같이 진욱 Chart/서울 회귀, 희철 admission/NP/Delivery, 광근 쓰기차단/Reconciliation, 보안 상세 PR 검토다. AWS API/state/DB 접속·실제 plan/apply·DNS/GitOps 활성화·배포·팀 메시지 전송은 수행하지 않았다.
