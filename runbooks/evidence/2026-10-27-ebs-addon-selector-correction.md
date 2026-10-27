# EBS add-on selector 중복 수정 — LBT-55

## 확인된 실패

2026-10-27 PR #29를 승인에 따라 squash merge한 뒤 main
`1e1cb6ba39d4c8e0e6f5da8f342498185098fc69`에서 전체 plan을 다시 검증했다.
EBS add-on configuration 1건 update만 있었으나 실제 update는
`UnsupportedAddonModification` / configuration invalid로 실패했다.
schema 통과와 실제 EKS add-on 렌더링/적용 성공은 같지 않다.

기존 Controller 두 Pod는 Ready 상태를 유지했고 CSI Node/기존 서비스는 변경하지 않았다.
add-on 상태는 `UPDATE_FAILED`이므로 정상 적용 완료로 표시하지 않는다.
수동 Deployment patch, add-on 삭제, 버전 변경 또는 노드 증설로 우회하지 않는다.

## 원인과 최소 수정

공식 EBS CSI **v1.67.2** controller 템플릿은 `kubernetes.io/os: linux`를 직접 선언한 뒤
사용자 `controller.nodeSelector`를 추가한다. custom 설정에 같은 키가 있으면
최종 YAML에 동일 키가 두 번 나타난다. 현재 add-on schema는 이 렌더링 충돌을 잡지 못한다.

- custom Linux selector 1개만 제거. Platform selector와 Controller replica 2 유지.
- hostname required anti-affinity 및 기존 compute-type 선호 조건 유지.
- Linux 제한은 기본 템플릿에서 유지. CSI Node/IAM/버전/resources/노드 수 변경 없음.
- 중복 key 회귀 검사 및 고정 EBS 차트 2.67.2의 실제 렌더링 검사를 추가한다.
- 원래 입력이 strict YAML 검사에서 거부되고, 수정 입력에서 Linux+Platform selector가
  한 번씩 나타나는지와 Node DaemonSet 렌더링 불변을 확인한다.

이 문서는 실패와 수정 근거다. 수정 후 실제 apply/Pod 이동/관측 수집의 성공 여부는
별도 실행 결과를 확인해야 하며 이 기록을 성공 증거로 사용하지 않는다.

참고: [공식 v1.67.2 Controller 템플릿](https://github.com/kubernetes-sigs/aws-ebs-csi-driver/blob/v1.67.2/charts/aws-ebs-csi-driver/templates/controller.yaml)
