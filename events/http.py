"""Calling the free external APIs (Open-Meteo, OSRM routing, Nominatim) from Django."""
import json
import ssl
import sys
from functools import cache as cached_once
from urllib.parse import urlencode
from urllib.request import Request, urlopen

# The free services ask clients to say who they are
USER_AGENT = "VUB-Events student project"


@cached_once
def ssl_context():
    """TLS settings for the API calls.

    On Windows, Python also trusts the "Intermediate Certification Authorities" store.
    Some PCs still keep an old, expired copy of "ISRG Root X2" there, and Python then
    rejects valid Let's Encrypt certificates (Open-Meteo, OpenStreetMap) as expired. So on
    Windows we trust only the real root certificates; the server sends the intermediates itself.
    Certificates are still fully checked (expiry, hostname, chain).
    """
    if sys.platform != "win32":
        return ssl.create_default_context()
    server_auth = ssl.Purpose.SERVER_AUTH.oid
    roots = [
        ssl.DER_cert_to_PEM_cert(der)
        for der, encoding, trust in ssl.enum_certificates("ROOT")
        if encoding == "x509_asn" and (trust is True or server_auth in trust)
    ]
    return ssl.create_default_context(cadata="".join(roots))


def get_json(url, params=None, timeout=8):
    """GET a JSON API. Raises URLError / TimeoutError / ValueError when it fails."""
    if params:
        url = f"{url}?{urlencode(params)}"
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(request, timeout=timeout, context=ssl_context()) as response:
        return json.load(response)
