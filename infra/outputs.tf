output "vpc_id" {
  value = aws_vpc.platform.id
}

output "medallion_bucket_name" {
  value = aws_s3_bucket.medallion_lake.bucket
}

output "tx_events_queue_url" {
  value = aws_sqs_queue.tx_events.url
}

output "tx_dlq_arn" {
  value = aws_sqs_queue.tx_dlq.arn
}

output "ecr_repository_url" {
  value = aws_ecr_repository.api.repository_url
}

output "workload_role_arn" {
  value = aws_iam_role.workload.arn
}
