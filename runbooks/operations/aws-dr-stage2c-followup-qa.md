# Stage 2C 후속 QA와 복제 지연 보조 판정 협의안

Stage 2B 지정 VersionId 독립 Reader와 별개로, [2C 후속 Evidence](../evidence/2026-11-18-LBT-60-stage2c-followup/README.md)의 정합성과 내부 HTTP 건강점검을 인수 검토할 수 있다. 복제 지연 보조 지표는 원인 해석을 돕는 제안이며 **현재 15초 기준·지표 TTL 180초·공통 TTL 300초·기존 FAIL·네 가지 NOT_VERIFIED·DR HOLD를 변경하지 않는다.**

## 현재 인수와 남은 범위

2026-11-19 [최종 인수표](../evidence/2026-11-19-LBT-60-stage2-scoped-acceptance/README.md): 합의된 2A·2B·2C 제한 시험·Evidence QA는 범위 한정 인수됐다. 2B 전체 운영 기계판정 `completeStage2bAccepted=false`와 기존 FAIL·필수 네 NOT_VERIFIED·HOLD/false는 유지한다.

| 항목 | 현재 근거 | 다음 처리 | 2B 완료 필요 |
| --- | --- | --- | --- |
| 2A 보존·비용·정리 관리 기준 | 희철 QA [#11234](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11234) PASS_SCOPED | 기존 보존·비용·Secret 재사용 일정 관리 유지 | 없음 |
| 기존 2C 3개 Phase Evidence와 FAIL/HOLD 보존 | 희철 QA [#11235](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11235) PASS_SCOPED | 기존 인수 유지. 전체 복구 성공으로 확대하지 않음 | 없음 |
| 이번 복제 지연 진단 | CloudWatch 120표본, source SQL 두 시점 LSN 차이0·archive_timeout5min | [#11236](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11236) PASS_SCOPED; 과거 원인·RPO 미입증 유지 | 없음 |
| 이번 내부 HTTP 건강점검 | 새 RUN에서 고정 Pod·digest, GET3건200, 기존 proxy timeout3 보존 | [#11236](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11236) 내부 건강점검 한정 PASS_SCOPED. 외부 서비스 기능 판정과 구분 | 없음 |
| 2B admin5 독립 Reader·한정 운영 관리 | [#11237](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11237) Reader2건 PASS_SCOPED 및 [#11241](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11241) ACCEPTED_SCOPED | Owner 위임 확인·사후 한정 예외 수용 완료. 누락 추적 정보와 전체2B 미승격은 보존 | 한정 QA 인수 완료 |
| 2단계 합의된 제한 시험·Evidence QA | 2A #11234 / 2B #11241 / 2C #11235·11236 | 범위 한정 최종 인수 반영. 실제 DR 기능·전체 운영 성공으로 확대하지 않음 | 해당 범위 인수 완료 |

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

2B 지정 버전 Reader 2건은 #11237, 2C 후속 Evidence와 내부 HTTP3건은 #11236에서 범위 한정 인수됐다. [#11241](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11241)은 기존 설정·보존·권한·수집 계보·운영 관리 Evidence와 Owner의 위임 확인·사후 한정 예외 수용을 근거로 최종 ACCEPTED_SCOPED를 기록했다. Reader RequestId2건 미보존과 승인 원문/정확 UTC 작업창 미확보는 남기되, PM 원문 추가 제출·AWS 재검증을 인수 조건으로 다시 요구하지 않는다. [최종 관리 기준](../evidence/2026-11-19-LBT-60-stage2-scoped-acceptance/README.md)의 미래 동일30일 USD5=2A USD1+2B USD4, 수동 보존·7일 재검토를 적용한다. 전체 운영 인수와 구분하여 completeStage2bAccepted=false를 유지한다. 과거 봉인 Evidence는 소급 수정하지 않았다. 이 문서 게시 자체는 담당자에게 메시지를 전송한 것이 아니다.
