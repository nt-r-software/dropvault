module "files" {
  source = "./modules/file_bucket"

  bucket_name = "${var.name_prefix}-files"
  # Local data is disposable, so `terraform destroy` may delete a full bucket.
  force_destroy = true
}

module "metadata" {
  source = "./modules/metadata_table"

  table_name = "${var.name_prefix}-metadata"
}
