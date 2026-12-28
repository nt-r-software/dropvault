mock_provider "aws" {}

variables {
  bucket_name = "test-files"
}

run "bucket_is_private_and_encrypted" {
  command = apply

  module {
    source = "./modules/file_bucket"
  }

  assert {
    condition = alltrue([
      aws_s3_bucket_public_access_block.this.block_public_acls,
      aws_s3_bucket_public_access_block.this.block_public_policy,
      aws_s3_bucket_public_access_block.this.ignore_public_acls,
      aws_s3_bucket_public_access_block.this.restrict_public_buckets,
    ])
    error_message = "All four public access blocks must be on."
  }

  assert {
    condition     = one(aws_s3_bucket_ownership_controls.this.rule).object_ownership == "BucketOwnerEnforced"
    error_message = "ACLs must be disabled."
  }

  assert {
    condition = alltrue([
      for rule in aws_s3_bucket_server_side_encryption_configuration.this.rule :
      one(rule.apply_server_side_encryption_by_default).sse_algorithm == "AES256"
    ])
    error_message = "Objects must be encrypted at rest."
  }

  assert {
    condition     = aws_s3_bucket.this.force_destroy == false
    error_message = "The module must protect non-empty buckets unless told otherwise."
  }
}

run "rejects_an_invalid_name" {
  command = plan

  module {
    source = "./modules/file_bucket"
  }

  variables {
    bucket_name = "Not_A_Bucket"
  }

  expect_failures = [var.bucket_name]
}
