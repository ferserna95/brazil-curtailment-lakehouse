data "archive_file" "dbt" {
  type             = "zip"
  output_file_mode = "0644"
  source_dir       = "${path.module}/../dbt"
  output_path      = "${path.module}/.terraform/dbt.zip"
  excludes         = ["target/**", "logs/**", ".user.yml", "**/*.duckdb", "**/*.duckdb.wal"]
}

resource "aws_s3_object" "dbt" {
  bucket = aws_s3_bucket.lake.id
  key    = "code/dbt-${data.archive_file.dbt.output_md5}.zip"
  source = data.archive_file.dbt.output_path
}

resource "aws_cloudwatch_log_group" "dbt" {
  name              = "/aws/codebuild/${var.project}-dbt"
  retention_in_days = 14
}

resource "aws_iam_role" "dbt" {
  name = "${var.project}-dbt"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "codebuild.amazonaws.com" }
      Condition = { StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id } }
    }]
  })
}

locals {
  glue_arn = "arn:aws:glue:${var.region}:${data.aws_caller_identity.current.account_id}"
  gold     = aws_glue_catalog_database.gold.name
  dbt_reads = [
    aws_glue_catalog_database.silver.name,
    aws_glue_catalog_database.ons_20261222.name,
    aws_glue_catalog_database.gold.name,
  ]
}

resource "aws_iam_role_policy" "dbt" {
  name = "silver-to-gold"
  role = aws_iam_role.dbt.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "RunQueries"
        Effect = "Allow"
        Action = [
          "athena:GetQueryExecution",
          "athena:GetQueryResults",
          "athena:GetWorkGroup",
          "athena:StartQueryExecution",
          "athena:StopQueryExecution",
        ]
        Resource = aws_athena_workgroup.this.arn
      },
      {
        Sid      = "ReadDataCatalogSettings"
        Effect   = "Allow"
        Action   = "athena:GetDataCatalog"
        Resource = "arn:aws:athena:${var.region}:${data.aws_caller_identity.current.account_id}:datacatalog/AwsDataCatalog"
      },
      {
        Sid      = "ListDatabases"
        Effect   = "Allow"
        Action   = "glue:GetDatabases"
        Resource = ["${local.glue_arn}:catalog", "${local.glue_arn}:database/*"]
      },
      {
        Sid    = "ReadTables"
        Effect = "Allow"
        Action = ["glue:GetDatabase", "glue:GetPartitions", "glue:GetTable", "glue:GetTableVersions", "glue:GetTables"]
        Resource = concat(
          ["${local.glue_arn}:catalog"],
          flatten([for db in local.dbt_reads : ["${local.glue_arn}:database/${db}", "${local.glue_arn}:table/${db}/*"]]),
        )
      },
      {
        Sid    = "ReplaceGoldTables"
        Effect = "Allow"
        Action = [
          "glue:BatchDeleteTableVersion",
          "glue:CreateTable",
          "glue:DeleteTable",
          "glue:DeleteTableVersion",
          "glue:UpdateTable",
        ]
        Resource = [
          "${local.glue_arn}:catalog",
          "${local.glue_arn}:database/${local.gold}",
          "${local.glue_arn}:table/${local.gold}/*",
        ]
      },
      {
        Sid      = "ListLake"
        Effect   = "Allow"
        Action   = ["s3:GetBucketLocation", "s3:ListBucket"]
        Resource = aws_s3_bucket.lake.arn
      },
      {
        Sid    = "ReadLake"
        Effect = "Allow"
        Action = "s3:GetObject"
        Resource = [
          "${aws_s3_bucket.lake.arn}/code/*",
          "${aws_s3_bucket.lake.arn}/silver/*",
          "${aws_s3_bucket.lake.arn}/snapshots/*",
        ]
      },
      {
        Sid      = "WriteGold"
        Effect   = "Allow"
        Action   = ["s3:AbortMultipartUpload", "s3:DeleteObject", "s3:GetObject", "s3:PutObject"]
        Resource = ["${aws_s3_bucket.lake.arn}/athena-results/*", "${aws_s3_bucket.lake.arn}/gold/*"]
      },
      {
        Sid      = "PublishSummary"
        Effect   = "Allow"
        Action   = "s3:PutObject"
        Resource = "${aws_s3_bucket.lake.arn}/api/summary.json"
      },
      {
        Sid      = "WriteLogs"
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.dbt.arn}:*"
      },
    ]
  })
}

resource "aws_codebuild_project" "dbt" {
  name                   = "${var.project}-dbt"
  service_role           = aws_iam_role.dbt.arn
  build_timeout          = 15 # minutes: at most USD 0.075 after the free 100 minutes
  concurrent_build_limit = 1

  source {
    type      = "S3"
    location  = "${aws_s3_bucket.lake.bucket}/${aws_s3_object.dbt.key}"
    buildspec = "buildspec.yml"
  }

  artifacts {
    type = "NO_ARTIFACTS"
  }

  environment {
    type         = "LINUX_CONTAINER"
    compute_type = "BUILD_GENERAL1_SMALL"
    image        = "aws/codebuild/amazonlinux-x86_64-standard:6.0"

    environment_variable {
      name  = "LAKE_BUCKET"
      value = aws_s3_bucket.lake.bucket
    }
  }

  logs_config {
    cloudwatch_logs {
      group_name = aws_cloudwatch_log_group.dbt.name
    }
  }

  depends_on = [aws_iam_role_policy.dbt]
}
