output "storage" {
  value = var.provision_storage ? {
    bucket        = aws_s3_bucket.evidence[0].bucket
    region        = "ap-northeast-3"
    trial_id      = var.trial_id
    prefix        = local.prefix
    writer_arn    = aws_iam_role.writer[0].arn
    qa_reader_arn = aws_iam_role.qa_reader[0].arn
  } : null
}

output "safety" {
  value = {
    execution_gate      = "HOLD"
    recovery_authorized = false
    remaining_not_verified = [
      "REQUIRED_SETTINGS", "RUNTIME_PROVENANCE", "SERVICE_FUNCTIONS", "SINGLE_WRITER"
    ]
    original_minimum_days     = 30
    qa_pending_blocks_cleanup = true
    pending_review_days       = 7
    automatic_expiration      = false
    monthly_management_usd    = 5
    hard_billing_cap          = false
  }
}
