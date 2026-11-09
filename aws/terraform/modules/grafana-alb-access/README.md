# Grafana ALB source-IP access contract

Grafana host에만 기존 Istio ingress target을 연결하는 ALBC action/condition을 생성한다. 빈 목록은 rule 미생성, 최대3개 distinct IPv4 /32만 허용한다. 광범위 CIDR·IPv6·중복은 검증 실패한다. 실제 승인된 공인IP의 확인은 초기 설정에서 별도 수행한다.

02-cluster의 기존 Ingress 단일 Owner 유지. 앱/Preview host·WAF·ACM·서브넷·LB 설정은 유지하며 새 LB/SG-wide 허용을 만들지 않는다. 값은 보존 SSM `/labbit/seoul/grafana-access-cidrs`에서 읽고 Git에는 실제 IP를 넣지 않는다. 해당 Parameter는00-observability-secrets root를 먼저 준비해야 한다.

`terraform init -backend=false && terraform test`는 AWS 호출 없이 빈 목록·협소 조건·오류 입력의 계약을 검증한다. 실제 ALB listener 조건과 비허용 네트워크 차단 시험은 별도 검증이다.
