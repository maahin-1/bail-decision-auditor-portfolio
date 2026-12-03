import shutil
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

from bail_auditor.awsdata.listing import BASE, list_keys

META_PREFIX = "metadata/parquet/"


def local_name(key: str) -> str:
    """Flat file name that keeps year, court and bench: year=2023__court=11_24__bench=x__metadata.parquet."""
    return key.removeprefix(META_PREFIX).replace("/", "__")


def stream_download(url: str, path: Path) -> None:
    with urllib.request.urlopen(url, timeout=120) as response, open(path, "wb") as out:
        shutil.copyfileobj(response, out, length=1 << 20)


def fetch_year(
    year: int,
    dest: Path,
    base_url: str = BASE,
    lister: Callable = list_keys,
    download: Callable[[str, Path], None] = stream_download,
) -> list[Path]:
    """Download one year of metadata. A file already present at the listed size is kept; a download is
    written to a .part file, size-checked against the listing, and only then renamed into place."""
    dest.mkdir(parents=True, exist_ok=True)
    paths = []
    for key, size in lister(f"{META_PREFIX}year={year}/", base_url=base_url):
        target = dest / local_name(key)
        paths.append(target)
        if target.exists() and target.stat().st_size == size:
            continue
        part = target.with_name(target.name + ".part")
        try:
            download(f"{base_url}/{urllib.parse.quote(key, safe='/=')}", part)
            if part.stat().st_size != size:
                raise OSError(f"{key}: got {part.stat().st_size} bytes, listing says {size}")
            part.replace(target)
        finally:
            part.unlink(missing_ok=True)
    return paths
