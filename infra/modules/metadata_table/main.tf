# owner_id groups one user's files; file_id sorts by creation time.
# Listing the newest files is therefore a Query, never a full-table Scan.
resource "aws_dynamodb_table" "this" {
  name         = var.table_name
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "owner_id"
  range_key    = "file_id"

  attribute {
    name = "owner_id"
    type = "S"
  }

  attribute {
    name = "file_id"
    type = "S"
  }

  point_in_time_recovery {
    enabled = var.point_in_time_recovery
  }
}
