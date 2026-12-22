# Runs without AWS credentials: the provider is mocked.
mock_provider "aws" {
  source = "./tests/mocks"
}

variables {
  alert_email         = "alerts@example.com"
  github_oidc_subject = "repo:octo@1/demo@2:ref:refs/heads/main"
}

run "monthly_budget" {
  command = apply

  assert {
    condition     = aws_budgets_budget.monthly.budget_type == "COST" && aws_budgets_budget.monthly.time_unit == "MONTHLY"
    error_message = "The budget must be a monthly COST budget."
  }

  assert {
    condition     = tonumber(aws_budgets_budget.monthly.limit_amount) == 4 && aws_budgets_budget.monthly.limit_unit == "USD"
    error_message = "The limit must come from var.budget_limit_usd, in USD."
  }

  assert {
    condition     = startswith(aws_budgets_budget.monthly.name, var.project)
    error_message = "The budget name must start with var.project."
  }

  assert {
    condition     = toset([for n in aws_budgets_budget.monthly.notification : n.threshold]) == toset([50, 80, 100])
    error_message = "Alerts are required at 50, 80 and 100 percent."
  }

  assert {
    condition = alltrue([
      for n in aws_budgets_budget.monthly.notification :
      n.notification_type == "ACTUAL" && n.threshold_type == "PERCENTAGE" &&
      n.comparison_operator == "GREATER_THAN" && contains(n.subscriber_email_addresses, var.alert_email)
    ])
    error_message = "Each alert must email var.alert_email when ACTUAL spend is above the percentage."
  }
}
