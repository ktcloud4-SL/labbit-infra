# Seoul EKS 1.36 / VPC CNI NetworkPolicy preflight

This runbook is for the **next, freshly recreated** `labbit-seoul-cluster`. It does not authorize applying Terraform to the existing 1.34 cluster. Infra owns the old cluster's lifecycle and state transition.

## What the Terraform change does

- `02-cluster` targets Kubernetes 1.36 for the new cluster.
- The EKS module manages the `vpc-cni` add-on before node groups and sets `enableNetworkPolicy=true`. `resolve_conflicts_on_create=OVERWRITE` is intended only for the default CNI installed during creation of this fresh cluster. Review the plan if an existing add-on or custom CNI configuration is present.
- This enables the policy agent; it **does not** create a Kubernetes NetworkPolicy or switch the agent to startup `strict` mode. Application allow/deny rules belong to LBT-111 in `labbit-gitops` after LBT-51 settles the ALB → Istio Gateway → app path.

## Read-only checks after Infra applies its reviewed plan

Run against the intended AWS account and Seoul region. Run `kubectl` only from an existing location that reaches the private EKS API.

```bash
aws eks describe-cluster --region ap-northeast-2 --name labbit-seoul-cluster \
  --query 'cluster.{status:status,version:version}' --output table
aws eks describe-addon --region ap-northeast-2 --cluster-name labbit-seoul-cluster \
  --addon-name vpc-cni \
  --query 'addon.{status:status,version:addonVersion,configuration:configurationValues}' --output json
kubectl -n kube-system get daemonset aws-node \
  -o jsonpath='{.spec.template.spec.containers[*].name}{"\n"}'
kubectl get crd policyendpoints.networking.k8s.aws -o name
```

Expected: EKS `ACTIVE` at 1.36; a healthy managed VPC CNI add-on at version 1.21 or later with `enableNetworkPolicy=true`; `aws-network-policy-agent` present in `aws-node`; PolicyEndpoint CRD present. These observations are prerequisites, **not** proof that app traffic is allowed or denied. LBT-111 needs a policy selected by the actual Backend/Web Pods, a normal product request, and a representative blocked request.

If the cluster is being upgraded in place after all, stop before using this Terraform change: EKS requires one minor version per control-plane upgrade (`1.34 → 1.35 → 1.36`). Also check the installed CNI add-on type before planning a managed add-on, since importing or migrating an existing add-on may be required.

References: [EKS NetworkPolicy configuration](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy-configure.html), [EKS NetworkPolicy considerations](https://docs.aws.amazon.com/eks/latest/userguide/cni-network-policy.html), [EKS version upgrades](https://docs.aws.amazon.com/eks/latest/userguide/update-cluster.html), [D-16 Public Entry decision](https://samsunglions.atlassian.net/wiki/spaces/SL/pages/6914050).
