module "alb" {
  source  = "terraform-aws-modules/alb/aws"
  version = "~> 9.0"

  name    = var.alb_name
  vpc_id  = var.vpc_id
  subnets = var.public_subnets # 인터넷과 통신하기 위해 Public Subnet 사용
  enable_deletion_protection = false   # 실습 및 차수별 destroy 시 삭제 에러가 나지 않도록 삭제 보호 잠금 해제

  # 외부 접속 허용 (HTTPS 443, HTTP 80)
  security_group_ingress_rules = {
    all_https = {
      from_port   = 443
      to_port     = 443
      ip_protocol = "tcp"
      description = "HTTPS web traffic"
      cidr_ipv4   = "0.0.0.0/0"
    }
    all_http = {
      from_port   = 80
      to_port     = 80
      ip_protocol = "tcp"
      description = "HTTP redirect"
      cidr_ipv4   = "0.0.0.0/0"
    }
  }
  security_group_egress_rules = {
    all = {
      ip_protocol = "-1"
      cidr_ipv4   = "0.0.0.0/0"
    }
  }

  listeners = {
    # HTTP(80)로 들어오면 HTTPS(443)로 강제 리다이렉트
    http_redirect = {
      port     = 80
      protocol = "HTTP"
      redirect = {
        port        = "443"
        protocol    = "HTTPS"
        status_code = "HTTP_301"
      }
    }
    # HTTPS(443) 리스너 (인증서 부착)
    https = {
      port            = 443
      protocol        = "HTTPS"
      certificate_arn = var.certificate_arn

      # 트래픽을 EKS 워커 노드(Istio Ingress Gateway NodePort)로 포워딩
      forward = {
        target_group_key = "istio_ingress"
      }
    }
  }

  target_groups = {
    istio_ingress = {
      name_prefix      = "istio-"
      protocol         = "HTTP"
      port             = 30080 # Istio Ingress Gateway의 NodePort (추후 GitOps 조율)
      target_type      = "instance" 
      create_attachment = false     
    }
  }
}