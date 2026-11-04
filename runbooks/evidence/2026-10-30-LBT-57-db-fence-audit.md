# LBT-57 DB 네트워크 격리·운영 입력 audit

2026-10-30 KST. PRE_MERGE_AUDIT.md 전체 적용. 범위: AWS 접속 없이 격리 코드/운영 입력 준비, 실제 배포 금지.

## 버전·전체 diff

PR base `2b494893bb13fe75f10442868e039739e15648bb`, 작업 전 HEAD `82b493076d3a922cf7648805c3b1ae18b18e7de7`, branch `feat/LBT-57-osaka-pre-g5`. 이전 전체 변경 목록/120파일 review표 및 이후 DB audit를 대조하고 영향 source(Seoul03-data 전체와 RDS module/기존 outputs)를 확인했다. 과거 전체 검토를 신규 전체 실행/독립 전수검토로 표시하지 않는다. 최신 확인 main `452501b`의 별도 budgets root는 변경 겹침 없음. ignored `.local/osaka`의 Mock JSONL은 합성 Secret이 포함될 수 있어 공개하지 않으며 추출 결과만 기록한다. provider/module 다운로드는 공개 registry, AWS state/API 미접속.

이번 파일별 변경:

| 파일 | 목적·consumer |
|---|---|
| modules/db-network-fence/main.tf + lock | opt-in 전용SG/정확한 단일 attachment 목록, AWS5.100.0 schema |
| module tests/fence.tftest.hcl | default보존·quarantine/SG규칙·입력/VPC 실패9개 |
| seoul03-data/db-network-fence.tf | nullable 입력·module 연결·선언모드 output |
| seoul03-data/main.tf:98 | 실제 RDS consumer의 SG 목록 연결1줄 |
| seoul03-data/tests/db-fence.tftest.hcl | full root Mockplan2개·remote state override |
| scripts/check_db_fence_plan.py + tests/test_db_fence_plan.py | 실제 aws_db_instance 계획값 검사·잘못된union/consumer/누락/중복/skip 거부 |
| operations/aws-osaka-db-sessions.sql | 전체DB client 상세 SELECT1개·실제 owner 판단은 수동 |
| operations/aws-osaka-db-operations-inputs.md | 기술입력/사용자결정·격리유지/승격후HOLD·재현 |
| operations/aws-osaka-db-transition.md §8 | 과거 미구현 기록과 이번 코드준비/실물미검증 구분 |
| 본 audit·db-fence-results.json | 실행·실패·미검증/해시/독립검토 기록 |

## SSOT·AC 추적

| 요구·원문 | 구현·검증 | 실제 Evidence/공백 |
|---|---|---|
| LBT57 G5전 준비/후실행, D24v13 WarmStandby·운영판단 | 기본null로 서울현행 유지·명시적 optin | source 선언·Mock만, 실제 plan/apply 미실행 |
| LBT56 #10824 oldDB쓰기격리·SingleWriter/최종WAL | 새 module과 root consumer, 기존 G1~7 유지 | module9/root2 MockPASS, SG교체가 세션종료/SingleWriter는 아님 |
| 사용자 진희회신+공식AWS SGtracking | adminSG전용/정확한목록교체, 신규/기존 probe 입력 분리 | tracked기존연결/Proxy/ENI/복제 실증 미실행 |
| LBT59 #10931(10/30 10:13), 광근 회신 | SQLinventory·owner매핑·업무Freeze/marker 입력대기 | 실제 CSI/DB/Delivery연결·Recreate/Provider미검증 |
| 반복/원복/보안 | nullable→normal 재개위험·지속입력/CD동결·승격후drift/HOLD | 자동 영구fencing/reverse replication 아님 |

Jira57/56/59 최신본문/댓글을 이번 재조회해 상태 유지 확인. D24v13은 직전 같은 세션 직접 재확인한 확정본 유지. HTTP/Realtime/Connector/schema 제품코드와 Runtime역할/DSN계약은 변경없음. 업무/Providerfencing 미구현을 낮춰 PASS하지 않는다. 공식 HashiCorp Mock와 AWS SGtracking 문서 직접 조회: 테스트는 실제 API 없음, 기존 tracked 연결 잔류 가능. 근거 링크는 operations 원문과 기존 §7에 유지.

## 수정 전 findings와 처리

- T1/P2: 초기 root test line26이 하위module 내부 resource를 직접 참조해 Unsupported attribute, 1FAIL/1SKIP. 사용자 보고 후 root output 검사+실제 test_plan의 aws_db_instance SG검사로 교체. reviewer도 output만으로consumer검증 공백을 지적해 수용했고 5개 checker 회귀로 보강.
- T2/P3: 초기 module test line36이 null인 생략규칙에 length/! 연산해 1PASS/1FAIL/7SKIP. 사용자 보고 후 coalesce 검사로 수정, 최종9PASS.
- E1/환경: 기존 전체 Python검사 첫 실행은 jsonschema import 누락으로 25PASS/1ERROR(26개 수집). 문서의 capacity dependency 경로를 PYTHONPATH에 포함해 최종29PASS(기존24+신규5), 실패/skip0. 제품코드 결함으로 기록하지 않는다.
- 위 초기실패를 최종PASS로 숨기지 않으며, 실AWS격리/관리경로 부재는 명시된 실행전 입력/실증 공백이다.

## 실행 범위·실패/보안/수명주기

Terraform1.15.8 AWS5.100.0: 새 module/실 Seoulroot init-backendfalse·validate, 변경HCL fmt검사. Mockplan9+2 최종PASS/0FAIL/0SKIP; 실제 RDS consumer normal=[sg-11111111], quarantine=[sg-33333333]를 JSONL에서 직접 추출검사. Python29PASS. 기존 Osaka 27Mock/Helm/부하 검사는 이번 변경에 재실행하지 않았다(공유RDS module/Osaka변경없음). root Mock에서 AWS/Random전부mock, S3remote-state는override해 인증·state조회없음.

신규 상세 SELECT는 loopback PG16.15 Primary에서 psql-X ON_ERROR_STOP 실행exit0/0rows(다른 client 없음), syntax/조회 실행 범위만 검증했다. 실제 세션 식별/종료/PID재사용/관리자구분 테스트가 아니며 RDS role·Replica 분기 미실행. pg_ctl fast stop 완료·55457 listener없음 확인. DB/role/table 생성·수정 없음. 기존 집계 SQL은 변경없음.

누락/잘못된ID·빈관리목록/승인·SG중복·다른VPC·normal union·잘못된consumer·누락/중복plan·skip을 검증했다. cross-field 입력검사는 실제승인이나 전체 ENI 인벤토리 증거가 아니다. 외부drift/SG강제재부착·adminSG가appENI에부착·Proxy우회·기존세션·복제상태·광근writefreeze·재시작/UNKNOWN·실제 권한과runtime보안은 실제 검증대기다. SG create_before_destroy는 새SG교체 graph이며 서비스무중단/복제보장은 아님. defaultnull 재apply는 접근재개위험이므로 active입력지속·CD동결/HOLD문서화. 임의 종료/승격/cleanup SQL·비밀정보 출력은 제공하지 않는다.

## 독립 리뷰·판정

독립 reviewer `/root/fence_implementation_review`가 baseline기록/영향source와 이번13파일 전체신규diff 검토, consumer검증공백을 지적해수용했다. 최종12파일 해시·bytes와로그일치, 실제RDSconsumer checker 독립PASS·listener없음 재확인, 추가 P0/P1/P2없음. 그 후 이 결과문구만 갱신하고 해당hash를재생성했다. 알려진 실제 코드결함 없이 비배포 코드준비로 판단하되 전체업무완료/실제격리·SingleWriter/G5PASS/merge가능판정은 아니다. 사용자 결정은 실행창/승인자·예산/유지기간·손실정책이며 기술ID는 담당자가 채운다. 광근/진욱확인·전용관리경로/권한실증·실AWSplan과독립증거는 남는다.
