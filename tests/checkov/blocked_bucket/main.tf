# The same bucket with public access blocked. Never deployed.
resource "aws_s3_bucket" "this" {
  bucket = "checkov-self-test"
}

resource "aws_s3_bucket_public_access_block" "this" {
  bucket = aws_s3_bucket.this.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
