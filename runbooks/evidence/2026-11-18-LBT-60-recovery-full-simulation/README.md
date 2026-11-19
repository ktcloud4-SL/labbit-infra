# 3단계 전체 복구 모형 — 오프라인 검증

2026-11-18 KST. 사용자 요청에 따라 기존 3단계 브랜치에서 Worker 포함 Failover → Failback →
오사카 재보호의 22개 단계를 모의 연결했다. 실제 AWS 조회·변경·업로드·삭제와 Slack 전송은 수행하지 않았다.

- [모의 실행기 Runbook](../../operations/aws-dr-recovery-simulation.md)
- [전체 시험 Plan](../../inputs/dr-recovery-full-simulation.plan.json)
- [전체 diff·SSOT·실패·보안·수명주기 audit](audit.md)
- [파일·테스트 소스·원본 로그 해시 manifest](validation.json)
- [최종 복구 테스트](tests-final.log), [중복 제외한 기존 회귀](runtime-regression.log)
- [공통 판정 테스트](contract-tests.log), [예제 4쌍](examples.log)
- [전체 복구 리허설 9개](full-rehearsal.json), [기존 리허설 7개](legacy-rehearsal.json)
- [수정 전 소스](initial-source-exact.json), [초기 실패](initial-tests.redacted.log),
  [초기 UNKNOWN 취소 문제 재현](initial-unknown-cancel.json)

테스트는 **합성 입력·로컬 SQLite**의 승인/재점검/단계 순서·실패 차단을 확인한다.
승인자는 인증된 사용자가 아닌 SIM_OPERATOR label이며 고정 합성 시각은 RTO/RPO 실측이 아니다.
모든 보고서에서 `execution_gate=HOLD`, `recovery_authorized=false`, `cloud_verified=false`,
기존 네 가지 NOT_VERIFIED를 유지한다. 기존 실환경 ReplicaLag FAIL은 재판정하지 않는다.
Worker pause/claim/dispatch·API admission·epoch·Connector/provider 제어의 실제 구현과 B안 최종 승인은 별도다.

검토 시작 HEAD는 `d6cbb620e385f65dddf811c4d47f4e9e2f6018ca`(기존 Draft PR #57),
PR base는 `eab14c79b7b8fbc63f3c19831eafde4e78c61dc4`다. 신규 실행 소스는 미커밋 작업본의
정확한 SHA256으로 연결한다. 이 패킷은 원격 push·새 CI·실제 복구 실행의 근거가 아니다.
