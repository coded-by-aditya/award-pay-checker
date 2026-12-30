# Bad on purpose: no public access block. Never deployed.
# scripts/checkov.sh fails if checkov does not catch this.
resource "aws_s3_bucket" "this" {
  bucket = "checkov-self-test"
}
