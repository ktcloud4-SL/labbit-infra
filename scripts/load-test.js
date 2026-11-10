import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
  // 3단계 점진적 부하 (총 2분 30초)
  stages: [
    { duration: '30s', target: 10 }, // 1단계: 10명 동시접속 (Warm-up)
    { duration: '40s', target: 30 }, // 2단계: 30명 동시접속 (Standard Load)
    { duration: '50s', target: 50 }, // 3단계: 50명 동시접속 (Peak Load)
    { duration: '20s', target: 0 },  // 4단계: 정상 복구 (Cool-down)
  ],
  thresholds: {
    http_req_failed: ['rate<0.01'],   // 에러율 1% 미만 유지 조건
    http_req_duration: ['p(95)<500'], // 95%의 요청이 500ms(0.5초) 이내 응답
  },
};

export default function () {
  // ALB -> Istio Ingress Gateway -> Web/Backend 인입 경로 테스트
  const res = http.get('https://labbit.jinnythecloud.cloud/');
  
  check(res, {
    'HTTP 상태코드 200': (r) => r.status === 200,
  });

  sleep(0.3); // 0.3초 대기 후 다음 요청 (사람의 빠른 클릭 패턴 시뮬레이션)
}