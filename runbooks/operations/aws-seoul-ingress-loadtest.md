# 서울 클러스터 ALB / Istio 진입점 부하 및 수용량 검증 런북

## 1. 개요 및 목적
- **목적**: 서울 EKS 클러스터의 퍼블릭 인입 관문(Route53 ➔ ALB ➔ Istio Ingress Gateway ➔ Web Pod)의 최대 트래픽 수용 능력, 응답 지연시간(Latency), 무결성(Error rate) 실측
- **수행 일시**: 2026-11-10 15:18 KST
- **수행 담당자**: 이진희 (인프라)
- **대상 엔드포인트**: `https://labbit.jinnythecloud.cloud/`

## 2. 테스트 환경 및 네트워크 경로
- **네트워크 경로**: Client (k6) ➔ AWS Route53 ➔ AWS WAFv2 (Count 모드) ➔ AWS ALB ➔ EKS Ingress TargetGroup ➔ Istio Ingress Gateway (Envoy) ➔ Web / Backend Pod
- **인프라 사양**:
  - EKS v1.36 (6 Managed Nodes: service, platform, gitops, observability)
  - Istio Ingress Gateway (1 replica)
  - Web Pod (2 replicas) / Backend Pod (1 replica)
  - RDS PostgreSQL Multi-AZ

## 3. 부하 테스트 시나리오 (k6)
- **도구**: Grafana k6 (v2.3.0)
- **단계별 부하 패턴 (Staged Ramp-up, 총 2분 20초)**:
  - 1단계: 10 VU (30초, Warm-up)
  - 2단계: 30 VU (40초, Standard Load)
  - 3단계: 50 VU (50초, Peak Load)
  - 4단계: 0 VU (20초, Cool-down)
- **목표 합격 기준 (SLA Thresholds)**:
  - HTTP 요청 실패율(`http_req_failed`): 1.0% 미만 (`rate < 0.01`)
  - 95 백분위수 지연시간(`p95`): 500ms 미만 (`p(95) < 500`)

---

## 4. 실측 결과 및 증적 (Execution Results)

### 4.1. k6 종합 측정 결과
- **총 전송 요청 수**: 11,006 회
- **초당 처리량 (Throughput / RPS)**: **평균 78.59 req/sec**
- **요청 실패율**: **0.00% (0 / 11,006)** - 100% 정상 처리 (`checks: 100.00%`)
- **지연 시간(Latency) 분포**:
  - `min`: 4.28 ms
  - `avg`: 10.34 ms
  - `med`: 9.29 ms
  - `p(90)`: 12.57 ms
  - **`p(95)`: 14.77 ms** (합격 기준 500ms 대비 97% 여유)
  - `max`: 112.85 ms
- **전송 데이터량**: 수신 7.1 MB (51 kB/s) / 송신 606 kB (4.3 kB/s)

### 4.2. k6 콘솔 출력 원본 로그
```text
  █ THRESHOLDS 

    http_req_duration
    ✓ 'p(95)<500' p(95)=14.77ms

    http_req_failed
    ✓ 'rate<0.01' rate=0.00%

  █ TOTAL RESULTS 

    checks_total.......: 11006   78.585679/s
    checks_succeeded...: 100.00% 11006 out of 11006
    checks_failed......: 0.00%   0 out of 11006

    ✓ HTTP 상태코드 200

    HTTP
    http_req_duration..............: avg=10.34ms  min=4.28ms   med=9.29ms   max=112.85ms p(90)=12.57ms  p(95)=14.77ms 
    http_req_failed................: 0.00%  0 out of 11006
    http_reqs......................: 11006  78.585679/s
    vus_max........................: 50     min=50         max=50
```

### 4.3. 인프라 자원 영향도
- **EKS 노드 사용량**: 50 VU 피크 부하 상태에서도 6대 노드 전체 CPU 사용률 10% 미만으로 극도로 안정적 유지
- **파드 상태**: `istio-ingressgateway` 및 `web` 파드 재시작(Restart) 0회, OOM/Crash 현상 전무
- **트래픽 종료 후**: 부하 차단 즉시 유휴(Idle) 상태(CPU 2~4m)로 신속히 복귀 확인

---

## 5. 결론 및 조치 사항
1. **결론**: 서울 EKS 클러스터의 ALB 및 Istio 인입 경로는 50명 동시 접속 및 초당 80 RPS 수준의 피크 트래픽 환경에서도 **지연시간 15ms 미만, 에러율 0.00%**의 완벽한 안정성을 보장함을 실측 증명함.
2. **후속 조치**: 부하 테스트 종료 후 WAF Rate Limit 규칙을 정상 차단(`block`) 모드로 즉시 원복 완료.