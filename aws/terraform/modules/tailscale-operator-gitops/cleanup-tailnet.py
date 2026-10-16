#!/usr/bin/env python3
"""CI에서 AWS 운영 화면용 Tailscale 기기만 정리한다. 기본 실행은 조회만 한다."""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.tailscale.com/api/v2"
OWNED_TAGS = {"tag:labbit-aws-operator", "tag:labbit-aws-ops-ui"}
OWNED_HOSTS = re.compile(r"(?:labbit-aws-operator|grafana-aws|argocd-aws)(?:-\d+)?")


class CleanupError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_json(url, *, token=None, form=None, method="GET"):
    headers = {}
    data = None
    if token:
        headers["Authorization"] = "Bearer " + token
    if form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        data = urllib.parse.urlencode(form).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=30) as response:
            payload = response.read()
            return json.loads(payload) if payload else {}
    except urllib.error.HTTPError as error:
        raise CleanupError(f"Tailscale 요청 실패: HTTP {error.code}") from None
    except (urllib.error.URLError, json.JSONDecodeError):
        raise CleanupError("Tailscale 연결 또는 응답 해석에 실패했다.") from None


def access_token(env):
    if env.get("TAILSCALE_ACCESS_TOKEN"):
        return env["TAILSCALE_ACCESS_TOKEN"]
    client_id = env.get("TAILSCALE_OAUTH_CLIENT_ID", "")
    jwt = env.get("TAILSCALE_IDENTITY_TOKEN", "")
    secret = env.get("TAILSCALE_OAUTH_CLIENT_SECRET", "")
    if secret and jwt:
        raise CleanupError("CI의 OAuth Secret과 OIDC 토큰 중 한 방식만 설정해야 한다.")
    if not jwt and not secret and env.get("TAILSCALE_AUDIENCE"):
        # GitHub Actions에서는 매 실행의 단기 OIDC 토큰을 자동 요청한다.
        oidc_url = env.get("ACTIONS_ID_TOKEN_REQUEST_URL", "")
        oidc_auth = env.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "")
        parsed = urllib.parse.urlparse(oidc_url)
        if parsed.scheme != "https" or not (parsed.hostname or "").endswith(".actions.githubusercontent.com") or not oidc_auth:
            raise CleanupError("CI OIDC 토큰 요청 환경이 준비되지 않았다.")
        query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        query = [(key, value) for key, value in query if key != "audience"]
        query.append(("audience", env["TAILSCALE_AUDIENCE"]))
        oidc_url = urllib.parse.urlunparse(parsed._replace(query=urllib.parse.urlencode(query)))
        jwt = request_json(oidc_url, token=oidc_auth).get("value", "")
    if client_id and jwt:
        # Tailscale 공식 Go 클라이언트의 OIDC token-exchange 형식.
        result = request_json(API + "/oauth/token-exchange", form={"client_id": client_id, "jwt": jwt}, method="POST")
    elif client_id and secret:
        result = request_json(API + "/oauth/token", form={"client_id": client_id, "client_secret": secret, "grant_type": "client_credentials"}, method="POST")
    else:
        raise CleanupError("CI용 Tailscale 인증 환경이 준비되지 않았다. Local Secret은 사용하지 않는다.")
    token = result.get("access_token")
    if not isinstance(token, str) or not token:
        raise CleanupError("Tailscale 단기 접근 토큰을 받지 못했다.")
    return token


def selected_devices(devices, suffix):
    if not re.fullmatch(r"[a-z0-9-]+\.ts\.net", suffix):
        raise CleanupError("정리할 Tailnet DNS 도메인이 정확히 지정되지 않았다.")
    selected = []
    for device in devices:
        tags = set(device.get("tags", []))
        if not tags.intersection(OWNED_TAGS):
            continue
        name = device.get("name", "").rstrip(".")
        domain = "." + suffix
        hostname = name[:-len(domain)] if name.endswith(domain) else ""
        if not tags.issubset(OWNED_TAGS) or not OWNED_HOSTS.fullmatch(hostname):
            raise CleanupError("AWS 전용 태그에 예상하지 않은 기기가 있어 삭제를 중단했다.")
        device_id = device.get("id")
        if not isinstance(device_id, str) or not device_id:
            raise CleanupError("기기 식별자가 없어 삭제를 중단했다.")
        selected.append(device_id)
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="AWS 전용 태그와 이름이 모두 일치하는 기기를 삭제한다.")
    args = parser.parse_args()
    try:
        suffix = os.environ.get("TAILSCALE_CLEANUP_DNS_SUFFIX", "")
        selected_devices([], suffix)
        token = access_token(os.environ)
        devices = request_json(API + "/tailnet/-/devices", token=token)["devices"]
        targets = selected_devices(devices, suffix)
        print(f"AWS 운영 화면 정리 대상: {len(targets)}개")
        if not args.apply:
            print("조회만 완료했다. 기기는 삭제하지 않았다.")
            return 0
        for device_id in targets:
            request_json(API + "/device/" + urllib.parse.quote(device_id, safe=""), token=token, method="DELETE")
        remaining = request_json(API + "/tailnet/-/devices", token=token)["devices"]
        if selected_devices(remaining, suffix):
            raise CleanupError("AWS 기기가 남아 있다. 클러스터 삭제를 중단해야 한다.")
        print("AWS 운영 화면용 Tailscale 기기 정리 완료")
        return 0
    except (CleanupError, KeyError, TypeError, ValueError):
        # 예외 원문이나 HTTP 응답에는 자격 증명이 있을 수 있어 출력하지 않는다.
        print("AWS Tailscale 기기 정리 실패. CI 인증 권한·Tailnet 도메인·기기 태그를 확인하세요.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
