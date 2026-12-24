resource "aws_iam_role" "daily" {
  name = "${var.project}-daily"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "states.amazonaws.com" }
      Condition = { StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id } }
    }]
  })
}

resource "aws_iam_role_policy" "daily" {
  name = "run-the-steps"
  role = aws_iam_role.daily.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "lambda:InvokeFunction"
        Resource = [aws_lambda_function.ingestion.arn, aws_lambda_function.operations["planner"].arn]
      },
      {
        Effect   = "Allow"
        Action   = ["glue:BatchStopJobRun", "glue:GetJobRun", "glue:GetJobRuns", "glue:StartJobRun"]
        Resource = aws_glue_job.silver.arn
      },
      {
        Effect   = "Allow"
        Action   = ["codebuild:BatchGetBuilds", "codebuild:StartBuild", "codebuild:StopBuild"]
        Resource = aws_codebuild_project.dbt.arn
      },
      {
        # Step Functions learns that the build ended through this rule, which it manages itself.
        Effect   = "Allow"
        Action   = ["events:DescribeRule", "events:PutRule", "events:PutTargets"]
        Resource = "arn:aws:events:${var.region}:${data.aws_caller_identity.current.account_id}:rule/StepFunctionsGetEventForCodeBuildStartBuildRule"
      },
      {
        Effect   = "Allow"
        Action   = "s3:PutObject"
        Resource = "${aws_s3_bucket.lake.arn}/ops/gold.json"
      },
      {
        Effect   = "Allow"
        Action   = "sns:Publish"
        Resource = aws_sns_topic.alerts.arn
      },
    ]
  })
}

resource "aws_sfn_state_machine" "daily" {
  name     = "${var.project}-daily"
  role_arn = aws_iam_role.daily.arn

  definition = templatefile("${path.module}/daily.asl.json", {
    ingestion_arn = aws_lambda_function.ingestion.arn
    planner_arn   = aws_lambda_function.operations["planner"].arn
    glue_job      = aws_glue_job.silver.name
    dbt_project   = aws_codebuild_project.dbt.name
    bucket        = aws_s3_bucket.lake.bucket
    alerts_arn    = aws_sns_topic.alerts.arn
    stale_days    = var.stale_days
  })

  depends_on = [aws_iam_role_policy.daily]
}

resource "aws_iam_role" "scheduler" {
  name = "${var.project}-scheduler"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "scheduler.amazonaws.com" }
      Condition = { StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id } }
    }]
  })
}

resource "aws_iam_role_policy" "scheduler" {
  name = "start-daily-run"
  role = aws_iam_role.scheduler.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "states:StartExecution"
      Resource = aws_sfn_state_machine.daily.arn
    }]
  })
}

# If the spend brake disabled this, the next plan shows it as a change: review the spend before applying.
resource "aws_scheduler_schedule" "daily" {
  name  = local.schedule_name
  state = var.schedule_enabled ? "ENABLED" : "DISABLED"
  # ONS updated its files between 12:01 and 12:16 on 2026-12-24. The margin covers a late day.
  schedule_expression          = "cron(0 15 * * ? *)"
  schedule_expression_timezone = "America/Sao_Paulo"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_sfn_state_machine.daily.arn
    role_arn = aws_iam_role.scheduler.arn

    retry_policy {
      maximum_retry_attempts = 2
    }
  }

  depends_on = [aws_iam_role_policy.scheduler]
}

output "daily_state_machine" {
  value = aws_sfn_state_machine.daily.arn
}
