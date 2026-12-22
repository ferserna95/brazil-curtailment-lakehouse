# Runs without AWS credentials: the provider is mocked.
mock_provider "aws" {
  source = "./tests/mocks"
}

variables {
  alert_email         = "alerts@example.com"
  github_oidc_subject = "repo:octo@1/demo@2:ref:refs/heads/main"
}

run "ingestion_is_least_privilege" {
  command = apply

  assert {
    condition = alltrue([
      for s in jsondecode(aws_iam_role_policy.ingestion.policy).Statement :
      !strcontains(jsonencode(s.Action), "*") && s.Resource != "*"
    ])
    error_message = "No wildcard actions, and every statement names its resources."
  }

  assert {
    condition     = !strcontains(aws_iam_role_policy.ingestion.policy, "Delete")
    error_message = "The ingestion must not be able to delete data."
  }

  assert {
    condition = alltrue([
      aws_s3_bucket_public_access_block.lake.block_public_acls,
      aws_s3_bucket_public_access_block.lake.block_public_policy,
      aws_s3_bucket_public_access_block.lake.ignore_public_acls,
      aws_s3_bucket_public_access_block.lake.restrict_public_buckets,
    ])
    error_message = "The lake must not be public."
  }

  assert {
    condition     = aws_cloudwatch_log_group.ingestion.retention_in_days <= 30
    error_message = "Logs must expire."
  }
}
