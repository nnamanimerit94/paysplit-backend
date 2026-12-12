"""Check candidate-owned Flutterwave v4 Test access without creating financial records."""

import argparse

from dotenv import dotenv_values

from app.flutterwave import FlutterwaveSandbox
from app.providers import ProviderError


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account-id", help="Existing sandbox static VA ID to inspect")
    args = parser.parse_args()
    values = dotenv_values(".env", interpolate=False)
    try:
        provider = FlutterwaveSandbox(
            values.get("FLUTTERWAVE_SANDBOX_CLIENT_ID"),
            values.get("FLUTTERWAVE_SANDBOX_CLIENT_SECRET"),
        )
        provider.list_customers()
        print("Sandbox customer read: accepted")
        print(f"Sandbox available NGN balance in kobo: {provider.available_ngn()}")
        if args.account_id:
            provider.read_static_account(args.account_id)
            charges = provider.list_account_charges(args.account_id)
            print(f"Active static NGN account verified. First-page linked charges: {len(charges)}")
    except ProviderError as error:
        status = f" (HTTP {error.status_code})" if error.status_code is not None else ""
        parser.exit(1, f"Flutterwave sandbox preflight stopped: {error}{status}.\n")


if __name__ == "__main__":
    main()
