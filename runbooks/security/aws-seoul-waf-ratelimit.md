# AWS WAF Rate-based Rule 운영 및 검증 런북 (LBT-187)

## 1. 개요 및 정책
- **목적**: 특정 IP 발 비정상 대량 요청(DoS/무차별 대입) 차단 및 정상 트래픽 보호
- **임계값**: 동일 IP 기준 5분(300초) 내 1,000회 초과 시 발동
- **적용 범위(Scope-down)**: `/api/*` 경로 한정 (웹 프론트엔드 정적 파일 및 WebSocket 오탐 방지)
- **현재 액션**: `Count` 모드 (실제 차단 없이 CloudWatch 집계)

## 2. 실환경 검증 절차 (서버 기동 시)
1. **정상 트래픽 관측 (오탐 0 확인)**:
   - 웹 브라우저 로그인, 클래스 조회, 웹 터미널 실습 중 CloudWatch `LabbitRateBasedRuleMetric` 카운트가 0인지 확인.
2. **모의 부하 테스트 (임계치 도달 확인)**:
   - 시험 단말에서 아래 명령어로 5분 내 1,200회 API 호출:
     ```bash
     for i in {1..1200}; do curl -s -o /dev/null https://labbit.jinnythecloud.cloud/api/v1/classes; done
     ```
   - AWS WAF 콘솔 ➡️ Web ACL ➡️ **Sampled Requests**에서 해당 시험 IP가 `Count` 처리되었는지 확인.
   - CloudWatch Alarm `labbit-seoul-waf-rate-limit-detected` 경보 상태 전이 확인.