# extract.py
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse
import os
import tempfile
import subprocess

import requests
import wget

IRIS_URL = "https://raw.githubusercontent.com/jbrownlee/Datasets/master/iris.csv"

# Column header the assignment wants present in the saved CSV for readability
HEADER = "sepal_length,sepal_width,petal_length,petal_width,species\n"


def filename_from_url(url: str) -> str:
    """
    Extract only the basename from the URL path (e.g. iris.csv).

    Why:
    - We never let the URL control the full output path.
    - Using only basename prevents path traversal like ../../something.
    """
    path = urlparse(url).path
    name = os.path.basename(path)
    if not name:
        raise ValueError(f"Could not infer filename from URL: {url}")
    return name


def ensure_dir(dir_path: Path) -> None:
    """
    Create directory if it doesn't exist.
    """
    dir_path.mkdir(parents=True, exist_ok=True)


def ensure_header(csv_path: Path) -> None:
    """
    Ensure the downloaded iris CSV has a header line.

    The source iris.csv often contains only rows of values without a header.
    We detect that by checking if the first line starts with a digit and contains commas.

    Also guards against empty/failed downloads so we fail with a clear error.
    """
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV not found: {csv_path}")

    if csv_path.stat().st_size == 0:
        raise RuntimeError(f"Downloaded file is empty: {csv_path}")

    lines = csv_path.read_text(encoding="utf-8").splitlines()
    if not lines:
        raise RuntimeError(f"Downloaded file has no lines: {csv_path}")

    first_line = lines[0]
    looks_like_data_row = first_line[0].isdigit() and ("," in first_line)

    if looks_like_data_row:
        # Preserve file content, just prepend the header
        csv_path.write_text(HEADER + "\n".join(lines) + "\n", encoding="utf-8")


def download_with_requests(url: str = IRIS_URL, input_dir: str | Path = "Input_dir") -> Path:
    """
    Download using requests (streamed).

    Robustness:
    - stream=True + iter_content downloads in chunks (doesn't load whole file in RAM)
    - write to a temp file first, then atomically replace the final output
      (prevents leaving half-written iris.csv if the download fails)

    Security:
    - No shell commands involved => no command injection risk.
    """
    input_dir = Path(input_dir)
    ensure_dir(input_dir)

    filename = filename_from_url(url)
    dest_path = input_dir / filename

    # Temp file inside Input_dir so rename/replace stays on same filesystem (atomic)
    fd, tmp_path = tempfile.mkstemp(prefix="download_", dir=str(input_dir))
    tmp_file = Path(tmp_path)

    try:
        with requests.get(url, stream=True, timeout=(5, 30)) as r:
            r.raise_for_status()

            with os.fdopen(fd, "wb") as f:
                for chunk in r.iter_content(chunk_size=64 * 1024):
                    if chunk:
                        f.write(chunk)

        tmp_file.replace(dest_path)   # overwrite if exists
        ensure_header(dest_path)
        return dest_path

    except Exception:
        # Cleanup temp file on any failure
        try:
            tmp_file.unlink(missing_ok=True)
        finally:
            raise


def download_with_wget(url: str = IRIS_URL, input_dir: str | Path = "Input_dir") -> Path:
    """
    Download using the python 'wget' package (not Linux wget).

    Important detail:
    - Passing a temp filename to python-wget can be unreliable across versions.
      The safest usage is: download into a directory, then validate the result.
    - This method doesn't call a shell => no command injection risk.

    Robustness:
    - We validate the downloaded file exists and is non-empty.
    - We add a header if missing.
    """
    input_dir = Path(input_dir)
    ensure_dir(input_dir)

    expected_name = filename_from_url(url)  # iris.csv
    dest_path = input_dir / expected_name

    # Download into directory; wget decides the filename from URL
    downloaded_path_str = wget.download(url, out=str(input_dir))
    downloaded_path = Path(downloaded_path_str)

    # Normalize the final filename if needed
    if downloaded_path.name != expected_name:
        downloaded_path.replace(dest_path)
    else:
        dest_path = downloaded_path

    # Validate download worked
    if not dest_path.exists() or dest_path.stat().st_size == 0:
        raise RuntimeError(f"wget download failed or produced empty file: {dest_path}")

    ensure_header(dest_path)
    print()  # wget prints progress without newline; this cleans output
    return dest_path


def validate_url(url: str) -> None:
    """
    Basic safety check for subprocess/curl:
    only allow http/https.
    """
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme}")


def download_with_curl(url: str = IRIS_URL, input_dir: str | Path = "Input_dir") -> Path:
    """
    Download by calling curl via subprocess.

    Security:
    - DO NOT use shell=True.
    - Pass args as a list => no shell parsing => avoids command injection.
    - Validate URL scheme (http/https only).

    Robustness:
    - --fail: error on HTTP status >= 400
    - --location: follow redirects
    - --retry: retry transient failures
    - temp file + replace prevents partial files on failure
    """
    validate_url(url)

    input_dir = Path(input_dir)
    ensure_dir(input_dir)

    filename = filename_from_url(url)
    dest_path = input_dir / filename

    fd, tmp_path = tempfile.mkstemp(prefix="download_", dir=str(input_dir))
    os.close(fd)
    tmp_file = Path(tmp_path)

    try:
        cmd = [
            "curl",
            "--fail",
            "--location",
            "-C"
            "--retry", "3",
            "--connect-timeout", "5",
            "--max-time", "60",
            "--output", str(tmp_file),
            url,
        ]

        # shell=False is default; list args prevents injection
        subprocess.run(cmd, check=True)

        tmp_file.replace(dest_path)
        ensure_header(dest_path)
        return dest_path

    except Exception:
        try:
            tmp_file.unlink(missing_ok=True)
        finally:
            raise


if __name__ == "__main__":
    print("\nRequests:")
    print("Downloaded to:", download_with_requests())

    print("\nWget module:")
    print("Downloaded to:", download_with_wget())

    print("\nCurl subprocess:")
    print("Downloaded to:", download_with_curl())
