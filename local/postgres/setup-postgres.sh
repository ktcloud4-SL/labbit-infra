#!/bin/bash
# 작성: Platform / Infra
# 목적: Local K8s 파드들이 VM7 PostgreSQL(172.16.8.51)에 접근할 수 있도록 원격 접속을 허용

echo ">>> 1. PostgreSQL 원격 접속 허용 설정..."
# localhost 제한을 풀고 전체 개방
sudo sed -i "s/#listen_addresses = 'localhost'/listen_addresses = '*'/g" /etc/postgresql/16/main/postgresql.conf

# Cilium 기본 IPv4 masquerading에서는 Pod→외부 VM 트래픽의 source가 Node IP로 SNAT된다.
# Local Node/VM 네트워크 SSOT인 172.16.8.0/24를 PostgreSQL 접근 대역으로 허용한다.
HBA_RULE="host    all             all             172.16.8.0/24          scram-sha-256"
sudo grep -Fqx "$HBA_RULE" /etc/postgresql/16/main/pg_hba.conf || echo "$HBA_RULE" | sudo tee -a /etc/postgresql/16/main/pg_hba.conf

echo ">>> 2. DB 재시작..."
sudo systemctl restart postgresql

echo ">>> ✅ PostgreSQL 원격 접속 설정 완료. K8s Pod에서 실제 연결 테스트를 수행하세요."
