#!/usr/bin/env python3
"""Print the pull request statistics block for BASE...HEAD; Git supplies every number.

Lines are counted per code area. A project declares its areas in a rules file (--areas FILE):
one rule per line, `PATTERN AREA`, first match wins, `*` also matches `/`, `#` starts a comment.
Areas appear in the table in the order the file first names them; a changed path that matches no
rule is refused. Without --areas the built-in rules below split tests, documentation, translations
and code. To cover a new translation layout, see TRANSLATION_FILES and TRANSLATION_FOLDERS.
"""
import argparse
import collections
import fnmatch
import re
import subprocess
import sys

# Add a translation layout here if the path alone proves it, with a case in tests/test_pr_stats.py.
TRANSLATION_FILES = (
    "*.strings", "*.stringsdict", "*.xcstrings",  # Apple
    "*/values/*strings*.xml", "*/values-*/*strings*.xml",  # Android, Compose Multiplatform
    "*/values/*plurals*.xml", "*/values-*/*plurals*.xml",
    "*/messages.properties", "*/messages_*.properties",  # Java, Spring
    "*.po", "*.pot", "*.xlf", "*.xliff", "*.resw",  # gettext, XLIFF, Windows
)
# Otherwise add its folder here, with its file types. Such a file also needs a language in its name
# or in a folder below, so i18n/index.ts, i18n/config.json and i18n/package.json stay code.
TEXT_TYPES = ("json", "json5", "yml", "yaml", "toml", "properties", "ini", "csv", "xml", "arb", "ftl")
TRANSLATION_FOLDERS = {
    **dict.fromkeys(("i18n", "l10n", "locale", "locales", "_locales", "language", "translation", "translations",
                     "localization", "localizations", "localisation", "localisations"), (*TEXT_TYPES, "ts")),
    "lang": (*TEXT_TYPES, "ts", "php"),  # Laravel keeps its texts in PHP arrays.
    **dict.fromkeys(("fastlane/metadata", "metadata/android", "play/listings", "play/release-notes"), ("txt",)),
}
# Data about the texts, for example their languages, may be in one of these folders, or in the one below.
COMPANION_FOLDERS = (*TRANSLATION_FOLDERS, "languages")
# ISO 639-1, then the three-letter codes that projects use.
LANGUAGES = frozenset("""
    aa ab ae af ak am an ar as av ay az ba be bg bh bi bm bn bo br bs ca ce ch co cr cs cu cv cy da de dv dz ee
    el en eo es et eu fa ff fi fj fo fr fy ga gd gl gn gu gv ha he hi ho hr ht hu hy hz ia id ie ig ii ik in io
    is it iu iw ja ji jv ka kg ki kj kk kl km kn ko kr ks ku kv kw ky la lb lg li ln lo lt lu lv mg mh mi mk ml
    mn mr ms mt my na nb nd ne ng nl nn no nr nv ny oc oj om or os pa pi pl ps pt qu rm rn ro ru rw sa sc sd se
    sg sh si sk sl sm sn so sq sr ss st su sv sw ta te tg th ti tk tl tn to tr ts tt tw ty ug uk ur uz ve vi vo
    wa wo xh yi yo za zh zu
    arz ast azb bar ber bqi ceb chr ckb cnr csb dsb fil fur gsw haw hin hsb kab kmr lad lzh mai mni mnw nan nds nqo
    pap pcm ry sah sat scn sco sma smj sme szl tai tlh tok tzm vec yue zgh
""".split())
WIDESPREAD = frozenset("en de es fr ja ko pl pt ru uk zh".split())
# A language tag: de, pt-BR, pt-rBR, zh_Hans_CN, es-419, b+sr+Latn.
TAG = r"(?:b\+)?[a-z]{2,3}(?:[-_+](?:r?[A-Z]{2}|[a-z]{2}|[A-Z][a-z]{3}|[0-9]{3}))*"
DEFAULT_RULES = (
    ("tests", ("test/*", "tests/*", "*/test/*", "*/tests/*", "__tests__/*", "*/__tests__/*",
               "spec/*", "*/spec/*", "*/androidTest/*", "*_test.*", "*-test.*", "*.test.*",
               "*_spec.*", "*.spec.*", "test_*", "*/test_*", "*_tests.*", "*Test.*", "*Tests.*")),
    ("documentation", ("docs/*", "doc/*", "*.md", "*.rst", "*.adoc", "LICENSE*")),
    ("translations", ()),  # Split off code by translation_test().
    ("code", ("*",)),
)


def language(tag):
    """The language code of a tag, or None if the text is not a known language."""
    code = re.split("[-_+]", tag.removeprefix("b+"))[0]
    return code if code in LANGUAGES and re.fullmatch(TAG, tag) else None


def in_translation_folder(path):
    folder, _, name = f"/{path}".rpartition("/")
    stem, _, extension = name.rpartition(".")
    for known, extensions in TRANSLATION_FOLDERS.items():
        _, found, below = f"{folder}/".lower().partition(f"/{known}/")
        if found and extension in extensions:
            suffix = re.fullmatch(rf".*?[-_.]({TAG})", stem)
            folders = folder[len(folder) + 1 - len(below):].split("/")
            return any(map(language, [*folders, stem, suffix[1] if suffix else ""]))
    return False


def companion_slot(path):
    """(path without folder and language, whether it has a language) for a file directly in a folder of texts.

    languages/a.json and translations/en/a.json have the same slot: the first belongs to the second.
    """
    *folders, name = path.split("/")
    tagged = bool(folders) and language(folders[-1]) is not None
    known = folders[:-1] if tagged else folders
    if known and name.rpartition(".")[2] in TEXT_TYPES:
        if known[-1].lower() in (TRANSLATION_FOLDERS if tagged else COMPANION_FOLDERS):
            return (*known[:-1], name), tagged
    return None, False


def language_slots(path):
    """(path with the language cut out, language tag) pairs; the tag of a source text may be ""."""
    *folders, name = path.split("/")
    stem, _, extension = name.rpartition(".")
    if extension in (*TEXT_TYPES, "txt"):
        parts = [*folders, stem] if extension != "txt" else folders  # words/de.txt is often a word list.
        for index, part in enumerate(parts):
            if re.fullmatch("[a-z]{2}", part) or language(part):
                yield ("tag", *parts[:index], None, *parts[index + 1:], extension), part
    separator = {"properties": "_", "resx": "."}.get(extension)
    if separator:  # app.properties and app_de.properties, Form.resx and Form.de.resx
        yield ("suffix", *folders, stem, extension), ""
        suffix = re.fullmatch(rf"(.+?){re.escape(separator)}({TAG})", stem)
        if suffix and (len(suffix[2]) == 2 or language(suffix[2])):
            yield ("suffix", *folders, suffix[1], extension), suffix[2]
    if folders and fnmatch.fnmatchcase(name, "*arrays*.xml"):  # Android: values and values-de
        values, _, tag = folders[-1].partition("-")
        if values == "values" and (not tag or language(tag)):
            yield ("values", *folders[:-1], name), tag


def is_fixture(path):
    return any(part.lower() == "fixtures" or part.endswith(("Test", "Tests")) for part in path.split("/")[:-1])


def translation_test(paths):
    """A test for paths that are "code" by DEFAULT_RULES; `paths` are all files of the project.

    Where neither TRANSLATION_FILES nor TRANSLATION_FOLDERS decide, the other files do. "de.json"
    or "de/a.json" alone may be a country, a word or a package. It is a translation if the same file
    exists in another language, a widespread one is among them, and no two-letter name in that place
    is something else: fr.json beside gf.json is a list of countries. A source text without a language
    in its name, such as app.properties, stands for a widespread language. A file without a language in
    a folder of texts counts with them if a file of its name is translated: see companion_slot().
    """
    tags = collections.defaultdict(set)
    for path in paths:
        for slot, tag in language_slots(path):
            tags[slot].add(tag)
    translated = {slot for slot, tagged in map(companion_slot, paths) if tagged}

    def is_set(found):
        codes = {language(tag) if tag else "en" for tag in found}
        return len(found) > 1 and None not in codes and bool(codes & WIDESPREAD)

    def is_translation(path):
        return not is_fixture(path) and (
            any(fnmatch.fnmatchcase(f"/{path}", pattern) for pattern in TRANSLATION_FILES)
            or in_translation_folder(path)
            or companion_slot(path)[0] in translated
            or any(is_set(tags[slot]) for slot, _ in language_slots(path)))

    return is_translation


def load_rules(path, refusals):
    """[(area, patterns)] in first-appearance order of areas, preserving rule order."""
    try:
        with open(path, encoding="utf-8") as file:
            text = file.read()
    except OSError as error:
        refusals.append(f"cannot read --areas {path}: {error.strerror}")
        return None
    rules = []
    for number, line in enumerate(text.splitlines(), 1):
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        pattern, _, area = line.partition(" ")
        area = " ".join(area.split())
        if not area:
            refusals.append(f"{path}:{number}: a rule is PATTERN AREA")
            continue
        rules.append((area, (pattern,)))
    if not rules:
        refusals.append(f"{path} has no rules")
    return rules


def areas_of(rules):
    return list(dict.fromkeys(name for name, _ in rules))


def area(rules, path):
    for name, patterns in rules:
        if any(fnmatch.fnmatchcase(path, pattern) for pattern in patterns):
            return name
    return None


def one_line(text):
    return " ".join(text.split()).replace("|", "\\|")


def pairs(values, label, refusals):
    result = {}
    for value in values:
        name, separator, text = value.partition("=")
        if not separator or not one_line(name) or not one_line(text):
            refusals.append(f"{label} must be NAME=TEXT: {one_line(value)!r}")
        elif one_line(name) in result:
            refusals.append(f"duplicate {label} name {one_line(name)!r}")
        else:
            result[one_line(name)] = one_line(text)
    return result


def git(*arguments):
    result = subprocess.run(["git", *arguments], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return result.stdout if result.returncode == 0 else None


def is_typescript(path, base):
    """Whether a .ts file is not a Qt translation, which is XML of the type TS."""
    commits = ("HEAD", (git("merge-base", base, "HEAD") or "").strip())  # The second has deleted files.
    return not any(git("grep", "-l", "<!DOCTYPE TS>", commit, "--", f":(top,literal){path}") for commit in commits)


def numstat(rules, base, built_in=False):
    """Lines per area over base...HEAD, plus unclassified paths; None if Git cannot diff."""
    output = git("diff", "--numstat", "-z", "-M", f"{base}...HEAD")
    if output is None:
        return None, []
    totals = {name: [0, 0] for name in areas_of(rules)}
    changes, unclassified, fields, index = [], [], output.split("\0"), 0
    while index < len(fields) and fields[index]:
        added, removed, path = fields[index].split("\t", 2)
        index += 1
        if path == "":  # A rename lists its old and new paths as separate fields.
            path, index = fields[index + 1], index + 2
        changes.append((added, removed, path))
    if built_in:
        files = (git("ls-tree", "-r", "-z", "--name-only", "--full-tree", "HEAD") or "").split("\0")
        is_translation = translation_test({*files, *(path for _, _, path in changes)})
    for added, removed, path in changes:
        name = area(rules, path)
        if built_in and name == "code" and is_translation(path):
            name = "code" if path.endswith(".ts") and is_typescript(path, base) else "translations"
        if name is None:
            unclassified.append(path)
            continue
        totals[name][0] += 0 if added == "-" else int(added)
        totals[name][1] += 0 if removed == "-" else int(removed)
    return totals, unclassified


def render(head, totals, review_cycles, checks, purposes):
    lines = ["### Statistics", "", f"Computed for `{head}`.", "",
             "| Area | Added | Removed | Purpose |", "| --- | ---: | ---: | --- |"]
    lines += [f"| {name} | {added} | {removed} | {purposes.get(name, '')} |"
              for name, (added, removed) in totals.items() if added or removed]
    lines += [f"| total | {sum(v[0] for v in totals.values())} | {sum(v[1] for v in totals.values())} | |",
              "", f"Review cycles: {review_cycles}", "", "Checks:"]
    lines += [f"- {name}: {url}" for name, url in checks.items()] or ["- none"]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", required=True, help="base ref, for example origin/master")
    parser.add_argument("--areas", help="the project's area rules file; built-in rules without it")
    parser.add_argument("--review-cycles", required=True)
    parser.add_argument("--check", action="append", default=[], help="NAME=run URL; repeatable")
    parser.add_argument("--purpose", action="append", default=[], help="AREA=one-line purpose; repeatable")
    args = parser.parse_args(argv)
    refusals = []
    rules = load_rules(args.areas, refusals) if args.areas else list(DEFAULT_RULES)
    if not args.review_cycles.isdigit():
        refusals.append("--review-cycles must be a non-negative integer")
    checks = pairs(args.check, "--check", refusals)
    refusals += [f"--check {name} needs an https URL" for name, url in checks.items() if not url.startswith("https://")]
    purposes = pairs(args.purpose, "--purpose", refusals)
    if rules:
        refusals += [f"unknown --purpose area {name!r}" for name in purposes if name not in areas_of(rules)]
    status = git("status", "--porcelain", "--untracked-files=normal")
    if status is None or status.strip():
        refusals.append("working tree is not clean; statistics describe committed HEAD only")
    head = (git("rev-parse", "--verify", "HEAD^{commit}") or "").strip()
    totals = None
    if not head or git("rev-parse", "--verify", "--quiet", f"{args.base}^{{commit}}") is None:
        refusals.append(f"cannot resolve HEAD and base {one_line(args.base)!r}")
    elif rules:
        totals, unclassified = numstat(rules, args.base, built_in=not args.areas)
        if totals is None:
            refusals.append(f"cannot diff {one_line(args.base)}...HEAD")
        refusals += [f"unclassified path {path!r}; add an area rule" for path in unclassified]
        refusals += [f"missing --purpose for changed area {name!r}" for name, lines in (totals or {}).items()
                     if any(lines) and name not in purposes]
    if refusals:
        for reason in refusals:
            print(f"pr-stats: refused: {reason}", file=sys.stderr)
        return 1
    sys.stdout.write(render(head, totals, args.review_cycles, checks, purposes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
