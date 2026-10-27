# Grafana CloudWatch metrics / Pod Identity

`seoul/03-data/grafana-cloudwatch.tf` manages a dedicated role, two-action metric policy,
attachment and EKS Pod Identity association. It does not modify the RDS instance, DB users,
existing Loki/Tempo roles, nodes, namespace metadata, Secrets or paid monitoring settings.

## Authorization boundary

- Trust is exact Seoul cluster ARN + `observability/kube-prometheus-stack-grafana` session tags.
- Allow only `cloudwatch:GetMetricData` and `cloudwatch:ListMetrics` in `ap-northeast-2`.
- `Resource="*"` is necessary for these APIs. This permits metrics in this account/region,
  not just one RDS instance. The dashboard DB dimension is not an IAM security boundary.
- No logs/alarms/Performance Insights/EC2/tag browsing/Secrets/KMS/write permissions.
- No static access keys, role assumption by humans, IRSA annotation or node-role fallback.
- A Grafana Pod must be recreated after association so Pod Identity admission injects credentials.
  GitOps sets `AWS_EC2_METADATA_DISABLED=true`; do not relax this to fix authentication.

## Plan / apply

Use the existing `seoul/03-data` S3 backend and approved AWS login. Full plan must show
exactly four new Grafana resources; stop on unrelated configuration drift, replacements or deletes.
Legacy refresh-only normalizations (null→empty tags/lists, AES256 bucket-key null→false,
IAM attachment metadata matching existing managed attachments) require explicit comparison
and no-op plan actions for those resources; they are not RDS/S3 configuration writes.
Keep raw plans/state/logs private: this state also contains DB configuration.
Do not use a targeted plan or import/state changes to hide unrelated drift.
Merge reviewed source before applying the exact saved plan under the normal state lock.

Then deploy the reviewed GitOps CloudWatch datasource and AWS-only RDS dashboard. Preserve
the current manual sync/pinned sources, Grafana PVC/admin Secret and restrictive HTTPS access.

## Verification / recovery

- IAM policy simulation: Seoul metric reads allowed; other region, writes, Secrets and logs denied.
- Confirm association, injected container credential metadata (names only), no static keys.
- Grafana datasource health and real RDS metric query must succeed from Grafana's role.
  Operator CLI success alone is not Pod authorization evidence.
- Verify old datasources/dashboards and app metrics remain healthy; no node resource additions.
- Recovery: revert datasource/dashboard/pod settings first, then remove only these four resources
  through a reviewed Terraform plan. Do not delete shared roles, the admin Secret or Grafana PVC.

Sources: [EKS trust conditions](https://docs.aws.amazon.com/eks/latest/userguide/pod-id-role.html),
[Grafana permissions](https://grafana.com/docs/grafana/latest/datasources/aws-cloudwatch/configure/#permissions-reference).
