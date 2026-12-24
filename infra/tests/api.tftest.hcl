# Runs without AWS credentials: the provider is mocked.
mock_provider "aws" {
  source = "./tests/mocks"
}

variables {
  alert_email         = "alerts@example.com"
  github_oidc_subject = "repo:octo@1/demo@2:ref:refs/heads/main"
}

run "the_api_has_a_cost_ceiling" {
  command = apply

  assert {
    condition     = aws_apigatewayv2_stage.public.default_route_settings[0].throttling_rate_limit <= 5
    error_message = "The API must keep a low request limit."
  }

  assert {
    condition     = contains(aws_cloudwatch_metric_alarm.api_traffic.alarm_actions, aws_lambda_function.operations["brake"].arn)
    error_message = "Unusual traffic must call the brake."
  }
}

run "the_api_only_reads" {
  command = apply

  assert {
    condition     = alltrue([for r in aws_apigatewayv2_route.api : startswith(r.route_key, "GET ")])
    error_message = "Only GET routes."
  }

  assert {
    condition = [
      for s in jsondecode(aws_iam_role_policy.api.policy).Statement : s.Resource if s.Action == "s3:GetObject"
    ] == ["${aws_s3_bucket.lake.arn}/api/summary.json"]
    error_message = "The API may read only the published file."
  }
}
