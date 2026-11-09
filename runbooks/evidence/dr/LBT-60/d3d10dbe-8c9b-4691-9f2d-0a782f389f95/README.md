# LBT-60 G6 DB Evidence — 2026-11-06

RUN_ID: `d3d10dbe-8c9b-4691-9f2d-0a782f389f95`. 수집 담당 서빈.

- [Collector 원본](data/write/events.jsonl), [종료 결과](data/write/result.json), [실행 정의](data/run.json): 합성 쓰기 COMMIT ACK 10건, UNKNOWN 0건.
- [서울 대조 원본](data/source-comparison.json), [오사카 승격 및 재시작 후 대조 원본](data/osaka-post-restart-ledger-comparison.json): 연속 복구 sequence 10, ACK 누락 및 불일치 0건.
- [서울 복귀 직전 양쪽 DB 대조 원본](data/seoul-osaka-full-table-comparison.json): 비교 범위 내 24개 테이블, 71행, 불일치 0건. 테이블별 건수와 일치 판정을 담는다.
- [Source DB 시계 관측](data/source-db-clock.json): DB 응답 관측 구간과 오차 범위 참고용. 공식 RTO·시간형 RPO 판정은 별도로 남긴다.

공유 파일 7개는 수집 파일과 바이트가 같다. [SHA-256 목록](SHA256SUMS)은 공유 파일만 대상으로 새로 만들었다. 원본 보관 위치에는 앱 행의 식별자와 내부 관리 정보가 담긴 DB 스냅샷·관리 증거도 별도로 보존한다. 공유 목록은 그 제한 파일의 봉인을 포함하지 않는다.

[팀 Timeline](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/57311259) · [LBT-60](https://samsunglions.atlassian.net/browse/LBT-60)
