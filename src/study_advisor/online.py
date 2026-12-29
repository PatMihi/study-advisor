"""The online version: how its data gets to the server.

The code is public, the data is not. `study-advisor publish` packs the database and the vectors
into one file and attaches it to a release of a second, private repository on GitHub. The server
downloads it when it starts, with a token that can only read that repository. On this computer
there is no token, so nothing is downloaded and nothing here can be overwritten.
"""

import shutil
import subprocess
import tempfile
import zipfile
from functools import lru_cache
from pathlib import Path

import httpx
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from study_advisor import config

RELEASE = "data"  # always the same release; a new file replaces the old one
BUNDLE = "bundle.zip"
API = "https://api.github.com/repos"


class Online(BaseSettings):
    """Separate from the API keys, because the pages with tables work without those."""

    model_config = SettingsConfigDict(
        env_file=config.ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    data_token: SecretStr | None = None  # set only on the server
    data_repository: str = "PatMihi/study-advisor-data"  # private, holds only the data
    daily_limit: float = 0.30  # dollars for answers on the web page, all visitors together


@lru_cache
def settings() -> Online:
    return Online()


def pack(target: Path) -> int:
    """Write the database and all vectors into one file. Returns the number of vectors."""
    from qdrant_client import QdrantClient

    from study_advisor.rag import index

    with tempfile.TemporaryDirectory() as folder:
        vectors = Path(folder) / config.VECTORS.name
        copy = QdrantClient(path=str(vectors))
        index.qdrant_client().migrate(copy, [index.COLLECTION])
        count = copy.count(index.COLLECTION).count
        copy.close()
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as bundle:
            bundle.write(config.DB_PATH, config.DB_PATH.name)
            for file in vectors.rglob("*"):
                if file.is_file() and file.name != ".lock":
                    bundle.write(file, file.relative_to(folder))
    return count


def publish() -> int:
    """Send the data to GitHub, using the GitHub CLI and its sign-in."""
    repository = settings().data_repository
    view = ["gh", "repo", "view", repository, "--json", "visibility", "--jq", ".visibility"]
    if subprocess.run(view, capture_output=True, text=True, check=True).stdout.strip() != "PRIVATE":
        raise RuntimeError(f"{repository} is not private, so the data would be public")
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / BUNDLE
        count = pack(file)
        exists = subprocess.run(
            ["gh", "release", "view", RELEASE, "--repo", repository], capture_output=True
        )
        if exists.returncode:
            create = ["--title", "Data for the online version", "--notes", "Made by `publish`."]
            subprocess.run(
                ["gh", "release", "create", RELEASE, "--repo", repository, *create], check=True
            )
        subprocess.run(
            ["gh", "release", "upload", RELEASE, str(file), "--clobber", "--repo", repository],
            check=True,
        )
    return count


def download(client: httpx.Client, repository: str, target: Path) -> None:
    """Ask GitHub for the release, find our file in it and save it."""
    release = client.get(f"{API}/{repository}/releases/tags/{RELEASE}").raise_for_status().json()
    [url] = [asset["url"] for asset in release["assets"] if asset["name"] == BUNDLE]
    # GitHub redirects to its storage. httpx does not send our token there.
    file = client.get(url, headers={"Accept": "application/octet-stream"}, follow_redirects=True)
    target.write_bytes(file.raise_for_status().content)


def unpack(bundle: Path, folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(folder / config.VECTORS.name, ignore_errors=True)
    with zipfile.ZipFile(bundle) as file:
        file.extractall(folder)


def fetch() -> None:
    """Get the data on the server. Does nothing on a computer without the token."""
    if not (token := settings().data_token):
        return
    headers = {"Authorization": f"Bearer {token.get_secret_value()}"}
    with tempfile.TemporaryDirectory() as folder, httpx.Client(headers=headers, timeout=60) as http:
        file = Path(folder) / BUNDLE
        download(http, settings().data_repository, file)
        unpack(file, config.DATA)
