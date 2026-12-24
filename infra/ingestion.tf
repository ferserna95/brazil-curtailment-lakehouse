data "archive_file" "ingestion" {
  type             = "zip"
  output_file_mode = "0644"
  source_dir       = "${path.module}/../src"
  output_path      = "${path.module}/.terraform/ingestion.zip"
  excludes         = ["**/__pycache__/**", "api/**", "operations/**", "silver/**"]
}

# Created here, not by Lambda, so that retention is set and the role needs no CreateLogGroup.
resource "aws_cloudwatch_log_group" "ingestion" {
  name              = "/aws/lambda/${var.project}-ingestion"
  retention_in_days = 14
}

resource "aws_iam_role" "ingestion" {
  name = "${var.project}-ingestion"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "lambda.amazonaws.com" }
    }]
  })
}

# No DeleteObject: the ingestion can add and tag versions, never remove them.
resource "aws_iam_role_policy" "ingestion" {
  name = "bronze-write-and-logs"
  role = aws_iam_role.ingestion.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "ListBronze"
        Effect    = "Allow"
        Action    = "s3:ListBucket"
        Resource  = aws_s3_bucket.lake.arn
        Condition = { StringLike = { "s3:prefix" = "bronze/*" } }
      },
      {
        Sid    = "ReadWriteBronze"
        Effect = "Allow"
        Action = [
          "s3:AbortMultipartUpload",
          "s3:GetObject",
          "s3:PutObject",
          "s3:PutObjectTagging",
        ]
        Resource = "${aws_s3_bucket.lake.arn}/bronze/*"
      },
      {
        Sid      = "WriteLogs"
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.ingestion.arn}:*"
      },
    ]
  })
}

# No reserved concurrency: the account limit is 10, which AWS requires to stay unreserved.
# Two overlapping runs are safe, because they write the same keys.
resource "aws_lambda_function" "ingestion" {
  function_name    = "${var.project}-ingestion"
  role             = aws_iam_role.ingestion.arn
  runtime          = "python3.13"
  architectures    = ["arm64"]
  handler          = "ingestion.handler.lambda_handler"
  filename         = data.archive_file.ingestion.output_path
  source_code_hash = data.archive_file.ingestion.output_base64sha256
  memory_size      = 1024
  timeout          = 900

  environment {
    variables = {
      BRONZE_BUCKET = aws_s3_bucket.lake.bucket
    }
  }

  depends_on = [aws_cloudwatch_log_group.ingestion, aws_iam_role_policy.ingestion]
}

# A failed run is visible at once instead of being retried twice in the background.
resource "aws_lambda_function_event_invoke_config" "ingestion" {
  function_name          = aws_lambda_function.ingestion.function_name
  maximum_retry_attempts = 0
}

output "lake_bucket" {
  value = aws_s3_bucket.lake.bucket
}

output "ingestion_function" {
  value = aws_lambda_function.ingestion.function_name
}
