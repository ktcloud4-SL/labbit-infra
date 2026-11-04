# LBT-57 합성 데이터 — 수정 전 findings와 처리

2026-11-03. 사용자 요청: 생성 스크립트 준비, 실제 DB 입력은 목요일11/05 배포 후. Base `2b494893bb13fe75f10442868e039739e15648bb`, HEAD `233ee3ed3041782e370b0df67cd4780d642eb7e3`, branch `codex/LBT-57-seoul-redeploy`. 기존 미커밋 Seoul 준비21파일을 보존하며 별도 Fixture delta를 추가한다. 첫 사전검토·구현 중 finding 모두 수정 전에 commentary로 알렸다.

| ID·심각도 | 발견 당시 파일·라인 / 재현·근거 | 영향·필요 회귀 / 처리 |
|---|---|---|
| Y-01/P2 (대안 재사용 부적합) | 다른 worktree `tmp/lbt57-source-fixture-20261103/runbooks/operations/fixtures/osaka-source/create.sql:6`의 DB 이름 guard. 현재 대상 `labbit_db` 입력 | 별도 marker 전용 DB용 SQL이므로 무작정 guard 완화 불가. App DDL 관계형 Fixture를 별도 준비하고 실제 local `labbit_db` 성공·잘못된 target 거부 검증 |
| Y-02/P2 | `runbooks/operations/aws-seoul-dr-redeploy.md:3`의11/04 일정. 최신 사용자 목요일11/05와 다름. 독립 최종closure에서43/45/57/91행의잔여‘내일’도확인 | 사용자수정전보고후 운영 런북 미래지칭 전체를목요일11/05로정정. 기존11/04 audit/evidence는 역사로 보존하며 변경 전 runbook snapshot·hash 승계 대조 |
| Y-03/P2 | 중간 generator `common():118–140`, RR BEGIN→set_config SELECT→advisory lock 순서. 독립 reviewer 실제PG 재현: 경쟁 migration이7을commit한 뒤에도 waiter는6만관측(`snapshot_versions=6`, `current_versions=6,7`) | exact baseline 검사의 동시성 공백. session lock을 BEGIN 전에 확보하고 seed/readback 전체 유지. 별도 실제PG 연결이 lock/미commit migration을 보유하다 해제하면 새 ledger를 감지해 무쓰기 거부하는 회귀 PASS. red 원본은 reviewer temp `lbt57_reviewer_snapshot_t7i81mf1/reviewer_reproduction.json`에 보존, 서버종료 확인 |

검증 준비 중 실패도 보존한다. 최초 Windows checkout CRLF로 canonical migration bytes 검사 실패(입력 전). Git 원본 bytes를 고립 App checkout에 materialize한 뒤 Git status의 개행/stat false-positive를 확인했다(실제 hash-object=HEAD). 생성기는 SQL 파일집합·원본과 정규화된 작업 SQL 내용 직접 비교로 고정하고 checksum은 항상 Git blob raw bytes로 기록한다. local runner build는 raw bytes 일치를 별도 요구한다. 이후 비ASCII PostgreSQL 설치 경로에서 initdb bootstrap UTF8 오류가 발생해 서버 시작 전 실패했다. ASCII junction + 경로 resolve 제거로 환경을 분리한다. 이러한 초기 실패는 AWS/Fixture SQL 실행 실패가 아니다.
