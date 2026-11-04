# Integer IPv4 ranges allow deterministic subnet containment/overlap checks.
locals {
  cidr_ranges = {
    for c in toset(concat([var.network.cidr], var.network.public, var.network.private, var.network.database)) : c => {
      start = try(sum([for i, octet in split(".", cidrhost(c, 0)) : tonumber(octet) * pow(256, 3 - i)]), -1)
      end   = try(sum([for i, octet in split(".", cidrhost(c, -1)) : tonumber(octet) * pow(256, 3 - i)]), -1)
    }
  }
  vpc_range     = local.cidr_ranges[var.network.cidr]
  subnet_ranges = [for c in concat(var.network.public, var.network.private, var.network.database) : local.cidr_ranges[c]]
}
resource "terraform_data" "network_guard" {
  lifecycle {
    precondition {
      condition     = try(alltrue([for r in local.subnet_ranges : r.start >= local.vpc_range.start && r.end <= local.vpc_range.end]) && alltrue(flatten([for i, a in local.subnet_ranges : [for j, b in local.subnet_ranges : i == j || a.end < b.start || b.end < a.start]])), false)
      error_message = "Subnets must be inside the VPC CIDR and must not overlap."
    }
  }
}
