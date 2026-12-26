"""One-shot VK ID OAuth probe. Exchanges an authorization code and tests VK API photo-upload access.

This script never prints access/refresh tokens and never publishes anything.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request


TOKEN_ENDPOINT = "https://id.vk.ru/oauth2/auth"
VK_API_ENDPOINT = "https://api.vk.com/method/photos.getWallUploadServer"
API_VERSION = "5.199"


class ProbeError(RuntimeError):
    pass


def post_form(url: str, params: dict[str, str], form: dict[str, str] | None = None) -> dict:
    encoded_url = url + ("?" + urllib.parse.urlencode(params) if params else "")
    request = urllib.request.Request(
        encoded_url,
        data=urllib.parse.urlencode(form or {}).encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise ProbeError(f"HTTP request failed ({type(exc).__name__})") from exc
    if not isinstance(payload, dict):
        raise ProbeError("VK returned a non-object response")
    return payload


def required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ProbeError(f"Missing GitHub secret/variable: {name}")
    return value


def run() -> int:
    app_id = required_env("VK_ID_APP_ID")
    redirect_uri = required_env("VK_ID_REDIRECT_URI")
    code = required_env("VK_ID_CODE")
    device_id = required_env("VK_ID_DEVICE_ID")
    verifier = required_env("VK_ID_CODE_VERIFIER")
    expected_state = required_env("VK_ID_STATE")
    callback_state = required_env("VK_ID_CALLBACK_STATE")
    group_id = required_env("VK_GROUP_ID")

    if not app_id.isdigit() or not group_id.isdigit():
        raise ProbeError("VK_ID_APP_ID and VK_GROUP_ID must be numeric")
    if not redirect_uri.startswith("https://"):
        raise ProbeError("VK_ID_REDIRECT_URI must use HTTPS")

    if callback_state != expected_state:
        raise ProbeError("OAuth callback state does not match the generated state; refusing token exchange")

    token_payload = post_form(
        TOKEN_ENDPOINT,
        {
            "grant_type": "authorization_code",
            "client_id": app_id,
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
            "state": expected_state,
            "device_id": device_id,
        },
        {"code": code},
    )

    if token_payload.get("error"):
        error = token_payload.get("error")
        description = token_payload.get("error_description", "no description")
        raise ProbeError(f"VK ID token exchange failed: {error}: {description}")

    access_token = token_payload.get("access_token")
    refresh_token = token_payload.get("refresh_token")
    if not access_token or not refresh_token:
        raise ProbeError("VK ID response did not contain both access_token and refresh_token")

    # Mask tokens in GitHub Actions logs even if a later exception occurs.
    print(f"::add-mask::{access_token}")
    print(f"::add-mask::{refresh_token}")

    print("SUCCESS: VK ID Authorization Code + PKCE exchange completed.")
    print(f"Granted scope reported by VK ID: {token_payload.get('scope', '(not returned)')}")
    print(f"VK user ID: {token_payload.get('user_id', '(not returned)')}")
    print("Now testing whether this VK ID access token is accepted as a classic VK API user token...")

    api_payload = post_form(
        VK_API_ENDPOINT,
        {},
        {
            "group_id": group_id,
            "access_token": access_token,
            "v": API_VERSION,
        },
    )

    if api_payload.get("error"):
        error = api_payload["error"]
        print(
            "RESULT: VK ID OAuth succeeded, but photos.getWallUploadServer rejected the token. "
            f"VK API {error.get('error_code')}: {error.get('error_msg', 'unknown error')}"
        )
        print("No photo was uploaded and no post was created.")
        return 2

    upload_url = (api_payload.get("response") or {}).get("upload_url")
    if not upload_url:
        raise ProbeError("VK API returned no upload_url; response format is unexpected")

    print("RESULT: SUCCESS — VK accepted the VK ID access token for photos.getWallUploadServer.")
    print("The upload URL was received but not used. No photo was uploaded and no post was created.")
    print("Tokens were not printed, saved, or persisted by this workflow.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(run())
    except ProbeError as exc:
        print(f"BLOCKED: {exc}")
        sys.exit(1)
