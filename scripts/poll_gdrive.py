#!/usr/bin/env python3
"""Select one unprocessed config or legacy script from a public Drive folder."""

from __future__ import annotations

import argparse
import ast
import html
from html.parser import HTMLParser
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urljoin, urlparse
from urllib.request import Request, urlopen


DEFAULT_FOLDER_ID = "15x_KMQ3kTsMlTHWPZb8gFejkVGPttwIj"
ALLOWED_IMPORTS = {
    "argparse", "base64", "collections", "dataclasses", "datetime", "hashlib",
    "io", "json", "math", "os", "pathlib", "random", "re", "struct", "sys", "time", "traceback",
    "typing", "wave",
}
FORBIDDEN_IMPORTS = {"http", "requests", "shutil", "socket", "subprocess", "urllib"}
FORBIDDEN_NAMES = {"GITHUB_TOKEN", "GROQ_API_KEY"}
FORBIDDEN_CALLS = {"__import__", "eval", "exec", "compile", "system", "popen"}


class DriveListingParser(HTMLParser):
    """Extract file links from Drive's public embedded folder listing."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.files = []
        self._anchors = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() == "a":
            self._anchors.append({"href": attrs.get("href", ""),
                                  "label": attrs.get("aria-label") or attrs.get("title") or "",
                                  "text": []})

    def handle_data(self, data):
        for anchor in self._anchors:
            anchor["text"].append(data)

    def handle_endtag(self, tag):
        if tag.lower() != "a" or not self._anchors:
            return
        anchor = self._anchors.pop()
        href = html.unescape(anchor["href"])
        parsed = urlparse(href)
        match = re.search(r"/file/d/([A-Za-z0-9_-]+)", parsed.path)
        file_id = match.group(1) if match else parse_qs(parsed.query).get("id", [None])[0]
        label = " ".join(" ".join(anchor["text"]).split()) or anchor["label"]
        # Drive sometimes adds the file type and sharing status after the filename.
        label = re.sub(r"\s+(?:Text|Python|Shared|PDF|Image|Video)(?:\s+(?:Shared|with me))*$", "", label).strip()
        if file_id and label:
            self.files.append({"id": file_id, "name": label, "href": href})


class DownloadFormParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.action = None
        self.fields = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() == "form" and attrs.get("id") == "download-form":
            self.action = attrs.get("action")
        elif tag.lower() == "input" and attrs.get("type") == "hidden" and attrs.get("name"):
            self.fields[attrs["name"]] = attrs.get("value", "")


def request(url: str, timeout: int = 30):
    req = Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; AudioPipeline/1.0)"})
    return urlopen(req, timeout=timeout)


def get_drive_files(folder_id: str) -> list[dict]:
    url = f"https://drive.google.com/embeddedfolderview?id={folder_id}#list"
    with request(url) as response:
        page = response.read().decode("utf-8", errors="replace")
    parser = DriveListingParser()
    parser.feed(page)
    # The embedded view exposes no documented modified-time metadata or sorting
    # parameter. Keep its DOM order, but callers must not treat this as a
    # guaranteed newest-first order.
    seen = set()
    files = []
    for item in parser.files:
        if item["id"] not in seen:
            seen.add(item["id"])
            files.append(item)
    return files


def slug_from_filename(filename: str) -> str:
    stem = Path(filename).stem.lower()
    slug = re.sub(r"[^a-z0-9]+", "-", stem).strip("-")
    if not slug:
        raise ValueError(f"Filename {filename!r} does not produce a valid episode slug")
    return slug


def branch_exists(branch: str) -> bool:
    result = subprocess.run(
        ["git", "ls-remote", "--heads", "origin", f"refs/heads/{branch}"],
        check=True, capture_output=True, text=True,
    )
    return bool(result.stdout.strip())


def validate_script(source: bytes, filename: str) -> str:
    try:
        text = source.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{filename}: script must be UTF-8 text") from exc
    try:
        tree = ast.parse(text, filename=filename)
        compile(tree, filename, "exec")
    except (SyntaxError, ValueError) as exc:
        raise ValueError(f"{filename}: invalid Python syntax: {exc}") from exc

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                raise ValueError(f"{filename}: relative imports are not allowed")
            modules = [node.module or ""]
        else:
            modules = []

        for module in modules:
            root = module.split(".", 1)[0]
            if root in FORBIDDEN_IMPORTS:
                raise ValueError(f"{filename}: forbidden import {module!r}")
            if root == "google":
                if not (module == "google" or module == "google.genai" or module.startswith("google.genai.")):
                    raise ValueError(f"{filename}: Google import {module!r} is not allowed")
            elif root not in ALLOWED_IMPORTS:
                raise ValueError(f"{filename}: import {module!r} is not in the allowed list")

        if isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            raise ValueError(f"{filename}: reference to {node.id} is not allowed")
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            for secret_name in FORBIDDEN_NAMES:
                if secret_name in node.value:
                    raise ValueError(f"{filename}: reference to {secret_name} is not allowed")
        if isinstance(node, ast.Call):
            called = node.func.id if isinstance(node.func, ast.Name) else (
                node.func.attr if isinstance(node.func, ast.Attribute) else "")
            if called in FORBIDDEN_CALLS:
                raise ValueError(f"{filename}: call to {called} is not allowed")
    return text



def validate_voiceover_config(config: object, filename: str) -> None:
    """Validate the public episode data contract without executing code."""
    if not isinstance(config, dict):
        raise ValueError(f"{filename}: config must be a JSON object")
    if config.get("schema_version") != 1:
        raise ValueError(f"{filename}: schema_version must be 1")
    if not isinstance(config.get("model"), str) or not config["model"].strip():
        raise ValueError(f"{filename}: model must be a non-empty string")
    if not isinstance(config.get("voice"), str) or not config["voice"].strip():
        raise ValueError(f"{filename}: voice must be a non-empty string")
    blocks = config.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        raise ValueError(f"{filename}: blocks must be a non-empty array")
    for index, block in enumerate(blocks, start=1):
        if not isinstance(block, dict):
            raise ValueError(f"{filename}: block {index} must be an object")
        if not isinstance(block.get("style"), str) or not block["style"].strip():
            raise ValueError(f"{filename}: block {index} style must be a non-empty string")
        if not isinstance(block.get("text"), str) or not block["text"].strip():
            raise ValueError(f"{filename}: block {index} text must be a non-empty string")


def download_file(file_id: str) -> bytes:
    url = "https://drive.google.com/uc?" + urlencode({"export": "download", "id": file_id})
    with request(url) as response:
        body = response.read()
        content_type = response.headers.get("Content-Type", "")
        final_url = response.geturl()
    if "text/html" not in content_type.lower():
        return body

    # Google may interpose a virus-scan confirmation form for executable files.
    parser = DownloadFormParser()
    parser.feed(body.decode("utf-8", errors="replace"))
    if not parser.action:
        raise ValueError("Drive returned an HTML page instead of the script download")
    confirm_url = urljoin(final_url, parser.action) + "?" + urlencode(parser.fields)
    with request(confirm_url) as response:
        body = response.read()
        content_type = response.headers.get("Content-Type", "")
    if "text/html" in content_type.lower():
        raise ValueError("Drive download confirmation did not return the script file")
    return body


def write_meta(path: Path, metadata: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder-id", default=os.environ.get("GDRIVE_FOLDER_ID") or DEFAULT_FOLDER_ID)
    parser.add_argument("--out-script", default="generate_voiceover.py")
    parser.add_argument("--out-meta", default="output/gdrive_pick.json")
    args = parser.parse_args(argv)
    out_meta = Path(args.out_meta)
    try:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", args.folder_id):
            raise ValueError("Drive folder ID contains unexpected characters")
        files = get_drive_files(args.folder_id)
        candidates = []
        for item in files:
            filename = item["name"]
            if filename.startswith("_"):
                continue
            suffix = Path(filename).suffix.lower()
            if suffix not in {".py", ".json"}:
                continue
            slug = slug_from_filename(filename)
            branch = f"episodes/{slug}"
            if not branch_exists(branch):
                candidates.append((item, slug, branch, "config" if suffix == ".json" else "legacy"))

        if not candidates:
            write_meta(out_meta, {"found": False})
            print('No unprocessed episode configs or legacy scripts found in the public Drive folder.')
            return 0

        # Prefer the config-driven path when a legacy script and config share a slug.
        candidates.sort(key=lambda c: (c[1], 0 if c[3] == "config" else 1, c[0]["name"].lower()))

        item, slug, branch, input_type = candidates[0]
        source = download_file(item["id"])
        if input_type == "legacy":
            script = validate_script(source, item["name"])
            out_path = Path(args.out_script)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(script, encoding="utf-8")
        else:
            try:
                config = json.loads(source.decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError(f"{item['name']}: invalid UTF-8 JSON: {exc}") from exc
            validate_voiceover_config(config, item["name"])
            out_path = Path("voiceover_config.json")
            out_path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        metadata = {"found": True, "file_id": item["id"], "filename": item["name"],
                    "slug": slug, "branch": branch, "input_type": input_type}
        write_meta(out_meta, metadata)
        print(json.dumps(metadata))
        return 0
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"Drive poll failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
