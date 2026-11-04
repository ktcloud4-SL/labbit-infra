# LBT-57/60 · 보관 경로 후속 검토 findings

2026-11-04. Base `2b494893bb13fe75f10442868e039739e15648bb`, HEAD `233ee3ed3041782e370b0df67cd4780d642eb7e3`. 이전 Ledger 감사 이후의 **문서/로컬 경로/Git byte 보존 설정**이며 제품 코드/SQL/TF/제품 테스트를 바꾸지 않는다. 사용자 최신 지시는 서빈이 Evidence 경로를 정리하고 희철에게 공유하는 것이다.

| ID·심각도 | 수정 전 파일/라인·근거·재현 | 영향·수정 방향·검증 |
|---|---|---|
| S-01/P2 | 변경 전 `runbooks/operations/aws-osaka-dr-ledger.md:8,18,110`, source SHA256 `6bc6885f97324904e35c217fb543e6bfd73e259705e9f6731940f813cedc9bf9`. 서빈이 정할 보관 경로가 여전히 후보이며 희철에게 Root/권한/보존기간을 요청하는 초안 | 최신 사용자 역할 분담과 불일치. 수정 전 commentary에서 보고한 후 서빈이 구체 경로를 선정하고 초안/운영서를 수정. 실제 로컬 폴더/ACL·준비 자료·private repo/희철 read 권한 확인, 원본 미수집·업로드/다운로드 미실행 구분. 문서 변경이므로 새 unit/PG 시험 대신 링크/경로·원본 hash·ACL 직접 검증 |

## 제한과 안전 범위 (confirmed 결함과 구분)

S-02/P2 — 중간 revision의 새 보관 README:57 / Ledger 운영서:82에서 고정 commit 다운로드만 안내하면 현재 `core.autocrlf=true`인 Windows Git checkout이 LF 원본을 CRLF로 변환할 수 있었다. 독립 reviewer가 실제 임시 로컬 Git add/checkout으로 재현했다. 입력 SHA256 `cb8daed7b30399a1c3c8b83b3b7bee4b774a30fc389afc1d375e4c23a3cc4ae8`, 수신 SHA256 `ca2cef5d003b5c2e8cc2ec6519af9db00ee07533cd72ba925164cf9fdbbb5882`로 달라져 seal 검증을 실패시킨다. 해당 중간 문서 revision hash는 별도 채집하지 않았으며 현재 hash로 소급하지 않는다. 수정 전에 사용자 commentary로 재현·수정 방향을 보고했다. Evidence 경로만 attributes 변환을 끄고 effective attributes/저장 blob/수신 사본 hash를 확인하도록 보완한다. 회귀 검증은 실제 로컬 Git 저장·checkout에서 LF/CRLF/UTF-8/ident 및 준비 파일 bytes 보존, 일반 경로의 기존 변환 유지다. 네트워크/실DB를 사용하지 않는다.

- AWS STS와 S3 bucket 목록 읽기 요청은 `Your session has expired`로 실패했다. 비밀값은 읽거나 출력하지 않았고, bucket 실재·region·S3 ACL을 확인한 것으로 쓰지 않는다. 선택한 방안은 AWS bucket을 사용하지 않아 이 세션 만료가 보관 경로 선정의 blocker가 아니다. 실제 AWS 배포 전에는 인증을 갱신해야 한다.
- 기존 Confluence/Jira 검색에서는 실사용 원본 Root가 확인되지 않았다. local OneDrive의 존재만으로 팀 공유/동기화를 가정하지 않았다. 신규 유료 bucket/서비스나 별도 Git 저장소를 만들지 않았다.
- 기존 private repo는 repo 회원권한 범위다. 폴더별 2인 ACL/디스크 암호화/실제 2인 검증·GitHub 자료 업로드를 입증하지 않는다.
- 현재 PC 준비 폴더는 run.json과 storage-layout.json만 있다. 실제 write/events.jsonl·snapshot·comparison·seal과 원격 Run 폴더는 아직 없다. 디렉터리 생성이나 선택된 경로를 실측 Evidence로 취급하지 않는다.
- 이전 감사/결과는 역사 기록으로 보존한다. 이전 Ledger unit69/실PG8 범위가 바뀌지 않았음을 hash로 승계하며 이번 문서만의 로컬 확인을 DB 재검증으로 과장하지 않는다.
