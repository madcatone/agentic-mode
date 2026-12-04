#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Executable documentation-consistency gate (project-agnostic framework).

Prose checklists spread across README / AGENTS / docs tend to drift out of
sync -- the same test command written six different ways, a neutrality
checklist that nobody runs, requirement IDs that skip a number. This script
turns those checks into an executable gate so CI can catch doc rot on every
merge / pull request.

Everything project-specific (ID prefix, doc file names, bilingual headings,
entry points, command rules, deny words, URL allowlist) lives in an external
JSON config -- the framework code below never changes between projects. Copy
this file to ``scripts/check_agentic_docs.py`` in any repo, drop a
``agentic-mode/config.json`` next to it, and run::

    python3 scripts/check_agentic_docs.py --config agentic-mode/config.json

Each finding is printed as::

    <file>:<line>: [<category>] <message>

Exit status is ``0`` when nothing is found and ``1`` when there is at least one
finding (``2`` for a hard error such as a bad config or I/O failure). A
trailing summary reports the finding count per category.

Check categories
----------------
1. ``id-continuity`` -- in the configured requirements doc: ``<prefix>-NNN``
   IDs must be duplicate-free and gap-free from min to max. IDs cited in every
   other governed prose doc must exist in the requirements doc (the
   requirements doc itself is the definition site and is skipped). When
   ``bilingual.enabled`` is true the two language regions must additionally
   carry identical ID sets; when false, no bilingual structure is required.
2. ``command-consistency`` -- each rule in ``checks.commands`` requires its
   ``run`` string to appear verbatim (inside a fenced code block or inline
   code) in every doc named by ``must_appear_in``. The match is
   identifier-bounded on both edges (leading and trailing reject
   ``[A-Za-z0-9_]`` and ``-``): a longer token that merely contains the
   ``run`` string (``build-all`` for ``build``, ``unit-test`` for ``test``)
   does not satisfy the rule. A target declared as an explicit ``null``
   under ``docs`` (e.g. the exempted surface doc) is skipped: no command can
   be required to appear in a doc the project deliberately does not use.
3. ``neutrality`` -- deny-listed words (config ``deny_words`` plus, when
   ``harness_neutrality.enabled``, a conservative built-in harness deny list)
   are flagged in prose only: lines inside a fenced code block are skipped
   and inline code spans are blanked before matching, so a CSS ``cursor``
   property inside a code sample is not a harness reference. Backtick and
   tilde fences are both recognized, at any indentation (deliberately wider
   than CommonMark's three-space indent cap, so code samples nested in lists
   keep their exemption); a closing fence must repeat the opening fence's
   character and may be followed only by spaces and tabs. The widening
   cuts both ways: prose between a stray deeply indented, balanced fence
   pair is silently exempt from the scan -- balanced fences raise no
   finding. Treat an unexpected exemption as a cue to look for stray
   indented fences. One ``scan_fences`` state
   machine feeds the deny-word scan, the command-span collection, and fence
   parity alike. A governed doc whose fence scan ends inside a block (an
   unclosed backtick or tilde fence) is flagged at the opening fence line:
   an unclosed fence would make the deny-word scan of the remainder
   unreliable. The remaining sweeps scan the
   full line including code: when ``url_allowlist`` is non-empty, http(s) URLs
   whose host is not on the allowlist; plus two opt-in leak sweeps --
   ``checks.forbid_ipv4`` flags IPv4 literals outside ``checks.ipv4_allowlist``
   (default loopback / any-address), and ``checks.forbid_local_paths`` flags
   single-machine absolute paths (``~/.`` , ``/Users/`` , ``/home/``).
4. ``line-limit`` -- per-file maximum line counts from ``checks.line_limits``.
   A limit whose key resolves to no file -- ``agents`` left ``null`` while
   ``line_limits.agents`` is set -- is itself a ``line-limit`` finding.
5. ``entrypoint`` -- each path in ``checks.entrypoints`` must exist; ``.py``
   files are additionally byte-compiled with ``py_compile``.
6. ``doc-presence`` -- every path declared under ``docs`` must exist (a value
   of ``null`` means "not used by this project" and is skipped). A key absent
   from ``docs`` entirely is not scanned by any check -- a ``must_appear_in``
   rule naming such a key raises a ``command-consistency`` finding instead.
   When ``checks.require_resident_docs`` is on, a ``SELF-TEST.md`` must also exist
   in the directory holding the config file.
7. ``iteration-continuity`` -- opt-in via ``checks.iteration_history.enabled``.
   Inside the requirements doc's Iteration History section (heading configurable
   via ``checks.iteration_history.heading``, default ``Iteration History``) the
   ``N.`` numbered entries must start at 1 (in document order) and be
   duplicate-free and gap-free; when bilingual, each language region's history
   is checked independently.
8. ``ci-runners`` -- opt-in via config ``ci.runners``. A governed doc's
   ``<!-- ci-runners: ... -->`` marker (comma-separated runner names; prose
   lines only -- fenced code and inline code spans are exempt) must list
   exactly the runners the
   config declares. When ``ci.runners`` is declared non-empty, at least one
   marker must exist (the finding anchors to the workflow doc, or the readme);
   a marker when config declares no runners is flagged as well.
9. ``path-crossref`` -- on by default via ``checks.path_crossref`` (an
   explicit ``enabled: false`` switches it off), scoped to the ``docs`` keys
   listed in ``checks.path_crossref.docs`` (default ``index`` / ``readme`` /
   ``agents`` -- the resident docs a newcomer reads first). Every
   repo-relative path such a doc cites -- in inline code or plain prose, but
   never inside a fenced block, an HTML comment, a URL, or after ``~`` /
   ``/`` / ``.`` -- must exist under the repo root, and a ``file.md#anchor``
   citation must match a heading of that file (both sides slugified the way
   link anchors are: lower-cased, punctuation dropped, spaces as hyphens).
   Fenced code is exempt wholesale (sample commands cite ``<placeholders>``
   and ``../``-style paths that are not repo-relative citations), lines
   carrying the allow marker are exempt, and
   ``checks.path_crossref.allow`` exempts cited paths by glob -- a bare
   file-name citation such as ``config.json``, a deliberately absent hygiene
   target such as ``tasks.json``, or a doc the project keeps no copy of.
   A multi-segment token without an extension or trailing slash (``and/or``,
   ``merge/pull``) is not a citation in plain prose; in inline code it is,
   because a backticked token is a deliberate citation.

Config validation
-----------------
Before any check runs, the config itself is validated; a violation exits ``2``
with a message naming the offending key and an honest remedy:

- Every field the checker reads must carry the right type: ``docs`` values are
  strings or ``null``, ``checks.line_limits`` values are integers, list fields
  are lists of strings, the ``enabled`` / ``forbid_*`` /
  ``require_resident_docs`` switches are actual booleans (a truthy ``"false"``
  string cannot flip an opt-in check on, and a falsy ``false`` cannot silently
  stand in for an empty list), and
  ``project.type`` is one of ``cli`` / ``library`` / ``web-service`` /
  ``docs-only``. A wrong type is
  an error -- never a silent coercion and never a traceback. A ``null`` on an
  optional field means "not provided": the optional list fields and the
  ``harness_neutrality`` / ``iteration_history`` / ``path_crossref`` objects
  fall back to their built-in default (empty lists and disabled objects --
  except ``checks.ipv4_allowlist``, whose default is the built-in loopback /
  any-address allowlist, and ``checks.path_crossref``, whose default is
  *enabled*, scanning the three resident-doc keys), and the string fields with
  a built-in default
  (``iteration_history.heading``, ``bilingual.primary_heading`` /
  ``secondary_heading``) take that default. A ``null`` on a structural section
  (``docs``, ``id``, ``bilingual``, ``checks``, ``project``, ``line_limits``,
  ``commands``) is itself a type error.
- An active check's dependent doc must be declared under ``docs`` (a missing
  key or ``null`` never silently disables a check): ``id-continuity`` requires
  ``requirements``, ``validation``, and the observable-surface doc selected by
  ``project.type`` -- ``cli`` / ``web-service`` require ``user_guide``,
  ``library`` requires ``api_reference``, and ``docs-only`` requires neither
  (no surface doc; REQUIREMENTS carries the surface). The surface doc admits
  exactly one explicit exemption: declaring it as ``null`` (the key present,
  value ``null``) is the Lite-profile opt-out -- the doc is deliberately
  absent, so doc-presence skips it, cross-doc references do not scan it, and a
  command rule's ``must_appear_in`` target naming it withdraws. A merely
  *missing* surface key (and a ``null`` on any other dependency) remains an
  error. An absent
  ``project.type`` takes the strict reading (a surface project, so
  ``user_guide``); ``iteration-continuity``
  (when enabled) requires ``requirements``. With
  ``checks.require_resident_docs`` on -- a boolean, default ``false``, so a
  config written before the switch existed still passes -- ``index``,
  ``readme``, and ``agents`` must be declared as non-empty paths.
  Checks without a disable switch say the path must be declared;
  ``iteration-continuity`` offers its ``enabled: false`` switch instead, and
  the resident-docs dependency offers ``checks.require_resident_docs: false``.

The marker ``agentic-gate: allow`` exempts a line's *content* from every
text-scanning check, so rule/spec docs can quote a bad example on purpose.
It does not exempt fence structure: a fence line carrying the marker still
opens or closes a code block -- for the fence-parity finding, the
inside/outside state, and command-span collection alike -- so a marked fence
left unclosed is flagged exactly like an unmarked one.

Pure standard library, Python 3.8+.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import py_compile
import re
import sys
from typing import Dict, List, NamedTuple, Optional, Sequence, Set, Tuple


SCHEMA_VERSION = 1

# Line-level exemption marker. Any line containing this substring is skipped by
# every text-scanning check, so rule/spec docs can show a bad example on
# purpose.
ALLOW_MARKER = "agentic-gate: allow"

# Conservative built-in harness deny list, enabled via
# ``checks.harness_neutrality.enabled``. Kept deliberately narrow to avoid
# false positives: harness product names, model family names, and a couple of
# harness-proprietary tool names. Bare generic words like "agent" are
# intentionally NOT here. Matching is case-insensitive with word boundaries and
# is exemptible via ALLOW_MARKER; ``extra_deny`` extends the list per project.
HARNESS_DENY_WORDS: Tuple[str, ...] = (
    "claude code",
    "claude-code",
    "anthropic",
    "openai",
    "chatgpt",
    "copilot",
    "cursor",
    "windsurf",
    "codeium",
)

# Doc keys whose file paths are subject to text scanning / command lookup.
# ``architecture`` is excluded because it is JSON, not prose.
PROSE_DOC_KEYS: Tuple[str, ...] = (
    "index",
    "readme",
    "agents",
    "requirements",
    "user_guide",
    "api_reference",
    "validation",
    "workflow",
)

# Absolute http(s) URL; capture the host portion.
URL_RE = re.compile(r"https?://([^/\s)\"'`>\]]+)")

# IPv4 literal (validated for octet range at match time). Used only when
# ``checks.forbid_ipv4`` is enabled.
IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

# Single-machine absolute paths: ``~/.`` , ``/Users/...`` , ``/home/...``. Used
# only when ``checks.forbid_local_paths`` is enabled.
LOCAL_PATH_RE = re.compile(
    r"(?:(?<![\w/])~/\.[^\s)\"'`]*|(?<![\w])/(?:Users|home)/[^\s)\"'`]*)"
)

# A fence line: any leading whitespace, then a run of three or more backticks
# or tildes. Group 1 is the fence run; group 2 is the rest of the line -- an
# opening fence's info string there, while a closing fence may be followed
# only by spaces and tabs (the allow marker excepted: it exempts content
# only, never fence structure). Indentation is deliberately wider than
# CommonMark's three-space cap: a fence nested inside a list still counts, so
# code samples nested in lists keep their exemption.
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")

# Neutral IPv4 literals that never trip ``forbid_ipv4`` (loopback / any-address).
DEFAULT_IPV4_ALLOWLIST: Tuple[str, ...] = ("127.0.0.1", "0.0.0.0")

# Iteration-history numbered item: a line that begins with ``N.`` followed by
# whitespace. Used only when ``checks.iteration_history.enabled`` is true.
ITER_ITEM_RE = re.compile(r"^\s*(\d+)\.\s")


class Finding(NamedTuple):
    path: str          # repo-relative path for display
    line: int          # 1-based line number (0 when file-scoped)
    category: str
    message: str


# ---------------------------------------------------------------------------
# Config loading
# ---------------------------------------------------------------------------
class ConfigError(Exception):
    """Raised when the config file is missing, malformed, or wrong schema."""


def load_config(config_path: str) -> Dict:
    """Load and lightly validate the JSON config.

    Missing optional keys are tolerated (callers use ``.get`` with defaults);
    a mismatched ``schema_version`` is a hard error so a v2 config never runs
    silently under v1 logic.
    """
    try:
        with open(config_path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise ConfigError(f"config not found: {config_path}") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"config is not valid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise ConfigError("config root must be a JSON object")

    version = data.get("schema_version")
    if version != SCHEMA_VERSION:
        raise ConfigError(
            f"unsupported schema_version {version!r}; this checker handles "
            f"version {SCHEMA_VERSION}"
        )
    return data


def doc_paths(config: Dict) -> Dict[str, Optional[str]]:
    """Return the ``docs`` mapping (doc key -> repo-relative path or None)."""
    docs = config.get("docs", {})
    return docs if isinstance(docs, dict) else {}


def resolve(root: str, rel_path: Optional[str]) -> Optional[str]:
    """Join a repo-relative path onto ``root`` (None passes through)."""
    if not rel_path:
        return None
    return os.path.join(root, rel_path)


def validate_config(config: Dict) -> None:
    """Raise ConfigError (exit 2) on config errors a run must not survive.

    Two families of error are caught here, both of which used to degrade a
    run silently:

    - Undeclared dependencies: an active check whose dependent doc is not
      declared under ``docs`` (missing key or ``null``) used to skip the whole
      check and the run still exited 0 -- dropping ``docs.requirements``
      silently disabled id-continuity and iteration-continuity, degrading the
      gate to doc-presence-only. Dependencies: id-continuity -> requirements,
      validation, and the surface doc selected by ``project.type`` (cli /
      web-service -> user_guide, library -> api_reference, docs-only -> none);
      iteration-continuity (when enabled) -> requirements; doc-presence
      (resident docs) (when ``checks.require_resident_docs`` is on) -> index,
      readme, agents. ``docs-only``
      projects have no observable-surface doc (REQUIREMENTS carries the
      surface), so neither surface key is required for them; an absent
      ``project.type`` takes the strict reading (a surface project, so
      ``user_guide``), so the dependency stays. A *declared*
      doc that cannot be read remains skippable inside the checks themselves;
      doc-presence reports it as a finding. The type-selected surface doc
      alone accepts an explicit ``null`` (key present, value ``null``) as the
      Lite-profile exemption -- it withdraws doc-presence, cross-doc
      references, and command-consistency targets for that doc; a missing
      surface key, and a ``null`` on every other dependency, stay errors.
    - Type errors: a wrongly typed field the checker reads used to crash with
      a traceback (exit 1), be coerced silently (``int(limit)`` accepted
      ``"200"``; a falsy ``must_appear_in`` / ``deny_words`` silently became
      an empty list and switched a check off), or flip an opt-in check on (a
      truthy ``"false"`` string). Every read field is type-checked on its
      *raw* value, before any ``or`` default is applied.

    Remedies stay honest: only checks that actually have a disable switch
    suggest one (iteration-continuity, doc-presence (resident docs)); the rest
    say the path must be declared.

    A ``null`` on an optional field means "not provided": the optional list
    fields and the ``harness_neutrality`` / ``iteration_history`` objects fall
    back to their built-in default (empty lists and disabled objects --
    except ``checks.ipv4_allowlist``, whose default is the built-in loopback /
    any-address allowlist), and the string fields with a built-in default
    (``iteration_history.heading``, ``bilingual.primary_heading`` /
    ``secondary_heading``) are normalized to that default here, so no later
    read ever sees ``None`` where a string is expected. A ``null`` on a
    structural section (``docs``, ``id``, ``bilingual``, ``checks``,
    ``project``, ``line_limits``, ``commands``) is rejected as a type error,
    like any other wrong type.
    """
    version = config.get("schema_version")
    if not isinstance(version, int) or isinstance(version, bool):
        raise ConfigError("config field schema_version must be an integer")

    for section in ("docs", "id", "bilingual", "checks", "project"):
        if section in config and not isinstance(config[section], dict):
            raise ConfigError(f"config field {section} must be an object")

    docs = doc_paths(config)
    checks = config.get("checks", {})

    # project.type selects the observable-surface doc (strict enum): cli /
    # web-service -> user_guide, library -> api_reference, docs-only -> none
    # (REQUIREMENTS carries the surface). The dependency rule below follows
    # this mapping; an absent type takes the strict reading (a surface
    # project, so user_guide).
    project = config.get("project") or {}
    ptype = project.get("type")
    if ptype is not None and (
        not isinstance(ptype, str)
        or ptype not in ("cli", "library", "web-service", "docs-only")
    ):
        raise ConfigError(
            "config field project.type must be one of: "
            "cli, library, web-service, docs-only"
        )

    def require_str_list(value: object, label: str) -> None:
        if not isinstance(value, list) or not all(
            isinstance(item, str) for item in value
        ):
            raise ConfigError(f"config field {label} must be a list of strings")

    def optional_str_list(raw: object, label: str) -> None:
        # Validate the raw value. A null means "not provided" (the downstream
        # ``or`` default then applies), but any other non-list -- including a
        # falsy ``false``, which ``or`` would silently turn into ``[]`` and
        # switch the check off -- is an error.
        if raw is not None:
            require_str_list(raw, label)

    def require_bool(section: Dict, key: str, label: str) -> None:
        # A truthy non-bool such as the string "false" would flip an opt-in
        # check on; a falsy non-bool such as 0 would silently switch it off.
        value = section.get(key)
        if value is not None and not isinstance(value, bool):
            raise ConfigError(f"config field {label} must be a boolean")

    # Type checks on every field the checker reads.
    for key, value in docs.items():
        if value is not None and not isinstance(value, str):
            raise ConfigError(f"config field docs.{key} must be a string or null")

    prefix = config.get("id", {}).get("prefix", "")
    if not isinstance(prefix, str):
        raise ConfigError("config field id.prefix must be a string")

    bilingual = config.get("bilingual") or {}
    require_bool(bilingual, "enabled", "bilingual.enabled")
    for key, default in (("primary_heading", "## English"),
                         ("secondary_heading", "## 繁體中文")):
        value = bilingual.get(key)
        if value is not None and not isinstance(value, str):
            raise ConfigError(
                f"config field bilingual.{key} must be a string or null"
            )
        if value is None:
            bilingual[key] = default  # null == not provided -> default

    limits = checks.get("line_limits", {})
    if not isinstance(limits, dict):
        raise ConfigError("config field checks.line_limits must be an object")
    for key, value in limits.items():
        if not isinstance(value, int) or isinstance(value, bool):
            raise ConfigError(
                f"config field checks.line_limits.{key} must be an integer"
            )

    commands = checks.get("commands", [])
    if not isinstance(commands, list):
        raise ConfigError("config field checks.commands must be a list")
    for index, rule in enumerate(commands):
        if not isinstance(rule, dict) or not isinstance(rule.get("run", ""), str):
            raise ConfigError(
                f"config field checks.commands[{index}].run must be a string"
            )
        optional_str_list(
            rule.get("must_appear_in"),
            f"checks.commands[{index}].must_appear_in",
        )

    optional_str_list(checks.get("deny_words"), "checks.deny_words")
    optional_str_list(checks.get("entrypoints"), "checks.entrypoints")
    optional_str_list(checks.get("url_allowlist"), "checks.url_allowlist")
    optional_str_list(checks.get("ipv4_allowlist"), "checks.ipv4_allowlist")

    ci = config.get("ci") or {}
    if not isinstance(ci, dict):
        raise ConfigError("config field ci must be an object")
    optional_str_list(ci.get("runners"), "ci.runners")
    require_bool(checks, "forbid_ipv4", "checks.forbid_ipv4")
    require_bool(checks, "forbid_local_paths", "checks.forbid_local_paths")
    require_bool(
        checks, "require_resident_docs", "checks.require_resident_docs"
    )

    harness = checks.get("harness_neutrality")
    if harness is not None and not isinstance(harness, dict):
        raise ConfigError("config field checks.harness_neutrality must be an object")
    harness = harness or {}
    require_bool(harness, "enabled", "checks.harness_neutrality.enabled")
    optional_str_list(
        harness.get("extra_deny"), "checks.harness_neutrality.extra_deny"
    )

    iter_raw = checks.get("iteration_history")
    if iter_raw is not None and not isinstance(iter_raw, dict):
        raise ConfigError("config field checks.iteration_history must be an object")
    iter_cfg = iter_raw or {}
    require_bool(iter_cfg, "enabled", "checks.iteration_history.enabled")
    heading = iter_cfg.get("heading")
    if heading is not None and not isinstance(heading, str):
        raise ConfigError(
            "config field checks.iteration_history.heading must be a string or null"
        )
    if heading is None:
        iter_cfg["heading"] = "Iteration History"  # null == not provided

    crossref = checks.get("path_crossref")
    if crossref is not None and not isinstance(crossref, dict):
        raise ConfigError("config field checks.path_crossref must be an object")
    crossref = crossref or {}
    # Default-on check: only an explicit boolean false switches it off.
    require_bool(crossref, "enabled", "checks.path_crossref.enabled")
    optional_str_list(crossref.get("docs"), "checks.path_crossref.docs")
    optional_str_list(crossref.get("allow"), "checks.path_crossref.allow")

    # Declared-dependency checks. The opt-in checks are verified first so their
    # remedy (the disable switch) is the one shown when it applies; checks
    # without a disable switch never suggest one.
    def require(key: str, check: str, remedy: str,
                null_ok: bool = False) -> None:
        # null_ok (the type-selected surface doc only): an explicit ``null``
        # -- the key present, value ``null`` -- is the Lite-profile
        # exemption, so only a missing key (or an empty string) is an error.
        # Every other dependency keeps the strict reading: ``null`` and a
        # missing key alike mean "not declared".
        value = docs.get(key)
        if null_ok:
            missing = value == "" or (value is None and key not in docs)
        else:
            missing = not value
        if missing:
            raise ConfigError(
                f"check '{check}' is active but docs.{key} is not declared; {remedy}"
            )

    if iter_cfg.get("enabled"):
        require(
            "requirements", "iteration-continuity",
            "declare it as a path, or set checks.iteration_history.enabled "
            "to false",
        )
    if checks.get("require_resident_docs"):
        for key in ("index", "readme", "agents"):
            require(
                key, "doc-presence (resident docs)",
                "declare it as a path, or set checks.require_resident_docs "
                "to false",
            )
    require(
        "requirements", "id-continuity",
        "declare it as a path (this check has no disable switch)",
    )
    # The observable-surface doc is required by project type: cli /
    # web-service -> user_guide, library -> api_reference, docs-only -> none
    # (REQUIREMENTS carries the surface). An absent type keeps the strict
    # reading (a surface project, so user_guide) -- never silently docs-only.
    # Declaring the surface key as an explicit ``null`` is the Lite-profile
    # exemption: the doc is deliberately absent, so every check that would
    # otherwise depend on it withdraws (doc presence, cross-doc references,
    # command-consistency targets). Only a *missing key* is an error.
    surface_key = {
        "library": "api_reference",
        "docs-only": None,
    }.get(ptype, "user_guide")
    if surface_key is not None:
        require(
            surface_key, "id-continuity (cross-doc references)",
            "declare it as a path, or as an explicit null for the Lite "
            "profile (a null surface doc withdraws the checks that depend "
            "on it), or set project.type to match the project (the "
            "required surface doc follows project.type; this check has no "
            "disable switch)",
            null_ok=True,
        )
    require(
        "validation", "id-continuity (cross-doc references)",
        "declare it as a path (this check has no disable switch)",
    )


# ---------------------------------------------------------------------------
# File discovery and helpers
# ---------------------------------------------------------------------------
def discover_targets(root: str, config: Dict) -> List[str]:
    """Return absolute paths of the prose docs in scope, de-duplicated.

    Scope is exactly the prose doc paths declared in the config (index,
    readme, agents, requirements, user_guide, api_reference, validation,
    workflow). Only
    existing files are returned; ``null`` / missing declarations are skipped.
    Unlike the original repo-specific version this does not walk directories
    -- the config is the single source of truth for which files are governed.
    """
    docs = doc_paths(config)
    targets: List[str] = []
    seen: Set[str] = set()
    for key in PROSE_DOC_KEYS:
        candidate = resolve(root, docs.get(key))
        if candidate and os.path.isfile(candidate) and candidate not in seen:
            seen.add(candidate)
            targets.append(candidate)
    return targets


def read_lines(path: str) -> List[str]:
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read().splitlines()


def make_rel(root: str):
    """Return a function that renders paths relative to ``root`` for display."""
    def rel(path: str) -> str:
        return os.path.relpath(path, root)
    return rel


class FenceScan(NamedTuple):
    """One pass of the fence state machine over a document.

    ``inside_flags`` marks per line whether the line is *content* inside a
    fenced code block (fence lines themselves are False). ``open_lineno`` is
    the 1-based line of the opening fence the scan ended inside of -- a fence
    left unclosed at end of file -- or None when every block closed.
    """

    inside_flags: List[bool]
    open_lineno: Optional[int]


def scan_fences(lines: Sequence[str]) -> FenceScan:
    """The single fence state machine every fence decision derives from.

    Recognition follows the CommonMark fence rules with one deliberate
    widening: a fence opens with any amount of leading whitespace followed by
    three or more backticks or tildes (CommonMark caps the indent at three
    spaces; this scan does not, so a fence nested inside a list still counts
    and code samples nested in lists keep their exemption). A backtick
    fence's info string may not itself contain a backtick. An open block is
    closed only by a fence of the *same* character, at least as long as the
    opening run, followed only by spaces and tabs -- a fence of the other
    character, a shorter run, or a run trailing anything else (even an exotic
    Unicode space) is block content. The widening cuts both ways: prose
    between a stray deeply indented, balanced fence pair is silently exempt
    from the scan -- balanced fences raise no finding. Treat an unexpected
    exemption as a cue to look for stray indented fences. The allow marker
    exempts a line's *content* only, so it is ignored for the spaces-and-tabs
    test: a marked closing fence still closes, and a marked opening fence
    left unclosed is still reported. Fence parity is this machine's terminal
    state -- the scan ended inside a block -- and the deny-word scan and the
    command-span collection read the same flags.
    """
    flags: List[bool] = []
    fence_char: Optional[str] = None
    fence_len = 0
    open_lineno: Optional[int] = None
    for lineno, line in enumerate(lines, start=1):
        match = FENCE_RE.match(line)
        if fence_char is None:
            if match is not None and (
                match.group(1)[0] == "~" or "`" not in match.group(2)
            ):
                fence_char = match.group(1)[0]
                fence_len = len(match.group(1))
                open_lineno = lineno
            flags.append(False)  # prose, or the opening fence itself
        elif (
            match is not None
            and match.group(1)[0] == fence_char
            and len(match.group(1)) >= fence_len
            and match.group(2).replace(ALLOW_MARKER, "").rstrip(" \t") == ""
        ):
            fence_char = None
            fence_len = 0
            open_lineno = None
            flags.append(False)  # the closing fence itself
        else:
            flags.append(True)  # block content
    return FenceScan(flags, open_lineno)


def in_code_block_flags(lines: Sequence[str]) -> List[bool]:
    """Return a per-line flag marking whether the line sits inside a fenced
    code block (backtick or tilde). Fence lines themselves are marked False
    so the delimiter is never treated as code content. Thin wrapper over
    ``scan_fences`` -- the one state machine behind every fence decision.
    """
    return scan_fences(lines).inside_flags


def code_spans(lines: Sequence[str]) -> List[str]:
    """Return the text of every location a command may legally live: full
    fenced-code lines plus the contents of inline ``code`` spans on any line.

    A command rule is satisfied if its ``run`` string appears verbatim inside
    one of these spans anywhere across the governed docs. Lines carrying the
    allow-marker are skipped so counter-examples do not count as fulfilment.
    """
    flags = in_code_block_flags(lines)
    spans: List[str] = []
    for idx, line in enumerate(lines):
        if ALLOW_MARKER in line:
            continue
        if flags[idx]:
            spans.append(line)
            continue
        # Inline code: everything between a pair of backticks on this line.
        for match in re.finditer(r"`([^`]+)`", line):
            spans.append(match.group(1))
    return spans


# ---------------------------------------------------------------------------
# 1. id-continuity
# ---------------------------------------------------------------------------
def _id_row_re(prefix: str) -> re.Pattern:
    """Match a requirement table row like ``| REQ-061 | ... |``.

    Anchoring to a leading table pipe (optionally preceded by whitespace)
    matches only definition rows, so prose citations such as ``(REQ-060)`` in
    an iteration-history paragraph are not miscounted as duplicate definitions.
    """
    return re.compile(r"^\s*\|\s*" + re.escape(prefix) + r"-(\d+)\b")


def _id_ref_re(prefix: str) -> re.Pattern:
    """Match any ``<prefix>-NNN`` reference anywhere on a line."""
    return re.compile(r"\b" + re.escape(prefix) + r"-(\d+)\b")


def _region_bounds(lines: Sequence[str], primary: str,
                   secondary: str) -> Optional[Tuple[int, int, int]]:
    """Locate the two bilingual region boundaries by their heading text.

    The requirements file is split by two headings whose exact stripped text
    is ``primary`` and ``secondary`` (e.g. ``## English`` / ``## 繁體中文``).
    Returns 0-based (primary_start, secondary_start, end) or None if the two
    headings are not both present with primary before secondary.
    """
    primary_start = secondary_start = None
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped == primary and primary_start is None:
            primary_start = idx
        elif stripped == secondary and secondary_start is None:
            secondary_start = idx
    if (primary_start is None or secondary_start is None
            or secondary_start <= primary_start):
        return None
    return primary_start, secondary_start, len(lines)


def _collect_ids(lines: Sequence[str], start: int, end: int,
                 pattern: re.Pattern, rel, path: str,
                 kind: str) -> Tuple[Dict[int, int], List[Finding]]:
    """Collect integer IDs matched by ``pattern`` within ``lines[start:end]``.

    Returns a mapping id -> first-seen 1-based line number, plus findings for
    any duplicate ID (each duplicate reported at its own line). Allow-marked
    lines are skipped.
    """
    seen: Dict[int, int] = {}
    findings: List[Finding] = []
    for offset in range(start, end):
        line = lines[offset]
        if ALLOW_MARKER in line:
            continue
        match = pattern.match(line)
        if not match:
            continue
        value = int(match.group(1))
        lineno = offset + 1
        if value in seen:
            findings.append(Finding(
                rel(path), lineno, "id-continuity",
                f"duplicate {kind} id {value} (first seen at line {seen[value]})",
            ))
        else:
            seen[value] = lineno
    return seen, findings


def _gap_findings(seen: Dict[int, int], rel, path: str, kind: str,
                  region: str, region_line: int) -> List[Finding]:
    """Report every missing integer between min and max of the collected ids."""
    findings: List[Finding] = []
    if not seen:
        return findings
    lo, hi = min(seen), max(seen)
    for value in range(lo, hi + 1):
        if value not in seen:
            suffix = f" in {region} region" if region else ""
            findings.append(Finding(
                rel(path), region_line, "id-continuity",
                f"missing {kind} id {value}{suffix} (sequence {lo}..{hi} has a gap)",
            ))
    return findings


def check_id_continuity(root: str, config: Dict, rel,
                        contents: Dict[str, List[str]]) -> List[Finding]:
    """Validate requirement-ID continuity and cross-doc reference integrity.

    ``contents`` maps absolute path -> lines for the already-read prose docs.
    """
    findings: List[Finding] = []
    docs = doc_paths(config)
    req_path = resolve(root, docs.get("requirements"))
    if not req_path or req_path not in contents:
        return findings  # doc-presence check reports a missing requirements doc

    prefix = config.get("id", {}).get("prefix", "")
    if not prefix:
        findings.append(Finding(
            rel(req_path), 0, "id-continuity",
            "config id.prefix is empty; cannot check requirement IDs",
        ))
        return findings

    row_re = _id_row_re(prefix)
    ref_re = _id_ref_re(prefix)
    req_lines = contents[req_path]

    bilingual = config.get("bilingual", {})
    is_bilingual = bool(bilingual.get("enabled"))

    defined: Set[int] = set()

    if is_bilingual:
        primary = bilingual.get("primary_heading", "## English")
        secondary = bilingual.get("secondary_heading", "## 繁體中文")
        bounds = _region_bounds(req_lines, primary, secondary)
        if bounds is None:
            findings.append(Finding(
                rel(req_path), 0, "id-continuity",
                f"bilingual.enabled but could not locate both '{primary}' and "
                f"'{secondary}' region headings",
            ))
            return findings
        p_start, s_start, end = bounds
        p_ids, p_dups = _collect_ids(req_lines, p_start, s_start, row_re, rel,
                                     req_path, prefix)
        s_ids, s_dups = _collect_ids(req_lines, s_start, end, row_re, rel,
                                     req_path, prefix)
        findings.extend(p_dups)
        findings.extend(s_dups)
        findings.extend(_gap_findings(p_ids, rel, req_path, prefix, "primary",
                                      p_start + 1))
        findings.extend(_gap_findings(s_ids, rel, req_path, prefix, "secondary",
                                      s_start + 1))
        for value in sorted(set(p_ids) - set(s_ids)):
            findings.append(Finding(
                rel(req_path), p_ids[value], "id-continuity",
                f"{prefix} id {value} present in primary region but missing "
                "from secondary region",
            ))
        for value in sorted(set(s_ids) - set(p_ids)):
            findings.append(Finding(
                rel(req_path), s_ids[value], "id-continuity",
                f"{prefix} id {value} present in secondary region but missing "
                "from primary region",
            ))
        defined = set(p_ids) | set(s_ids)
    else:
        # Single-language repo: no bilingual structure is required or checked.
        ids, dups = _collect_ids(req_lines, 0, len(req_lines), row_re, rel,
                                 req_path, prefix)
        findings.extend(dups)
        findings.extend(_gap_findings(ids, rel, req_path, prefix, "", 0))
        defined = set(ids)

    # Cross-doc references: every <prefix>-NNN cited in any governed prose doc
    # must be defined in the requirements doc. The requirements doc itself is
    # skipped -- its IDs are the definitions. A doc that is declared but
    # unreadable stays skippable here (doc-presence reports it); an undeclared
    # dependency exits 2 in validate_config.
    for key in PROSE_DOC_KEYS:
        if key == "requirements":
            continue
        ref_path = resolve(root, docs.get(key))
        if not ref_path or ref_path not in contents:
            continue
        for idx, line in enumerate(contents[ref_path], start=1):
            if ALLOW_MARKER in line:
                continue
            for match in ref_re.finditer(line):
                value = int(match.group(1))
                if value not in defined:
                    findings.append(Finding(
                        rel(ref_path), idx, "id-continuity",
                        f"{key} references {prefix}-{match.group(1)} which is "
                        "not defined in the requirements doc",
                    ))
    return findings


# ---------------------------------------------------------------------------
# 1b. iteration-continuity (opt-in)
# ---------------------------------------------------------------------------
def _is_heading(line: str) -> bool:
    """A Markdown ATX heading line (``#`` .. ``######`` followed by space)."""
    stripped = line.lstrip()
    return bool(re.match(r"#{1,6}\s", stripped))


def check_iteration_history(root: str, config: Dict, rel,
                            contents: Dict[str, List[str]]) -> List[Finding]:
    """Validate the ``N.`` numbering of the Iteration History section(s).

    Opt-in via ``checks.iteration_history.enabled``. Each section is bounded by
    a heading whose text contains the configured phrase (default
    ``Iteration History``) and runs until the next heading. Within a section
    the first numbered item in document order must be 1, and the items must be
    duplicate-free and gap-free from min to max. Multiple sections (e.g. one
    per bilingual region) are each checked independently.
    """
    findings: List[Finding] = []
    checks = config.get("checks", {})
    iter_cfg = checks.get("iteration_history", {}) or {}
    if not iter_cfg.get("enabled"):
        return findings

    docs = doc_paths(config)
    req_path = resolve(root, docs.get("requirements"))
    if not req_path or req_path not in contents:
        return findings  # doc-presence reports a missing requirements doc

    heading_phrase = iter_cfg.get("heading", "Iteration History")
    lines = contents[req_path]

    # Locate every section start (heading containing the phrase) + its end.
    starts = [
        idx for idx, line in enumerate(lines)
        if _is_heading(line) and heading_phrase in line
    ]
    if not starts:
        findings.append(Finding(
            rel(req_path), 0, "iteration-continuity",
            f"iteration_history enabled but no heading containing "
            f"'{heading_phrase}' was found",
        ))
        return findings

    for start in starts:
        end = len(lines)
        for idx in range(start + 1, len(lines)):
            if _is_heading(lines[idx]):
                end = idx
                break
        seen: Dict[int, int] = {}
        for offset in range(start + 1, end):
            line = lines[offset]
            if ALLOW_MARKER in line:
                continue
            match = ITER_ITEM_RE.match(line)
            if not match:
                continue
            value = int(match.group(1))
            lineno = offset + 1
            if value in seen:
                findings.append(Finding(
                    rel(req_path), lineno, "iteration-continuity",
                    f"duplicate iteration entry {value} "
                    f"(first seen at line {seen[value]})",
                ))
            else:
                seen[value] = lineno
        if seen:
            first = next(iter(seen))  # dicts preserve insertion == document order
            lo, hi = min(seen), max(seen)
            # A history whose first entry in document order is not 1 was
            # renumbered or rewritten, which the append-only rule forbids --
            # 3..5 with no 1 or 2 is a self-consistent sequence, and even
            # 3./1./2. passed when the test looked at min(seen) instead.
            if first != 1:
                findings.append(Finding(
                    rel(req_path), start + 1, "iteration-continuity",
                    f"iteration history must start at entry 1 "
                    f"(first entry found is {first})",
                ))
            for value in range(lo, hi + 1):
                if value not in seen:
                    findings.append(Finding(
                        rel(req_path), start + 1, "iteration-continuity",
                        f"missing iteration entry {value} "
                        f"(sequence {lo}..{hi} has a gap)",
                    ))
    return findings


# ---------------------------------------------------------------------------
# 2. command-consistency
# ---------------------------------------------------------------------------
def check_command_consistency(root: str, config: Dict, rel,
                              contents: Dict[str, List[str]]) -> List[Finding]:
    """Each command rule requires ``run`` to appear in every doc it names.

    A rule is::

        {"run": "<literal>", "must_appear_in": ["agents", "readme", ...]}

    The literal must occur inside a fenced code block or an inline code span in
    each named doc, and must not be embedded in a longer identifier: both
    edges reject the identifier characters ``[A-Za-z0-9_]`` plus ``-``, so a
    longer token that merely contains the ``run`` string (``build-all`` for
    ``build``, ``unit-test`` for ``test``) does not satisfy the rule. A
    finding (scoped to the doc, line 0) is emitted per doc where it is absent.
    A target declared as an explicit ``null`` under ``docs`` -- e.g. the
    surface doc under its Lite-profile exemption -- is skipped: no command
    can be required to appear in a doc the project deliberately does not use.
    """
    findings: List[Finding] = []
    checks = config.get("checks", {})
    commands = checks.get("commands", []) or []
    docs = doc_paths(config)

    # Pre-compute the code spans of every prose doc once.
    spans_by_path: Dict[str, List[str]] = {
        path: code_spans(lines) for path, lines in contents.items()
    }

    for rule in commands:
        run = rule.get("run", "")
        targets = rule.get("must_appear_in", []) or []
        if not run:
            continue
        run_re = re.compile(
            r"(?<![A-Za-z0-9_-])" + re.escape(run) + r"(?![A-Za-z0-9_-])"
        )
        for key in targets:
            if key in docs and docs[key] is None:
                # Explicit null = "not used by this project" (the surface
                # doc's Lite exemption uses the same mechanism): the doc is
                # deliberately withdrawn, so no command can be required to
                # appear in it. A key missing from ``docs`` entirely keeps
                # the finding below.
                continue
            doc_path = resolve(root, docs.get(key))
            if not doc_path or doc_path not in spans_by_path:
                # The doc is not present at all; doc-presence reports that.
                findings.append(Finding(
                    key, 0, "command-consistency",
                    f"required command not found (doc '{key}' is missing): {run!r}",
                ))
                continue
            if not any(run_re.search(span) for span in spans_by_path[doc_path]):
                findings.append(Finding(
                    rel(doc_path), 0, "command-consistency",
                    f"required command missing from a code block: {run!r}",
                ))
    return findings


# ---------------------------------------------------------------------------
# 2b. ci-runners (opt-in, config ci.runners)
# ---------------------------------------------------------------------------
_CI_RUNNERS_RE = re.compile(r"<!--\s*ci-runners:\s*(.*?)\s*-->")
# An inline code span quotes text (docs explaining the marker syntax), it
# does not declare runners -- blank spans before scanning, as neutrality does.
_INLINE_SPAN_RE = re.compile(r"`[^`]*`")


def check_ci_runners(root: str, config: Dict, rel,
                     contents: Dict[str, List[str]]) -> List[Finding]:
    """``ci-runners`` markers in governed docs must equal ``ci.runners``.

    The workflow doc declares the repo's pipeline runners on one line as
    ``CI runners: <names> <!-- ci-runners: <names> -->`` (names comma-
    separated). The gate reads the marker; the visible prose travels with it
    on the same line, so editing one without the other becomes a finding
    instead of silent drift. Markers inside fenced code blocks or inline
    code spans are exempt (quoted, not declared).

    - a marker whose names differ from ``ci.runners`` is flagged;
    - a marker when config declares no runners is flagged;
    - runners declared but no marker anywhere is flagged (anchored to the
      workflow doc, or the readme when no workflow doc is declared).
    """
    findings: List[Finding] = []
    declared = (config.get("ci") or {}).get("runners") or []
    declared_set = set(declared)

    found_any = False
    for path, lines in contents.items():
        fenced = in_code_block_flags(lines)
        for lineno, line in enumerate(lines, start=1):
            if fenced[lineno - 1]:
                continue
            masked = _INLINE_SPAN_RE.sub(lambda m: " " * len(m.group(0)), line)
            for match in _CI_RUNNERS_RE.finditer(masked):
                found_any = True
                names = {p.strip() for p in match.group(1).split(",") if p.strip()}
                if names == declared_set:
                    continue
                listed = ", ".join(sorted(names)) or "(empty)"
                if declared_set:
                    expected = ", ".join(sorted(declared_set))
                    findings.append(Finding(
                        rel(path), lineno, "ci-runners",
                        f"ci-runners marker lists {listed!r} but config "
                        f"ci.runners declares {expected!r}",
                    ))
                else:
                    findings.append(Finding(
                        rel(path), lineno, "ci-runners",
                        f"ci-runners marker lists {listed!r} but config "
                        "declares no ci.runners (remove the marker or "
                        "declare ci.runners)",
                    ))

    if declared_set and not found_any:
        docs = doc_paths(config)
        anchor = (resolve(root, docs.get("workflow"))
                  or resolve(root, docs.get("readme")))
        if anchor:
            findings.append(Finding(
                rel(anchor), 0, "ci-runners",
                f"config ci.runners declares {len(declared_set)} runner(s) "
                "but no ci-runners marker exists in any governed doc "
                "(declare it on the CI-runners line of the workflow doc)",
            ))
        else:
            findings.append(Finding(
                "docs", 0, "ci-runners",
                f"config ci.runners declares {len(declared_set)} runner(s) "
                "but no ci-runners marker exists in any governed doc "
                "(declare it on the CI-runners line of the workflow doc)",
            ))
    return findings


# ---------------------------------------------------------------------------
# 3. neutrality
# ---------------------------------------------------------------------------
def _build_deny_words(config: Dict) -> List[Tuple[str, re.Pattern]]:
    """Return (display word, compiled word-boundary regex) for every deny word.

    Combines ``checks.deny_words`` with the built-in harness list (plus
    ``extra_deny``) when ``harness_neutrality.enabled`` is true. Matching is
    case-insensitive with word boundaries so a deny word is not tripped by a
    longer word that merely contains it.
    """
    checks = config.get("checks", {})
    words: List[str] = list(checks.get("deny_words", []) or [])

    # validate_config guarantees this is a dict or None (null == not provided).
    harness = checks.get("harness_neutrality") or {}
    if harness.get("enabled"):
        words.extend(HARNESS_DENY_WORDS)
        words.extend(harness.get("extra_deny", []) or [])

    compiled: List[Tuple[str, re.Pattern]] = []
    seen: Set[str] = set()
    for word in words:
        if not word or word.lower() in seen:
            continue
        seen.add(word.lower())
        pattern = re.compile(
            r"(?<![\w-])" + re.escape(word) + r"(?![\w-])", re.IGNORECASE
        )
        compiled.append((word, pattern))
    return compiled


def check_neutrality(config: Dict, rel, path: str,
                     lines: Sequence[str],
                     deny: List[Tuple[str, re.Pattern]]) -> List[Finding]:
    """Flag deny-listed words and (when configured) non-allowlisted URL hosts.

    The deny-word sweep governs prose, not code samples: lines inside a
    fenced code block are skipped and inline ``code`` spans are blanked
    before matching, so a CSS property named like a deny word inside inline
    code is not a harness reference. Backtick and tilde fences are both
    recognized, at any indentation, and a closing fence must repeat the
    opening fence's character and trail only spaces and tabs -- all from the
    single ``scan_fences`` state machine.
    The URL / IPv4 / machine-path sweeps below keep scanning the full line
    -- example commands can still leak those. A doc whose fence scan ends
    inside a block -- an unclosed backtick or tilde fence -- is itself
    flagged here at its opening line: silently skipping the remainder would
    make the deny-word sweep unreliable.

    Two further sweeps are opt-in per config (both default off, so existing
    configs are unaffected): ``checks.forbid_ipv4`` flags IPv4 literals not on
    ``checks.ipv4_allowlist`` (default loopback / any-address), and
    ``checks.forbid_local_paths`` flags single-machine absolute paths. Both
    carry over the leak-detection behavior of the original repo-specific gate.
    """
    findings: List[Finding] = []
    checks = config.get("checks", {})
    url_allow = {h.lower() for h in checks.get("url_allowlist", []) or []}

    forbid_ipv4 = bool(checks.get("forbid_ipv4"))
    ipv4_allow = {
        a for a in (checks.get("ipv4_allowlist") or DEFAULT_IPV4_ALLOWLIST)
    }
    forbid_local_paths = bool(checks.get("forbid_local_paths"))

    # One state machine behind every fence decision: the deny-word scan here,
    # the command-span collection (``code_spans``), and fence parity below all
    # read ``scan_fences``. The allow marker exempts a line's *content* from
    # the text scans; it never exempts fence structure -- the machine ignores
    # it when testing a closing fence, so a marked closing fence keeps a doc
    # balanced and a marked opening fence left unclosed is still flagged.
    scan = scan_fences(lines)
    code_flags = scan.inside_flags
    if scan.open_lineno is not None:
        # The scan ended inside a fence: everything after its opening line
        # reads as code and the deny-word scan skips it. Never silent.
        findings.append(Finding(
            rel(path), scan.open_lineno, "neutrality",
            "unclosed code fence makes the deny-word scan of the remainder "
            "unreliable",
        ))
    inline_code_re = re.compile(r"`[^`]*`")

    for idx, line in enumerate(lines, start=1):
        if ALLOW_MARKER in line:
            continue

        prose = "" if code_flags[idx - 1] else inline_code_re.sub(" ", line)

        # (a) deny-list words (case-insensitive, word-boundary) -- prose only.
        for original, pattern in deny:
            if pattern.search(prose):
                findings.append(Finding(
                    rel(path), idx, "neutrality",
                    f"deny-list word '{original}' found",
                ))

        # (b) URLs with a non-allowlisted host (only when an allowlist is set).
        if url_allow:
            for match in URL_RE.finditer(line):
                host = match.group(1)
                host = host.split("@")[-1].split(":")[0].lower()
                if host not in url_allow:
                    findings.append(Finding(
                        rel(path), idx, "neutrality",
                        f"URL host '{host}' is not on the allowlist",
                    ))

        # (c) IPv4 literals outside the allowlist (opt-in leak sweep).
        if forbid_ipv4:
            for match in IPV4_RE.finditer(line):
                addr = match.group(0)
                if any(int(octet) > 255 for octet in addr.split(".")):
                    continue  # not a valid IPv4 (e.g. a version string)
                if addr not in ipv4_allow:
                    findings.append(Finding(
                        rel(path), idx, "neutrality",
                        f"IPv4 literal '{addr}' is not neutral",
                    ))

        # (d) single-machine absolute paths (opt-in leak sweep).
        if forbid_local_paths:
            for match in LOCAL_PATH_RE.finditer(line):
                findings.append(Finding(
                    rel(path), idx, "neutrality",
                    f"single-machine path '{match.group(0)}' should not be "
                    "hard-coded",
                ))
    return findings


# ---------------------------------------------------------------------------
# 4. line-limit
# ---------------------------------------------------------------------------
def check_line_limits(root: str, config: Dict, rel,
                      contents: Dict[str, List[str]]) -> List[Finding]:
    """Enforce per-file maximum line counts from ``checks.line_limits``.

    Keys may be a doc key (``AGENTS.md`` value resolved via config.docs is
    supported by also accepting a raw repo-relative path). The original config
    keys line limits by file basename / path; here we accept either a declared
    doc *path* or a doc *key* for convenience.
    """
    findings: List[Finding] = []
    checks = config.get("checks", {})
    limits = checks.get("line_limits", {}) or {}
    docs = doc_paths(config)

    # Build a lookup from both the doc-key and the doc-path to its absolute path.
    key_to_path: Dict[str, Optional[str]] = {}
    for key, value in docs.items():
        key_to_path[key] = resolve(root, value)
        if value:
            key_to_path[value] = resolve(root, value)  # allow path-keyed limits
            key_to_path[os.path.basename(value)] = resolve(root, value)

    for name, limit in limits.items():
        abs_path = key_to_path.get(name)
        if abs_path is None:
            abs_path = resolve(root, name)  # a raw path not declared in docs
        if not abs_path or not os.path.isfile(abs_path):
            findings.append(Finding(
                name, 0, "line-limit",
                f"line_limits target '{name}' does not resolve to a file",
            ))
            continue
        lines = contents.get(abs_path) or read_lines(abs_path)
        count = len(lines)
        if count > int(limit):
            findings.append(Finding(
                rel(abs_path), 0, "line-limit",
                f"file has {count} lines, exceeding the limit of {limit}",
            ))
    return findings


# ---------------------------------------------------------------------------
# 5. entrypoint existence + py_compile
# ---------------------------------------------------------------------------
def check_entrypoints(root: str, config: Dict, rel) -> List[Finding]:
    """Every entrypoint must exist; ``.py`` entrypoints must byte-compile."""
    findings: List[Finding] = []
    checks = config.get("checks", {})
    for entry in checks.get("entrypoints", []) or []:
        abs_path = resolve(root, entry)
        if not abs_path or not os.path.isfile(abs_path):
            findings.append(Finding(
                entry, 0, "entrypoint",
                "declared entrypoint does not exist",
            ))
            continue
        if abs_path.endswith(".py"):
            try:
                py_compile.compile(abs_path, doraise=True)
            except py_compile.PyCompileError as exc:
                findings.append(Finding(
                    rel(abs_path), 0, "entrypoint",
                    f"py_compile failed: {exc.msg}",
                ))
    return findings


# ---------------------------------------------------------------------------
# 6. doc-presence
# ---------------------------------------------------------------------------
def check_doc_presence(root: str, config: Dict, rel,
                       config_dir: str) -> List[Finding]:
    """Every declared doc path must exist; ``null`` means "not used" and skips.

    When ``checks.require_resident_docs`` is on, the resident ``SELF-TEST.md``
    must exist in the config file's directory as well.
    """
    findings: List[Finding] = []
    docs = doc_paths(config)
    for key, value in docs.items():
        if value is None:
            continue  # explicitly opted out
        abs_path = resolve(root, value)
        if not abs_path or not os.path.isfile(abs_path):
            findings.append(Finding(
                value, 0, "doc-presence",
                f"declared doc '{key}' does not exist",
            ))
    if config.get("checks", {}).get("require_resident_docs"):
        self_test = os.path.join(config_dir, "SELF-TEST.md")
        if not os.path.isfile(self_test):
            findings.append(Finding(
                rel(self_test), 0, "doc-presence",
                "resident doc 'SELF-TEST.md' beside the config file does not "
                "exist; checks.require_resident_docs requires it",
            ))
    return findings


# ---------------------------------------------------------------------------
# 6b. path/section cross-references (default on, checks.path_crossref)
# ---------------------------------------------------------------------------
# A repo-relative path citation, optionally with a ``#heading`` anchor. The lookbehind
# keeps the token from starting inside a longer token, or directly after ``~`` / ``/`` /
# ``.``: home paths, absolute paths, and ``./``-style entries are not repo-relative
# citations.
CITE_RE = re.compile(
    r"(?<![\w/~.-])"
    r"([A-Za-z0-9_][\w.-]*(?:/[A-Za-z0-9_][\w.-]*)*)"
    r"(?:#([A-Za-z0-9_][\w.-]*))?"
)

# Extensions that make a file-name citation unambiguous ("README.md" cites a file;
# "v1.4.0" and "e.g." do not).
CROSSREF_DOC_EXTS = (".md", ".py", ".sh", ".json", ".yml", ".yaml", ".txt", ".toml")

MD_LINK_RE = re.compile(r"\]\(([^)\s]+)\)")


def _mask_html_comments(text: str) -> str:
    """Blank HTML-comment interiors, newlines preserved: line numbers stay stable."""
    return re.sub(
        r"<!--.*?-->",
        lambda m: re.sub(r"[^\n]", " ", m.group(0)),
        text,
        flags=re.S,
    )


def _cited_path_like(token_raw: str, in_code: bool) -> bool:
    """Whether a token counts as a cited path.

    A trailing slash (``checker/``) or a known extension (``README.md``) is a citation
    anywhere; a bare multi-segment token without either (``and/or``, ``merge/pull``)
    only in inline code, where backticks mark a deliberate citation.
    """
    if token_raw.endswith("/"):
        return True
    if token_raw.lower().endswith(CROSSREF_DOC_EXTS):
        return True
    return in_code and "/" in token_raw


def _heading_slug(text: str) -> str:
    """The anchor form of a heading: lower-cased, punctuation dropped, spaces as hyphens."""
    return re.sub(r"[^\w\- ]", "", text.lower()).replace(" ", "-")


def _heading_slugs(abs_path: str, contents: Dict[str, List[str]]) -> Set[str]:
    """Slug set of every ATX heading of the cited file, fences exempt."""
    lines = contents.get(abs_path)
    if lines is None:
        try:
            with open(abs_path, encoding="utf-8") as handle:
                lines = handle.read().splitlines()
        except OSError:
            return set()
    flags = in_code_block_flags(lines)
    slugs: Set[str] = set()
    for idx, line in enumerate(lines):
        if flags[idx]:
            continue
        m = re.match(r" {0,3}#{1,6}\s+(.+?)\s*$", line)
        if m:
            slugs.add(_heading_slug(re.sub(r"\s+#+\s*$", "", m.group(1))))
    return slugs


def _cites_in(text: str, in_code: bool) -> List[Tuple[str, Optional[str]]]:
    """(token, anchor) pairs in ``text``, path-like tokens only."""
    out: List[Tuple[str, Optional[str]]] = []
    for m in CITE_RE.finditer(text):
        if _cited_path_like(m.group(1), in_code):
            out.append((m.group(1), m.group(2)))
    return out


def check_path_crossref(root: str, config: Dict, rel,
                        contents: Dict[str, List[str]]) -> List[Finding]:
    """Verify the repo-relative paths and ``file.md#heading`` citations of the docs named
    by ``checks.path_crossref.docs`` (default index/readme/agents).

    Fenced blocks, HTML comments, URLs, home/absolute/``./``-prefixed tokens, and
    allow-marked lines are out of scope; ``checks.path_crossref.allow`` exempts cited
    paths by glob. An anchor is checked only for a cited ``.md`` file: its headings,
    slugified both sides, must carry the anchor.
    """
    findings: List[Finding] = []
    crossref = (config.get("checks", {}) or {}).get("path_crossref") or {}
    if not crossref.get("enabled", True):
        return findings
    docs = doc_paths(config)
    allow = crossref.get("allow") or []
    keys = crossref.get("docs") or ("index", "readme", "agents")
    slugs_cache: Dict[str, Set[str]] = {}
    for key in keys:
        path = resolve(root, docs.get(key))
        if not path or path not in contents:
            continue    # not declared or unreadable: doc-presence reports it
        masked = _mask_html_comments("\n".join(contents[path]))
        lines = masked.splitlines()
        flags = in_code_block_flags(lines)
        for lineno, line in enumerate(lines, start=1):
            if (ALLOW_MARKER in contents[path][lineno - 1]
                    or flags[lineno - 1]):
                continue
            clean = URL_RE.sub(" ", line)
            plain = re.sub(r"`[^`]+`", lambda m: " " * len(m.group(0)), clean)
            citations = set(_cites_in(plain, False))
            for span in re.finditer(r"`([^`]+)`", clean):
                citations.update(_cites_in(span.group(1), True))
            for token_raw, anchor in sorted(citations):
                token = token_raw.rstrip("/")
                if any(fnmatch.fnmatch(token, pattern) for pattern in allow):
                    continue
                target = os.path.join(root, token)
                if not os.path.exists(target):
                    findings.append(Finding(
                        rel(path), lineno, "path-crossref",
                        f"cited path '{token}' does not exist",
                    ))
                    continue
                if anchor and token_raw.lower().endswith(".md"):
                    if token not in slugs_cache:
                        slugs_cache[token] = _heading_slugs(target, contents)
                    if _heading_slug(anchor) not in slugs_cache[token]:
                        findings.append(Finding(
                            rel(path), lineno, "path-crossref",
                            f"cited heading '#{anchor}' not found in '{token}'",
                        ))
    return findings


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------
def run(config_path: str, root_override: Optional[str]) -> int:
    config = load_config(config_path)
    validate_config(config)
    config_dir = os.path.dirname(os.path.abspath(config_path))
    root = root_override or config_dir or "."
    # Without an explicit --root the root is unconditionally the config
    # directory's parent -- the repo root when the config lives in
    # <repo>/agentic-mode/, and the directory above the config's folder
    # wherever else the config is placed.
    if root_override is None:
        parent = os.path.dirname(os.path.dirname(os.path.abspath(config_path)))
        if parent:
            root = parent
    rel = make_rel(root)

    targets = discover_targets(root, config)
    contents: Dict[str, List[str]] = {path: read_lines(path) for path in targets}

    findings: List[Finding] = []

    # File-scoped structural checks first.
    findings.extend(check_doc_presence(root, config, rel, config_dir))
    findings.extend(check_entrypoints(root, config, rel))
    findings.extend(check_line_limits(root, config, rel, contents))
    findings.extend(check_id_continuity(root, config, rel, contents))
    findings.extend(check_iteration_history(root, config, rel, contents))
    findings.extend(check_command_consistency(root, config, rel, contents))
    findings.extend(check_ci_runners(root, config, rel, contents))

    # Per-line neutrality scan across every governed prose doc.
    deny = _build_deny_words(config)
    for path in targets:
        findings.extend(check_neutrality(config, rel, path, contents[path], deny))

    # Path/section cross-references of the resident docs the knob names.
    findings.extend(check_path_crossref(root, config, rel, contents))

    # Stable ordering: file, then line, then category, then message.
    findings.sort(key=lambda f: (f.path, f.line, f.category, f.message))
    for finding in findings:
        print(f"{finding.path}:{finding.line}: [{finding.category}] {finding.message}")

    # Per-category summary.
    categories = (
        "id-continuity",
        "iteration-continuity",
        "command-consistency",
        "ci-runners",
        "neutrality",
        "line-limit",
        "entrypoint",
        "doc-presence",
        "path-crossref",
    )
    counts: Dict[str, int] = {}
    for finding in findings:
        counts[finding.category] = counts.get(finding.category, 0) + 1

    print("")
    print("Summary:")
    for category in categories:
        print(f"  {category}: {counts.get(category, 0)}")
    print(f"  total: {len(findings)}")

    return 1 if findings else 0


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Executable documentation-consistency gate (config-driven).",
    )
    parser.add_argument(
        "--config",
        default="agentic-mode/config.json",
        help="path to the JSON config (default: agentic-mode/config.json)",
    )
    parser.add_argument(
        "--root",
        default=None,
        help="repo root for resolving doc paths "
             "(default: the parent directory of the config file's directory, "
             "e.g. the repo root when the config lives in "
             "<repo>/agentic-mode/)",
    )
    return parser.parse_args(list(argv))


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        return run(args.config, args.root)
    except ConfigError as exc:
        print(f"check_agentic_docs: config error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:  # pragma: no cover - surfaced to CI as a hard error
        print(f"check_agentic_docs: I/O error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
