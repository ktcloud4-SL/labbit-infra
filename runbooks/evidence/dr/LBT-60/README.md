# LBT-60 · Synthetic DR Evidence 보관 위치

2026-11-04 서빈(Data Owner)이 보관 경로를 선정했다. 희철은 전달받은 원본/참조를 Drill Timeline·판정표에 연결한다. 이 결정은 저장소 위치/수집 절차 준비이며 실제 DB 쓰기·업로드·G5/G6 완료가 아니다.

## 확정한 경로

| 용도 | 경로 | 상태 |
|---|---|---|
| 실행 중 원본 수집 | `C:\Users\user\Documents\Labbit-DR-Evidence\LBT-60\<RUN_ID>\data\` | 전용 Root·준비용 Run 생성, NTFS ACL 확인. 실제 수집 원본 없음 |
| 관리 원문 별도 보관 | 같은 `<RUN_ID>\restricted\` | 내부 Endpoint/관리용 clock·lineage 원문 전용. Git에 복사하지 않음. credential/DSN/password는 이곳에도 수집 금지 |
| 팀 공유·추가 보관 | 비공개 `ktcloud4-SL/labbit-infra`의 `runbooks/evidence/dr/LBT-60/<RUN_ID>/` | 기존 저장소 사용으로 결정. 현재는 경로 정의만 했고 실행 자료 업로드는 하지 않음 |
| 결과 요약·링크 | [공동 패킷 §7](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/53149698), [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60) | 실행 후 owner가 고정 Git commit/파일 hash 참조를 전달. 이번 작업에서 외부 문서 수정/메시지 전송 없음 |

RUN_ID는 `run.json.fixture.run_id`의 UUID다. 현재 준비용 Run은 `0d57dd91-4fc1-41f0-9e3a-2cae840d6003`이다. 기존 준비 패키지의 `run.json`을 byte 그대로 복사했고 실제 쓰기/ACK가 들어간 `write/`는 아직 없다. Backend digest가 없는 후보여서 live writer는 시작할 수 없다. 최종 배포 기준을 연결할 때는 준비 원본을 덮어쓰지 말고 새 Run 패키지를 만든다. `run.json`의 clock/shared 경로 미인수 필드는 당시 생성 기록이므로 수정하지 않으며 경로 결정은 별도 `storage-layout.json`과 이 문서로 연결한다.

## 팀 저장소에 보관할 파일

```text
runbooks/evidence/dr/LBT-60/<RUN_ID>/
  data/
    run.json
    storage-layout.json
    write/events.jsonl
    write/result.json              # crash/실패 시 없을 수 있으며 새로 꾸며 넣지 않음
    source-snapshot.json
    osaka-snapshot.json
    comparison.json
    clock/summary.json             # 비민감 요약 + restricted 원본 참조
    lineage/reference.json         # 마스킹 identity/계보 증거 참조
  seal.json                        # data 전체 byte hash, data 밖
  copy-verification.json           # 내려받은 복사본 hash 검증 결과, data 밖
  summary.md                       # 실행/실패/UNKNOWN/미검증·검증자·고정 commit 링크
```

이 디렉터리의 README만 지금 작성했다. `<RUN_ID>` 하위 실제 자료는 실행 전후 별도로 수집·검토한다. Git의 private 속성을 확인한 것은 Root 결정 근거이며 미생성 자료의 보관 완료 증거가 아니다.

## 접근·보존

- 로컬 Root는 현재 Windows 사용자·SYSTEM·로컬 Administrators에만 FullControl을 주고 상속된 광범위 권한을 제거했다. 하위 폴더는 이 ACL을 상속한다. NTFS ACL은 디스크 암호화/분실 방지나 팀 공유를 의미하지 않는다.
- 11/04 GitHub API 직접 조회에서 repo `visibility=private`, 서빈 연결 계정 admin/push/pull, 희철 계정 `wkfkeha784-pixel`의 `permission=read`를 확인했다. 신규 권한을 부여하지 않았다. **repo 기존 회원권한을 그대로 사용하며, 폴더별로 서빈/희철 두 명만 제한하는 ACL이 아니다.** 추후 공개 전환/회원 변경 시 보관 조건을 재검토한다.
- 원본 작성·수집·내용 검토·인계는 서빈, 수신 후 다운로드/대조·Timeline 연결은 희철이다. read 권한 조회가 실제 다운로드/2인 검증을 대신하지 않는다.
- 희철이 직접 실행한 Drill 기록은 희철이 수집·검토·공유하고 서빈이 사본을 확인한다. 이는 DB 쓰기·ACK·복구 DB 대조 원본 수집을 희철에게 넘기는 의미가 아니다. 같은 시험의 공통 RUN_ID에 연결하되 수집자/종류별 원본 폴더를 구분해 덮어쓰지 않는다. 별도 Drill 기록은 DB `data/` seal에 나중에 끼워 넣지 말고 별도 목록/hash와 summary 참조로 연결한다.
- **자동 삭제하지 않는다.** 최소한 이번 G6 결과 인수와 프로젝트 최종 발표/검토가 끝날 때까지 보존하고, 이후 필요성/보존정책에 따라 Owner가 정리 여부를 판단한다. 고정 삭제일·30일 등의 팀 미합의 수치는 만들지 않는다. Git 파일/브랜치 삭제만으로 과거 commit의 사본이 제거되지 않는다는 점을 포함해 별도 정리한다.

## 원본 보존·비밀 분리

1. `data/`에는 collector가 만든 비민감 합성 원장/조회·대조 원본과 비민감 clock/lineage 요약만 둔다. `restricted/`의 내부 Endpoint·관리 명령 원문은 data에 넣지 않는다. 비밀번호·DSN·token·kubeconfig·PGPASSFILE·실제 env·Secret·Provider/Terminal 본문은 수집/commit하지 않는다. private repo라도 예외가 아니다.
2. 실제 clock/lineage 원문에 제한 정보가 있으면 restricted에 보존하고 **별도 요약 사본**만 data에 만든다. 요약은 원문으로 위장하지 않으며 원본 식별자·작성/관측 UTC·제한 사유·작성자·검증 범위와 별도 보관 참조를 남긴다. 정책상 공유 가능한 경우 원문 SHA256도 연결한다. data seal은 restricted 원문의 무결성까지 검증하지 않는다. `events.jsonl`·DB snapshot을 편집해 ACK를 보충하거나 원본으로 바꾸어 쓰지 않는다.
3. data를 고정한 다음 `seal`한다. Git에 복사할 때 data **전체를 같은 bytes로** 복제한다. 일부만 제외하거나 수정한 후 원래 seal을 재사용하지 않는다. 민감파일을 뒤늦게 발견하면 전송을 중단하고 기존 원본/실패 seal을 보존한 채 안전한 별도 공유 패키지를 새로 구분한다.
4. 수집기 원본은 요청 전 INTENT/수신 ACK마다 서울·오사카 장애와 독립적인 위치에 fsync돼야 한다. 위 PC 폴더를 원본 수집 위치로 사용하며, 서울 Pod 임시디스크만 기록하고 나중에 PC로 옮기는 경로를 같은 증거로 취급하지 않는다. 다른 실행 위치를 사용할 때도 동일한 외부 원본 영속화를 입증해야 한다. Migration/정적 seed를 서울 내부 Job에서 수행하는 것과 별개이며 PC Tailscale을 유일한 DB 접근 수단으로 정한 것은 아니다.
5. PC 원본과 Git 복사본은 자동 동기화되지 않는다. 실제 DB 접근·collector 실행 위치 연동, 실행 후 전송·복사본 검증은 남아 있다. 장애 시험 진입 전 수집 위치·원본 읽기/쓰기가 작동하는지 확인한다. PC 고장까지 견디는 실시간 이중 기록을 검증한 것은 아니다.

## 실행 후 공유 순서

1. [Ledger 실행서](../../../operations/aws-osaka-dr-ledger.md)대로 수집·snapshot·compare한다. 실패/UNKNOWN도 보존하고 성공으로 승격하지 않는다.
2. PC의 `<RUN_ID>`에서 data를 고정하고 `seal --run-dir ...\data --output ...\seal.json`을 실행한다. 코드에서 `seal.json`/검증 결과를 data 안에 쓰는 것은 거절한다.
3. 새 작업 브랜치에서 해당 Run의 안전한 data 전체와 seal·요약을 **검토한 파일만 명시적으로** 준비하고 일반 PR 절차로 반영한다. 기존 코드/TF/Secret을 함께 stage하거나 main에 직접 push하지 않는다. 현재 경로 선정 요청은 원격 push/PR/외부 자료 전송 지시가 아니므로 이번에는 전송하지 않는다.
4. 이 경로의 bytes는 루트 `.gitattributes`에서 `-text -ident -filter -working-tree-encoding`으로 보존한다. 전송 전과 수신 후 `git check-attr text ident filter working-tree-encoding -- <각 파일>` 결과가 모두 `unset`인지 확인한다. `.git/info/attributes` 등의 우선 설정이 다르면 중단한다. stage한 blob도 seal의 원본 hash와 대조한다. 반영 후 실제 저장 commit SHA를 고정해 해당 Run을 새 폴더에 받으며, 수신 환경의 변환도 확인한다. `verify-seal`을 실행하고 결과는 data 밖에 기록한다. 파일 누락/추가/hash 차이는 FAIL로 보존한다. 별도 검증자가 받은 copy-verification과 검증 범위를 summary에 연결한다. 실제 원본의 이 단계는 아직 미실행이다. 개행 변환을 끄는 의미는 [Git 공식 문서](https://git-scm.com/docs/gitattributes)를 따른다.
5. 희철에게 고정 commit의 Run 경로·seal·comparison/summary 링크와 restricted 증거의 별도 열람 범위를 전달한다. Confluence/Jira에는 요약/링크만 기록한다. 새 저장소 주소를 희철에게 정해 달라고 요청하지 않는다.

## 희철님께 전달할 초안 (미전송)

> 희철님, Ledger 원본 수집 위치는 제 PC의 `Labbit-DR-Evidence/LBT-60/<RUN_ID>`로 정리했고, 비민감 원장·DB 대조 결과와 hash 목록은 기존 비공개 `labbit-infra`의 `runbooks/evidence/dr/LBT-60/<RUN_ID>/`에 보관하겠습니다. 저장소의 희철님 읽기 권한도 확인했습니다. 실제 수집 후 자료를 검토·반영하고 고정 commit 링크를 공유드리면 해당 원본으로 Timeline과 판정표에 연결 부탁드립니다. 내부 Endpoint/관리 원문은 Git 밖 제한 폴더에 별도 보관하겠습니다. 현재는 경로·폴더 준비 단계이며 실제 DB 쓰기나 원본 업로드는 아직 하지 않았습니다.
