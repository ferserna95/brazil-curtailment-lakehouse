# Runs without AWS credentials: the provider is mocked.
mock_provider "aws" {
  source = "./tests/mocks"
}

variables {
  alert_email         = "alerts@example.com"
  github_oidc_subject = "repo:octo@1/demo@2:ref:refs/heads/main"
}

run "nothing_runs_by_default" {
  command = apply

  assert {
    condition     = aws_scheduler_schedule.daily.state == "DISABLED"
    error_message = "The schedule must be turned on explicitly."
  }
}

run "the_budget_calls_the_brake" {
  command = apply

  assert {
    condition = [
      for n in aws_budgets_budget.monthly.notification : n.threshold
      if length(coalesce(n.subscriber_sns_topic_arns, [])) > 0
    ] == [80]
    error_message = "Only the 80% notification calls the brake."
  }

  assert {
    condition     = aws_lambda_function.operations["brake"].environment[0].variables.SCHEDULE_NAME == aws_scheduler_schedule.daily.name
    error_message = "The brake must stop the daily schedule."
  }
}

run "roles_are_least_privilege" {
  command = apply

  assert {
    condition = alltrue(flatten([
      for policy in [
        aws_iam_role_policy.dbt.policy,
        aws_iam_role_policy.daily.policy,
        aws_iam_role_policy.scheduler.policy,
        aws_iam_role_policy.operations["planner"].policy,
        aws_iam_role_policy.operations["brake"].policy,
        ] : [
        for s in jsondecode(policy).Statement : !strcontains(jsonencode(s.Action), "*") && s.Resource != "*"
      ]
    ]))
    error_message = "No wildcard actions, and every statement names its resources."
  }
}

run "glue_limit_stays_inside_the_budget" {
  command = plan

  variables {
    glue_monthly_limit_usd = 3.5
  }

  expect_failures = [var.glue_monthly_limit_usd]
}
