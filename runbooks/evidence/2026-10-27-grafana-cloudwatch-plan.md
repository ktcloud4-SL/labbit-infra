# Grafana CloudWatch Pod Identity — pre-apply evidence

2026-10-27 KST. AWS Seoul actual existing 03-data backend full plan; no targeted plan.

- Terraform 1.15 / AWS provider 5.100.0. Existing versions retained.
- init/validate PASS. Offline HCL/chart contracts 25 tests PASS.
- Full plan exit 2: exactly four creates (dedicated Grafana IAM role, metrics policy,
  attachment, Pod Identity association), no existing resource updates/replacements/deletes.
- Initial conservative drift gate stopped on 15 refresh entries. Exact comparison showed
  null→empty tags/lists, existing managed IAM attachment metadata 0→1 / []→expected ARN,
  AES256 S3 bucket-key null→false. Each existing resource is no-op in the change plan.
  No RDS/Secret/S3/IAM configuration change was hidden or applied. Raw state/plan remain private.
- After explicit semantic review the metadata entries were accepted as refresh-only; no
  configuration drift is allowed. Saved plan gates still require only the four intended creates.
- Rendered trust uses exact cluster ARN + namespace + Grafana ServiceAccount session tags.
- Rendered policy: GetMetricData/ListMetrics only; requested region ap-northeast-2.
  Resource * means account/region metric read, not one-DB IAM scoping.
- IAM SimulateCustomPolicy: Seoul two reads allowed; PutMetricData, Secret read, KMS decrypt,
  Logs StartQuery denied. Same two reads in Osaka denied. This is policy evaluation, not live Pod proof.
- First simulator call passed a standalone policy object through a CLI list shorthand and was
  rejected as InvalidInput. Repeating with a correctly typed PolicyInputList of policy strings
  succeeded without changing the policy or removing its conditions.
- No AWS feature/IAM write yet at this pre-apply evidence point. Existing RDS data/users,
  backend configuration and observability Secret/PVC were not changed.

Follow-up must record actual role association, injected credential metadata, Grafana datasource
query and original datasource health, then a post-apply full plan. Operator CLI success alone
does not establish Pod permission success.
