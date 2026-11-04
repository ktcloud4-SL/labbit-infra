# LBT-57 로컬 준비 도구

`deployment.example.json`은 **실제 조회에 기반한 미승인 제안**이다. 테스트 fixture나 배포 승인서가 아니다. 실제 운영 값은 Git 밖 `.local/osaka/`에 복사하고 [사용자 결정 목록](../../../../../runbooks/operations/aws-osaka-user-decisions.md)에 따라 보완한다.

저장소 root에서 Python 3로 실행한다.

```powershell
python scripts/osaka_prepare.py inventory --config aws/terraform/environments/osaka/preflight/deployment.example.json --output .local/osaka/inventory.json
python scripts/osaka_prepare.py check --config aws/terraform/environments/osaka/preflight/deployment.example.json --inventory .local/osaka/inventory.json
python scripts/osaka_prepare.py assemble --config aws/terraform/environments/osaka/preflight/deployment.example.json --output .local/osaka/review-package
python -m unittest discover -s scripts/tests -v
```

inventory output의 부모 폴더는 먼저 만든다. inventory는 allowlist된 AWS metadata 조회만, check는 입력·계정/리전·source ARN·조회 요청/시각(1시간)·backup·비중첩·버전/제공 목록을 검사한다. source backup=0 및 미승인 입력으로 현재 check exit1은 **정상적인 차단**이다. quota·실제 용량·권한·전체 비용 확인이나 배포 허가가 아니다. 결정 후 또는 1시간이 지나면 inventory를 새로 조회한다.

assemble은 `.local/osaka/` 아래 비어 있거나 없는 목적지만 허용하고 검증 후 파일 묶음을 생성한다. 기존 package는 덮어쓰지 않는다. 처음에는 prerequisites/서울 backup opt-in tfvars와 세 root의 분리 backend config만 생성한다. `--prerequisite-output`에 실제 prerequisite의 `terraform output -json delivery_handoff` 파일을 주면 foundation 입력을, 추가로 `--foundation-output`에 실제 foundation handoff를 주면 bootstrap 입력을 생성한다. 가짜 ARN/endpoint로 실행 입력을 미리 채우지 않는다. SA/Secret/cluster 불일치·전체 state 입력을 거절하며 `deployment_authorized=false`를 유지한다.

이 도구에는 init/plan/apply/install이나 AWS 변경 API가 없다. source backup tfvars가 만들어져도 서울 DB를 변경하지 않는다. 실제 실행은 prerequisite README의 승인/단계 순서를 따른다. `scripts/osaka_cost.py`는 Pricing GetProducts 조회만 수행해 고정 후보 용량의 선택 항목 소계를 저장하며 전체 비용 추정/상한을 제공하지 않는다.

사용자 선택: platform1 medium On-Demand / gitops1 medium On-Demand / service1 medium Spot / 전용 관측0. `capacity_decision`은 배포 승인이 아니다. `capacity_and_budget=false`는 이미 선택한 구성을 재승인하라는 뜻이 아니라 남은 예산/유지기간 결정을 포함한다. 비용 도구는 현재 선택 모델 외 수량·NAT·DB 구성을 거절하고 선택 AZ의 Spot 관측 단가 범위를 따로 표시한다.
