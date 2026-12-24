# The fixed file mode gives the same package on Windows and on Linux, here and in the other archives.
data "archive_file" "api" {
  type             = "zip"
  output_file_mode = "0644"
  source_dir       = "${path.module}/../src"
  output_path      = "${path.module}/.terraform/api.zip"
  excludes         = ["**/__pycache__/**", "ingestion/**", "operations/**", "silver/**"]
}

resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${var.project}-api"
  retention_in_days = 14
}

resource "aws_iam_role" "api" {
  name = "${var.project}-api"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

# The public can only reach one file, already built and free of anything private.
resource "aws_iam_role_policy" "api" {
  name = "read-summary"
  role = aws_iam_role.api.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "s3:GetObject"
        Resource = "${aws_s3_bucket.lake.arn}/api/summary.json"
      },
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.api.arn}:*"
      },
    ]
  })
}

resource "aws_lambda_function" "api" {
  function_name    = "${var.project}-api"
  role             = aws_iam_role.api.arn
  runtime          = "python3.13"
  architectures    = ["arm64"]
  handler          = "api.handler.lambda_handler"
  filename         = data.archive_file.api.output_path
  source_code_hash = data.archive_file.api.output_base64sha256
  memory_size      = 256
  timeout          = 10

  environment {
    variables = {
      LAKE_BUCKET = aws_s3_bucket.lake.bucket
    }
  }

  depends_on = [aws_cloudwatch_log_group.api, aws_iam_role_policy.api]
}

resource "aws_apigatewayv2_api" "public" {
  name          = "${var.project}-public"
  protocol_type = "HTTP"

  cors_configuration {
    allow_origins = [var.dashboard_origin]
    allow_methods = ["GET"]
    max_age       = 86400
  }
}

resource "aws_apigatewayv2_integration" "api" {
  api_id                 = aws_apigatewayv2_api.public.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.api.invoke_arn
  payload_format_version = "2.0"
}

resource "aws_apigatewayv2_route" "api" {
  for_each  = toset(["GET /v1/summary", "GET /v1/tables", "GET /v1/tables/{name}"])
  api_id    = aws_apigatewayv2_api.public.id
  route_key = each.value
  target    = "integrations/${aws_apigatewayv2_integration.api.id}"
}

# A visit makes one request. Two per second is far more than this page needs.
resource "aws_apigatewayv2_stage" "public" {
  api_id      = aws_apigatewayv2_api.public.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_rate_limit  = 2
    throttling_burst_limit = 20
  }
}

resource "aws_lambda_permission" "api" {
  function_name = aws_lambda_function.api.function_name
  action        = "lambda:InvokeFunction"
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.public.execution_arn}/*/*"
}

# Budgets learns about spend hours later. This closes the API within minutes of unusual traffic.
# Just below it, a whole month of requests costs under USD 2 and stays inside the 100 GB of free traffic.
resource "aws_cloudwatch_metric_alarm" "api_traffic" {
  alarm_name          = "${var.project}-api-traffic"
  alarm_description   = "The API got more than 200 requests in five minutes."
  namespace           = "AWS/ApiGateway"
  metric_name         = "Count"
  dimensions          = { ApiId = aws_apigatewayv2_api.public.id }
  statistic           = "Sum"
  period              = 300
  evaluation_periods  = 1
  comparison_operator = "GreaterThanThreshold"
  threshold           = 200
  treat_missing_data  = "notBreaching"
  alarm_actions       = [aws_lambda_function.operations["brake"].arn]
}

resource "aws_lambda_permission" "api_traffic" {
  function_name  = aws_lambda_function.operations["brake"].function_name
  action         = "lambda:InvokeFunction"
  principal      = "lambda.alarms.cloudwatch.amazonaws.com"
  source_account = data.aws_caller_identity.current.account_id
  source_arn     = aws_cloudwatch_metric_alarm.api_traffic.arn
}

output "api_url" {
  value = aws_apigatewayv2_api.public.api_endpoint
}
