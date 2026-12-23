"""Generate VAPID keys for Web Push and write them to .env (only if not already set)."""
import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

import envfile


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def main() -> None:
    env = envfile.load()
    if env.get("VAPID_PRIVATE_KEY") and env.get("VAPID_PUBLIC_KEY"):
        print("VAPID keys already present; not regenerating (that would break existing subscriptions)")
        return
    key = ec.generate_private_key(ec.SECP256R1())
    priv = key.private_numbers().private_value.to_bytes(32, "big")
    pub = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    envfile.set_values({"VAPID_PRIVATE_KEY": b64u(priv), "VAPID_PUBLIC_KEY": b64u(pub)})
    print("VAPID keys written to .env")


if __name__ == "__main__":
    main()
