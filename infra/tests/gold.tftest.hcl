# Runs without AWS credentials: the provider is mocked.
mock_provider "aws" {
  source = "./tests/mocks"
}

variables {
  alert_email         = "alerts@example.com"
  github_oidc_subject = "repo:octo@1/demo@2:ref:refs/heads/main"
}

run "athena_queries_are_bounded" {
  command = apply

  assert {
    condition = alltrue([
      aws_athena_workgroup.this.configuration[0].enforce_workgroup_configuration,
      aws_athena_workgroup.this.configuration[0].bytes_scanned_cutoff_per_query <= 2000000000,
    ])
    error_message = "Every query must have a known maximum cost."
  }
}
