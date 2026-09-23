#!/bin/bash
# 작성자: 이진희
# 목적: K8s 파드들이 독립 DB에 접근할 수 있도록 방화벽(listen) 오픈 (51번 DB 노드 전용)

echo ">>> 1. PostgreSQL 원격 접속(방화벽) 허용 설정..."
# localhost 제한을 풀고 전체 개방
sudo sed -i "s/#listen_addresses = 'localhost'/listen_addresses = '*'/g" /etc/postgresql/16/main/postgresql.conf

# K8s IP 대역(192.168.240.x) 허용 규칙 추가
echo "host    all             all             192.168.240.0/24        scram-sha-256" | sudo tee -a /etc/postgresql/16/main/pg_hba.conf

echo ">>> 2. DB 재시작..."
sudo systemctl restart postgresql

echo ">>> ✅ DB 방화벽 개방 완료! 이제 파드에서 접속 가능합니다."
