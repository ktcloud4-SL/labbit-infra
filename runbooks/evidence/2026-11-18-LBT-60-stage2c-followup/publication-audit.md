# Stage 2C 후속 Evidence 게시 검토

## 목적과 변경 경계

사용자가 이번 후속 Evidence를 기존 Draft PR #56에 반영하고 2B 완료 없이 진행할 수 있는 일을 요청했다. 수집 당시 HEAD는 `3b366fd0603500f4d435d51e32039555c3395a2e`, 최신 main은 `2f34902b2c805bd39429ff0e49fd8f725a4f83f5`, 기존 PR merge-base는 `ddc130df440562db3ea3bfd8173b2abdb77ff2b7`이다. 게시 HEAD는 이 문서를 포함하는 커밋이며 수집·배포 source와 구분한다.

새 작업은 후속 Evidence 전체, 기존 Phase README의 최신 QA 상태/링크, `.gitattributes` 원본 바이트 보존 규칙, 기존 offline CI의 양 OS 증거검사, Phase 부정시험의 임시 경로 정규화, [2C 후속 QA·LSN 협의안](../../operations/aws-dr-stage2c-followup-qa.md)이다. 이번 게시 작업에서 AWS 조회·변경·업로드·삭제·Slack 전송은 수행하지 않는다. 실제 수집과 앱 기동/정리 결과는 앞선 [audit](audit.md) 범위다.

`publication-inventory.json`은 merge-base부터 이번 staged tree까지 전체 파일을 열거하고, parent HEAD 이후 추가/수정 여부·바이트/SHA와 선행 인수 경계를 구분한다. inventory 자신과 manifest·파생 verification은 순환 해시를 피하기 위해 제외 사유를 기록한다. 이번에 바뀌지 않은 실행기·Terraform·Archive 구현은 선행 `listbucket`, `stage2a-reconciliation`, `stage2a-final-readiness`, `stage2c-phases` audit 및 Jira #11234/#11235와 연결한다. 이들의 기존 전체 테스트를 새로 독립 재실행했다는 주장은 하지 않는다. 전체 PR에 대한 검토 목록·변경 추적은 갱신하되 이번 증분 게시와 전체 PR merge 인수는 구분한다.

최신 main의 merge-base 이후 변경은 EKS platform 타입 기본값과 서울 workload 문서 두 파일이다. 이번 게시 증분은 이를 변경하거나 apply하지 않으며, 현재 실행기/배포 소스의 바이트는 parent와 동일하다. 원격 CI의 merge 결과는 게시 HEAD CI와 함께 별도로 확인한다.

## 최신 SSOT와 추적성

LBT-60 본문·최신 댓글 #11235, Confluence 60850179 공통 계약 본문을 이번 게시 검토에서 다시 읽었다. 기존 scoped 인수와 FAIL/HOLD, 실제 업무 RPO·Single Writer의 별도 입증 경계를 대조했다. 저장소 CONTRIBUTING과 개인 PRE_MERGE_AUDIT 전체도 적용했다. 공개 HTTP/Connector/Realtime/DB migration 동작은 이번 증분에서 바꾸지 않으며 owning runtime의 관리 건강점검 계약만 적용한다. Jira·Confluence 기록은 읽기 전용으로 확인하고 수정하지 않는다.

| 요구사항 | 파일·검증 연결 | 판정 한계 |
| --- | --- | --- |
| 실제 Evidence 게시 | 이 폴더 receipts·manifest, 기존 Phase README, Git index/commit blob 바이트 대조 | 당시 raw 관측과 게시 source가 다름을 표시; 새 AWS 재시험 없음 |
| 원본 SHA 보존 | `.gitattributes` followup 폴더의 text/ident/filter/encoding 해제 | Windows add/checkout 및 원격 CI에서 바이트 확인. manifest는 서명/독립 보관 인증이 아님 |
| 부정 회귀·실패를 CI에서 차단 | 양 OS job에 followup/phase validator와 unittest를 각각 별도 step으로 연결 | offline 검사이며 실제 AWS 또는 DR 성공이 아님 |
| 2B와 독립된 후속 QA 준비 | operation 문서의 인수 구분·정확 HEAD QA 목록·LSN 해석 표 | 담당자 검토/2B 실제 실행은 별도 회신 필요 |
| 정책·안전 유지 | 협의안은 기존15/180/300·FAIL·4NV·HOLD 보존 | 보조 LSN을 공통 판정에 연결하거나 정책을 완화하지 않음 |

## 수정 전 findings와 처리

| ID·심각도 | 수정 전 위치·재현 | 영향·수정 및 확인 |
| --- | --- | --- |
| F-PUB-BYTES-01 / P2 | parent `.gitattributes` 끝, 새 followup 폴더 규칙 없음; `core.autocrlf=true`에서 새 파일 add/다른 OS checkout | 원본 CRLF/LF 변환으로 SHA가 달라질 수 있음. 기존 Evidence와 같은 `-text -ident -filter -working-tree-encoding`을 적용하고 모든 staged blob의 바이트 대조 |
| F-PUB-CI-01 / P2 | parent workflow paths 및 두 job의 step 목록 | 새 validator/부정시험이 원격 CI에서 실행되지 않음. phase/followup paths와 두 OS의 검사 step 추가 |
| F-CI-EXIT-01 / P2 | 새 workflow 초안60~62행과 같은 multiline step, pwsh에서 첫 native 실패 뒤 마지막 성공 | 선행 검사 실패가 마지막 exit0에 가려질 수 있음. validator와 unittest를 개별 step으로 나눠 native 실패 독립 반영 |
| F-CI-TEMP-01 / P2 | 게시 `eb437f1`의 Phase `test_validate.py:14–15`; 전역 TEMP의 미정규화 경로를 fixture ROOT로 설정 | 원격 Windows에서 UID 부정검사 3건이 의도한 분기 전 경로 가드에 걸림. 원본 폴더 옆에 고유 임시 폴더를 만들고 resolve한 경로를 사용. 운영 guard·원본 Evidence는 수정하지 않음. 실패 원문과 추정 한계는 `ci-initial-windows-failure.json`에 보존 |

앞선 검증기의 경로 탈출 finding은 [audit](audit.md)에 원인·재현·수정·독립 검토를 보존한다. 게시 증분에서 실제 AWS 실행기나 SQL helper를 추가하지 않았다.

## 실패·보안·수명주기와 검토 한계

- 새 LSN 문서는 fresh/대상 결속·NULL·관측창의 해석을 제안할 뿐 새 machine field·PASS 규칙·정식 운영 기준을 만들지 않는다. 관련자 결정 전에 실행 코드에 연결하지 않는다.
- 이번 CI는 읽기 전용 offline 파일 검사다. 새 AWS credentials·Secret·배포·SSM·클러스터 접근이 필요 없다. 기존 workflow의 다른 job/권한/SDK·Terraform Mock 흐름은 유지한다.
- .local 도구·접속 설정·Secret·State·원문 body는 게시하지 않는다. 원본 receipt·허용 목록·SHA를 수동 검토하고 민감 패턴을 추가 확인한다. 보안 검사는 악의적인 동시 로컬 파일 교체까지 방어하는 서비스 인증 기능이 아니다.
- 재현에 필요한 Python stdlib와 공개 receipt는 포함한다. 실제 운영 helper는 SHA만 있어 AWS mutation 재실행 번들이 아니며, 인계 자료 검증·실제 실행·독립 Reader를 혼동하지 않는다.
- 네 필수 미검증·HOLD와 기존 정책 FAIL은 유지한다. 새200은 내부 건강점검이며 기존 proxy 시간 초과·외부 서비스/업무 E2E 미검증을 지우지 않는다.

## 검증 기록과 판정

로컬 Windows에서 최종 게시 파일을 포함한 followup validator160개 조건, 회귀14개 중13 PASS/실제 symlink 생성 환경 제한1 SKIP, 기존 Phase validator263개 조건·부정시험3개 PASS를 확인했다. 파일 경로 탈출은 Mock resolve/read 감시로 외부 read0을 별도 검사한다. 최초 게시 파일은 Git staged blob을 별도 디렉터리에 checkout해 원본 바이트/동일 검사 통과를 확인했다. 최초 원격 Windows CI에서는 followup158/회귀14(실제 symlink 포함)와 Phase263 통과 후 기존 Phase 부정시험3개가 실패했다. 실패를 보존하고 fixture 경로만 정규화한 뒤 로컬 3개 부정시험이 기대한 UID 검사까지 도달함을 확인했다. 새 HEAD의 양 OS CI는 게시 후 확인한다. 추가 파일을 포함한 staged 바이트도 재검토한다. 로컬 Phase unittest는 해당 폴더에서 실행해야 하며, 저장소 root에서 직접 모듈을 지정한 시도는 import 오류로 끝나 올바른 작업 폴더에서 재실행했다. 제품 코드·Terraform 변경이 없어 기존 전체 제품 suite나 실 AWS를 이번에 재실행하지 않는다.

독립 reviewer `/root/review_activation_impact`가 이전 실측 bundle과 최초 게시 증분을 검토했다. 최신 main 영향·전체 diff inventory·선행 audit 의존 범위·새 조건과 정책 의미를 대조했고 실제 AWS는 별도 조회하지 않았다. 최초 전체420파일·증분62·기존바이트불변358, 명시 제외3개를 뺀417개의 Git blob/크기/SHA와 관련 테스트를 확인했다. 이번 CI 수정·실패 기록을 포함한 최종 목록은 전체421파일·증분64·기존바이트불변357 및 해시 대상418개이며 재검토 대상으로 고정한다. 최종 독립 검토와 정확한 게시 HEAD의 원격 CI 결과는 게시 후 PR 본문에서 구분한다. 이 기록은 **merge 승인·2B 완료·전체 2C/DR 성공 판정이 아니다**.
