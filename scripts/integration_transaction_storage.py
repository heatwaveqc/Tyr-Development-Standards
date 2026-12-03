#!/usr/bin/env python3
"""Native Git storage for a single canonical integration ledger projection.

No CLI, hosted protection verifier, journal initialization, merge endpoint,
or activation. A trusted caller must establish append-only writer enforcement
before using this adapter. Ordinary issue comments are not an atomic store.
"""
import hashlib
import json
import os
import re
import secrets
import subprocess
from dataclasses import dataclass
from pathlib import Path

SHA = re.compile(r"[0-9a-f]{40}")
REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
TARGET = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,149}")
MAX_EVENTS = 4096
MAX_BYTES = 60000
MARKER_FILE = "ledger.json"
EVENT_FILE = "event.json"

class StorageStop(ValueError):
    """No safe storage operation is available."""

def require(condition, reason):
    if not condition:
        raise StorageStop(reason)

def sha(value):
    require(isinstance(value, str) and SHA.fullmatch(value), "invalid object SHA")
    return value

def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")

def parse(raw):
    require(len(raw) <= MAX_BYTES, "journal object exceeds bound")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "duplicate journal key")
            result[key] = value
        return result
    value = json.loads(raw, object_pairs_hook=unique)
    require(canonical(value) == raw, "noncanonical journal object")
    return value

def marker(repository, target, ledger_issue):
    require(isinstance(repository, str) and REPO.fullmatch(repository)
            and isinstance(target, str) and TARGET.fullmatch(target)
            and ".." not in target and not target.endswith(".lock")
            and all(p not in ("", ".", "..") and not p.endswith(".lock")
                    for p in target.split("/"))
            and type(ledger_issue) is int and ledger_issue > 0,
            "invalid ledger scope")
    return {"schema": 1, "repository": repository, "target": target,
            "ledger_issue": ledger_issue}

@dataclass(frozen=True)
class Snapshot:
    tip: str
    commits: tuple
    events: tuple
    view: dict

class GitJournal:
    """Existing dedicated journal ref, not a product or protected target ref.

    reducer is the existing integration_transaction module (fold/propose).
    guard is a mandatory trusted enforcement verifier, called before read,
    before push, and after push. It must verify repository/identity/config,
    native append-only/no-delete/no-force and authorized writer restrictions,
    and the independently durable high-water anchor. No implementation of
    that hosted verifier is included here; no permissive default exists.
    """
    def __init__(self, *, repository, target, ledger_issue, genesis, anchor,
                 git_dir, reducer, guard):
        self.identity = marker(repository, target, ledger_issue)
        self.genesis = sha(genesis)
        self.anchor = sha(anchor)
        self.git_dir = Path(git_dir).resolve()
        self.reducer = reducer
        require(callable(guard), "trusted enforcement verifier required")
        self.guard = guard
        # Per target, derived only from trusted configuration; no arbitrary ref.
        target_key = hashlib.sha256(target.encode("utf-8")).hexdigest()
        self.ref = "refs/heads/tyr-integration-journal/" + target_key
        require(self.ref != "refs/heads/" + target, "journal overlaps target")
        self.remote = "https://github.com/" + repository + ".git"
        require(self._git("rev-parse", "--is-bare-repository").strip() == b"true",
                "isolated bare Git object store required")
        self._git("check-ref-format", self.ref)

    def _git(self, *args, data=None, extra_env=None):
        # The caller supplies a trusted isolated object store and repository-
        # local credentials. No worktree, checkout, source execution or hooks.
        env = os.environ.copy()
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
                    "GIT_NAMESPACE", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
                    "GIT_REPLACE_REF_BASE"):
            env.pop(key, None)
        env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_NO_REPLACE_OBJECTS": "1"})
        if extra_env:
            env.update(extra_env)
        proc = subprocess.run(["git", "--git-dir", str(self.git_dir),
                               "-c", "core.hooksPath=/dev/null",
                               "-c", "commit.gpgsign=false", *args],
                              input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              env=env, timeout=90)
        if proc.returncode:
            # Never print credential-bearing Git diagnostics or remote text.
            raise StorageStop("native Git operation failed: " + args[0])
        return proc.stdout

    def _enforcement(self, stage):
        # Explicit dependency injection is NOT proof that a real host has
        # this enforcement. Deployment review must supply a real verifier.
        require(self.guard(identity=dict(self.identity), ref=self.ref,
                           genesis=self.genesis, anchor=self.anchor,
                           stage=stage) is True,
                "journal writer/append-only/high-water enforcement unavailable")

    def _tip(self):
        raw = self._git("ls-remote", "--refs", self.remote, self.ref)
        rows = raw.decode("ascii").splitlines()
        require(len(rows) == 1, "journal ref absent or ambiguous")
        fields = rows[0].split("\t")
        require(len(fields) == 2 and fields[1] == self.ref, "unexpected journal ref")
        return sha(fields[0])

    def _fetch(self, revision):
        self._git("fetch", "--no-tags", "--no-recurse-submodules",
                  "--no-write-fetch-head", self.remote, revision)

    def _tree(self, revision):
        rows = self._git("ls-tree", "-z", revision).split(b"\0")
        require(rows[-1] == b"", "invalid tree encoding")
        result = {}
        for row in rows[:-1]:
            meta, name = row.split(b"\t", 1)
            mode, typ, obj = meta.split(b" ")
            require(mode == b"100644" and typ == b"blob",
                    "unexpected journal tree entry")
            key = name.decode("ascii")
            require(key in (MARKER_FILE, EVENT_FILE) and key not in result,
                    "unexpected journal path")
            result[key] = sha(obj.decode("ascii"))
        return result

    def _blob(self, revision):
        size = int(self._git("cat-file", "-s", revision))
        require(0 <= size <= MAX_BYTES, "oversize journal blob")
        raw = self._git("cat-file", "blob", revision)
        require(len(raw) == size, "journal blob size changed")
        return raw

    def _parents(self, revision):
        raw = self._git("cat-file", "commit", revision)
        # Native object identity, not traversal influenced by shallow grafts.
        header = raw.split(b"\n\n", 1)[0]
        return [sha(row[7:].decode("ascii")) for row in header.splitlines()
                if row.startswith(b"parent ")]

    def _history(self, tip):
        cursor = sha(tip)
        commits, events = [], []
        expected_marker = canonical(self.identity)
        while True:
            tree = self._tree(cursor)
            require(MARKER_FILE in tree and self._blob(tree[MARKER_FILE]) == expected_marker,
                    "journal marker mismatch")
            parents = self._parents(cursor)
            if cursor == self.genesis:
                require(set(tree) == {MARKER_FILE} and not parents,
                        "invalid pinned journal genesis")
                break
            require(len(events) < MAX_EVENTS and len(parents) == 1 and
                    set(tree) == {MARKER_FILE, EVENT_FILE},
                    "journal history is not bounded single-parent appends")
            event = parse(self._blob(tree[EVENT_FILE]))
            commits.append(cursor)
            events.append(event)
            cursor = parents[0]
        commits = (self.genesis, *reversed(commits))
        require(self.anchor in commits, "journal rolled back behind trusted high-water anchor")
        events = tuple(reversed(events))
        # The domain reducer owns all state transitions, not the storage layer.
        view = self.reducer.fold(list(events), self.identity["repository"], self.identity["target"])
        return Snapshot(tip, commits, events, view)

    def read(self):
        """Fetch and validate a stable current snapshot; never initialize."""
        self._enforcement("read")
        tip = self._tip()
        self._fetch(tip)
        snapshot = self._history(tip)
        require(self._tip() == tip, "journal moved during read")
        self._enforcement("readback")
        return snapshot

    def _object(self, payload):
        require(len(payload) <= MAX_BYTES, "journal object exceeds bound")
        return sha(self._git("hash-object", "-w", "--stdin", data=payload).strip().decode("ascii"))

    def _commit(self, expected, event):
        marker_blob = self._object(canonical(self.identity))
        event_blob = self._object(canonical(event))
        entries = (f"100644 blob {event_blob}\t{EVENT_FILE}\n"
                   f"100644 blob {marker_blob}\t{MARKER_FILE}\n").encode("ascii")
        tree = sha(self._git("mktree", data=entries).strip().decode("ascii"))
        identity = {"GIT_AUTHOR_NAME": "Tyr integration journal",
                    "GIT_AUTHOR_EMAIL": "tyr-integration@users.noreply.github.com",
                    "GIT_COMMITTER_NAME": "Tyr integration journal",
                    "GIT_COMMITTER_EMAIL": "tyr-integration@users.noreply.github.com"}
        # Git authorship is not authentication. Native writer enforcement is
        # mandatory. One child of the exact expected remote journal commit.
        return sha(self._git("commit-tree", tree, "-p", expected,
                             data=("Tyr integration ledger append " + secrets.token_hex(32) + "\n").encode("ascii"),
                             extra_env=identity).strip().decode("ascii"))

    def _push(self, candidate):
        # A normal fast-forward push cannot replace a competing sibling.
        # The native host must forbid deletion/rewind for all actors: without
        # that premise, a normal push could recreate or advance an older ref.
        # Never use force, --force-with-lease, wildcard, or target ref writes.
        raw = self._git("push", "--porcelain", "--no-force", "--no-follow-tags",
                        "--no-verify", "--recurse-submodules=no", self.remote,
                        candidate + ":" + self.ref)
        # Only a native fast-forward status is an affirmative write; an
        # up-to-date result must never let a second invoker claim the lease.
        statuses = [line.split("\t") for line in raw.decode("utf-8").splitlines()
                    if "\t" in line]
        require(len(statuses) == 1 and len(statuses[0]) == 3 and
                statuses[0][0] == " " and statuses[0][1].endswith(":" + self.ref),
                "native push did not confirm a single fast-forward append")

    def append(self, *, expected_tip, kind, tx, payload, now):
        """Propose, validate, append, and independently read back one event.

        Only state committed proves this invocation got a successful push
        and exact readback. Even that is not merge authorization. A timeout,
        nonzero push, interrupted response, or changed readback is uncertain;
        caller must recover from read(), never repeat a potentially sent write.
        """
        result = {"state": "blocked", "write_confirmed": False, "retry_allowed": False}
        attempted = False
        try:
            expected = sha(expected_tip)
            before = self.read()
            require(before.tip == expected, "journal lease changed")
            require(len(before.events) < MAX_EVENTS, "journal capacity exhausted")
            event = self.reducer.propose(list(before.events),
                                         self.identity["repository"], self.identity["target"],
                                         kind, tx, payload, now, before.view["previous"])
            # Validate the full proposed event history again before object creation.
            self.reducer.fold([*before.events, event],
                              self.identity["repository"], self.identity["target"])
            candidate = self._commit(expected, event)
            result.update(expected_tip=expected, candidate=candidate)
            self._enforcement("before-push")
            require(self._tip() == expected, "journal lease changed before push")
            attempted = True
            self._push(candidate)
            self._enforcement("after-push")
            after = self.read()
            require(after.tip == candidate and after.commits[-2:] == (expected, candidate)
                    and after.events[-1] == event, "journal append readback differs")
            result.update(state="committed", write_confirmed=True, tip=after.tip)
        except (ValueError, KeyError, TypeError, AttributeError, OSError,
                RuntimeError, subprocess.TimeoutExpired) as exc:
            result["state"] = "uncertain" if attempted else "blocked"
            result["reason"] = str(exc) if isinstance(exc, StorageStop) else "storage evidence unavailable or invalid"
        return result
