# ACM 인증서 생성 
# 실제 도메인이 결정되면 변경
resource "aws_acm_certificate" "cert" {
  domain_name               = "jinnythecloud.cloud" #테스트를 위한 임시 도메인
  subject_alternative_names = ["*.jinnythecloud.cloud"]
  validation_method         = "DNS"
}

module "ingress_alb" {
  source = "../../../modules/alb"

  alb_name        = "labbit-ingress-alb"
  vpc_id          = data.terraform_remote_state.network.outputs.vpc_id
  public_subnets  = data.terraform_remote_state.network.outputs.public_subnets
  certificate_arn = aws_acm_certificate_validation.cert.certificate_arn
}

data "aws_route53_zone" "main" {
  name = "jinnythecloud.cloud"
}

resource "aws_route53_record" "cert_validation" {
  for_each = {
    for dvo in aws_acm_certificate.cert.domain_validation_options : dvo.domain_name => {
      name   = dvo.resource_record_name
      record = dvo.resource_record_value
      type   = dvo.resource_record_type
    }
  }
  allow_overwrite = true
  name            = each.value.name
  records         = [each.value.record]
  ttl             = 60
  type            = each.value.type
  zone_id         = data.aws_route53_zone.main.zone_id
}

resource "aws_acm_certificate_validation" "cert" {
  certificate_arn         = aws_acm_certificate.cert.arn
  validation_record_fqdns = [for record in aws_route53_record.cert_validation : record.fqdn]
}

resource "aws_route53_record" "alb_alias" {
  zone_id = data.aws_route53_zone.main.zone_id
  name    = "*.jinnythecloud.cloud"
  type    = "A"
  alias {
    name                   = module.ingress_alb.dns_name
    zone_id                = module.ingress_alb.zone_id
    evaluate_target_health = true
  }
}

   resource "aws_route53_record" "alb_alias_root" {                                                                                                                                                        
      zone_id = data.aws_route53_zone.main.zone_id                                                                                                                                                               
      name    = "jinnythecloud.cloud"  # 루트 도메인                                                                                                                                                                  
      type    = "A"                                                                                                                                                                                         
      alias {                                                                                                                                                                                               
        name                   = module.ingress_alb.dns_name                                                                                                                                                
        zone_id                = module.ingress_alb.zone_id                                                                                                                                                 
        evaluate_target_health = true                                                                                                                                                                       
      }                                                                                                                                                                                                     
    }         