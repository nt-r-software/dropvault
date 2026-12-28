# The mocked provider answers every call in memory: no network, no credentials,
# no LocalStack.
mock_provider "aws" {}

run "names_match_the_app_defaults" {
  command = apply

  assert {
    condition     = output.bucket_name == "dropvault-local-files"
    error_message = "Bucket name must match Settings.bucket in app/config.py."
  }

  assert {
    condition     = output.table_name == "dropvault-local-metadata"
    error_message = "Table name must match Settings.table in app/config.py."
  }
}

run "accepts_the_compose_hostname" {
  command = plan

  variables {
    localstack_endpoint = "http://localstack:4566"
  }
}

run "rejects_a_real_aws_endpoint" {
  command = plan

  variables {
    localstack_endpoint = "https://s3.eu-west-1.amazonaws.com"
  }

  expect_failures = [var.localstack_endpoint]
}

run "rejects_a_lookalike_hostname" {
  command = plan

  variables {
    localstack_endpoint = "http://localhost.example.com:4566"
  }

  expect_failures = [var.localstack_endpoint]
}
