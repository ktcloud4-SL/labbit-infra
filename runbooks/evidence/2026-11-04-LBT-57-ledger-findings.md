# LBT-57 · ACK Ledger 수정 전 findings / 처리

2026-11-04. Base `2b494893bb13fe75f10442868e039739e15648bb`, HEAD `233ee3ed3041782e370b0df67cd4780d642eb7e3`. 신규 untracked 파일은 commit으로 식별할 수 없으므로 아래 버전/원본 hash 한계와 최종 source manifest를 함께 사용한다. 각 confirmed finding은 사용자 commentary로 먼저 알린 뒤 수정했다. 실제 AWS/RDS 쓰기·배포는 하지 않았다.

| ID·심각도 | 수정 전 위치·재현 / 근거 | 영향·필요 회귀·처리 |
|---|---|---|
| L-00/P2 · 준비 누락/consumer 연결 | 기존 `aws-osaka-synthetic-data.md:50`은 정적 생성기만 제공하며 ACK 원장을 구현하지 않음. `generate_osaka_synthetic.py:104`의 strict comparison은 marker 쓰기 후 classes 전체가 baseline과 달라 거절함 | 사용자 요청의 수집기 준비가 일정에서 빠져 있었음. 새 수집/대조 도구와 실행서를 추가하고 static verifier는 그대로 유지. marker-aware snapshot/compare 및 marker cleanup→static verify/cleanup 실제PG 회귀 PASS |
| L-01/P2 · 독립 재현 | 중간 `osaka_dr_ledger.py read_events():169–171`. receipt UTC/monotonic 필드가 없는 ACK를 정상 hash chain으로 기록하고 matching snapshot을 대조하면 MATCH. §7의 실제 ACK UTC 근거 누락 | 필수 receipt·UTC offset0·INTENT≤receipt≤ACK 순서·monotonic·event ID·START/END/ACK count를 검사. 필드 누락/시각 불일치/중복 START 회귀 PASS. 원래 red 입력을 새 parser가 거절함을 독립 재실행. **초기 red 실행 source hash는 미채집**이므로 새 파일 hash로 소급하지 않음 |
| L-02/P2 · 독립 코드 분석 | 중간 `write():299–314`; count×interval만3600초로 제한하면서 각 query timeout45초를 별도 반복 | 느린 성공 query가 계속되면 전체 시험창을 초과할 수 있음. `max_duration_seconds`1..3600의 monotonic deadline을 실제 query/sleep에 적용. fakeclock으로 첫 ACK 후 시간 상한 초과 시 다음 INTENT/요청 없이 INCOMPLETE 종료 회귀 PASS. 실제1시간 대기는 미실행 |
| L-03/P2 · 독립 CLI red | source SHA `e2977cf675fdd94cda9f5b2492739d0096efb73ac000fda7cc4cb00eaadf58fa`, `main()` verify-seal 분기(당시645행). `--output <run-dir>/verified.json`은 exit0로 결과를 쓴 뒤 원래 seal과 다른 파일 집합을 만듦 | 검증 결과가 원본을 바꿈. `save_verification():604`에서 수집 경로 밖 출력만 허용하고 내부 지정은 파일 생성 없이 거절. 새 회귀 및 원래 CLI red 입력 독립 재검증으로 닫음 |
| L-04/P2 · 독립 Windows 재현 | 같은 PG-tested source의 `inventory():544`는 is_symlink만 검사하고 `sorted(rglob())`를 먼저 순회. Junction으로 외부 synthetic sentinel을 연결하면 외부 파일도 inventory에 포함됨 | 수집 범위 이탈/순환 위험. `os.walk(topdown,followlinks=False)`에서 lstat reparse/symlink를 하위 순회 전에 거절하고 읽기 오류도 실패로 처리. 실제 Windows Junction 회귀에서 거절·외부 sentinel 보존 PASS. 최종 snapshot/DB 쓰기 경로는 이 변경의 영향 없음 |

## 원본·초기 실행 보존

- L01 입력과 green 결과: `C:/Users/user/AppData/Local/Temp/lbt57-review-ack-parser-7k605mes/`의 run/run.json·run/write/events.jsonl·snapshot.json·current-parser-regression.json. 원본 events SHA256 `864b961ab80d9c1ab167c117ee8f3142bbed08068ac9a0fc27a85d82c6f4d0a6`. 원본은 재작성하지 않았다. 당시 초기 source hash가 없다는 한계를 기록한다.
- L03 CLI red: `C:/Users/user/AppData/Local/Temp/lbt57-review-seal-output-_369ehkr/reviewer_reproduction.json`, run/, seal.json. Fake ACK 기반 offline 재현이며 실제 DB 결과가 아니다. 당시 source hash와 exit0/원본 불일치가 기록돼 있다.
- 첫 구현자 PG8 `.local/synthetic/verification-9ece7d02c1244286801e8499845fc118`은 동작 시험은 통과했으나 시험 중 source 변경·종료 시 hash 채집 경쟁이 있었다. **최종 실행 source 식별 증거에서 제외**하고 코드 고정 후 재실행했다. 기록을 숨기거나 이전 결과를 새 hash로 치환하지 않는다.
- 실제 PG 재실행 source는 `e2977cf...`, 구현자 `verification-0477bff1c05742259ded509e85526fda`, 독립 `verification-827a3e1f444f4a02afe9b044d7682c59`, 각각8 PASS·0skip·stop0/status3. 시작/종료 source hash 일치 확인.
- 이후 L03/L04 수정은 stat import·inventory/seal/verify 출력 경계만 바꾸었다. PG 실행 원본 소스는 `outputs/ledger-20261104/osaka_dr_ledger.pg-tested.py`에 보존했다. 최종 DB/ACK/SQL 함수가 해당 소스와 같음을 AST/독립 리뷰로 확인하고 실제PG 검증을 영향 범위 내에서 승계한다. 최종 hash로 실제PG를 다시 실행했다고 표시하지 않는다.
- 최종 자동검증·독립 리뷰·파일별 hash와 정확한 검증 범위는 [audit](2026-11-04-LBT-57-ledger-audit.md)·[results](2026-11-04-LBT-57-ledger-results.json)에 연결한다. 실패/불완전 run도 원본 hash로 보관하되 RPO/실행 성공으로 승격하지 않는다.
