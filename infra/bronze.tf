data "aws_caller_identity" "current" {}

resource "aws_s3_bucket" "lake" {
  bucket        = "${var.project}-lake-${data.aws_caller_identity.current.account_id}"
  force_destroy = true # everything here can be rebuilt from the public source
}

resource "aws_s3_bucket_public_access_block" "lake" {
  bucket                  = aws_s3_bucket.lake.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_lifecycle_configuration" "lake" {
  bucket = aws_s3_bucket.lake.id

  # ONS rewrites recent months every day. The ingestion tags replaced versions; keep them 30 days.
  rule {
    id     = "expire-superseded-bronze"
    status = "Enabled"

    filter {
      and {
        prefix = "bronze/"
        tags   = { superseded = "true" }
      }
    }

    expiration {
      days = 30
    }
  }

  rule {
    id     = "expire-athena-results"
    status = "Enabled"

    filter {
      prefix = "athena-results/"
    }

    expiration {
      days = 7
    }
  }

  rule {
    id     = "abort-incomplete-uploads"
    status = "Enabled"
    filter {}

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}
