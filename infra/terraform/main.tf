# AeroSim Pro — cloud foundation (stub).
# Provisions the storage + cluster substrate. Fill in backend state, networking,
# and node groups per environment before production use.

terraform {
  required_version = ">= 1.6"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "bucket_name" {
  type    = string
  default = "aerosim-runs"
}

provider "aws" {
  region = var.region
}

# Private bucket for STL uploads, mesh cache, and result artefacts.
# Access is via pre-signed URLs only (see app/storage.py).
resource "aws_s3_bucket" "runs" {
  bucket = var.bucket_name
}

resource "aws_s3_bucket_public_access_block" "runs" {
  bucket                  = aws_s3_bucket.runs.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "runs" {
  bucket = aws_s3_bucket.runs.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# TODO: EKS cluster + KEDA-scaled solver node group (high-mem, spot).
# TODO: RDS Postgres (run metadata) and ElastiCache Redis (queue + pub/sub).

output "bucket" {
  value = aws_s3_bucket.runs.bucket
}
