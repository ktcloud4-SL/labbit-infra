variable "alb_name" {
  type = string
}
variable "vpc_id" {
  type = string
}
variable "public_subnets" {
  type = list(string)
}
variable "certificate_arn" {
  type = string
  description = "ACM 인증서 ARN"
}