# AWS Seoul 인프라 라이프사이클 자동화 런북

본 문서는 `scripts/` 디렉터리에 구축된 원클릭 프로비저닝(`deploy-seoul.ps1`), Teardown(`destroy-seoul.ps1`), 및 DNS/WAF 바인딩(`bind-dns.ps1`) 스크립트의 표준 사용 절차를 정의합니다.

---

## 1. 사전 요구사항
* AWS CLI v2 (ap-northeast-2 리전 및 자격 증명 설정 완료)
* Terraform v1.5+
* kubectl v1.28+
* Helm v3.12+

---

## 2. 전체 인프라 원클릭 배포 (Provisioning)
```powershell
.\scripts\deploy-seoul.ps1