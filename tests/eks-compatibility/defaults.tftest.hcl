mock_provider "aws" {
  mock_resource "aws_eks_cluster" {
    override_during = plan
    defaults = {
      arn                   = "arn:aws:eks:ap-northeast-2:111111111111:cluster/fixture-existing-seoul"
      endpoint              = "https://fixture.ap-northeast-2.eks.amazonaws.com"
      identity              = [{ oidc = [{ issuer = "https://oidc.eks.ap-northeast-2.amazonaws.com/id/fixture" }] }]
      certificate_authority = [{ data = "LS0tLS1CRUdJTiBDRVJUSUZJQ0FURS0tLS0tCg==" }]
    }
  }
  mock_data "aws_partition" { defaults = { partition = "aws", dns_suffix = "amazonaws.com" } }
  mock_data "aws_caller_identity" { defaults = { account_id = "111111111111", arn = "arn:aws:iam::111111111111:role/fixture" } }
  mock_data "aws_iam_session_context" { defaults = { issuer_arn = "arn:aws:iam::111111111111:role/fixture" } }
  mock_data "aws_iam_policy_document" { defaults = { json = "{}" } }
}
run "preserve_existing_caller_defaults" {
  command = plan
  assert {
    condition     = module.cluster.bootstrap_access.ebs_trust.Statement[0].Condition.StringEquals["aws:RequestTag/kubernetes-service-account"] == "ebs-csi-controller-sa"
    error_message = "Existing callers must retain the scoped EBS CSI identity."
  }
}
