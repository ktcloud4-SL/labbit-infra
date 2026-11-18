# Stage 2C 후속 QA와 복제 지연 보조 판정 협의안

Stage 2B 지정 VersionId 독립 Reader와 별개로, [2C 후속 Evidence](../evidence/2026-11-18-LBT-60-stage2c-followup/README.md)의 정합성과 내부 HTTP 건강점검을 인수 검토할 수 있다. 복제 지연 보조 지표는 원인 해석을 돕는 제안이며 **현재 15초 기준·지표 TTL 180초·공통 TTL 300초·기존 FAIL·네 가지 NOT_VERIFIED·DR HOLD를 변경하지 않는다.**

## 현재 인수와 남은 범위

| 항목 | 현재 근거 | 다음 처리 | 2B 완료 필요 |
| --- | --- | --- | --- |
| 2A 보존·비용·정리 관리 기준 | 희철 QA [#11234](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11234) PASS_SCOPED | 기존 보존·비용·Secret 재사용 일정 관리 유지 | 없음 |
| 기존 2C 3개 Phase Evidence와 FAIL/HOLD 보존 | 희철 QA [#11235](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11235) PASS_SCOPED | 기존 인수 유지. 전체 복구 성공으로 확대하지 않음 | 없음 |
| 이번 복제 지연 진단 | CloudWatch 120표본, source SQL 두 시점 LSN 차이0·archive_timeout5min | [#11236](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11236) PASS_SCOPED; 과거 원인·RPO 미입증 유지 | 없음 |
| 이번 내부 HTTP 건강점검 | 새 RUN에서 고정 Pod·digest, GET3건200, 기존 proxy timeout3 보존 | [#11236](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11236) 내부 건강점검 한정 PASS_SCOPED. 외부 서비스 기능 판정과 구분 | 없음 |
| 2B admin5 독립 Reader | [#11237](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11237) 지정 원본2건 PASS_SCOPED | [Reader 원본·누락 추적 정보](../evidence/2026-11-18-LBT-60-stage2b-reader/README.md) 보완; 전체2B 인수와 구분 | 별도 작업 자체 |
| 2단계 전체 인수 | 위 scoped 인수와 남은 검증을 대조 | 2B Reader와 2C 후속의 scoped QA는 확인됨. 전체 운영 인수·미해결 범위를 함께 명시해 판단 | 필요 |

## 복제 지연 보조 지표 제안

이번 5~6분의 증가·하락과 `archive_timeout=5min`, 가시적인 source 복제 연결의 LSN 차이0은 저쓰기 지표 특성을 강하게 뒷받침한다. source의 해당 연결이 정확한 오사카 복제본인지는 replica 측 SQL로 독립 결속하지 않았고, SQL과 CloudWatch는 정확한 동시 표본이 아니다. 따라서 과거 Phase의 원인 확정이나 정책 FAIL 해제 근거로 쓰지 않는다.

지표 해석은 [AWS ReplicaLag·복제 슬롯 모니터링](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PostgreSQL.Replication.ReadReplicas.Monitor.html)과 [PostgreSQL pg_stat_replication](https://www.postgresql.org/docs/16/monitoring-stats.html#MONITORING-PG-STAT-REPLICATION-VIEW)을 참고한다. 이 자료가 우리 DB의 과거 상태나 업무 RPO를 입증하는 것은 아니다.

후속 실측을 합의한다면 source와 replica에서 읽기 전용 조회로 아래 자료를 같은 짧은 관측 창에 수집하는 방향을 제안한다. 이번 문서는 새 조회·권한 추가·DB 쓰기·파라미터 변경·heartbeat를 실행하거나 승인하지 않는다.

| 보조 자료 | 필요한 결속·유효성 | 해석 |
| --- | --- | --- |
| source/replica 신원·관계 | STS 계정, 두 DB ARN/리전, 실제 복제 관계, SQL 접속 대상과 역할을 RUN/Target에 연결 | 익명 source row만으로 대상 확정 금지 |
| LSN 전송·write·flush·replay 위치 | 양쪽 원본 LSN·관측 UTC·쿼리 소요·실제 SQL role, 같은 관계와 시간 창 확인 | 0바이트는 해당 관측의 backlog 보조 근거이며 RPO0이 아님 |
| ReplicaLag 원본 | Dimension·Timestamp·Period·Statistic·SampleCount·조회 UTC, 기존 TTL 재검증 | 시간형 지연의 원래 값과 FAIL 보존 |
| 활동·복제 상태 | archive_timeout 실제값, streaming 상태, WAL 활동, 접속·트랜잭션 통계 | 무활동이나 단순 stats 변화만으로 업무 쓰기 부재 확정 금지 |
| 불명·누락 | NULL·권한 부족·조회 실패·신원 미결속·시각 불일치·만료 | 0이나 정상으로 대체하지 않고 보조 진단 미검증으로 기록 |

새 보조 자료에도 관측 시각과 fresh 여부를 명시한다. 기존 180/300초 TTL을 소급 연장하거나 새 SQL 유효기간의 운영 기본값으로 확정하지 않는다. source↔replica 관측 간 허용 시간차, SQL 권한·부하와 원본 보관 기준은 희철·DB Owner와 실제 조회 전에 맞춘다.

| 예시 조건 | 기존 공통 판정 | 보조 진단에서 허용할 해석 |
| --- | --- | --- |
| 신선한 Lag>15, 같은 대상·시간 창의 LSN 차이0 | FAIL 유지 | 저쓰기 시간형 지표와 부합 가능. 자동 PASS/GO 금지 |
| 신선한 Lag>15, 양의 LSN 차이 관측 | FAIL 유지 | 관측 창의 backlog 가능성 검토. 손실량/업무 RPO로 환산 금지 |
| Lag≤15, 보조 자료 결속·조회 실패 | 기존 판정 기준대로 처리 | 보조 진단 미검증. 복제·전체 DR 성공으로 확대 금지 |
| Lag 누락/만료/미래 시각, LSN 차이0 | 해당 새 관측은 NOT_VERIFIED, 이전 FAIL 별도 보존 | LSN으로 누락 Lag 대체 금지 |
| SQL replay_lag=NULL, source/replica 식별 불명 | 기존 판정 유지 | NULL≠0, 불명 row를 대상 DB의 정상 근거로 사용 금지 |

[#11236](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11236)에서 진단용 보조 해석을 조건부 수용했다. 이 표를 실행기의 새 branch나 JSON 판정 필드로 연결하지 않는다. 담당 제안은 서빈이 수집·실행기/Evidence 연결, 희철이 판정 기준·기대 결과·독립 QA, DB Owner가 LSN 해석·실제 조회 권한/부하 검토다. 새 역할 확정이나 원본 작성자의 인수 완료로 취급하지 않는다.

## 2C 후속 QA 확인 목록

검토 기준은 PR #56에 게시한 정확한 새 HEAD와 [manifest](../evidence/2026-11-18-LBT-60-stage2c-followup/manifest.json)다. `operational-source-hashes.json`의 실행 당시 HEAD는 `3b366fd`이며 게시 커밋·기존 배포 runtime208a114와 다르다. 새 게시에 따른 AWS 재시험은 수행하지 않는다.

1. 복제: 120개 Lag 표본과 source 슬롯 지연, 두 source SQL의 읽기 전용·LSN 차이·실제 archive_timeout 및 NULL을 원문과 비교한다. 과거 원인·정확한 대상 결속·RPO 미입증을 확인한다.
2. HTTP: Backend `/livez`·`/readyz`, Web `/healthz`의 200, 고정 Pod UID·digest·요청 시각·본문 SHA를 확인한다. 같은 Pod proxy timeout을 지우지 않았고 외부 ALB·로그인·Connector·Terminal까지 PASS로 확장하지 않았는지 확인한다.
3. 정리: 새 trial의 Application2·앱 자원7·임시 인증2 UID와 삭제 목록, 종료 후 앱/인증 부재·기존 namespace/SPC 유지·터널 종료를 비교한다. 기반 EKS/RDS/NAT는 유지됐다.
4. 무결성·실패: manifest 바이트/SHA·초기 SQL 실패2·HTTP 사전 실패1, 기존 Phase 원본 불변을 대조한다. 오프라인 validator와 부정 시험을 실행하고 skip과 실제 AWS 관측을 분리한다.
5. 판정: 기존 FAIL·네 NOT_VERIFIED·HOLD/false 유지, 새 실측의 한정 인수 가능 여부와 보조 LSN 제안의 수정 의견을 기록한다. 2B 독립 Reader 수행/전체 2단계 완료를 이 QA에 합산하지 않는다.

2B 지정 버전 Reader 2건은 #11237에서 인수됐고, 2C 후속 Evidence와 내부 HTTP3건은 #11236에서 범위 한정 인수됐다. Reader RequestId2건은 미보존으로 확인됐고 승인 원문/작업창은 미확보다. [2B 운영 인수용 기존 설정·보존·권한·비용 Evidence](../evidence/2026-11-18-LBT-60-stage2b-operations-handoff/README.md)를 대조한 최종 QA와 PM의 승인 추적성 공백 예외 판단은 대기다. 전체 운영 인수와 구분한다. 과거 Evidence의 당시 미검증 표기는 소급 수정하지 않는다. 이 문서 게시 자체는 담당자에게 QA 요청 메시지를 전송한 것이 아니다.
