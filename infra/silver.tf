locals {
  silver_database = replace("${var.project}-silver", "-", "_")
  silver_logs     = "/aws-glue/${var.project}"

  # Iceberg tables registered in the Glue Data Catalog, so that Athena can query them.
  spark_conf = {
    "spark.sql.extensions"                 = "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions"
    "spark.sql.catalog.lake"               = "org.apache.iceberg.spark.SparkCatalog"
    "spark.sql.catalog.lake.type"          = "glue"
    "spark.sql.catalog.lake.io-impl"       = "org.apache.iceberg.aws.s3.S3FileIO"
    "spark.sql.catalog.lake.warehouse"     = "s3://${aws_s3_bucket.lake.bucket}/silver"
    "spark.sql.session.timeZone"           = "UTC"
    "spark.sql.legacy.parquet.nanosAsLong" = "true"
  }
}

resource "aws_glue_catalog_database" "silver" {
  name         = local.silver_database
  location_uri = "s3://${aws_s3_bucket.lake.bucket}/silver"
}

data "archive_file" "silver" {
  type             = "zip"
  output_file_mode = "0644"
  source_dir       = "${path.module}/../src"
  output_path      = "${path.module}/.terraform/silver.zip"
  excludes         = ["**/__pycache__/**", "api/**", "ingestion/**", "operations/**"]
}

# The hash in the key makes the job point to a new object on every change of the code.
resource "aws_s3_object" "silver_package" {
  bucket = aws_s3_bucket.lake.id
  key    = "code/silver-${data.archive_file.silver.output_md5}.zip"
  source = data.archive_file.silver.output_path
}

resource "aws_s3_object" "silver_script" {
  bucket = aws_s3_bucket.lake.id
  key    = "code/silver-${filemd5("${path.module}/../src/silver/job.py")}.py"
  source = "${path.module}/../src/silver/job.py"
}

resource "aws_cloudwatch_log_group" "silver" {
  for_each          = toset(["output", "error"])
  name              = "${local.silver_logs}/${each.key}"
  retention_in_days = 14
}

resource "aws_iam_role" "silver" {
  name = "${var.project}-silver"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Action    = "sts:AssumeRole"
      Principal = { Service = "glue.amazonaws.com" }
      Condition = { StringEquals = { "aws:SourceAccount" = data.aws_caller_identity.current.account_id } }
    }]
  })
}

# Bronze is read-only for this job. It can delete only inside silver/, where Iceberg replaces files.
resource "aws_iam_role_policy" "silver" {
  name = "bronze-to-silver"
  role = aws_iam_role.silver.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ListLake"
        Effect   = "Allow"
        Action   = "s3:ListBucket"
        Resource = aws_s3_bucket.lake.arn
      },
      {
        Sid      = "ReadBronzeAndCode"
        Effect   = "Allow"
        Action   = "s3:GetObject"
        Resource = ["${aws_s3_bucket.lake.arn}/bronze/*", "${aws_s3_bucket.lake.arn}/code/*"]
      },
      {
        Sid      = "WriteSilver"
        Effect   = "Allow"
        Action   = ["s3:AbortMultipartUpload", "s3:DeleteObject", "s3:GetObject", "s3:PutObject"]
        Resource = "${aws_s3_bucket.lake.arn}/silver/*"
      },
      {
        Sid    = "ManageSilverTables"
        Effect = "Allow"
        Action = [
          "glue:CreateTable",
          "glue:GetDatabase",
          "glue:GetTable",
          "glue:GetTables",
          "glue:UpdateTable",
        ]
        Resource = [
          replace(aws_glue_catalog_database.silver.arn, "/database\\/.*$/", "catalog"),
          aws_glue_catalog_database.silver.arn,
          "${replace(aws_glue_catalog_database.silver.arn, ":database/", ":table/")}/*",
        ]
      },
      {
        Sid      = "WriteLogs"
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = [for group in aws_cloudwatch_log_group.silver : "${group.arn}:*"]
      },
    ]
  })
}

resource "aws_glue_job" "silver" {
  name              = "${var.project}-silver"
  role_arn          = aws_iam_role.silver.arn
  glue_version      = "6.0"
  worker_type       = "G.1X"
  number_of_workers = 2 # the minimum
  execution_class   = "FLEX"

  # Cost limits: a run cannot pass one hour (2 DPU-hours, about USD 0.41), overlap or retry by itself.
  timeout     = 60
  max_retries = 0
  execution_property {
    max_concurrent_runs = 1
  }

  command {
    name            = "glueetl"
    python_version  = "3"
    script_location = "s3://${aws_s3_bucket.lake.bucket}/${aws_s3_object.silver_script.key}"
  }

  default_arguments = {
    "--conf"                   = join(" --conf ", [for k, v in local.spark_conf : "${k}=${v}"])
    "--custom-logGroup-prefix" = local.silver_logs
    "--database"               = "lake.${aws_glue_catalog_database.silver.name}"
    "--datalake-formats"       = "iceberg"
    "--extra-py-files"         = "s3://${aws_s3_bucket.lake.bucket}/${aws_s3_object.silver_package.key}"
    "--lake-root"              = "s3://${aws_s3_bucket.lake.bucket}"
  }

  depends_on = [aws_iam_role_policy.silver]
}

output "silver_job" {
  value = aws_glue_job.silver.name
}
