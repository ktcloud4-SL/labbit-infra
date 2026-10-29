# Osaka 최소 구성·비용 (현재 선택)

2026-10-29. platform1 OD + gitops1 OD + service1 Spot, 모두 t3.medium. 관측0/Web1/Backend1/Worker off. network2AZ/workers AZ-a, NAT1/ALB1/RDS db.t3.micro Single-AZ. AWS 미적용. 이전 platform2/gitops0 제안을 대체한다.

| 항목 | USD/시간 | 730시간 USD |
| --- | ---: | ---: |
| Platform 1대 On-Demand | 0.0544 | 39.712 |
| GitOps 1대 On-Demand | 0.0544 | 39.712 |
| Service 1대 Spot · AZ-a 관측 | 0.0225 | 16.425 |
| EKS 표준 지원 1개 | 0.1000 | 73.000 |
| NAT1 시간 요금 | 0.0620 | 45.260 |
| RDS Replica 시간 요금 | 0.0280 | 20.440 |
| ALB1 시간 요금 | 0.0243 | 17.739 |
| **선택 항목 부분 소계** | **0.3456** | **252.288** |

24시간 $8.2944. On-Demand2/Spot1은 같아 이전3대 안과 소계가 같다. Spot 관측 단가의 단순 연장이며 미래 가격·확보 보장이 아니다. 비용 AZ는 실제 first-subnet 배치와 일치해야 하며 mismatch는 거절한다.

전체 청구액이 아니다. 노드 루트 EBS/RDS storage·snapshot·추가 backup, 공인IPv4, ALB LCU, WAF, NAT처리/리전간·AZ간 전송, KMS/Secrets/logs, T3 Unlimited CPU credit, 임시·surge 자원, 세금/환율과 서울 비용은 제외한다. EBS CSI를 제외해도 EC2 루트 디스크 비용은 남는다.

[단가 원본](../evidence/2026-10-29-LBT-57-three-node-cost.json), [3노드 용량·재현·한계](../../aws/terraform/environments/osaka/capacity/README.md), [최신 감사](../evidence/2026-10-29-LBT-57-three-node-audit.md).

서울 source DB 마지막 조회는 backup0일이다. 사용자는 오늘 서울 철거 후 다음 생성에 backup7일 반영·확인을 선택했다. 다음 재생성 전 진희님 IaC 입력7일 반영·확인을 총정리에서 다시 안내한다. 삭제한다면 데이터/최종 snapshot 보존을 별도 확인한다. 이번 서울 backup 기본값·AWS 변경 없음.

남은 입력은 관리자 CIDR/외부망, 유지기간·예산 상한·정리 책임, 관리역할·DNS/WAF·credential 전달 경로다. 구성 선택은 G5/실제 배포 승인이 아니다.
