# Stage 2B 운영 인수 자료 게시 감사

목적은 LBT-60 최신 QA11237의 후속 요청에 기존 자료를 연결하는 것이다. PR56 branch `codex/docs/LBT-60-dr-stage2-preparation`, parent `be092ed5183633633f1b151e911f24cda30530d7`, main `2f34902b2c805bd39429ff0e49fd8f725a4f83f5`, merge-base `ddc130df440562db3ea3bfd8173b2abdb77ff2b7`을 기준으로 한다. 게시 HEAD는 이 문서를 포함한 커밋이다. `inventory.json`은 전체 PR과 이번 증분을 구분한다. 기존437파일의 제품 구현·선행 상세 검토는 Reader audit와 그 선행 audit를 계승하며 이번에 새 전체 제품/실환경 재감사를 했다고 주장하지 않는다.

개인 PRE_MERGE_AUDIT·CONTRIBUTING 전체, 최신 Jira LBT-60 본문/11216/11234/11236/11237(updated2026-11-18T20:33:24.314+0900), Confluence63275012의 HTML 최신20:26이후 인수 패널을 직접 확인했다. 해당 Confluence markdown 응답에는 최신 패널이 빠져 있어 HTML을 우선했다. HTTP/Connector/Realtime/DB schema/runtime의 동작 변경은 없고, 선행 코드·Terraform source는 그대로다. dr-evidence-storage root의 e9b7642→parent diff도0이다. 이번 작업은 증거·문서·바이트보존규칙만 추가한다.

## 검토 결과와 추적성

| 요구사항·원문 | 게시 근거 | 검증·한계 |
| --- | --- | --- |
| 실제 전용 저장소 설정 인계 /11237 | raw/get6, protection-review | 11/13 기존 ExpectedBucketOwner/region/exit0, Versioning/AES256/PAB4/ownership/policy 파싱·대조. 현재 상태/독립 AWS 조회 아님 |
| 권한 분리 | raw Archive GetRole trust3, saved-plan IAM5 추출, negative3+provenance | 계획 추출·실제 trust조회·운영자 거부관측·사후 command연결을 구분. 실제 inline정책 GetRolePolicy와 전 계정 effective permissions 미검증 |
| 수집 계보 | Collector receipt·metadata·기존 독립감사 | 당시 canonical표현/최종package SHA의 대상 구분,10page/3stream/15event 한정. 지연유입/미수집 이벤트·전로그 완전성 인수 아님 |
| 보존·담당·비용 | 당시 manifest/summary·인계2개·Jira11216·2BPlan/outputs·2A비용자료 | Archive/Synthetic 정확 UTC수동하한,7일재검토·자동삭제금지;2A·2B합산5USD설계와2A8개1USD수용을 분리. 실비용 귀속/PM최종예산은 미확인 |
| 최신 scoped 판정과 공백 | 최신 jira-11237-final·acceptance-status | RequestId NOT_RETAINED 비차단 QA, PM원문/창미확보 및 예외 PENDING, completeStage2bAccepted=false 유지 |
| 원본 보존 | sources·manifest·.gitattributes | 기존 파일을 바이트 복사하고 로컬원본/허용필드 추출·Git blob SHA 비교. Secret/State/전체plan/복호화로그 미게시 |

이번 문서 증분에서 수정 전 재현된 제품 결함은 없다. 기존 기록이 로컬에만 있어 QA가 링크로 대조할 수 없는 공백을 공개 가능한 최소 자료로 연결한다. 비용의2A·2B합산5USD설계와2A1USD관리목표, 당시 설정과현재설정, Reader최종scoped와전체운영인수는 서로 바꾸지 않는다. 기존 Reader 봉인 bundle의 raw/traceability/manifest와 과거 QA 문구는 수정하지 않고 최신 상태를 새 부록으로 기록한다.

## 실패·보안·수명주기

공개할 기존 JSON·md를 직접 읽고 token/webhook/credential/State/로그 원문이 없는지 확인했다. IAM plan 추출은 정확히5개의 inline-policy after값만 파싱해 게시하고 full plan·sensitive/user session 값은 제외한다. 원본 SHA는 변경검출용이며 실제 AWS 응답의 진정성이나 서명/WORM 인증이 아니다. 기존 역할/상태에 대한 최신 mutation·동시성·소유권 재검증은 수행하지 않는다.

리소스·소켓·프로세스·재시도·상태 전이·Cleanup 동작을 새로 만들지 않아 해당 제품 경계의 새 테스트는 불필요하다. 보존날짜 도래로 자동삭제하거나 enable_archive/trial/collection/trust를 바꾸는 지시는 없다. 만료/권한/누락은 원본 한계로 남기며 새 AWS나 credential 요청으로 보충하지 않는다. 승인 공백의 사후 수용 여부는 PM 결정 전이며 이 감사·사용자의 자료 정리 지시로 승인하지 않는다.

## 검증·두 번째 검토

`validation.json`은 이번에 실행한 로컬 표준라이브러리 검증과 기존 원본 대조 결과다. 새 제품/테스트코드·workflow 변경이 없어 제품 전체 suite는 로컬 재실행하지 않는다. 기존 Reader verify/test는 봉인 bundle 불변 확인용으로 실행하고 skip을 별도 기록한다. 원격 CI는 기존 `.gitattributes` 경로 trigger로 실행되며 정확한 새 HEAD 결과는 PR에 연결한다. Mock/CI와 실제 제출 원본의 증거등급을 혼합하지 않는다.

독립 reviewer `/root/review_activation_impact`가 최신 SSOT와 S3조회6·trust3·계획추출한계·부정관측한계를 별도로 확인했다. 최종 staged 증분·manifest·전체 diff inventory·민감정보·scope를 재검토하며 결과는 validation 및 PR에 연결한다. 전체2B 운영 인수·PM 예외 승인·DR 성공·merge 승인은 판단하지 않는다. 남은 결정은 PM의 공백 예외/관리기준 수락과 희철의 전체운영 인수 대조다. 메시지는 전송하지 않는다.

독립 검토 F-2B-BUDGET-SCOPE-01/P2: 초안 README30~31/39행과 acceptance-status25~26행이 원문 Plan70~74행의 USD5 합산범위를 2B 전용처럼 축소했다. 사용자에게 수정 전 보고 후 합산 scope를 복원하고 2B 전용 배분은 미확정으로 명시했다. 2A USD1과 합산해 USD6으로 확정하지 않는다. 원문 Plan/2A 비용 summary와 문서·JSON의 scope 대조로 회귀 확인한다.
