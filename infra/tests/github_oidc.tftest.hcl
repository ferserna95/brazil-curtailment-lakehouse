# Runs without AWS credentials: the provider is mocked.
mock_provider "aws" {
  source = "./tests/mocks"
}

variables {
  alert_email         = "alerts@example.com"
  github_oidc_subject = "repo:octo@1/demo@2:ref:refs/heads/main"
}

run "github_roles" {
  command = apply

  variables {
    create_github_oidc_provider = true
  }

  assert {
    condition     = aws_iam_openid_connect_provider.github[0].url == "https://token.actions.githubusercontent.com"
    error_message = "Wrong OIDC provider URL."
  }

  assert {
    condition     = contains(aws_iam_openid_connect_provider.github[0].client_id_list, "sts.amazonaws.com")
    error_message = "The audience must be sts.amazonaws.com."
  }

  assert {
    condition     = startswith(aws_iam_role.github["plan"].name, var.project)
    error_message = "The role name must start with var.project."
  }

  assert {
    condition     = length(jsondecode(aws_iam_role.github["plan"].assume_role_policy).Statement) == 1
    error_message = "The trust policy must have exactly one statement."
  }

  assert {
    condition = (
      jsondecode(aws_iam_role.github["plan"].assume_role_policy).Statement[0].Effect == "Allow" &&
      jsondecode(aws_iam_role.github["plan"].assume_role_policy).Statement[0].Action == "sts:AssumeRoleWithWebIdentity" &&
      jsondecode(aws_iam_role.github["plan"].assume_role_policy).Statement[0].Principal.Federated == aws_iam_openid_connect_provider.github[0].arn
    )
    error_message = "Only web identity federation through the GitHub provider may assume the role."
  }

  assert {
    condition = (
      jsondecode(aws_iam_role.github["plan"].assume_role_policy).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:aud"] == "sts.amazonaws.com" &&
      jsondecode(aws_iam_role.github["plan"].assume_role_policy).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:sub"] == var.github_oidc_subject
    )
    error_message = "Both audience and subject must be checked with StringEquals."
  }
}

run "reuses_existing_provider" {
  command = apply

  variables {
    create_github_oidc_provider = false
  }

  assert {
    condition     = length(aws_iam_openid_connect_provider.github) == 0
    error_message = "An existing provider must not be created or owned by this project."
  }

  assert {
    condition     = jsondecode(aws_iam_role.github["plan"].assume_role_policy).Statement[0].Principal.Federated == data.aws_iam_openid_connect_provider.github[0].arn
    error_message = "The role must trust the existing provider."
  }
}

run "only_the_approved_environment_deploys" {
  command = apply

  assert {
    condition = (
      jsondecode(aws_iam_role.github["deploy"].assume_role_policy).Statement[0].Condition.StringEquals["token.actions.githubusercontent.com:sub"]
      == "repo:octo@1/demo@2:environment:production"
    )
    error_message = "Only jobs of the production environment may assume the deploy role."
  }

  assert {
    condition = length(setintersection(
      toset(flatten([for s in jsondecode(aws_iam_role_policy.github_write.policy).Statement : s.Action])),
      toset(["iam:PutRolePolicy", "iam:AttachRolePolicy", "iam:CreateRole", "iam:UpdateAssumeRolePolicy",
      "scheduler:UpdateSchedule", "budgets:ModifyBudget", "apigateway:PATCH", "lambda:UpdateFunctionConfiguration"])
    )) == 0
    error_message = "GitHub must not change permissions, the budget, the schedule or the limits."
  }

  assert {
    condition = !strcontains(aws_iam_role_policy.github_write.policy, "operations") && alltrue([
      for s in jsondecode(aws_iam_role_policy.github_write.policy).Statement :
      !strcontains(jsonencode(s.Action), "*") && s.Resource != "*"
    ])
    error_message = "Write actions must be explicit, and name their resources."
  }

  assert {
    condition = alltrue(flatten([
      for s in jsondecode(aws_iam_role_policy.github_read["plan"].policy).Statement : [
        for action in flatten([s.Action]) : length(regexall(":(Get|List|Describe|View|BatchGet|GET)", action)) == 1
      ]
    ]))
    error_message = "The plan role only reads."
  }
}
