#!/bin/bash
# 작성자: 이진희
# 목적: Control Plane(마스터 노드) 초기화 스크립트 (10번 노드 전용)

echo ">>> 1. Control Plane 클러스터 초기화 시작..."
sudo kubeadm init --apiserver-advertise-address=192.168.240.10 --pod-network-cidr=10.244.0.0/16

echo ">>> 2. Kubeconfig 권한 설정..."
mkdir -p $HOME/.kube
sudo cp -i /etc/kubernetes/admin.conf $HOME/.kube/config
sudo chown $(id -u):$(id -g) $HOME/.kube/config

echo ">>> ✅ CP 초기화 완료! (화면 아래의 'kubeadm join' 문장을 반드시 메모장에 복사하세요)"
