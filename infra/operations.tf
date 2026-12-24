data "archive_file" "operations" {
  type             = "zip"
  output_file_mode = "0644"
  source_dir       = "${path.module}/../src"
  output_path      = "${path.module}/.terraform/operations.zip"
  excludes         = ["**/__pycache__/**", "api/**", "ingestion/**", "silver/**"]
}

locals {
  schedule_name = "${var.project}-daily"
  schedule_arn  = "arn:aws:scheduler:${var.region}:${data.aws_caller_identity.current.account_id}:schedule/default/${local.schedule_name}"

  operations = {
    planner = {
      environment = {
        LAKE_BUCKET            = aws_s3_bucket.lake.bucket
        GLUE_JOB               = aws_glue_job.silver.name
        USD_PER_DPU_HOUR       = "0.203" # Flex, Glue 6.0, us-east-1
        MAX_RUN_USD            = "0.41"  # the job is cut after one hour with 2 DPU
        GLUE_MONTHLY_LIMIT_USD = tostring(var.glue_monthly_limit_usd)
      }
      statements = [
        {
          Effect    = "Allow"
          Action    = "s3:ListBucket"
          Resource  = aws_s3_bucket.lake.arn
          Condition = null
        },
        {
          Effect = "Allow"
          Action = "s3:GetObject"
          Resource = [
            "${aws_s3_bucket.lake.arn}/bronze/_manifest/*",
            "${aws_s3_bucket.lake.arn}/silver/_state/*",
            "${aws_s3_bucket.lake.arn}/ops/*",
          ]
          Condition = null
        },
        {
          Effect    = "Allow"
          Action    = "glue:GetJobRuns"
          Resource  = aws_glue_job.silver.arn
          Condition = null
        },
      ]
    }
    brake = {
      environment = {
        SCHEDULE_NAME = local.schedule_name
        ALERTS_TOPIC  = aws_sns_topic.alerts.arn
        API_ID        = aws_apigatewayv2_api.public.id
      }
      statements = [
        {
          Effect    = "Allow"
          Action    = ["scheduler:GetSchedule", "scheduler:UpdateSchedule"]
          Resource  = local.schedule_arn
          Condition = null
        },
        {
          # update_schedule sends the target back, and AWS asks for this permission again.
          Effect    = "Allow"
          Action    = "iam:PassRole"
          Resource  = aws_iam_role.scheduler.arn
          Condition = { StringEquals = { "iam:PassedToService" = "scheduler.amazonaws.com" } }
        },
        {
          Effect    = "Allow"
          Action    = ["apigateway:GET", "apigateway:PATCH"]
          Resource  = "arn:aws:apigateway:${var.region}::/apis/${aws_apigatewayv2_api.public.id}"
          Condition = null
        },
        {
          Effect    = "Allow"
          Action    = "sns:Publish"
          Resource  = aws_sns_topic.alerts.arn
          Condition = null
        },
      ]
    }
  }
}

resource "aws_cloudwatch_log_group" "operations" {
  for_each          = local.operations
  name              = "/aws/lambda/${var.project}-${each.key}"
  retention_in_days = 14
}

resource "aws_iam_role" "operations" {
  for_each = local.operations
  name     = "${var.project}-${each.key}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy" "operations" {
  for_each = local.operations
  name     = each.key
  role     = aws_iam_role.operations[each.key].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [for s in each.value.statements : { for k, v in s : k => v if v != null }],
      [{
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.operations[each.key].arn}:*"
      }],
    )
  })
}

resource "aws_lambda_function" "operations" {
  for_each         = local.operations
  function_name    = "${var.project}-${each.key}"
  role             = aws_iam_role.operations[each.key].arn
  runtime          = "python3.13"
  architectures    = ["arm64"]
  handler          = "operations.${each.key}.lambda_handler"
  filename         = data.archive_file.operations.output_path
  source_code_hash = data.archive_file.operations.output_base64sha256
  memory_size      = 256
  timeout          = 60

  environment {
    variables = each.value.environment
  }

  depends_on = [aws_cloudwatch_log_group.operations, aws_iam_role_policy.operations]
}

# Spend brake: Budgets (80%) -> SNS -> Lambda, which disables the schedule and closes the API.
resource "aws_sns_topic" "brake" {
  name = "${var.project}-spend-brake"
}

resource "aws_sns_topic_policy" "brake" {
  arn = aws_sns_topic.brake.arn
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sns:Publish"
      Resource  = aws_sns_topic.brake.arn
      Principal = { Service = "budgets.amazonaws.com" }
      Condition = { StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id } }
    }]
  })
}

resource "aws_sns_topic_subscription" "brake" {
  topic_arn = aws_sns_topic.brake.arn
  protocol  = "lambda"
  endpoint  = aws_lambda_function.operations["brake"].arn
}

resource "aws_lambda_permission" "brake" {
  function_name = aws_lambda_function.operations["brake"].function_name
  action        = "lambda:InvokeFunction"
  principal     = "sns.amazonaws.com"
  source_arn    = aws_sns_topic.brake.arn
}
