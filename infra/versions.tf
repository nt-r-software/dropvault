terraform {
  required_version = ">= 1.9"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.75"
    }
  }

  # State stays on this machine. Docker Compose points the path at a volume.
  backend "local" {}
}
