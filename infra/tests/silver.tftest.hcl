# Runs without AWS credentials: the provider is mocked.
mock_provider "aws" {
  source = "./tests/mocks"
}

variables {
  alert_email         = "alerts@example.com"
  github_oidc_subject = "repo:octo@1/demo@2:ref:refs/heads/main"
}

run "silver_job_is_bounded" {
  command = apply

  assert {
    condition = alltrue([
      aws_glue_job.silver.number_of_workers == 2,
      aws_glue_job.silver.execution_class == "FLEX",
      aws_glue_job.silver.timeout <= 60,
      aws_glue_job.silver.max_retries == 0,
      aws_glue_job.silver.execution_property[0].max_concurrent_runs == 1,
    ])
    error_message = "A run must have a known maximum cost."
  }
}

run "silver_role_is_least_privilege" {
  command = apply

  assert {
    condition = alltrue([
      for s in jsondecode(aws_iam_role_policy.silver.policy).Statement :
      !strcontains(jsonencode(s.Action), "*") && s.Resource != "*"
    ])
    error_message = "No wildcard actions, and every statement names its resources."
  }

  assert {
    condition = alltrue([
      for s in jsondecode(aws_iam_role_policy.silver.policy).Statement :
      endswith(jsonencode(s.Resource), "/silver/*\"")
      if strcontains(jsonencode(s.Action), "DeleteObject") || strcontains(jsonencode(s.Action), "PutObject")
    ])
    error_message = "The job may write and delete only inside silver/."
  }

  assert {
    condition     = !strcontains(aws_iam_role_policy.silver.policy, "glue:Delete")
    error_message = "The job must not drop tables."
  }
}
