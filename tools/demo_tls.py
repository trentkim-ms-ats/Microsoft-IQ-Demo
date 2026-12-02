"""Use verified HTTPS with system trust and the demo's public CA bundle."""

import os
import ssl


def create_https_context() -> ssl.SSLContext:
    cafile = os.environ.get("SSL_CERT_FILE")
    capath = os.environ.get("SSL_CERT_DIR")
    if cafile:
        return ssl.create_default_context(cafile=cafile, capath=capath or None)

    context = ssl.create_default_context()
    if not capath:
        try:
            import certifi
        except ModuleNotFoundError as error:
            if error.name != "certifi":
                raise
        else:
            context.load_verify_locations(cafile=certifi.where())
    return context
