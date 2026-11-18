# Stage 2C 복제 지연 진단과 HTTP 재검증

2026-11-18 후속 관측에서 저쓰기 상태의 시간형 ReplicaLag 특성이 강하게 뒷받침됐고, 새 오사카 시험의 HTTP 건강점검 3건은 Pod별 로컬 터널을 통해 200을 반환했다. 기존 API 서버 Pod proxy의 시간 초과는 재현됐다. **기존 복제 정책 FAIL, 필수 네 항목 NOT_VERIFIED 및 DR HOLD는 유지한다.**

기존 [3개 Phase 시험](../2026-11-18-LBT-60-stage2c-phases/README.md)의 제출 Evidence 정합성과 FAIL/HOLD 보존은 희철의 [LBT-60 댓글 #11235](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11235)에서 PASS_SCOPED로 인수됐다. 이번 후속 관측은 별도 QA 대상이며, 기존 Phase의 원본·Finalize·관측값을 수정하지 않았다. [2C 후속 QA·복제 지연 보조 판정 협의안](../../operations/aws-dr-stage2c-followup-qa.md)은 2B와 독립적으로 검토할 수 있으며 기존 실행기 정책을 변경하지 않는다.

## 복제 지연 진단

`replica/`는 04:44:21~06:44:21 UTC CloudWatch 관측과 06:51 UTC 서울 원본 DB의 읽기 전용 SQL 두 번을 연결한다. 계정 `299311846289`, 실행자 `admin3`, 저장소 HEAD `3b366fd0603500f4d435d51e32039555c3395a2e` 기준이다.

| 관측 | 결과 | 해석 범위 |
| --- | --- | --- |
| 60초 간격 Maximum 120개 | ReplicaLag 11~311초, 주로 5분·일부 6분마다 하락 | 저쓰기 때 마지막 재생 트랜잭션 이후 시간이 늘어나는 패턴과 부합 |
| 원본 슬롯 지연 | 120개 관측 모두 0바이트 | 그 지표에서 관측한 backlog이며 업무 RPO가 아님 |
| SQL 06:51:29.887939 / 06:51:50.146046 UTC | 가시적인 복제 연결 1개, streaming/async, 전송·쓰기·flush·재생 사이 차이 각각 0바이트 | 두 시점의 원본 측 관측. 복제본 측 SQL로 해당 연결의 오사카 신원을 독립 결속하지 않음 |
| 실제 `archive_timeout` | 두 SQL 모두 `5min` | 선언값만 본 결과가 아님 |
| SQL `replay_lag` | 0.022958초 / NULL | NULL을 0으로 바꾸지 않음. 최근 WAL 지연이며 새 업무 쓰기의 회복시간이 아님 |
| 같은 분 CloudWatch | 06:51:00 표본 296초 | SQL과 정확히 동시 관측이 아님 |

이는 [AWS의 유휴 PostgreSQL 복제 설명](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PostgreSQL.Replication.ReadReplicas.html), [ReplicaLag 모니터링 정의](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PostgreSQL.Replication.ReadReplicas.Monitor.html), [PostgreSQL 복제 통계의 NULL·지연 의미](https://www.postgresql.org/docs/16/monitoring-stats.html#MONITORING-PG-STAT-REPLICATION-VIEW)와 일치한다. 과거 Phase의 101/221/41초 원인을 소급 확정하거나 데이터 손실 부재·Single Writer·RPO를 입증하지 않는다. DB heartbeat 쓰기, 파라미터 변경은 수행하지 않았다. 15초 기준 완화나 보조 LSN 판정 채택은 팀 협의가 필요하다.

`diagnosis.json`은 한 시점의 진단 요약이고 `diagnostic-manifest.json`은 당시 27개 파일의 SHA256/크기를 고정한다. SQL 초기 실패 두 건과 마지막 성공 기록, SSM 세션 종료·로컬 포트 닫힘 기록을 보존했다. 05/06 UTC DB 로그는 비민감 패턴·페이지·원본 SHA만 남긴 요약이며 원본 로그 내용이나 전체 기간 완전성 증명이 아니다.

## HTTP 재검증

새 RUN은 `osaka-http-trial-20261118-02`다. 고정 GitOps `cad804831e048d6c30e4fd923997c40e306aa226`, Backend `sha-8778584`/Web `sha-2d8f000` 및 registry·실제 Pod digest 일치를 확인했다. Backend는 `api,realtime`만 실행했다. 기동 전 현재 DSN의 모든 대상이 오사카이고 TLS를 사용하는지 확인했으며 Secret 값은 보존하지 않았다.

| 대상 | 포트 | API 서버 Pod proxy | 동일 Pod의 loopback port-forward |
| --- | --- | --- | --- |
| Backend `/livez` | 9090 | TRANSPORT_TIMEOUT | 07:13:41 UTC, HTTP 200 |
| Backend `/readyz` | 9090 | TRANSPORT_TIMEOUT | 07:13:42 UTC, HTTP 200 |
| Web `/healthz` | 8080 | TRANSPORT_TIMEOUT | 07:13:50 UTC, HTTP 200 |

실제 HTTP 시각·Pod UID·body SHA256은 `http/http-recheck.json`에 있다. 응답 본문과 provider 오류 원문은 저장하지 않았다. 새 전용 접속 설정의 클러스터 ARN·HTTPS endpoint·CA를 확인하고, 프로세스가 소유한 `127.0.0.1` 임의 포트와 요청 전후 Pod UID·이미지를 확인했다. 원본 소유권 GET 전체는 보관하지 않아 완전한 provider attestation은 아니다. 접속 설정 파일은 Git에서 제외하고 SHA만 기록했다.

노드 SG는 자기 SG의 1025~65535 포트를 허용하지만 control-plane SG에서 8080/9090으로 들어오는 규칙은 없었다. 실제 Pod IP의 ENI도 이 노드 SG를 사용했다. NACL은 해당 VPC 기본 allow 규칙이고, Pod의 Kubernetes 건강점검은 Istio의 15020 경로로 재작성돼 있었다. **API 서버 직접 경로 제약이 유력하지만 packet drop·흐름 로그·mesh 경로까지 상관 검증한 원인 확정은 아니다.** 네트워크 규칙은 변경하지 않았다.

이번 200은 정확한 Pod의 내부 건강점검에 한정한다. 외부 ALB·DNS·사용자 인증·Connector·Terminal·서비스 전체 E2E 성공을 의미하지 않는다. Backend 관리용 9090 포트는 외부 공개하지 않았다. 기존 세 HTTP 미확보 기록도 그대로 유지한다. 첫 접속 설정 생성 시 endpoint 문자열 대소문자 비교가 실패해 HTTP/터널 시작 전에 중단됐으며, 실제 UTC 시각 미수집을 `null`과 관측 시간 범위로 표시했다. URL 구성 요소 비교로 수정한 후 재시험했다.

## 시험 정리와 재검증

07:12 UTC에 새 Application 2개·앱 자원 7개와 누락된 임시 인증 2개를 생성했다. 07:16 UTC에 UID·Argo 소유권·생성 시각을 대조해 이번 자원만 정리했다. 새 조회에서 Application/Deployment/업무 Pod 0개, 시험 인증 0개, 외부 라우팅 없음 및 기존 namespace/공용 SecretProviderClass 유지가 확인됐다. 로컬 터널 두 개도 종료하고 포트 닫힘을 확인했다. 기존 EKS·노드·NAT·RDS와 2A/2B 보관 자원은 유지돼 과금이 계속된다.

이 폴더에서 `python validate.py`, `python -m unittest -v test_validate.py`로 원본 SHA/크기와 결과·UID·정리·안전 조건을 오프라인 재검증한다. AWS/Slack을 호출하지 않는다. `manifest.json`은 자신과 파생 `verification.json`, Python 캐시만 제외한다. 자체 manifest는 무결성 비교 목록이며 서명된 독립 증명이 아니다.

최초 게시 `eb437f1`의 원격 Windows CI에서 새 followup 검사는 통과했지만 기존 Phase 부정시험 3건이 임시 경로 정규화 문제로 실패했다. [실패 기록](ci-initial-windows-failure.json)을 보존하고 시험 fixture의 임시 폴더만 정규화했다. 운영 검증·기존 Phase 원본은 바꾸지 않았으며 수정 HEAD의 최종 CI 결과는 PR 본문에 별도로 기록한다.

`operational-source-hashes.json`은 실제 사용한 로컬 helper의 해시를 기록한다. helper 소스·전용 kubeconfig·자격증명·실행 도구 전체는 배포하지 않으므로 이 자료는 **제출 Evidence 검증용이며 앱 재기동 실행 번들이 아니다**. 별도 실제 재시험에는 새 RUN, 승인된 현재 작업창, 계정·리전·Pod 신원·DSN·인증 재확인과 소유권 기반 정리가 필요하다.

2B의 `admin5` 지정 VersionId 독립 Reader는 별도로 남아 있다. `REQUIRED_SETTINGS`, `RUNTIME_PROVENANCE`, `SERVICE_FUNCTIONS`, `SINGLE_WRITER`는 NOT_VERIFIED이고 `execution_gate=HOLD`, `recovery_authorized=false`, `cloud_verified=false`다. 이번 후속 검증은 2C 전체 또는 반자동 복구 완료 판정이 아니다.
