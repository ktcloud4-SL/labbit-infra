# LBT-57 DB Owner 회신 반영 audit

2026-10-30 KST. 사용자 요청: 진희 회신을 공식 문서로 재확인하고 런북/기존 Draft PR38 갱신, AWS 미적용. PRE_MERGE_AUDIT.md 전체 읽고 CONTRIBUTING 적용.

## 범위·버전

- PR merge-base `2b494893bb13fe75f10442868e039739e15648bb`; 수정 전 HEAD `8b2e38c38b14d56b2f3352efb7802b0c296ca516`; branch `feat/LBT-57-osaka-pre-g5`, 최초 worktree clean.
- fetch 후 main `452501baf8283e16c8b7640c6a43ab111ba3edea`: 별도 global/budgets 7파일 추가, 이번 변경과 경로 중복 없음. merge/rebase 없음.
- 기존 PR127파일 목록/기존120파일 전체 검토표 및 DB7파일 audit/manifest를 재대조하고 영향 source Seoul SG·master DSN·backup 입력/RDS module과 읽기 SQL을 확인했다. 기존 소스 전체를 신규 재실행·독립 전수 리뷰했다고 주장하지 않는다.
- 이번 diff: `operations/aws-osaka-db-transition.md` §2에 회신/실물 구분, §7에 공식 근거/수용·보류·운영 입력 추가; 본 audit. SQL·Terraform·제품/Chart·기존 Evidence 원본은 변경 없음.
- 최신 LBT57 본문(10/29), LBT56 #10824(10/28), LBT59 #10931(10/30 10:13 갱신), D24 v13을 직접 조회. Warm Standby/비배포/최소 재사용/HOLD 원칙 유지. LBT59 최신 Chart PENDING·실 Output 미검증도 확인.

## 수정 전 발견사항

제품 코드의 새 결함 없음. 사용자가 전달한 회신을 그대로 실행안에 채택하면 아래 위험이 있어 수정 전 사용자에게 보고했다. 기존 런북은 이미 해당 안전 경계를 유지하고 있었다.

| ID·심각도 | 원문 위치/조건 | 영향·근거 | 처리·검증 |
|---|---|---|---|
| R1/P2 | 사용자 제공 진희 회신 §1, 내부 스토리지 복제/SG 무영향을 전제해 격리 | PostgreSQL WAL streaming·AWS 관리 보안 채널과 다른 설명; 복제 영향 미확인 | §7에 단정 금지, replay/marker 실증 HOLD 명시. AWS 원문 대조 |
| R2/P1 | 회신 §1②, default read_only로 Fencing PASS | 변경 가능한 기본값, 기존 쓰기 tx/재설정 보장 못함. ALTER SYSTEM은 권한/지원 미검증 | §7 실행명령 불채택, SG+정확한 세션 종료+재접속 거절 유지. PG16/RDS 원문 대조 |
| R3/P2 | 회신 §2, 같은 DB client 전부 terminate | 다른 관리자 세션까지 종료·role 공유/PID재사용 오인 | §7 대상 매핑·PID/backend_start 재확인, 종료 후 소멸 검증; 일괄 실행SQL 미추가 |

## 추적성·검증·실환경 공백

| 요구·원문 | 반영 | 자동/실제 검증 | 공백·판정 |
|---|---|---|---|
| D24v13/LBT56 SingleWriter·재실행 전 대조 | 기존 G1~7 + §7 보충 | 문서/영향 코드 대조 | 실제 Fencing·승격·Provider 미검증 |
| 복제/WAL·SG 영향 | §7 복제와SG, AWS blog/USER_ReadRepl 공식 링크 | 공식 본문 직접 확인 | 실제 SG규칙/복제 관측 미실행 |
| RDS role·read-only·종료 | §7 권한·지원 단정 금지, 제어/관측 분리 | PG16 sql-altersystem/sql-set-transaction/functions-admin, RDS role/parameters 직접 확인 | 실제 labbit_user role 조회·terminate 미실행 |
| 진희 회신 테스트 데이터·snapshot 권고 | §7 고유runID·available·KMS/보존/restore 구분 | AWS snapshot/backup 공식 대조 | snapshot 생성/복원 미실행, 현재 데이터 영구보존 의무 없음 |
| 다음 source backup7·Replica >0 전제 | §7 및 기존 source→module→RDS 입력 | 소스 라인/공식 Create replica/Enable backup 대조 | 실제 값/백업 미조회, default0 유지 |

새 동작 코드가 없는 운영 문서 보충이므로 구현 복제형 테스트·전체 Terraform/제품 회귀 재실행은 하지 않았다. SQL은 8b2e38c와 byte 동일, 기존 로컬 PG16.15 Primary 4 SELECT PASS 이력만 유효하며 Replica/RDS 테스트로 확대하지 않는다. 이번 정적 diff whitespace·SQL 동일성·참조 파일 확인을 수행한다. skip된 자동 테스트 없음(미실행과 구분). 실제 AWS·DB·Provider·네트워크 명령 실행 없음, 자원 생성/Cleanup 대상 없음. 외부 공개 공식 문서와 Jira/Confluence/GitHub 조회만 수행.

## 실패·보안·수명주기 / 두 번째 검토

복제 중단·앱 허용 우회·기존 연결 잔류·read_only override·공유 masterrole·관리자 강제종료·PID 재사용·권한不足·snapshot ID충돌/Creating·snapshot 이후 commit·KMS삭제/복원 불가·backup활성화 중단·승격 후 drift를 재검토. 새 권한/테이블/비밀값/실행 mutation 명령은 추가하지 않는다. snapshot은 새 DB 복원 입력이며 즉시 원복·무손실 증거가 아니다.

독립 reviewer `/root/db_owner_reply_audit`가 공식 AWS/PG 원문, 영향 source/기존 전체 변경 기록과 이번 런북 diff를 검토했다. P0/P1/P2 없음. P3 명확성 제안: 기존 §6 제목 '(답변 대기)'를 회신 수신 상태와 구분하도록 수정했으며, 수정 전 사용자에게 보고했다. SQL 변경 없음·diff whitespace PASS 확인. 기존 whole-PR audit는 baseline evidence로 구분하고 이번 범위 밖 전체 재실증을 주장하지 않는다.

## 판정

담당자 회신 수신은 실제 권한/차단/SingleWriter 검증 완료와 다르다. 서빈의 구체 격리 구현·광근 freeze/marker/canary·운영 승인·실제 G5 검증은 남는다. 이번 범위는 공식 근거가 있는 준비 문서 갱신이며, merge/배포/G5 PASS/LBT57 완료 판정이 아니다. PR38은 Draft 유지, 팀 메시지는 전송하지 않고 답장 초안만 제공한다.
