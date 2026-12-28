output "bucket_name" {
  description = "Bucket that stores the file contents."
  value       = module.files.bucket_name
}

output "table_name" {
  description = "Table that stores the file metadata."
  value       = module.metadata.table_name
}
