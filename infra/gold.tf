resource "aws_glue_catalog_database" "gold" {
  name         = replace("${var.project}-gold", "-", "_")
  location_uri = "s3://${aws_s3_bucket.lake.bucket}/gold"
}

# The files ONS replaced on 2026-12-23, read in place. Only the columns that the revision table needs.
resource "aws_glue_catalog_database" "ons_20261222" {
  name = replace("${var.project}-ons-20261222", "-", "_")
}

resource "aws_glue_catalog_table" "ons_20261222" {
  for_each = {
    wind  = "restricao_coff_eolica_tm"
    solar = "restricao_coff_fotovoltaica_tm"
  }

  name          = each.key
  database_name = aws_glue_catalog_database.ons_20261222.name
  table_type    = "EXTERNAL_TABLE"
  parameters    = { classification = "parquet" }

  storage_descriptor {
    location      = "s3://${aws_s3_bucket.lake.bucket}/snapshots/2026-12-22/bronze/${each.value}/"
    input_format  = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat"

    ser_de_info {
      serialization_library = "org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe"
    }

    dynamic "columns" {
      for_each = {
        id_ons                         = "string"
        din_instante                   = "timestamp"
        val_geracaonaorealizadaapurada = "double"
      }
      content {
        name = columns.key
        type = columns.value
      }
    }
  }
}

resource "aws_athena_workgroup" "this" {
  name          = var.project
  force_destroy = true

  configuration {
    enforce_workgroup_configuration = true
    bytes_scanned_cutoff_per_query  = 2 * 1000 * 1000 * 1000 # 2 GB, one cent: a larger query is cancelled

    result_configuration {
      output_location = "s3://${aws_s3_bucket.lake.bucket}/athena-results/"
    }
  }
}
