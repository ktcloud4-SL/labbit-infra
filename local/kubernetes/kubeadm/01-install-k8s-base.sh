#!/bin/bash
# 작성자: 이진희
# 목적: K8s 구동을 위한 기본 패키지 및 containerd 설치 (모든 노드에서 실행)

echo ">>> 1. Swap 메모리 비활성화..."
sudo swapoff -a
sudo sed -i '/ swap / s/^\(.*\)$/#\1/g' /etc/fstab

echo ">>> 2. Containerd 런타임 설치..."
sudo apt-get update && sudo apt-get install -y containerd

echo ">>> 3. Kubeadm 1.36 패키지 설치..."
sudo apt-get install -y apt-transport-https ca-certificates curl
curl -fsSL https://pkgs.k8s.io/core:/stable:/v1.36/deb/Release.key | sudo gpg --dearmor -o /etc/apt/keyrings/kubernetes-apt-keyring.gpg
echo 'deb [signed-by=/etc/apt/keyrings/kubernetes-apt-keyring.gpg] https://pkgs.k8s.io/core:/stable:/v1.36/deb/ /' | sudo tee /etc/apt/sources.list.d/kubernetes.list
sudo apt-get update
sudo apt-get install -y kubelet kubeadm kubectl
sudo apt-mark hold kubelet kubeadm kubectl

echo ">>> ✅ K8s 기본 패키지 설치 완료!"
