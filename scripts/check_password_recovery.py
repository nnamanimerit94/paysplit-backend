"""Operator-run Supabase PKCE recovery smoke test for one approved sandbox inbox."""

import argparse
import base64
from getpass import GetPassWarning, getpass
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import re
import secrets
from time import monotonic
from urllib.parse import parse_qs, urlsplit
import warnings

import httpx
from dotenv import dotenv_values

HOST, PORT = "127.0.0.1", 8765
CALLBACK_PATH = "/auth/callback"
REDIRECT_URL = f"http://{HOST}:{PORT}{CALLBACK_PATH}"
HOSTED_IDENTITY = "https://paysplit-backend-three.vercel.app/api/v1/me"


class RecoveryListener(HTTPServer):
    code: str | None = None

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(5)
        return connection, address


class Callback(BaseHTTPRequestHandler):
    def log_message(self, *_):
        # The request URL contains a temporary authorization code.
        return

    def do_GET(self):
        try:
            target = urlsplit(self.path)
            params = parse_qs(target.query, keep_blank_values=True, max_num_fields=12)
        except ValueError:
            self._reply(400, b"Invalid recovery callback.")
            return
        if (self.headers.get("Host") != f"{HOST}:{PORT}" or target.path != CALLBACK_PATH
                or target.scheme or target.netloc):
            self._reply(404, b"Unknown callback.")
            return
        if "error" in params or "error_code" in params:
            if params.get("error_code") == ["otp_expired"]:
                self._reply(400, b"Supabase rejected the recovery link as invalid or expired.")
            else:
                self._reply(400, b"Supabase returned a recovery error.")
            return
        codes = params.get("code", [])
        if len(codes) != 1 or not re.fullmatch(r"[A-Za-z0-9._~-]{1,512}", codes[0]):
            self._reply(400, b"Invalid recovery callback.")
            return
        if self.server.code is not None:
            self._reply(409, b"Recovery code already received.")
            return
        self.server.code = codes[0]
        self._reply(200, b"Recovery code received. Continue in the local terminal.")

    def _reply(self, status, body):
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)


def read_private(prompt):
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        try:
            return getpass(prompt)
        except GetPassWarning:
            raise ValueError("A private interactive terminal is required") from None


def require_success(label, response):
    print(f"{label}: HTTP {response.status_code}", flush=True)
    if response.is_error:
        try:
            error = response.json()
        except ValueError:
            error = None
        if isinstance(error, dict):
            code = error.get("error_code", error.get("code"))
            if code in (
                "invalid_credentials", "email_not_confirmed", "user_banned", "over_request_rate_limit",
                "weak_password", "same_password", "reauthentication_needed", "validation_failed",
            ):
                print(f"Auth error: {code}", flush=True)
    response.raise_for_status()
    return response


def run(redirect_confirmed, *, use_configured_test_user=False, verify_previous_password=False):
    values = dotenv_values(".env", interpolate=False)
    origin = urlsplit(values["SUPABASE_URL"])
    if (
        origin.scheme != "https" or not origin.hostname or not origin.hostname.endswith(".supabase.co")
        or origin.username or origin.password or origin.path not in ("", "/") or origin.query or origin.fragment
    ):
        raise ValueError("Invalid sandbox Supabase project origin")
    if not redirect_confirmed:
        with RecoveryListener((HOST, PORT), Callback):
            print(f"Local bind succeeded at {REDIRECT_URL}. No recovery request sent.")
        return

    if use_configured_test_user:
        email = values["PAYSPLIT_RECOVERY_TEST_EMAIL"].strip()
        password = values["PAYSPLIT_RECOVERY_TEST_NEW_PASSWORD"]
        if not password:
            raise ValueError("The approved test password is missing")
    else:
        email = read_private("Approved test inbox: ").strip()
    if "@" not in email or (
        not use_configured_test_user and input("Type SEND to request one approved recovery email: ") != "SEND"
    ):
        raise ValueError("Recovery request cancelled")
    previous_password = None
    if verify_previous_password:
        previous_password = values.get("PAYSPLIT_RECOVERY_TEST_PREVIOUS_PASSWORD")
        if not previous_password or previous_password == password:
            print("PAYSPLIT_RECOVERY_TEST_PREVIOUS_PASSWORD must be set privately and differ from the new password.",
                  flush=True)
            raise ValueError("Previous-password preflight failed")
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    with httpx.Client(
        base_url=f"https://{origin.netloc}/auth/v1",
        headers={"apikey": values["SUPABASE_PUBLISHABLE_KEY"]},
        timeout=15,
        trust_env=False,
    ) as auth:
        previous_user_id = None
        if previous_password is not None:
            previous_session = require_success("Sign in with previous password before recovery", auth.post(
                "token", params={"grant_type": "password"}, json={"email": email, "password": previous_password},
            )).json()
            previous_user_id = previous_session["user"]["id"]
        with RecoveryListener((HOST, PORT), Callback) as listener:
            listener.timeout = 1
            require_success("Recovery request", auth.post(
                "recover", params={"redirect_to": REDIRECT_URL},
                json={"email": email, "code_challenge": challenge, "code_challenge_method": "s256"},
            ))
            print("Open the recovery email on this machine. Waiting up to five minutes.", flush=True)
            deadline = monotonic() + 300
            while listener.code is None and monotonic() < deadline:
                listener.handle_request()
            if listener.code is None:
                raise ValueError("No recovery callback received")
            code = listener.code

        recovered = require_success("PKCE exchange", auth.post(
            "token", params={"grant_type": "pkce"}, json={"auth_code": code, "code_verifier": verifier},
        )).json()
        initial_user = recovered["user"]
        if initial_user["email"].casefold() != email.casefold():
            raise ValueError("Recovery session is for a different inbox")
        if previous_user_id is not None and initial_user["id"] != previous_user_id:
            raise ValueError("Recovery identity differs from previous sign-in identity")
        if not use_configured_test_user:
            password = read_private("New test password: ")
            if not password or password != read_private("Repeat new test password: "):
                raise ValueError("Passwords must match")
        require_success("Password update", auth.put(
            "user", headers={"Authorization": f"Bearer {recovered['access_token']}"},
            json={"password": password},
        ))
        signed_in = require_success("Sign in with new password", auth.post(
            "token", params={"grant_type": "password"}, json={"email": email, "password": password},
        )).json()
        if signed_in["user"]["id"] != initial_user["id"]:
            raise ValueError("Sign-in identity differs from recovery identity")
        if previous_password is not None:
            rejected = auth.post(
                "token", params={"grant_type": "password"}, json={"email": email, "password": previous_password},
            )
            print(f"Sign in with previous password after recovery: HTTP {rejected.status_code}", flush=True)
            if rejected.status_code != 400:
                raise ValueError("Previous password rejection was not confirmed")
            error = rejected.json()
            if error.get("error_code", error.get("code")) != "invalid_credentials":
                raise ValueError("Previous password rejection was not confirmed")
            print("Supabase rejected the previous password as invalid credentials.", flush=True)
    with httpx.Client(timeout=15, trust_env=False) as hosted:
        require_success("Hosted PaySplit identity", hosted.get(
            HOSTED_IDENTITY, headers={"Authorization": f"Bearer {signed_in['access_token']}"},
        ))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--send-approved-email", action="store_true",
        help="Send a recovery email only after the sender, inbox and exact Supabase redirect are approved.",
    )
    parser.add_argument(
        "--use-configured-test-user", action="store_true",
        help="Read the approved test inbox and new password from the ignored local .env.",
    )
    parser.add_argument(
        "--verify-previous-password", action="store_true",
        help="Verify the privately configured previous password before and after recovery.",
    )
    args = parser.parse_args()
    if args.use_configured_test_user and not args.send_approved_email:
        parser.error("--use-configured-test-user requires --send-approved-email")
    if args.verify_previous_password and not args.use_configured_test_user:
        parser.error("--verify-previous-password requires --use-configured-test-user")
    try:
        run(args.send_approved_email, use_configured_test_user=args.use_configured_test_user,
            verify_previous_password=args.verify_previous_password)
    except (httpx.HTTPError, OSError, EOFError, KeyError, TypeError, AttributeError, ValueError) as error:
        parser.exit(1, f"Recovery check stopped ({type(error).__name__}).\n")


if __name__ == "__main__":
    main()
