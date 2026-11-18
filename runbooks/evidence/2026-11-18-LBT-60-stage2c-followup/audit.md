# Stage 2C 후속 관측 감사 기록

## 범위와 기준

LBT-60의 기존 복제 FAIL·네 가지 NOT_VERIFIED·HOLD를 유지하면서 복제 지연 진단과 HTTP 건강점검 3건을 보완하는 작업이다. 실제 관측일은 2026-11-18이며 Windows `LAPTOP-5ICSOOU4`, AWS `299311846289/admin3`에서 실행했다.

- 저장소 `ktcloud4-SL/labbit-infra`, 브랜치 `codex/docs/LBT-60-dr-stage2-preparation`.
- 이번 증분 base/tested repository HEAD: `3b366fd0603500f4d435d51e32039555c3395a2e`. 새 helper는 미커밋 로컬 소스이며 `operational-source-hashes.json`으로 식별한다. 기존 배포 runtime의 tested source `208a114`와 혼동하지 않는다.
- 확인한 최신 main: `2f34902b2c805bd39429ff0e49fd8f725a4f83f5`. 기존 PR merge-base `ddc130df440562db3ea3bfd8173b2abdb77ff2b7`부터 HEAD까지 361개 파일은 이전 단계별 구현·인수 증분이다. 이번에는 그 전체를 신규 재인수하지 않으며 **전체 PR merge 가능 판정을 하지 않는다**.
- 실측 수집 때의 변경은 이 폴더와 기존 `stage2c-phases/README.md` 세 문단이었다. 실행기·Lambda·Terraform·정책·기존 Phase 원본은 변경하지 않았다. 수집 시점에는 commit/push하지 않았으며 후속 PR 게시 준비·CI·협의안의 검토 범위는 [publication-audit.md](publication-audit.md)에 따로 기록한다.
- SSOT: 사용자 이번 요청 및 선행 오사카 기동/정리 승인, Jira LBT-60 최신 조회와 댓글 #11235, 공통 계약 Confluence 60850179 v10, `runbooks/operations/aws-dr-trial-phases.md:106-122`, 저장소 CONTRIBUTING 및 개인 PRE_MERGE_AUDIT 전체를 확인했다. Confluence/Jira에 쓰기는 하지 않았다.
- runtime owning source는 인접 앱 저장소 `runtime/README.md:54-62`의 admin health 계약을 확인했다. 현재 앱 checkout을 배포 이미지 커밋과 동일하다고 주장하지 않는다. 공개 HTTP·Connector·Realtime·migration 계약은 이번 제품 동작/스키마 변경이 없어 변경 검증 대상이 아니며, 건강점검을 그 기능의 인수로 확대하지 않았다.

## 추적성

| 요구사항·근거 | 실행·구현 연결 | 자동 검증 | 실환경 Evidence와 한계 |
| --- | --- | --- | --- |
| 원인 진단, 기존 15/180/300 정책 유지 | `replica/diagnosis.json`, SQL source SHA, 안전 조건 | `validate.py` SQL 두 시점·LSN·NULL·HOLD 검사, NULL 변조 거부 | RDS/CloudWatch 조회, 고정 읽기 전용 SQL 2회. 과거 원인/업무 RPO 미입증 |
| HTTP 3건 원인 확인·재검증, admin 포트 비공개 | `http/http-recheck.json`, helper SHA | 정확한 3 path·200·Pod UID·digest·시간, 누락/503/다른 UID 거부 | 같은 Pod proxy timeout3, loopback200×3. E2E·외부 경로 미검증 |
| 다른 작업 영향 사전 고지, 오사카 앱 기동/정리 승인 | 기존 사용자 승인, `http/plan.json`, DSN 판정, 기동·정리 receipts | 삭제9 UID 집합, 인증2 UID, 새 baseline·SPC·터널 종료, foreign UID 거부 | 시험 자원만 정리. 서울 시스템 전체 영향 계측이나 완전한 raw ownership attestation은 아님 |
| 실패·결과 불명 숨기지 않음 | SQL 초기 실패2·HTTP 사전 실패1·proxy timeout 모두 보존 | 원본 SHA/크기 및 NULL 보존 | 원본 DB 로그 대신 패턴·페이지·SHA 요약이며 전체 기간 완전성은 미입증 |
| 기존 상태 유지 | `safety.json`, 기존 Phase 원본 미변경 | HOLD 해제·hash 변조·포트 잔존 거부, 기존 Phase 검사263 PASS | 실제 failover·DB 승격·DNS·Single Writer·RTO/RPO는 이번 범위 밖 |
| 재현·검토 가능성 | 명시 allowlist의 receipt 원본 바이트, manifest, helper SHA | offline validator 및 부정 시험 | 운영 helper와 kubeconfig는 배포하지 않아 제출 Evidence 검증만 재현 가능. 실제 mutation 독립 재실행 번들은 아님 |

## 수정 전 findings와 처리

기존 운영 helper 검토 findings는 실제 시험 전에 사용자에게 보고한 뒤 수정했다. 아래 라인은 로컬 해당 pre-fix revision으로 고정되며 현재 줄 번호와 다를 수 있다.

| ID·심각도 | 위치·재현 조건 | 영향·수정·재검증 |
| --- | --- | --- |
| F-HTTP-TRIAL-01 / P2 | 기존 port-forward helper의 11/11 driver import·기존 RUN cleanup 고정 | 오래된 UID/출력 혼동. 새 RUN/driver/cleanup import·별도 경로로 고정하고 실제 새 UID·정리 확인 |
| F-HTTP-TRIAL-02 / P2 | 빈 Pod 배열에서 `all([])` | 거짓 성공 가능. 정확한 두 Pod·세 endpoint·digest·요청 전후 UID 확인; 증거 누락/다른 UID 거부 시험 |
| F-HTTP-TARGET-01 / P2 | 초기 probe의 공유 kubeconfig 의존 | 다른 클러스터 대상 위험. 새 RUN config·fresh ARN/URL/CA·고정 exec profile/role로 결속. 실제 성공 receipt의 SHA·endpoint/CA 확인 |
| F-HTTP-ENDPOINT-01 / P2 | 첫 접속 설정 생성 시 raw endpoint 대소문자 비교 | HTTP 전 중단. HTTPS URL 구성 요소로 비교하고 실패의 시각 미수집/관측 범위·요청0·터널0 기록을 보존, 후속 실제3 GET 성공 |
| F-EVIDENCE-01 / P2 | 새 `validate.py` 최초 초안의 등록 receipt `entries` 참조(수정 후86행은 `created`) | 실제 형식과 달라 검증 불가. 원문 `created`에 맞추고 foreign credential UID 거부를 포함한 10개 시험 PASS |
| F-DOC-01 / P3 | 기존 Phase README 첫 문단/남은사항의 QA 미인수·SQL 미확인 문구 | 최신 댓글 #11235/후속 진단과 불일치. scoped 인수와 전체 복구를 구분하고 새 관측만 별도 링크, 원본 Phase는 불변 |
| F-FOLLOWUP-PATH-01 / P2 | 새 validator의 최초40~45행 및 `load`15~16행 | 변조 manifest나 의미 검사 입력의 symlink를 통해 폴더 밖 파일을 읽을 가능성. 모든 JSON/manifest/바이트 읽기에 공통 guard 적용. Windows drive/절대경로·상위경로와 resolve 후 bundle 탈출을 읽기 전에 거부하고 안전한 FAIL 반환. 위험 경로5종·resolve 탈출·실제 입력3종의 read_text/read_bytes 외부 read0 회귀 추가 |

복제 SQL 세션/SELECT의 이전 findings와 실패 복구는 원본 `replica/diagnosis.json`에 보존한다. SG 원인 확정은 finding으로 간주하지 않으며 packet drop·mesh 경로 상관 근거가 없는 가설로 남긴다.

## 실패·보안·수명주기

- 신원/대상: AWS 계정·EKS ARN/endpoint/CA, 고정 Git·registry/Pod digest, DSN 대상·TLS를 확인했다. runtime provenance 전체 PASS는 아니다.
- 소유권: 실제 기동·정리 helper는 Pod→ReplicaSet→Deployment, Argo 소유권과 UID·생성 시각을 확인한다. 공개 receipt는 그 전체 원본 GET을 보관하지 않으므로 독립 raw chain 증명으로 표현하지 않는다.
- cleanup: Application2+앱 자원7+임시 인증2만 UID 사전조건으로 정리했고, 자원/Pod 부재·기존 namespace·SPC 및 터널 종료/포트 닫힘을 새로 확인했다. EKS/RDS/NAT 등은 유지한다.
- 동시성/재시도: 같은 receipt가 존재하면 probe는 덮어쓰기 재실행을 거부한다. 임의 새 포트는 kubectl이 할당하고 소유 프로세스 생존·listener·요청 전후 UID를 확인한다. API 결과 불명에 대해 무조건 mutation 재전송하지 않았다. 프로세스 강제 종료 후 자동 복구/완전한 동시 운영 보장은 구현 범위가 아니다.
- 비밀: Secret은 메모리에서만 사용하고 원문·토큰·개인키·접속 설정·State를 게시하지 않았다. SHA/길이·원본 ARN/VersionId·boolean만 남긴다. 문자열 패턴 검사는 수동 검토 보조이며 무누출의 절대 증명은 아니다.
- 이번 새 재검증에는 IAM/SG/DB 설정·DNS·Worker/Job·Slack·원격 업로드를 수행하지 않았다. 읽기/SSM 진단과 건강점검은 접속·감사 활동을 만든다. 업무 쓰기 부재나 완전한 서울 비영향 측정으로 확대하지 않는다.

## 검증과 두 번째 리뷰

실제 RDS/CloudWatch 조회와 SSM 읽기 전용 SQL, 오사카 앱 기동/세 HTTP/정리 관측은 live다. manifest·validator·14개 정상/부정 시험, 기존 Phase 263개 조건은 offline이다. Windows drive/절대/UNC·상위 경로와 resolve/symlink 탈출의 외부 read0 검사는 Mock filesystem 경계이며 AWS Mock이 아니다. 실제 symlink 생성은 이 Windows 환경에서 errno22로 실패해 해당 한 건은 skip이고 나머지13건은 PASS다. 이번 변경에는 Mock AWS 실행이나 Linux CI를 새로 수행하지 않았고, 제품/전체 runtime suite는 실행기 변경이 없어 재실행하지 않았다. 별도 E2E·2B admin5 Reader·failover·RTO/RPO는 미실행이다.

구현과 분리된 `/root/review_activation_impact`가 운영 source와 receipts를 검토했다. 첫 독립 검토32개 대조에서 세 HTTP200, proxy timeout 보존, digest·UID·앱/인증 정리·새 baseline·SPC를 확인했다. 새 bundle 전체·validator·기존 README 증분을 별도로 다시 검토하고 Jira #11235·Confluence v10도 직접 대조했다. 공개 원본47개와 helper12개의 바이트/SHA 대조59개가 일치하고 민감값 패턴은 발견되지 않았다. F-FOLLOWUP-PATH-01을 독립적으로 재현한 뒤 수정 후 외부 read0을 다시 확인해 해결 판정했다. 최종 독립 실행은 validator154/154 PASS, 회귀13 PASS·실제 symlink 생성1 SKIP이며 추가 차단 finding은 없었다. 이는 제출 코드/자료 검토이며 reviewer의 별도 AWS 조회는 아니다.

이번 요청의 **진단 Evidence 정리·제한 HTTP 재시험·시험 자원 정리와 로컬 증분 검토는 충족**했다. manifest54개 파일의 SHA/크기 및 기존 복제 진단 원본27개를 재대조했고, 기존 Phase 검사263개 조건도 PASS다. 기존 15초 FAIL, 네 미검증 항목, HOLD 및 2B 독립 Reader 대기는 유지한다. PR 전체 인수·merge/배포 승인·외부 전송 승인으로 취급하지 않는다.
