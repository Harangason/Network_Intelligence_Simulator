#!/usr/bin/env python3
"""Versions- und Update-Prüfung über GitHub (gleiches Prinzip wie Vessel).

Die Version steht in der Datei ``VERSION`` im Projektordner (SemVer, z. B. 1.4.2).
Der Starter ruft ``python scripts/app_update.py launch`` auf:

1. ``git fetch`` des Upstream-Zweigs (Standard ``origin/main``) mit Zeitlimit.
2. Vergleich der lokalen ``VERSION`` mit der ``VERSION`` auf GitHub.
3. Nur wenn GitHub eine höhere Version hat, der lokale Stand keine eigenen Commits
   enthält und keine versionierten Dateien geändert sind, wird per
   ``git merge --ff-only`` aktualisiert und anschließend der projektübliche
   Bereitstellungsweg ausgeführt (``--deploy``). Lokale Arbeit wird nie verworfen.

Ergebnis und Verlauf: ``<state-dir>/update-state.json`` und ``update.log``.
Nur Standardbibliothek, damit der Starter ohne virtuelle Umgebung auskommt.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEMVER = re.compile(r"^\s*v?(\d+)\.(\d+)\.(\d+)(?:[-+][0-9A-Za-z.-]+)?\s*$")
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def parse_version(text: str | None) -> tuple[int, int, int] | None:
    match = SEMVER.match(text or "")
    return tuple(int(part) for part in match.groups()) if match else None  # type: ignore[return-value]


def compare_versions(a: str | None, b: str | None) -> int:
    """-1, 0 oder 1; eine ungültige Version gilt als kleiner als jede gültige."""
    pa, pb = parse_version(a), parse_version(b)
    if pa == pb:
        return 0
    if pa is None:
        return -1
    if pb is None:
        return 1
    return -1 if pa < pb else 1


def git(*args: str, timeout: int = 60, root: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"},
    )


def read_local_version(root: Path = ROOT) -> str | None:
    try:
        text = (root / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return text if parse_version(text) else None


def upstream_ref(root: Path, remote: str, branch: str | None) -> tuple[str, str]:
    if not branch:
        current = git("rev-parse", "--abbrev-ref", "HEAD", root=root).stdout.strip()
        branch = current if current and current != "HEAD" else "main"
    return branch, f"{remote}/{branch}"


def check(root: Path = ROOT, *, remote: str = "origin", branch: str | None = None, fetch: bool = True, fetch_timeout: int = 45) -> dict:
    branch, ref = upstream_ref(root, remote, branch)
    state: dict = {
        "checkedAt": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "branch": branch,
        "current": read_local_version(root),
        "remote": None,
        "available": False,
        "canApply": False,
        "reason": None,
        "fetchError": None,
        "ahead": 0,
        "behind": 0,
        "localChanges": 0,
    }
    current_branch = git("rev-parse", "--abbrev-ref", "HEAD", root=root).stdout.strip()
    if fetch:
        try:
            result = git("fetch", "--quiet", remote, branch, timeout=fetch_timeout, root=root)
            if result.returncode != 0:
                state["fetchError"] = (result.stderr.strip().splitlines() or ["git fetch fehlgeschlagen"])[-1][:300]
        except subprocess.TimeoutExpired:
            state["fetchError"] = "GitHub nicht erreichbar (Zeitlimit)"
    shown = git("show", f"{ref}:VERSION", root=root)
    remote_version = shown.stdout.strip() if shown.returncode == 0 else None
    state["remote"] = remote_version if parse_version(remote_version) else None
    counts = git("rev-list", "--left-right", "--count", f"HEAD...{ref}", root=root)
    if counts.returncode == 0 and counts.stdout.split():
        ahead, behind = (int(value) for value in counts.stdout.split()[:2])
        state["ahead"], state["behind"] = ahead, behind
    status = git("status", "--porcelain", "--untracked-files=no", timeout=120, root=root)
    state["localChanges"] = len([line for line in status.stdout.splitlines() if line.strip()])

    state["available"] = bool(state["remote"]) and compare_versions(state["remote"], state["current"]) > 0
    if not state["available"]:
        if state["fetchError"] and not state["remote"]:
            state["reason"] = "GitHub nicht erreichbar"
        elif not state["remote"]:
            state["reason"] = "Auf GitHub noch keine Versionsdatei"
        elif state["remote"] and compare_versions(state["remote"], state["current"]) < 0:
            state["reason"] = "Lokaler Stand ist neuer als GitHub"
        else:
            state["reason"] = "aktuell"
    elif current_branch != branch:
        state["reason"] = f"Anderer Zweig ausgecheckt ({current_branch})"
    elif state["ahead"] > 0:
        state["reason"] = "Lokale Commits noch nicht auf GitHub – Update übersprungen"
    elif state["localChanges"] > 0:
        state["reason"] = "Lokale Änderungen vorhanden – Update übersprungen"
    elif state["behind"] == 0:
        state["reason"] = "Kein neuer Commit auf GitHub"
    else:
        state["canApply"] = True
        state["reason"] = "Update bereit"
    state["short"] = short_status(state)
    return state


def short_status(state: dict) -> str:
    """Kurzer Text für die Anzeige im Starter."""
    if state.get("applied"):
        return "aktualisiert" if state.get("deploy") in (None, "ok") else "Bereitstellung fehlgeschlagen"
    reason = state.get("reason") or ""
    if state.get("canApply"):
        return f"Update auf {state.get('remote')}"
    if state.get("available"):
        return f"{state.get('remote')} auf GitHub – wartet"
    if reason == "aktuell":
        return "aktuell"
    if reason.startswith("Lokaler Stand ist neuer"):
        return "lokal neuer als GitHub"
    if reason.startswith("GitHub nicht erreichbar"):
        return "GitHub nicht erreichbar"
    return reason or "unbekannt"


def log(state_dir: Path, message: str) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    stamp = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")
    with (state_dir / "update.log").open("a", encoding="utf-8") as handle:
        handle.write(f"[{stamp}] {message}\n")


def write_state(state_dir: Path, state: dict) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    target = state_dir / "update-state.json"
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(target)


def apply(state: dict, root: Path, deploy: list[str] | None, state_dir: Path, *, remote: str = "origin", deploy_timeout: int = 4 * 3600) -> dict:
    if not state.get("canApply"):
        return {**state, "applied": False}
    ref = f"{remote}/{state['branch']}"
    log(state_dir, f"Update {state['current']} → {state['remote']} ({ref})")
    merged = git("merge", "--ff-only", ref, timeout=300, root=root)
    if merged.returncode != 0:
        detail = (merged.stderr.strip().splitlines() or ["git merge --ff-only fehlgeschlagen"])[-1][:300]
        log(state_dir, f"Abbruch: {detail}")
        failed = {**state, "applied": False, "canApply": False, "reason": f"Zusammenführen nicht möglich: {detail}"}
        failed["short"] = short_status(failed)
        return failed
    result = {**state, "applied": True, "previous": state["current"], "current": read_local_version(root), "deploy": None}
    if deploy:
        log(state_dir, "Bereitstellung: " + " ".join(deploy))
        try:
            with (state_dir / "update-deploy.log").open("w", encoding="utf-8") as out:
                done = subprocess.run(deploy, cwd=root, stdout=out, stderr=subprocess.STDOUT, timeout=deploy_timeout, creationflags=CREATE_NO_WINDOW)
            result["deploy"] = "ok" if done.returncode == 0 else f"fehlgeschlagen (Code {done.returncode})"
        except (OSError, subprocess.TimeoutExpired) as error:
            result["deploy"] = f"fehlgeschlagen ({error.__class__.__name__})"
        log(state_dir, f"Bereitstellung {result['deploy']}")
        result["reason"] = "Update eingespielt" if result["deploy"] == "ok" else "Quellstand aktualisiert, Bereitstellung fehlgeschlagen – siehe update-deploy.log"
    else:
        result["reason"] = "Quellstand aktualisiert"
    log(state_dir, f"Fertig: {result['reason']}")
    result["short"] = short_status(result)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["version", "check", "launch"], help="version: nur lokale Version; check: prüfen; launch: prüfen und ggf. einspielen")
    parser.add_argument("--state-dir", default="var/update", help="Ablage für update-state.json und Protokolle (relativ zum Projekt)")
    parser.add_argument("--remote", default="origin")
    parser.add_argument("--branch", default=None, help="Standard: aktuell ausgecheckter Zweig")
    parser.add_argument("--deploy", nargs=argparse.REMAINDER, default=None, help="Befehl für die Bereitstellung nach dem Update (alle folgenden Argumente)")
    parser.add_argument("--no-fetch", action="store_true")
    args = parser.parse_args(argv)
    state_dir = (ROOT / args.state_dir).resolve()

    if args.command == "version":
        print(read_local_version() or "unbekannt")
        return 0
    try:
        state = check(ROOT, remote=args.remote, branch=args.branch, fetch=not args.no_fetch)
    except (OSError, subprocess.SubprocessError) as error:
        state = {"current": read_local_version(), "available": False, "canApply": False, "reason": f"Prüfung fehlgeschlagen ({error.__class__.__name__})"}
    if args.command == "launch":
        deploy = args.deploy or None
        state = apply(state, ROOT, deploy, state_dir, remote=args.remote)
    write_state(state_dir, state)
    print(json.dumps(state, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
