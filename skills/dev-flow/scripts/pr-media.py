#!/usr/bin/env python3
"""Build a pull request media table from committed images or publish local images."""
import argparse
import html
import os
from pathlib import Path
import posixpath
import re
import shutil
import subprocess
import tempfile
from urllib.parse import quote, urlsplit, urlunsplit
from uuid import uuid4


ASSETS_REF = "refs/heads/pr-assets"
FENCE = re.compile(rb" {0,3}(`{3,}|~{3,})(.*)")
START = b"<!-- pr-media:start -->"
END = b"<!-- pr-media:end -->"


def git(*args, env=None, data=None, check=True, config=()):
    result = subprocess.run(
        ["git", *config, *args], env=env, input=data, capture_output=True, check=False,
    )
    if check and result.returncode:
        # Remote diagnostics may include credentials embedded in a URL.
        raise ValueError(f"git {args[0]} failed (exit {result.returncode})")
    return result


def git_text(*args, **kwargs):
    return git(*args, **kwargs).stdout.decode().rstrip("\n")


def url_base(remote_url, private, override):
    if override:
        base = urlsplit(override)
        if (base.scheme not in ("http", "https") or not base.hostname or base.username
                or base.password or base.query or base.fragment):
            raise ValueError("--url-base must be an HTTP(S) URL without credentials or a query")
        return override.rstrip("/")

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


def publishing_remote(remote, override):
    if not override:
        fetch = git_text("remote", "get-url", "--all", "--", remote).splitlines()
        push = git_text("remote", "get-url", "--push", "--all", "--", remote).splitlines()
        if len(push) != 1 or fetch != push:
            raise ValueError("fetch and push destinations differ; select one with --remote-url")
        return remote, push[0], ()
    # An explicit push URL prevents pushInsteadOf from redirecting the chosen endpoint.
    name = f"pr-media-{uuid4().hex}"
    config = ("-c", f"remote.{name}.url={override}", "-c", f"remote.{name}.pushurl={override}")
    url = git_text("ls-remote", "--get-url", "--", name, config=config)
    return name, url, config


def committed_paths(ref, paths):
    sha = git_text("rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")
    destinations = {}
    for path in paths:
        normalized = posixpath.normpath(path)
        if normalized in (".", "..") or normalized.startswith(("/", "../")):
            raise ValueError(f"expected a repository-relative image path: {path}")
        if git_text("cat-file", "-t", f"{sha}:{normalized}") != "blob":
            raise ValueError(f"expected a file at {sha}:{normalized}")
        destinations[path] = normalized
    return sha, destinations


def publish(remote, config, paths):
    branch = git_text("symbolic-ref", "HEAD").removeprefix("refs/heads/")
    if branch == "pr-assets":
        raise ValueError("publish images from the task branch")
    destinations = {path: f"{branch}/{Path(path).name}" for path in paths}
    if len(set(destinations.values())) != len(destinations):
        raise ValueError("local images must have distinct filenames")
    blobs = {dest: git("hash-object", "-w", "--stdin", data=Path(path).read_bytes())
             .stdout.strip().decode() for path, dest in destinations.items()}

    def remote_head():
        output = git_text("ls-remote", "--refs", "--", remote, ASSETS_REF, config=config)
        return output.partition("\t")[0]

    parent = remote_head()
    for _ in range(3):
        if parent:
            git("fetch", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules",
                "--", remote, parent, config=config)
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
        result = git("push", "--", remote, f"{sha}:{ASSETS_REF}", config=config, check=False)
        if not result.returncode:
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

    comparisons = []
    singles = []
    for label, left, right in rows:
        if pack and not (left and right):
            column = columns[0] if left else columns[1]
            caption = cell(f"{label} ({column})")
            singles.append(f"{caption}<br>{image(left or right, label)}")
        else:
            comparisons.append(f"| {cell(label)} | {image(left, label)} | {image(right, label)} |")
    lines = []
    if comparisons:
        lines += [f"| View | {cell(columns[0])} | {cell(columns[1])} |", "| --- | --- | --- |"]
        lines += comparisons
    if singles:
        if lines:
            lines.append("")
        lines += ["| Image 1 | Image 2 |", "| --- | --- |"]
        for index in range(0, len(singles), 2):
            right = singles[index + 1] if index + 1 < len(singles) else ""
            lines.append(f"| {singles[index]} | {right} |")
    return "\n".join(lines) + "\n"


def heading_offset(body, heading):
    matches = []
    fence = None
    comment = False
    offset = 0
    for line in body.splitlines(keepends=True):
        offset += len(line)
        content = line.rstrip(b"\r\n")
        marker = FENCE.fullmatch(content) if not comment else None
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = None
        elif marker and (marker[1][0:1] == b"~" or b"`" not in marker[2]):
            fence = marker[1]
        else:
            unindented = content.lstrip(b" ")
            if not comment and len(content) - len(unindented) <= 3 and unindented.rstrip() == heading:
                matches.append(offset)
            for token in re.findall(rb"<!--|-->", content):
                comment = token == b"<!--"
    if len(matches) != 1:
        raise ValueError("--section must match exactly one heading outside fenced code and comments")
    return matches[0]


def body_edit(body, initialize, heading):
    starts, ends = body.count(START), body.count(END)
    if starts == ends == 0:
        if not initialize:
            raise ValueError("the PR body has no media markers; use --init to insert them")
        offset = heading_offset(body, heading.encode()) if heading else len(body)
        newline = b"\r\n" if body[:offset].endswith(b"\r\n") else b"\n"
        leading = newline if offset else b""
        if offset and not body[:offset].endswith(b"\n"):
            leading += newline
        return offset, offset, newline, leading + START + newline * 2, newline + END + newline * 2

    start = re.search(rb"^" + START + rb"(\r?\n)", body, re.MULTILINE)
    end = re.search(rb"^" + END + rb"(?:\r?\n|\Z)", body, re.MULTILINE)
    if starts != 1 or ends != 1 or not start or not end or start.end() > end.start():
        raise ValueError("the PR body must contain one ordered pair of standalone media markers")
    if initialize:
        raise ValueError("the PR body already has media markers; omit --init to update them")
    newline = start[1]
    return start.end(), end.start(), newline, newline, newline


def replace_body(path, updated):
    with tempfile.TemporaryDirectory(prefix=".pr-media-", dir=path.parent) as directory:
        replacement = Path(directory) / "body"
        replacement.write_bytes(updated)
        shutil.copymode(path, replacement)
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
    parser.add_argument("--remote-url", help="explicit destination for publishing")
    parser.add_argument("--url-base", help="URL prefix immediately before the commit SHA")
    parser.add_argument("--row", nargs=3, action="append", required=True,
                        metavar=("LABEL", "LEFT", "RIGHT"), help="use an empty string for no image")
    parser.add_argument("--columns", nargs=2, default=("Before", "After"), metavar=("LEFT", "RIGHT"))
    parser.add_argument("--pack-singles", action="store_true", help="pair adjacent single-image rows")
    parser.add_argument("--width", type=int, default=360)
    parser.add_argument("--body", type=Path)
    parser.add_argument("--init", action="store_true", help="insert a media block in --body")
    parser.add_argument("--section", help='insert after this heading with --init, e.g. "## Screenshots"')
    args = parser.parse_args()
    if args.width < 1:
        parser.error("--width must be positive")
    if args.init and args.body is None:
        parser.error("--init requires --body")
    if args.section is not None and not args.init:
        parser.error("--section requires --init")
    if args.section is not None and not re.fullmatch(r"#{1,6}[ \t]+\S.*", args.section):
        parser.error("--section must be an ATX heading, e.g. '## Screenshots'")
    if args.remote_url and not args.publish:
        parser.error("--remote-url requires --publish")
    if any(not label.strip() or not (left or right) for label, left, right in args.row):
        parser.error("each row needs a label and at least one image")
    if any(not column.strip() for column in args.columns):
        parser.error("column names must not be empty")

    try:
        if args.body is not None:
            args.body = args.body.resolve()
            body = args.body.read_bytes()
            start, end, newline, leading, trailing = body_edit(body, args.init, args.section)
        if args.publish:
            remote, remote_url, config = publishing_remote(args.remote, args.remote_url)
        else:
            remote_url = "" if args.url_base else git_text("remote", "get-url", "--", args.remote)
        base = url_base(remote_url, args.private, args.url_base)
        paths = dict.fromkeys(path for _, left, right in args.row for path in (left, right) if path)
        sha, destinations = (publish(remote, config, paths) if args.publish
                             else committed_paths(args.sha, paths))
        suffix = "?raw=true" if args.private else ""
        urls = {path: f"{base}/{sha}/{quote(dest)}{suffix}" for path, dest in destinations.items()}
        table = media_table(args.row, args.columns, urls, args.width, args.pack_singles)
        if args.body is not None:
            content = leading + table.encode().replace(b"\n", newline) + trailing
            updated = body[:start] + content + body[end:]
            if updated != body:
                replace_body(args.body, updated)
        print(table, end="")
    except (OSError, ValueError) as error:
        parser.exit(1, f"pr-media: {error}\n")


if __name__ == "__main__":
    main()
