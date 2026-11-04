# LBT-57 DB 전환 준비 최종 Draft audit

2026-10-30 KST. PRE_MERGE_AUDIT.md 전체 절차 적용. 사용자 지시: DB 절차/SQL을 audit 후 Draft PR #38에 추가. AWS 적용 금지.

## 버전·전체 변경 검토

- PR merge-base: `2b494893bb13fe75f10442868e039739e15648bb`; 추가 전 HEAD: `18af39d8c1ebf52e7c12b9c064891d149b809cc0`, branch `feat/LBT-57-osaka-pre-g5`.
- fetch 후 main: `452501baf8283e16c8b7640c6a43ab111ba3edea`. main 추가 7개 파일은 global/budgets 독립 root이며 이번 PR과 경로 중복 없음. 이번 작업에서 merge/rebase하지 않음.
- 기존 120파일 전체 목록은 `2026-10-29-LBT-57-final-file-review.md`, 원본 검증과 해시는 final-draft-audit/source-manifest에 보존. 이번에는 기존 검토 기록·전체 변경 목록과 영향 source(Seoul SG/DSN, RDS module, Osaka replica)를 대조했다. 기존 120파일 전체 소스를 새로 독립 재검토/재실행했다고 주장하지 않는다.
- 추가: operations/aws-osaka-db-transition.md(수동 절차/담당자 입력), aws-osaka-db-checks.sql(조회 4개), 10/29 local-primary.log(실행 원본), db-transition-audit.md(당시 로컬 audit), db-transition-manifest.json(당시 4파일 hash), 본 최종 audit와 db-final-manifest.json(이번 전체 추가 파일 hash, 자기 자신 제외).
- 10/29 audit의 원격 미변경 표기는 당시 이력이다. 이번에는 사용자 지시에 따라 커밋/push와 PR 본문 갱신을 진행한다. 기존 manifest는 당시 runbook 해시를 보존하며, 담당자 확인 문구 추가 후 현재 해시는 새 manifest로 식별한다.

## SSOT 추적성

| 요구·원문 | 구현/준비 | 검증·실행 Evidence | 공백·판정 |
|---|---|---|---|
| D-24 v13 Warm Standby·수동 판단·재실행 전 대조 | runbook §1~5, G0~7 | 10/30 Confluence 원문 재조회, 독립 안전 검토 | 구성 유지, 실 DR 미검증 |
| LBT-57 본문 G5 전 준비/후 실행 | 수동 승격·HOLD/복구 순서, 읽기 SQL | 최신 Jira 본문 10/30 재조회 | AWS plan/apply·승격 미실행, 전체 AC 미완료 |
| LBT-56 #10824 old fence·final WAL·single writer | G1~6, SG 합집합·session·2PC·marker/readback | 영향 코드 및 PG/AWS 원문 대조 | 격리 SG/관리 경로/권한·probe 미구현 |
| LBT-59 #10931 최신 10/30 인계 | §6, Output/CSI/SA 별도 활성화 경계 유지 | 최신 댓글 원문 대조 | 실제 Output/Delivery 결합 실증 없음 |
| 관측 SQL의 안전성·재현성 | SQL 줄 1~37, 4 SELECT, CASE recovery guard | 10/29 PG16.15 Primary 원본 로그 exit0; SQL hash 동일 | recovery=true/RDS 권한·보안차단 미실행 |
| 사용자 요청 담당자 확인 | runbook §6 진희/광근 목록 | 문서 검토 | 답변 대기, 메시지 전송 안 함 |

HTTP/WSS/Connector/schema/runtime 제품 구현 변경 없음. 관련 업무 차단·기수락 작업·credential 경계는 LBT-56와 Backend 회신에 맞춰 미구현/확인 대기로 남긴다. 운영 SQL 실행이 없으므로 제품 회귀/실 AWS 부하 검증은 이번 문서 추가에 해당 없음.

## 실패·보안·수명주기

확인된 새 결함 없음. SG union 우회/기존 tracked 연결 잔류, master/app 공유 role 오인, session 종료 신호와 실제 종료 차이, 2PC, replay와 receive 차이, 다른 lineage LSN 비교, source 관측불가, 승격 응답 유실/중복 재시도, Provider UNKNOWN, 재기동 후 쓰기 재개, 승격 후 drift 및 DNS-only failback을 모두 HOLD/재검증 조건으로 확인했다. 관리자 우회 통제까지 없으면 Single Writer PASS를 주장할 수 없다. 비밀값·DSN·사용자 query/payload 원문 없음.

## 실행과 독립 검토

- 기존 SQL 그대로: 로컬 PG16.15 Primary 4조회 성공(10/29 로그). 이번에는 원본 수치/SQL hash 대조, 정적 4 SELECT·문서/manifest·diff whitespace 검사. 로컬 DB 재실행은 변경 없는 SQL에 반복 필요 없어 미실행.
- 기존 Terraform Mock27/Unit24/Helm/용량 결과는 baseline 이력이며 이번 SQL의 테스트가 아니다. 신규 자동 테스트 추가/skip 없음.
- 독립 reviewer `/root/db_final_audit`: 5파일 전체, baseline 전체 검토 기록과 영향 source, AWS/PG 공식 원문 확인. P0/P1/P2 없음. reviewer도 DB/AWS 미접속. 그 후 작성자는 담당자 목록·최신 인계 문구만 추가하고 별도 재검토했다(SQL/절차 변화 없음).
- 운영 DB/AWS 조회·변경, Replica 분기, 실제 SG·기존/신규 접속 차단, canary, 승격/역복제/RTO/RPO/Single Writer는 미실행. 로컬 PG는 기존 검증 후 종료 상태이며 이번에 기동하지 않았다.

## 판정

최종 stage 검사: `git diff --cached --check`는 psql 원본 로그 줄1/6/8/11/15의 정렬용 trailing space와 줄18의 빈 EOF를 보고했다(P3 형식 항목, 제품 영향 없음). 원본 Evidence 보존을 위해 수정하지 않고 명시적 예외로 수용했다. 해당 로그를 제외한 전체 staged diff whitespace 검사는 통과했다. SQL은 실제 36줄이며 위 추적표의 줄1~37은 EOF 포함 범위를 뜻한다.

**문서·SELECT 점검수단을 Draft PR에 추가하는 범위에 한해 적합.** merge/배포 승인 또는 LBT-57 완료가 아니다. 실제 격리 수단 구현과 담당자 입력, 권한·손실 정책·승인, G5 실증은 남아 있다. AWS 적용/운영 DB 접속/팀 메시지 전송은 하지 않는다.
