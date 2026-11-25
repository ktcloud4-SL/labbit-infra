# Stage 2 최종 인수 기록 — 합의된 제한 시험·Evidence·운영 관리 범위

2026-11-19. [PR #56](https://github.com/ktcloud4-SL/labbit-infra/pull/56)의 기존 실행·Evidence와 독립 QA 판정을 연결한다. **합의된 2단계의 제한 시험·Evidence QA는 범위 한정 인수됐으며, 전체 운영·실제 DR 복구 성공과 구분한다.** `completeStage2bAccepted=false`, 기존 ReplicaLag 정책 FAIL, 필수 네 항목 NOT_VERIFIED, `execution_gate=HOLD`, `recovery_authorized=false`, `cloud_verified=false`는 그대로다.

| 구분 | 최종 QA 근거 | 인수 범위 | 계속 남는 범위 |
| --- | --- | --- | --- |
| 2A | [11234](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11234) · 11/18 | Slack 수신, 제출 Evidence·보존 8개/삭제 4개 정합성, 보존·비용·정리 관리 기준 PASS_SCOPED | Secret 재사용·보존 검토, 실제 비용 귀속, 실제 폐기·Webhook 해제 별도 판단 |
| 2B | [11237](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11237) Reader 2/2 및 [11241](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11241) · 11/19 | 기존 저장소·지정 원본 Reader 2건·수동 보존·담당·수집 계보·예산 관리의 문서화된 한정 운영 인수 ACCEPTED_SCOPED | 전체 IAM 실효·CloudWatch 완전성·전체 운영 인수로 승격하지 않음 |
| 2C | [11235](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11235) 및 [11236](https://samsunglions.atlassian.net/browse/LBT-60?focusedCommentId=11236) · 11/18 | 3-Phase 제출 Evidence 정합성, FAIL/HOLD 보존, 복제 진단과 내부 HTTP 3건 200의 한정 QA | 101/221/41초의 Lag 정책 FAIL 유지. 외부·업무 기능, Worker, Single Writer, 실제 Failover/Failback·공식 RTO/RPO 미인수 |

[현재 판정 JSON](acceptance-status.json)은 보고용 기록이며 실행기 계약이나 진행 조건을 변경하지 않는다. [출처](sources.json), [Jira 11241 정규화 스냅샷](sources/jira-11241.json), [audit](audit.md), [검증 결과](validation.json), [바이트 목록](manifest.json)을 함께 확인한다. 새 AWS 조회·변경·S3 업로드·삭제·Terraform 실행·Slack 전송은 수행하지 않았다.

## 2B 최종 결정과 추적성 한계

11241은 광근 PM의 해당 범위 판단 위임에 대한 **서빈 Owner의 확인을 업무상 근거로 수용**했다. 서빈이 과거 승인 원문·정확한 UTC 작업창 공백을 인지한 상태에서 기존 지정 원본 2건의 Reader 결과만 **사후·범위 한정 예외 수용**했고, 이 승인 판단은 완료된 것으로 QA 인수됐다. **PM 메시지 원문·permalink를 다시 요청하거나 새 AWS 조회로 승인 공백을 메우는 조건을 추가하지 않는다.**

기존 Reader S3 RequestId 2건은 NOT_RETAINED, 당시 승인 원문 링크와 정확한 UTC 작업창은 미확보로 계속 기록한다. 실행 시각을 승인 작업창으로 바꾸거나 과거 Writer RequestId를 Reader RequestId로 대체하지 않는다. 예외 수용은 과거 원문이 발견됐다는 뜻이 아니다.

## 보존·비용·담당

| 항목 | 합의된 관리 기준 |
| --- | --- |
| Archive 원본 | 최소 `2026-12-13T07:45:20Z`까지 보존 |
| Synthetic 원본 | 최소 `2026-12-13T08:02:44.869184Z`까지 보존 |
| 수동 보존 | QA 미완료 시 계속 보관, 7일 단위 재검토. 기한 도래는 자동 삭제·최종 처분 승인이 아님 |
| 2A 후속 | Secret 재사용 검토 11/20 18:00 KST, 임시 보존 검토 11/27 18:00 KST, S3 보존 검토 12/18 18:00 KST. CloudWatch 이벤트 30일 유지 |
| 담당 | 서빈: 실행·보관·비용 관리 / 희철: 독립 QA. 인프라 영향·폐기는 기존 협의와 별도 승인 절차 유지 |
| 비용 | **앞으로 동일한 30일 기간** 합산 USD5 관리 목표 = **2A 잔여 8개 USD1 + 2B 전용 자원 USD4**. 이번 신규 Owner 결정이며 11/13 Plan의 소급 배분·실비용·확정 청구액·AWS 하드캡이 아님 |
| 비용 한계 | 실제 비용 귀속 NOT_VERIFIED. 원문에 정확한 UTC 기간 시작·종료가 없어 임의 생성하지 않음. 초과 예상 시 PM/Owner 재협의, 자동 삭제 없음 |

기존 [11/13 보관 Plan](../../inputs/dr-stage2b-storage.plan.json)의 USD5 설계 목표와 [11/18 운영 인계](../2026-11-18-LBT-60-stage2b-operations-handoff/README.md)의 당시 미확정 기록을 수정하지 않는다. 신규 USD1+4 배분과 최종 수락은 이 문서 및 11241로 연결한다.

## Evidence를 해석하는 범위

- 기존 S3 설정 readback 6개, 신규 자원 16개의 계획·배포 receipt, Trust 3개, 제한된 거부 관측 3개, 수집 3 stream/10 page/15 event/4 Invocation, Writer/Reader의 지정 VersionId·SHA 계보에 한정한다. 이번 문서화로 새 실측을 추가하지 않는다.
- IAM inline 5개는 saved Plan 추출이다. 실제 GetRolePolicy와 전체 effective permissions 검증으로 부르지 않는다. Collector의 페이지 종료는 지연 유입 등을 포함한 CloudWatch 전량 수집 증거가 아니다. `prevent_destroy`는 WORM이나 관리자 삭제 방지를 보장하지 않는다.
- 내부 HTTP 200 3건과 기존 proxy timeout 3건의 NOT_VERIFIED를 함께 보존한다. 저쓰기 시간형 ReplicaLag 해석과 LSN 차이 0은 진단용이며 정책 FAIL 해제·과거 원인 확정·RPO 0·Single Writer 입증에 사용하지 않는다.
- REQUIRED_SETTINGS / RUNTIME_PROVENANCE / SERVICE_FUNCTIONS / SINGLE_WRITER는 계속 NOT_VERIFIED다. 이 최종 인수는 DB 승격·DNS 변경·Worker 실행·실제 복구·Failback, PR Ready 전환·merge, 자원 폐기를 승인하지 않는다.

## 기존 기록과 재현

11/18 봉인 패킷은 당시의 PENDING·미검증 상태까지 불변으로 보존한다. Confluence 인수표에서 조회한 11/18 스냅샷과 현재 인수 상태가 다르면 **11/19 Jira 11241의 최신 증분**과 이 추가 기록을 함께 읽는다. 이번 작업에서 Jira·Confluence·팀 메시지를 수정·전송하지 않았다.

다음 명령은 Python 표준 라이브러리로 로컬 파일·출처·기존 봉인 바이트·Git 증분 경계만 검사한다. AWS SDK·자격 증명·네트워크는 사용하지 않는다. 증분 기준은 23df69b이며 이후 PR에 다른 실행 코드가 추가되면 이 기록의 검증 범위를 자동 승계하지 않는다.

```powershell
python runbooks/evidence/2026-11-19-LBT-60-stage2-scoped-acceptance/verify.py
```
