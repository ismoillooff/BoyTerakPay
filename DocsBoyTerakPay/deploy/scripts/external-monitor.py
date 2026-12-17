#!/usr/bin/env python3
"""Credential-free BoyTerakPay probe intended to run on a different host."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import socket
import ssl
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import urlparse


USER_AGENT = "BoyTerakPay-External-Monitor/1.0"


def request(url: str, acceptable: set[int], timeout: float) -> tuple[bool, str]:
    try:
        response = urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=timeout)
        status = response.status
        body = response.read(4096)
    except HTTPError as exc:
        status, body = exc.code, exc.read(4096)
    except (URLError, TimeoutError, OSError) as exc:
        return False, type(exc).__name__
    if status not in acceptable:
        return False, f"HTTP {status}"
    if url.endswith("/health/") and status == 200:
        try:
            payload = json.loads(body)
        except (ValueError, TypeError):
            return False, "invalid health JSON"
        if payload.get("status") != "ok" or payload.get("database") is not True:
            return False, "health degraded"
    return True, f"HTTP {status}"


def tls_days(url: str, timeout: float) -> tuple[bool, str]:
    host = urlparse(url).hostname
    if not host:
        return False, "invalid hostname"
    context = ssl.create_default_context()
    try:
        with socket.create_connection((host, 443), timeout=timeout) as raw:
            with context.wrap_socket(raw, server_hostname=host) as wrapped:
                expires = wrapped.getpeercert()["notAfter"]
        expiry = datetime.strptime(expires, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
    except (OSError, ssl.SSLError, KeyError, ValueError) as exc:
        return False, type(exc).__name__
    days = int((expiry - datetime.now(timezone.utc)).total_seconds() // 86400)
    return days >= 21, f"{days} days"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", default="https://boyterak.nyrosoft.uz/app/")
    parser.add_argument("--api", default="https://boyterak.nyrosoft.uz/api/v1/health/")
    parser.add_argument("--click", default="https://click.nyrosoft.uz/api/v1/payments/click/prepare/")
    parser.add_argument("--payme", default="https://boyterak.nyrosoft.uz/api/v1/payments/payme/")
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args()
    checks = [
        ("frontend", *request(args.app, {200}, args.timeout)),
        ("api", *request(args.api, {200}, args.timeout)),
        # GET is intentionally non-mutating. Auth/method rejection proves the
        # callback path is reachable without sending a fake provider callback.
        ("click_callback_reachability", *request(args.click, {400, 401, 403, 405}, args.timeout)),
        ("payme_callback_reachability", *request(args.payme, {400, 401, 403, 405}, args.timeout)),
        ("app_tls", *tls_days(args.app, args.timeout)),
        ("click_tls", *tls_days(args.click, args.timeout)),
    ]
    for name, ok, detail in checks:
        print(f"{name}={'OK' if ok else 'FAIL'} detail={detail}")
    return 0 if all(ok for _, ok, _ in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
