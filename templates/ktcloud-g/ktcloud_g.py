"""kt cloud Platform @G(G1/G2)용 최소 Open API 클라이언트.

공식 SDK가 아닌 문서 기반 예제입니다. DX/@D에는 사용하지 마세요.
인증 정보를 포함하는 URL, HTTP 원문 응답은 로그에 기록하지 않습니다.
실제 API Key 호출 테스트 성공이 PR #1에 기록되었습니다(2026-09-18, 경훈 보고).
작업별 검증 범위는 TEST_RESULTS.md를 참고하세요. 단일 프로세스/단일 클라이언트 기준입니다.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import threading
import time
from getpass import getpass
from typing import Any, Mapping
from urllib.parse import quote, urlencode

import requests
from requests.adapters import HTTPAdapter

ENDPOINTS = {
    "v1": "https://api.ucloudbiz.olleh.com/server/v1/client/api",
    "v2": "https://api.ucloudbiz.olleh.com/server/v2/client/api",
}


class KTCloudError(RuntimeError):
    """서명 URL이나 원문 응답을 포함하지 않는 오류."""


class JobFailed(KTCloudError):
    """비동기 Job이 실패 상태를 반환함. 잔여 자원이 없다는 뜻은 아님."""


def normalize_parameters(parameters: Mapping[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    for key, value in parameters.items():
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_.\[\]-]+", key):
            raise ValueError("API 파라미터 이름이 올바르지 않습니다.")
        key = key.lower()
        if key in result:
            raise ValueError(f"대소문자만 다른 중복 파라미터: {key}")
        if value is None:
            continue
        if isinstance(value, bool):
            result[key] = "true" if value else "false"
        elif isinstance(value, (str, int)):
            result[key] = str(value)
        elif isinstance(value, (list, tuple)) and all(isinstance(x, str) for x in value):
            result[key] = ",".join(value)
        else:
            raise ValueError(f"{key}: 문자열·정수·불리언·문자열 목록만 지원합니다.")
    return result


def signed_query(parameters: Mapping[str, Any], secret_key: str) -> str:
    """URL encoding → 정렬 → 서명용 소문자화 → HMAC-SHA1 → Base64.

    요청 값의 대소문자는 보존합니다. 공백은 '+'가 아닌 '%20'입니다.
    반환값에는 API Key/Signature가 있으므로 출력하거나 저장하지 마세요.
    """
    params = normalize_parameters(parameters)
    query = urlencode(sorted(params.items()), quote_via=quote, safe="")
    digest = hmac.new(
        secret_key.encode("utf-8"), query.lower().encode("utf-8"), hashlib.sha1
    ).digest()
    signature = base64.b64encode(digest).decode("ascii")
    return f"{query}&signature={quote(signature, safe='')}"


class KTCloudG:
    def __init__(
        self, api_key: str, secret_key: str, api_version: str,
        *, min_interval: float = 1.1, timeout: float = 30.0,
    ) -> None:
        if api_version not in ENDPOINTS:
            raise ValueError("api_version은 v1 또는 v2여야 합니다.")
        if not api_key or not secret_key:
            raise ValueError("API Key와 Secret Key가 필요합니다.")
        if not 1.0 <= min_interval < float("inf") or not 0 < timeout < float("inf"):
            raise ValueError("호출 간격은 1초 이상, HTTP timeout은 양수여야 합니다.")
        self.endpoint = ENDPOINTS[api_version]
        self._api_key, self._secret_key = api_key, secret_key
        self._min_interval, self._timeout = min_interval, timeout
        self._last_call = -float("inf")
        self._lock = threading.Lock()
        self._session = requests.Session()
        # GET 형태여도 생성 API일 수 있으므로 자동 재시도를 사용하지 않습니다.
        self._session.mount("https://", HTTPAdapter(max_retries=0))

    @classmethod
    def from_env(cls, api_version: str) -> KTCloudG:
        """환경변수가 없으면 화면에 표시하지 않고 키를 입력받습니다."""
        api_key = os.environ.get("KT_CLOUD_API_KEY") or getpass("kt cloud API Key: ")
        secret = os.environ.get("KT_CLOUD_SECRET_KEY") or getpass("kt cloud Secret Key: ")
        return cls(api_key, secret, api_version)

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> KTCloudG:
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def call(self, command: str, **parameters: Any) -> dict[str, Any]:
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]+", command):
            raise ValueError("API command가 올바르지 않습니다.")
        if any(k.lower() in {"command", "apikey", "secretkey", "signature", "response"}
               for k in parameters):
            raise ValueError("command·인증·response 파라미터는 클라이언트가 관리합니다.")
        params = {**parameters, "apikey": self._api_key, "command": command, "response": "json"}
        url = f"{self.endpoint}?{signed_query(params, self._secret_key)}"
        # 이 limiter는 이 인스턴스에만 적용됩니다. 같은 계정의 다른 실행과 공유되지 않습니다.
        with self._lock:
            delay = self._min_interval - (time.monotonic() - self._last_call)
            if delay > 0:
                time.sleep(delay)
            self._last_call = time.monotonic()
            try:
                response = self._session.get(
                    url, timeout=(5, self._timeout), allow_redirects=False,
                )
            except requests.RequestException as exc:
                raise KTCloudError(
                    f"{command}: 통신 오류({type(exc).__name__}). 결과를 확인하지 못했습니다. "
                    "생성/변경 요청이었다면 콘솔·기존 Job/자원부터 확인하고 재실행을 판단하세요."
                ) from None
        if 300 <= response.status_code < 400:
            raise KTCloudError(f"{command}: HTTP redirect를 차단했습니다. Endpoint를 확인하세요.")
        try:
            data = response.json()
        except ValueError:
            raise KTCloudError(
                f"{command}: HTTP {response.status_code}, JSON 응답이 아닙니다. "
                "생성/변경 요청의 결과는 별도로 확인하세요."
            ) from None
        if not isinstance(data, dict):
            raise KTCloudError(f"{command}: 예상하지 못한 응답 구조입니다.")
        # 일부 구현의 응답 키 대소문자 차이는 허용합니다.
        envelopes = {str(k).lower(): v for k, v in data.items()}
        body = envelopes.get(f"{command.lower()}response", envelopes.get("errorresponse"))
        if not isinstance(body, dict):
            raise KTCloudError(
                f"{command}: HTTP {response.status_code}, 예상한 response envelope가 없습니다."
            )
        code = body.get("errorcode")
        if not 200 <= response.status_code < 300 or "errorresponse" in envelopes or code not in (None, 0, "0"):
            # 서버 에러 텍스트가 요청 URL/비밀값을 되비추는 경우를 피합니다.
            safe_code = str(code) if str(code).isdigit() else "unknown"
            raise KTCloudError(
                f"{command}: HTTP {response.status_code}, API errorcode={safe_code}. "
                "인증·권한·Zone·상품 파라미터를 확인하세요. 원문 응답은 출력하지 않습니다."
            )
        return body

    def wait_job(self, job_id: str, *, timeout: float = 600, interval: float = 5) -> dict[str, Any]:
        if not job_id or not 0 < timeout < float("inf") or not 1 <= interval < float("inf"):
            raise ValueError("job_id, 양의 timeout, 1초 이상의 interval이 필요합니다.")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            job = self.call("queryAsyncJobResult", jobid=job_id)
            try:
                status = int(job["jobstatus"])
            except (KeyError, TypeError, ValueError):
                raise KTCloudError(f"Job {job_id}: jobstatus 응답을 확인할 수 없습니다.") from None
            if status == 1:
                result = job.get("jobresult", {})
                if not isinstance(result, dict):
                    raise KTCloudError(f"Job {job_id}: 예상하지 못한 jobresult 구조입니다.")
                return result
            if status == 2:
                raise JobFailed(f"Job {job_id}: 작업 실패. 콘솔에서 실패 원인·잔여 자원을 확인하세요.")
            if status != 0:
                raise KTCloudError(f"Job {job_id}: 알 수 없는 jobstatus={status}.")
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(min(interval, remaining))
        raise KTCloudError(
            f"Job {job_id}: 대기시간 초과. 클라우드 작업을 취소한 것은 아닙니다. "
            "같은 Job을 다시 조회하고, 생성 API는 재전송하지 마세요."
        )
