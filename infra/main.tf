terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.40"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = var.project_name
      Environment = var.environment
      ManagedBy   = "Terraform"
      Owner       = "federicomoza"
    }
  }
}

locals {
  prefix = "${var.project_name}-${var.environment}"
}

resource "random_id" "suffix" {
  byte_length = 4
}

# -----------------------------------------------------
# 1. VPC Networking (Public + Private Subnets)
# -----------------------------------------------------
resource "aws_vpc" "platform" {
  cidr_block           = var.vpc_cidr
  enable_dns_support   = true
  enable_dns_hostnames = true

  tags = {
    Name = "${local.prefix}-vpc"
  }
}

resource "aws_internet_gateway" "igw" {
  vpc_id = aws_vpc.platform.id

  tags = {
    Name = "${local.prefix}-igw"
  }
}

resource "aws_subnet" "public" {
  vpc_id                  = aws_vpc.platform.id
  cidr_block              = cidrsubnet(var.vpc_cidr, 8, 1)
  map_public_ip_on_launch = true

  tags = {
    Name = "${local.prefix}-public-subnet"
    Tier = "public"
  }
}

resource "aws_subnet" "private" {
  vpc_id     = aws_vpc.platform.id
  cidr_block = cidrsubnet(var.vpc_cidr, 8, 2)

  tags = {
    Name = "${local.prefix}-private-subnet"
    Tier = "private"
  }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.platform.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.igw.id
  }

  tags = {
    Name = "${local.prefix}-public-rt"
  }
}

resource "aws_route_table_association" "public" {
  subnet_id      = aws_subnet.public.id
  route_table_id = aws_route_table.public.id
}

# -----------------------------------------------------
# 2. Encrypted Medallion S3 Data Lake + Lifecycle
# -----------------------------------------------------
resource "aws_s3_bucket" "medallion_lake" {
  bucket = "${local.prefix}-medallion-${random_id.suffix.hex}"
}

resource "aws_s3_bucket_public_access_block" "medallion_lake" {
  bucket                  = aws_s3_bucket.medallion_lake.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "medallion_lake" {
  bucket = aws_s3_bucket.medallion_lake.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "medallion_lake" {
  bucket = aws_s3_bucket.medallion_lake.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "medallion_lake" {
  bucket = aws_s3_bucket.medallion_lake.id

  rule {
    id     = "archive-bronze-to-glacier"
    status = "Enabled"

    filter {
      prefix = "bronze/"
    }

    transition {
      days          = 90
      storage_class = "GLACIER"
    }
  }
}

# -----------------------------------------------------
# 3. Event-Driven SQS Queue + Dead-Letter Queue
# -----------------------------------------------------
resource "aws_sqs_queue" "tx_dlq" {
  name                      = "${local.prefix}-tx-dlq"
  message_retention_seconds = 1209600
}

resource "aws_sqs_queue" "tx_events" {
  name                       = "${local.prefix}-tx-events"
  visibility_timeout_seconds = 60
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.tx_dlq.arn
    maxReceiveCount     = 3
  })
}

# -----------------------------------------------------
# 4. Amazon ECR & CloudWatch Observability
# -----------------------------------------------------
resource "aws_ecr_repository" "api" {
  name                 = "${local.prefix}-api"
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }
}

resource "aws_cloudwatch_log_group" "platform" {
  name              = "/aws/${local.prefix}/platform"
  retention_in_days = 30
}

# -----------------------------------------------------
# 5. Least-Privilege IAM Role for Workloads
# -----------------------------------------------------
data "aws_iam_policy_document" "workload_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com", "lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "workload" {
  name               = "${local.prefix}-workload-role"
  assume_role_policy = data.aws_iam_policy_document.workload_assume.json
}

data "aws_iam_policy_document" "workload_policy" {
  statement {
    sid       = "MedallionS3List"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.medallion_lake.arn]
  }

  statement {
    sid       = "MedallionS3ReadWrite"
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = ["${aws_s3_bucket.medallion_lake.arn}/*"]
  }

  statement {
    sid       = "SQSConsumerAccess"
    actions   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"]
    resources = [aws_sqs_queue.tx_events.arn]
  }
}

resource "aws_iam_role_policy" "workload" {
  name   = "${local.prefix}-workload-policy"
  role   = aws_iam_role.workload.id
  policy = data.aws_iam_policy_document.workload_policy.json
}
