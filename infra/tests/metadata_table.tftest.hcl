mock_provider "aws" {}

run "table_supports_newest_first_queries" {
  command = apply

  module {
    source = "./modules/metadata_table"
  }

  variables {
    table_name = "test-metadata"
  }

  assert {
    condition     = aws_dynamodb_table.this.hash_key == "owner_id" && aws_dynamodb_table.this.range_key == "file_id"
    error_message = "The app queries by owner_id and sorts by file_id."
  }

  assert {
    condition     = aws_dynamodb_table.this.billing_mode == "PAY_PER_REQUEST"
    error_message = "The table must not reserve paid capacity."
  }

  assert {
    condition     = one(aws_dynamodb_table.this.point_in_time_recovery).enabled == false
    error_message = "Billed backups must be opt-in."
  }
}
