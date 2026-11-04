# LBT-57/60 · 원본 보관 경로 선정 후속 Audit

2026-11-04. 사용자 `PRE_MERGE_AUDIT.md`를 읽고 적용했다. 목적은 서빈이 **실제 수집 Root/공유 위치를 결정·준비**하는 것이며 AWS 구축·RDS 쓰기·원격 push/PR·메시지 전송은 아니다.

## 전체 범위·SSOT 승계

- Repo/branch `ktcloud4-SL/labbit-infra`, `codex/LBT-57-seoul-redeploy`. Base `2b494893bb13fe75f10442868e039739e15648bb`, HEAD `233ee3ed3041782e370b0df67cd4780d642eb7e3`. base→HEAD+staged/unstaged/untracked 전체는 [results](2026-11-04-LBT-57-ledger-storage-results.json)의 파일별 목적/hash manifest로 고정한다.
- 기존 [Ledger audit](2026-11-04-LBT-57-ledger-audit.md)의182파일 candidate/180hash를 승계한다. 기존 runbook1개는 수정 전 snapshot과 기존 hash를 대조하고 새 문서를 직접 검토한다. 나머지 기존 manifest 항목은 현재 byte/LF hash와 대조한다. 이전 audit/results는 덮어쓰지 않는다.
- 이번 delta는 기존 Ledger 운영서 수정·새 `runbooks/evidence/dr/LBT-60/README.md`·새 follow-up findings/audit/results·Evidence 경로만 변환을 끄는 루트 `.gitattributes`다. Git 밖 새 전용 Root 및 준비 run.json 복사본/storage-layout.json·NTFS ACL은 실제 로컬 산출물로 역할/hash를 기록한다. 수집기/제품 테스트/SQL/TF 변경 없음.
- 최신 사용자 대화: 서빈이 경로를 결정해 희철에게 공유한다. source/SA 결정과 받은 Migration 자료를 다시 승인받지 않는다. Infra CONTRIBUTING의 비밀 Git 금지/PR 규칙, 이번에 직접 조회한 LBT-57 본문·최신 #11065(updated2026-11-04T09:42:42+09:00), 공동 패킷53149698 §7·D06을 대조했다. Read-only 검색/조회만 했고 Jira/Confluence 수정은 없다.
- App owning DB/Runtime/HTTP/Connector/Realtime 계약과 producer/consumer는 이 delta가 변경하지 않는다. 기존 Ledger 감사의 해당 SSOT 대조·69unit/8PG scope를 승계한다. 경로/속성 변경에 DB 테스트는 필요 없으며 과거 시험을 이번 실행으로 표시하지 않는다. Git 공식 gitattributes 문서를 직접 확인하고 실제 로컬 Git 저장/수신 byte 회귀를 별도로 실행했다. Notion/Pages/Browser UI는 해당 없음; 연결된 GitHub/Jira/Confluence와 로컬 파일을 사용했다.

## 요구사항 → 구현 → 직접 확인 → 남은 경계

| 요구·원문 | 준비한 위치 | 실제 확인 Evidence | 공백·판정 |
|---|---|---|---|
| 서빈이 구체 경로 선정·희철 인계 (최신 user, LBT57#11065) | 운영서§수집·보관, 새 README§확정한 경로/초안 | 두 파일의 경로/역할 일치 및 상대 링크 직접 확인 | 경로/절차 정리 범위 충족. 메시지 전송/원격 게시 아님 |
| DB/리전 장애 밖 원본 유지, §7 | `C:\Users\user\Documents\Labbit-DR-Evidence\LBT-60\<RUN_ID>\data` | 새 로컬 Root 생성·일반 Directory 확인, 준비 run.json byte 일치·storage-layout.json·restricted 빈폴더 | 실제 collector가 외부위치에 INTENT/ACK fsync하는 실행·사설DB경로 검증은 남음. 서울Job 임시디스크 사후복사로 대체하지 않음 |
| 제한 접근/공유 저장소, credential 금지 | Root NTFS ACL, 기존 private `labbit-infra/runbooks/evidence/dr/LBT-60/<RUN_ID>` | 실제 ACL 현재user/SYSTEM/Administrators만 허용·하위상속. GitHub get_repo private/actor admin-push-pull, 희철 wkfkeha784-pixel get_permission read 직접 조회/독립 재조회 | repo 전체 회원권한이며 폴더별2인 ACL 아님. remote Run 업로드/희철 download는 미실행. 비밀은 private라도 commit 금지 |
| 원본/요약·hash·2인 구분, packet§7 | data/ vs restricted/, seal은 data밖, pinned commit | 읽기 전용 경로·원본 복사 hash와 load_run 확인, data에 실행 원본 없음 확인 | 기존원본편집/부분복사 후 seal 재사용 금지. 실제 seal/외부copy/hash·2인검증은 아직 미실행 |
| 공유 사본 byte 보존, packet§7 hash/원본 | 루트.gitattributes의 LBT60 scope, README 공유4/운영서 Evidence | 실제 temporary Git core.autocrlf=true add/blob/clone/checkout에서 LF·CRLF·UTF8/ident·준비run/layout 5개 hash동일, 일반 경로 CRLF변환유지 | 실GitHub 전송은 없음. effective attrs를 덮는 info/global설정은 각 실환경에서 검사·불일치시중단 |
| 보존/Cleanup 경계 | README§접근·보존 | 자동삭제 없음·최소G6인수/최종검토까지·이후Owner판단, Git history 회수한계 문서 확인 | 삭제일을 임의 확정하지 않음. 추후 팀 정책/삭제 결정에 따름 |

## 실패·보안·수명주기·실행 경계

- 원본 수집 Root는 Git checkout/`.local`/OneDrive/서울·오사카 고객 리소스 밖 PC의 새 전용 디렉터리다. 기존 디렉터리가 있으면 ACL을 변경하지 않고 중단하는 조건으로 생성했고, 새 Root에만 상속 차단/3개 Allow를 설정했다. 부모 Documents·다른 폴더 ACL은 바꾸지 않았다. root/하위 ACL·일반 Directory 속성 및 실제 file read를 확인했다. 현재 사용자·OS/관리자 접근만 허용한 NTFS ACL이며 암호화·노트북 분실 보호는 확인하지 않았다.
- 준비 run.json은 이전 candidate의 immutable bytes 그대로 복사했다. Backend digest/clock/당시 sharedStorage미확정 표시는 생성 기록으로 유지하며 현재 경로 결정은 storage-layout.json에 분리했다. 실제 DBcontact/ACK/upload/two-person 필드는 false/null이다. 최종 배포기준이 바뀌면 기존 준비파일을 덮어쓰지 말고 새 Run을 준비한다.
- 기존 repo를 read-only 조회해 private/read 권한을 확인했으며 새 멤버/권한 변경은 없다. repo 회원 전체가 접근할 수 있어 endpoint/관리 원문·credential이 들어가는 제한자료를 이 경로에 일괄 Git 복사하지 않는다. data의 안전 원본과 구분된 요약을 먼저 고정하고 seal한 뒤 같은 bytes 전체만 복사한다. restricted는 PC에 남긴다. 원본을 편집해 ACK/성공을 만들어 넣지 않는다.
- private Git은 새 고객 AWS 자원에 의존하지 않는 공유 사본 경로이며, 현재 자동동기화/실시간 이중기록·실제 업로드를 입증하지 않는다. 실측 직전 원본 위치/쓰기 권한·실제 collector 경로를 확인해야 한다. PC 장애까지 포함한 실시간 복제 검증은 없다. DB 접근수단/Tailscale을 이번 문서가 유일한 경로로 고정하지 않는다.
- 자동 삭제·retention cron·유료 bucket·스토리지 설치·새 repo/권한 부여·파일 공유 메시지 전송은 없다. 실제 유료RDS/Replica·G5G6 및 source/SA/기존 원본RPO 판단을 바꾸지 않는다.
- AWS STS/list-buckets 읽기는 세션 만료로 실패했다. 이 제한을 새로운 AWS storage 실재 확인으로 확대하지 않았다. 선택한 방식은 AWS storage 조회 없이 기존 private Git+로컬 준비로 진행할 수 있다. 로그인/토큰/인증정보를 보고서에 수집하지 않았다.

## Findings·두 번째 검토·판정

[수정 전 findings](2026-11-04-LBT-57-ledger-storage-findings.md) S01은 사용자 commentary 보고 후 Owner 역할/Root/초안을 수정했다. `/root/synthetic_fixture_review`가 사전 검토에서 repo범위ACL·원본/요약/seal·Git보존·준비와실제전송의 구분을 점검하고 GitHub private/read를 독립 조회했다. 최종 문서/manifest·로컬 산출물 검토 결과는 results의 closure로 남긴다.

S02는 independent reviewer의 실제 LF→CRLF 재현을 확인하고 사용자 보고 후 scope attributes·effective 설정/staged blob/수신검증 절차를 보완했다. `outputs/ledger-storage-20261104/git_roundtrip.py`와 결과를 hash로 연결한다. 테스트는 네트워크·DB 없는 임시 로컬 Git이며 실제 운영원본의 업로드/2인검증을 대신하지 않는다. restricted 원문은 seal범위 밖이며 별도참조/관측UTC/허용될경우 원문hash를 남기도록 명시했다.

최종 manifest/ACL helper의 첫 시도는 child Windows PowerShell5가 현재 모듈환경에서 Get-Acl을 로드하지 못해 assertions에서 중단했고 결과파일은 작성하지 않았다. runtime의 PowerShell7 실행파일과 terminating-error 설정을 명시한 뒤 전체 ACL7개와 manifest를 다시 실제 확인해 PASS했다. 이는 ACL 변경이나 수집기 실패가 아니며 초기 실패를 성공 로그로 대체해 해석하지 않는다.

판정은 **보관 경로 정의·로컬 폴더/권한 준비** 범위다. 실제 RDS 쓰기/원본 수집·Git 공유본 업로드·다운로드/hash·실2인검증·clock·G5/G6·원격 push/PR/배포 승인은 포함하지 않는다. 비용·최종이미지/GitOps·실DB접근 등 이전 실행 조건은 남는다. 필요한 경로를 희철에게 정해 달라고 되묻는 상태는 해소했다.

최종 독립 closure는 `PASS_LOCAL_STORAGE_PREPARATION`이다. 전체187경로·185개manifest byte/LF hash·기존180개승계(변경전snapshot1포함), 로컬2개준비파일·7개ACL·두 transport결과/helper를 직접 대조했고 S01/S02 해결 후 추가 confirmed finding은 없다. 제품코드의 이전 실제PG범위/한계는 기존 감사 그대로이며 이번 검증으로 확대하지 않는다. 공유 방식·역할 분담의 로컬 준비는 충족했고 실제 실행/전송은 후속이다.
