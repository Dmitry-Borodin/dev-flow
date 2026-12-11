#!/usr/bin/env python3
"""Build a pull request media table from committed images or publish local images."""
import argparse
import html
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile
from urllib.parse import quote, urlsplit, urlunsplit


ASSETS_REF = "refs/heads/pr-assets"
HEADING = re.compile(rb" {0,3}(#{1,6})(?:[ \t]+.*)?")
FENCE = re.compile(rb" {0,3}(`{3,}|~{3,})(.*)")


def git(*args, env=None, data=None, check=True):
    result = subprocess.run(
        ["git", *args], env=env, input=data, capture_output=True, check=False,
    )
    if check and result.returncode:
        # Remote diagnostics may include credentials embedded in a URL.
        raise ValueError(f"git {args[0]} failed (exit {result.returncode})")
    return result


def git_text(*args, env=None):
    return git(*args, env=env).stdout.decode().rstrip("\n")


def url_base(remote, private, override):
    if override:
        base = urlsplit(override)
        if (base.scheme not in ("http", "https") or not base.hostname or base.username
                or base.password or base.query or base.fragment):
            raise ValueError("--url-base must be an HTTP(S) URL without credentials or a query")
        return override.rstrip("/")

    remote_url = git_text("remote", "get-url", "--", remote)
    remote_url = re.sub(r"^[\w+.-]+::(?=[\w+.-]+://)", "", remote_url)
    if "://" not in remote_url:
        match = re.fullmatch(r"(?:[^@/]+@)?([^:/]+):(.+)", remote_url)
        if not match:
            raise ValueError("use --url-base with a local or unsupported remote")
        remote_url = f"https://{match[1]}/{match[2]}"
    parsed = urlsplit(remote_url)
    repo = parsed.path.rstrip("/").removesuffix(".git")
    if parsed.scheme not in ("http", "https", "ssh", "git") or not parsed.hostname or not repo:
        raise ValueError("use --url-base with a local or unsupported remote")
    if parsed.scheme in ("http", "https"):
        scheme = parsed.scheme
        host = parsed.netloc.rsplit("@", 1)[-1]
    else:
        scheme = "https"
        host = parsed.hostname
        if ":" in host:
            host = f"[{host}]"
    endpoint = "blob" if private else "raw"
    return urlunsplit((scheme, host, f"{quote(repo, safe='/%')}/{endpoint}", "", ""))


def committed_paths(ref, paths):
    sha = git_text("rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")
    for path in paths:
        if PurePosixPath(path).is_absolute() or ".." in PurePosixPath(path).parts:
            raise ValueError(f"expected a repository-relative image path: {path}")
        if git_text("cat-file", "-t", f"{sha}:{path}") != "blob":
            raise ValueError(f"expected a file at {sha}:{path}")
    return sha, {path: path for path in paths}


def publish(remote, paths):
    branch = git_text("symbolic-ref", "HEAD").removeprefix("refs/heads/")
    if branch == "pr-assets":
        raise ValueError("publish images from the task branch")
    destinations = {path: f"{branch}/{Path(path).name}" for path in paths}
    if len(set(destinations.values())) != len(destinations):
        raise ValueError("local images must have distinct filenames")
    blobs = {dest: git("hash-object", "-w", "--stdin", data=Path(path).read_bytes())
             .stdout.strip().decode() for path, dest in destinations.items()}

    def remote_head():
        output = git_text("ls-remote", "--refs", "--", remote, ASSETS_REF)
        return output.partition("\t")[0]

    parent = remote_head()
    for _ in range(3):
        if parent:
            git("fetch", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules",
                "--", remote, parent)
        with tempfile.TemporaryDirectory(prefix="pr-media-") as directory:
            env = dict(os.environ, GIT_INDEX_FILE=str(Path(directory) / "index"))
            git("read-tree", parent or "--empty", env=env)
            for path, blob in blobs.items():
                git("update-index", "--add", "--cacheinfo", f"100644,{blob},{path}", env=env)
            tree = git_text("write-tree", env=env)
        if parent and tree == git_text("rev-parse", f"{parent}^{{tree}}"):
            return parent, destinations
        args = ["-p", parent] if parent else []
        sha = git_text("commit-tree", tree, *args, "-m", f"Publish PR media for {branch}")
        if not git("push", "--", remote, f"{sha}:{ASSETS_REF}", check=False).returncode:
            return sha, destinations
        latest = remote_head()
        if latest == parent:
            break
        parent = latest
    raise ValueError("could not push pr-assets; verify remote write access and retry")


def cell(text):
    return html.escape(" ".join(text.split())).replace("|", "&#124;")


def media_table(rows, columns, images, width, pack):
    def image(path, label):
        if not path:
            return ""
        return f'<img src="{html.escape(images[path])}" alt="{cell(label)}" width="{width}">'

    lines = [f"| View | {cell(columns[0])} | {cell(columns[1])} |", "| --- | --- | --- |"]
    index = 0
    while index < len(rows):
        label, left, right = rows[index]
        index += 1
        if pack and not (left and right) and index < len(rows):
            next_label, next_left, next_right = rows[index]
            if not (next_left and next_right):
                first = image(left or right, label)
                second = image(next_left or next_right, next_label)
                lines.append(f"| | {cell(label)}<br>{first} | {cell(next_label)}<br>{second} |")
                index += 1
                continue
        lines.append(f"| {cell(label)} | {image(left, label)} | {image(right, label)} |")
    return "\n".join(lines) + "\n"


def section_bounds(body, heading):
    headings = []
    fence = None
    offset = 0
    for line in body.splitlines(keepends=True):
        content = line.rstrip(b"\r\n")
        marker = FENCE.fullmatch(content)
        if fence:
            if (marker and marker[1].startswith(fence)
                    and not marker[2].strip()):
                fence = None
        elif marker and (marker[1][0:1] == b"~" or b"`" not in marker[2]):
            fence = marker[1]
        else:
            match = HEADING.fullmatch(content)
            if match:
                headings.append((offset, offset + len(line), len(match[1]), content))
        offset += len(line)
    matches = [index for index, (_, _, _, text) in enumerate(headings)
               if text.strip() == heading.encode()]
    if len(matches) != 1:
        raise ValueError("--section must match exactly one Markdown heading")
    index = matches[0]
    start, content_start, level, _ = headings[index]
    end = next((offset for offset, _, depth, _ in headings[index + 1:] if depth <= level),
               len(body))
    heading_line = body[start:content_start]
    newline = b"\r\n" if heading_line.endswith(b"\r\n") else b"\n"
    leading = newline if heading_line.endswith(b"\n") else newline * 2
    return content_start, end, newline, leading


def replace_body(path, original, updated):
    if updated == original:
        return
    with tempfile.TemporaryDirectory(prefix=".pr-media-", dir=path.parent) as directory:
        replacement = Path(directory) / "body"
        replacement.write_bytes(updated)
        shutil.copymode(path, replacement)
        if path.read_bytes() != original:
            raise ValueError("the PR body changed while building the media table")
        replacement.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--sha", help="commit containing the repository-relative image paths")
    source.add_argument("--publish", action="store_true", help="push local images to pr-assets")
    visibility = parser.add_mutually_exclusive_group(required=True)
    visibility.add_argument("--public", action="store_true", help="use raw-file links")
    visibility.add_argument("--private", action="store_true", help="use blob links with ?raw=true")
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--url-base", help="URL prefix immediately before the commit SHA")
    parser.add_argument("--row", nargs=3, action="append", required=True,
                        metavar=("LABEL", "LEFT", "RIGHT"), help="use an empty string for no image")
    parser.add_argument("--columns", nargs=2, default=("Before", "After"), metavar=("LEFT", "RIGHT"))
    parser.add_argument("--pack-singles", action="store_true", help="pair adjacent single-image rows")
    parser.add_argument("--width", type=int, default=360)
    parser.add_argument("--body", type=Path)
    parser.add_argument("--section", help='heading to replace, e.g. "## Screenshots"')
    args = parser.parse_args()
    if args.width < 1:
        parser.error("--width must be positive")
    if (args.body is None) != (args.section is None):
        parser.error("--body and --section must be used together")
    if any(not label.strip() or not (left or right) for label, left, right in args.row):
        parser.error("each row needs a label and at least one image")
    if any(not column.strip() for column in args.columns):
        parser.error("column names must not be empty")

    try:
        if args.body is not None:
            args.body = args.body.resolve()
            body = args.body.read_bytes()
            start, end, newline, leading = section_bounds(body, args.section)
        base = url_base(args.remote, args.private, args.url_base)
        paths = dict.fromkeys(path for _, left, right in args.row for path in (left, right) if path)
        sha, destinations = (publish(args.remote, paths) if args.publish
                             else committed_paths(args.sha, paths))
        suffix = "?raw=true" if args.private else ""
        urls = {path: f"{base}/{sha}/{quote(dest)}{suffix}" for path, dest in destinations.items()}
        table = media_table(args.row, args.columns, urls, args.width, args.pack_singles)
        if args.body is not None:
            content = leading + table.encode().replace(b"\n", newline)
            if end < len(body):
                content += newline
            replace_body(args.body, body, body[:start] + content + body[end:])
        print(table, end="")
    except (OSError, ValueError) as error:
        parser.exit(1, f"pr-media: {error}\n")


if __name__ == "__main__":
    main()
