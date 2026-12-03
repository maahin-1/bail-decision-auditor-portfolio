import urllib.parse
import urllib.request
from defusedxml import ElementTree as ET
from collections.abc import Callable

BASE = "https://indian-high-court-judgments.s3.ap-south-1.amazonaws.com"
_NS = {"s": "http://s3.amazonaws.com/doc/2006-03-01/"}


def http_get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read()


def list_keys(prefix: str, base_url: str = BASE, get: Callable[[str], bytes] = http_get) -> list[tuple[str, int]]:
    """Every (key, size in bytes) under a prefix of the public bucket, following pagination."""
    keys: list[tuple[str, int]] = []
    token = None
    while True:
        query = {"list-type": "2", "prefix": prefix}
        if token:
            query["continuation-token"] = token
        root = ET.fromstring(get(f"{base_url}/?{urllib.parse.urlencode(query)}"))
        for item in root.findall("s:Contents", _NS):
            keys.append((item.find("s:Key", _NS).text, int(item.find("s:Size", _NS).text)))
        if root.find("s:IsTruncated", _NS).text != "true":
            return keys
        token = root.find("s:NextContinuationToken", _NS).text
