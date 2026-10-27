# Seoul EBS CSI Controller 배치 — LBT-55

## 목적과 범위

공용 스토리지 제어 역할인 `ebs-csi-controller`만 Platform 노드에 고정한다.
현재 add-on 기본값의 Linux selector에는 역할 제한이 없어 클러스터 재생성 시
Observability 등에 배치될 수 있다. 이는 관측 스택 배치와 별개의 scheduling 계약이다.

- Seoul `02-cluster/main.tf`가 `addon-values/ebs-csi-controller.json`을 EKS 모듈에 전달.
- 파일 끝 개행은 `trimspace`로 제거해 EKS가 반환하는 문자열과 맞춘다. JSON 의미가 같은데도
  매번 `configuration_values` update가 남는 것을 방지하며 `ignore_changes`로 숨기지 않는다.
- EKS managed add-on의 `configuration_values` 사용. Deployment 수동 patch/Helm 중복 설치 없음.
- Controller replica 2 유지. Platform selector + hostname required anti-affinity 적용.
- Linux selector는 add-on 기본 템플릿이 제공하므로 custom `nodeSelector`에
  `kubernetes.io/os`를 중복 선언하지 않는다. JSON schema 검사만으로 이를 잡지 못할 수 있다.
- 기존 compute-type 선호 조건 유지. IAM/Pod Identity·버전·resources·PDB·노드 수/사양 변경 없음.
- `node`/`additionalDaemonSets` 미설정: CSI Node DaemonSet은 기존 노드들에서 유지.
- 공통 모듈 입력 기본값은 `null`. 이를 지정하지 않는 Osaka에는 해당 배치 변경 없음.

설정은 Controller 최상위 키만 허용하도록 변수 validation을 둔다. 직접 Pod 삭제로 이동시키지 않는다.
Controller의 Kubernetes 리더 선출/롤링 동작을 사용하며 무중단을 보장하는 설정은 아니다.

## 배포 전 검증

1. 승인된 Seoul profile/context로 계정·클러스터·state backend 확인.
2. 현재 add-on 버전과 `configurationValues`, Controller Deployment·PDB, CSI Node DaemonSet 확인.
   현재 custom 설정이 생겼다면 이를 검토/보존하기 전 덮어쓰지 않는다.
3. `describe-addon-configuration`으로 **현재 add-on 버전**의 JSON schema 조회 후 입력 검증.
   문서 작성 시 확인한 버전은 `v1.67.2-eksbuild.1`이며 최신 버전으로 자동 변경하지 않는다.
4. Platform 노드 최소 2대 Ready, Linux/role 라벨, 노드별 Pod 슬롯 및 CPU/Memory 확인.
   현재 Controller Pod는 232Mi/60m 요청. 재검증 없이 고정값으로 간주하지 않는다.
   이전 Pod와 신규 Pod가 겹치는 rollout 및 전 노드 node-exporter 추가분도 합산한다.
5. 전체 Terraform plan에서 **EBS add-on configuration만 in-place update**인지 확인.
   EKS/노드그룹/IAM/KMS/다른 add-on/Helm release 변경·삭제·교체가 섞이면 중단.
6. 공용 EKS 변경은 관련 담당자 리뷰 후 main 반영 및 정상 state lock을 유지한 적용 경로 사용.
   force/target/ignore_changes 또는 수동 patch로 차이를 숨기지 않는다.

현재 Platform 수용량은 타이트하다. 배치 성공을 시스템 Pod 추가/교체 여유나 HA 검증으로 해석하지 않는다.
Hard anti-affinity는 두 Controller가 한 노드에 몰리지 않게 하지만, Platform이 한 대만 남으면
두 번째 Controller는 Pending일 수 있다. 가용 replica 1개와 전체 복구 여유는 별도 확인한다.

## 사후 확인

- add-on `ACTIVE`, health issue 없음.
- Deployment Ready/Updated/Available 2/2, 서로 다른 Platform 노드에서 실행.
- CSI Node DaemonSet의 selector/template가 적용 전과 같고 기존 6개 노드에서 Ready.
- 기존 IAM/Pod Identity association 유지. 토큰/Secret 내용은 출력하지 않는다.
- Istio/App/Argo와 기존 PVC/VolumeAttachment 상태 확인. 새 PVC/임시 EBS는 별도 승인 전 만들지 않는다.
- 전체 Terraform 재plan 변경 없음 확인. 실조회 없이 완료로 표시하지 않는다.
- 이후 관측 전체 차트의 requests/slot 재산정. Collector sidecar, Operator 추가 컨테이너,
  설치 Job 및 배포 surge, 실제 부하를 선언 requests의 단순 합계로 대체하지 않는다.

## 오프라인 검사

저장소 root에서 `tests/requirements-scheduling.txt`를 설치한 별도 venv 사용:

```bash
python -m unittest discover -s tests -p 'test_ebs_controller_placement.py' -v
```

입력 범위/replica/selector/anti-affinity/Seoul 연결/Osaka 미변경을 검사하며 AWS에 연결하지 않는다.
`LABBIT_EBS_CHART_DIR`를 공식 EBS CSI chart 2.67.2 디렉터리로 지정하면 실제 Helm 렌더링에서
중복 key 거부/수정 후 selector/CSI Node DaemonSet 불변도 검사한다. 미지정 시 해당 검사만 SKIP이다.
실제 add-on schema 확인, Terraform plan 및 배치 확인은 별도 런타임 증거다.

## 복구

Controller 설정을 적용 전의 승인된 값으로 Terraform에서 복구한다.
EKS에서 custom configuration 초기화가 필요하면 명시적인 빈 JSON `{}`를 통한 초기화와
provider의 null 미전송 동작을 구분하고 별도 plan을 검토한다.
add-on/DaemonSet 삭제·재설치, PV/PVC 삭제, 강제 Pod 삭제는 복구 절차가 아니다.

참고:
- [EBS CSI 설계](https://github.com/kubernetes-sigs/aws-ebs-csi-driver/blob/master/docs/design.md)
- [EKS add-on configuration API](https://docs.aws.amazon.com/eks/latest/APIReference/API_DescribeAddonConfiguration.html)
- [EKS add-on update](https://docs.aws.amazon.com/eks/latest/userguide/updating-an-add-on.html)
