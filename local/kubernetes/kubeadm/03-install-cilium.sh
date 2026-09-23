#!/bin/bash
# 작성자: 이진희
# 목적: Cilium 네트워크 CNI 설치 (10번 노드 전용)

echo ">>> 1. Cilium CLI 다운로드..."
CILIUM_CLI_VERSION=$(curl -s https://raw.githubusercontent.com/cilium/cilium-cli/main/stable.txt)
curl -L --fail --remote-name-all https://github.com/cilium/cilium-cli/releases/download/${CILIUM_CLI_VERSION}/cilium-linux-amd64.tar.gz
sudo tar xzvfC cilium-linux-amd64.tar.gz /usr/local/bin

echo ">>> 2. Cilium 설치 시작..."
cilium install --version 1.20.2 --set kubeProxyReplacement=false --set cni.exclusive=false

echo ">>> ✅ Cilium 설치 완료! (kubectl get nodes 로 Ready 상태를 확인하세요)"
