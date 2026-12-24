# GitHub deploys code, never permissions, the budget, the schedule or the spend brake. Those are applied by hand.
#
#   plan    any push to main                                reads the project
#   deploy  the "production" environment, after approval    also replaces the packages of the pipeline and the API

locals {
  github_roles = {
    plan   = var.github_oidc_subject
    deploy = replace(var.github_oidc_subject, "/:ref:.*$/", ":environment:production")
  }

  account      = data.aws_caller_identity.current.account_id
  regional     = "${var.region}:${local.account}"
  state_bucket = "arn:aws:s3:::${var.project}-tfstate-${local.account}"
  state_object = "${local.state_bucket}/platform/terraform.tfstate"
}

resource "aws_iam_role" "github" {
  for_each = local.github_roles
  name     = "${var.project}-github-${each.key}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = local.github_oidc_provider_arn }
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          "token.actions.githubusercontent.com:sub" = each.value
        }
      }
    }]
  })
}

moved {
  from = aws_iam_role.github_deploy
  to   = aws_iam_role.github["deploy"]
}

# What a plan reads. The wildcards cover only read actions, on resources of this project.
resource "aws_iam_role_policy" "github_read" {
  for_each = local.github_roles
  name     = "read-project"
  role     = aws_iam_role.github[each.key].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ReadState"
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:ListBucket"]
        Resource = [local.state_bucket, local.state_object]
      },
      {
        # The bucket settings and the code. Not the data.
        Sid    = "ReadBucketSettingsAndCode"
        Effect = "Allow"
        Action = [
          "s3:GetAccelerateConfiguration",
          "s3:GetBucket*",
          "s3:GetEncryptionConfiguration",
          "s3:GetLifecycleConfiguration",
          "s3:GetObject",
          "s3:GetObjectTagging",
          "s3:GetReplicationConfiguration",
          "s3:ListBucket",
          "s3:ListTagsForResource",
        ]
        Resource = [aws_s3_bucket.lake.arn, "${aws_s3_bucket.lake.arn}/code/*"]
      },
      {
        Sid    = "ReadProject"
        Effect = "Allow"
        Action = [
          "apigateway:GET",
          "athena:GetWorkGroup",
          "athena:ListTagsForResource",
          "budgets:ListTagsForResource",
          "budgets:ViewBudget",
          "cloudwatch:DescribeAlarms",
          "cloudwatch:ListTagsForResource",
          "codebuild:BatchGetProjects",
          "events:DescribeRule",
          "events:List*",
          "glue:GetDatabase",
          "glue:GetJob",
          "glue:GetPartitionIndexes",
          "glue:GetTable",
          "glue:GetTags",
          "iam:GetOpenIDConnectProvider",
          "iam:GetRole",
          "iam:GetRolePolicy",
          "iam:ListAttachedRolePolicies",
          "iam:ListRolePolicies",
          "lambda:Get*",
          "lambda:List*",
          "logs:ListTagsForResource",
          "scheduler:GetSchedule",
          "sns:Get*",
          "sns:ListSubscriptionsByTopic",
          "sns:ListTagsForResource",
          "states:DescribeStateMachine",
          "states:ListStateMachineVersions",
          "states:ListTagsForResource",
        ]
        Resource = [
          local.github_oidc_provider_arn,
          "arn:aws:apigateway:${var.region}::/apis/${aws_apigatewayv2_api.public.id}",
          "arn:aws:apigateway:${var.region}::/apis/${aws_apigatewayv2_api.public.id}/*",
          "arn:aws:athena:${local.regional}:workgroup/${var.project}",
          "arn:aws:budgets::${local.account}:budget/${var.project}-*",
          "arn:aws:cloudwatch:${local.regional}:alarm:${var.project}-*",
          "arn:aws:codebuild:${local.regional}:project/${var.project}-*",
          "arn:aws:events:${local.regional}:rule/${var.project}-*",
          "arn:aws:glue:${local.regional}:catalog",
          "arn:aws:glue:${local.regional}:database/${replace(var.project, "-", "_")}_*",
          "arn:aws:glue:${local.regional}:job/${var.project}-*",
          "arn:aws:glue:${local.regional}:table/${replace(var.project, "-", "_")}_*/*",
          "arn:aws:iam::${local.account}:role/${var.project}-*",
          "arn:aws:lambda:${local.regional}:function:${var.project}-*",
          "arn:aws:logs:${local.regional}:log-group:/aws*/${var.project}*",
          "arn:aws:scheduler:${local.regional}:schedule/default/${var.project}-*",
          "arn:aws:sns:${local.regional}:${var.project}-*",
          "arn:aws:states:${local.regional}:stateMachine:${var.project}-*",
        ]
      },
      {
        # AWS does not accept a narrower resource for these two.
        Sid      = "ReadWithoutResource"
        Effect   = "Allow"
        Action   = ["logs:DescribeLogGroups", "sns:GetSubscriptionAttributes"]
        Resource = "*"
      },
    ]
  })
}

resource "aws_iam_role_policy" "github_write" {
  name = "deploy-code"
  role = aws_iam_role.github["deploy"].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "SaveState"
        Effect   = "Allow"
        Action   = "s3:PutObject"
        Resource = local.state_object
      },
      {
        Sid      = "LockState"
        Effect   = "Allow"
        Action   = ["s3:DeleteObject", "s3:GetObject", "s3:PutObject"]
        Resource = "${local.state_object}.tflock"
      },
      {
        Sid      = "ReplacePackages"
        Effect   = "Allow"
        Action   = ["s3:DeleteObject", "s3:PutObject", "s3:PutObjectTagging"]
        Resource = "${aws_s3_bucket.lake.arn}/code/*"
      },
      {
        # Not the planner or the brake: they control the spend.
        Sid      = "UpdateFunctions"
        Effect   = "Allow"
        Action   = "lambda:UpdateFunctionCode"
        Resource = [aws_lambda_function.api.arn, aws_lambda_function.ingestion.arn]
      },
      {
        Sid      = "PointJobsToNewPackages"
        Effect   = "Allow"
        Action   = ["codebuild:UpdateProject", "glue:UpdateJob"]
        Resource = [aws_codebuild_project.dbt.arn, aws_glue_job.silver.arn]
      },
      {
        Sid       = "KeepTheRolesOfThoseJobs"
        Effect    = "Allow"
        Action    = "iam:PassRole"
        Resource  = [aws_iam_role.dbt.arn, aws_iam_role.silver.arn]
        Condition = { StringEquals = { "iam:PassedToService" = ["codebuild.amazonaws.com", "glue.amazonaws.com"] } }
      },
    ]
  })
}
