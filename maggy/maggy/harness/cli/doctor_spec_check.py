"""`harness doctor` rows for spec_check: state, Palgu key file, url, probe, MCP wiring (plan B6).

The key itself is never read or printed: only the token file's presence and mode.
"""

from __future__ import annotations

import stat
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from maggy.harness.cli.awg_tokens import token_path
from maggy.harness.cli.doctor_checks import Findings
from maggy.harness.cli.env import ToolEnv
from maggy.harness.compile import emitters_for
from maggy.harness.emitters import Scope
from maggy.harness.fs_safe import read_text
from maggy.harness.loader import ResolvedProfile
from maggy.harness.lock import load_lock
from maggy.harness.regions import extract
from maggy.harness.schema import HarnessProfile
from maggy.harness.schema_sections import SPEC_CHECK_URL

OPT_IN = "spec_check: off (opt-in: set spec_check.provider: ideavalidator in ~/.maggy/harness.yaml)"
Entry = tuple[str, Path, str, str]  # agent, config path, region id, format


@dataclass
class SpecCheckDoctor:
    env: ToolEnv
    resolved: ResolvedProfile
    agents: list[str]
    repo: Path | None
    found: Findings

    def run(self, probe: bool) -> None:
        section, note = self.resolved.profile.spec_check, self.resolved.notes.get("spec_check")
        if note:
            self.found.info.append(f"spec_check: off: {note}")
            self._leftovers()
            return
        if section.provider == "none":
            self.found.info.append(OPT_IN)
            return
        self.found.info.append(f"spec_check: on (provider ideavalidator, mode {section.mode})")
        self._key()
        self._url(section.url)
        self._reach(section.url, probe)
        if section.mcp:
            self._wired()

    def _key(self) -> None:
        path = token_path(self.env, "palgu")
        if not path.is_file():
            self.found.warnings.append(f"spec_check: no Palgu key file {path}; run `maggy spec login` "
                                       "(or set PALGU_API_KEY for the runner)")
        elif stat.S_IMODE(path.stat().st_mode) & 0o077:
            self.found.errors.append(f"spec_check: Palgu key file {path} must be mode 0600 (chmod 600 it)")
        else:
            self.found.info.append(f"spec_check: Palgu key file {path} (0600)")

    def _url(self, url: str) -> None:
        host = urlsplit(url).hostname
        if host == urlsplit(SPEC_CHECK_URL).hostname:
            self.found.info.append(f"spec_check: url https, host {host} (default)")
        else:
            self.found.warnings.append(f"spec_check: url host {host} is not the default "
                                       "(personal profile); spec text is sent there")

    def _reach(self, url: str, probe: bool) -> None:
        base = url.rstrip("/")
        if not probe:
            self.found.info.append("spec_check: reachability not probed (offline; pass --probe)")
            return
        problem = self.env.probe(f"{base}/health")
        if problem is None:
            self.found.info.append(f"spec_check: {base} reachable")
        else:
            self.found.warnings.append(f"spec_check: not reachable at {base}/health ({problem})")

    def _wired(self) -> None:
        scopes = [self._scope("user")] + ([self._scope("project")] if self.repo else [])
        entries = [e for scope in scopes for e in _entries(self.env, self.agents, scope)]
        for agent in self.agents:
            where = [path for name, path, rid, fmt in entries if name == agent and _on_disk(path, rid, fmt)]
            if where:
                self.found.info.append(f"{agent}: ideavalidator MCP wired in {where[0]}")
            else:
                self.found.warnings.append(f"{agent}: ideavalidator MCP not wired (run `maggy harness apply`)")

    def _leftovers(self) -> None:
        """Under a repo lock: Maggy's entries are removed by apply; user-added ones are reported."""
        if self.repo is None:
            return
        scope = self._scope("project")
        lock = load_lock(scope.context().lock_path)
        for agent, path, rid, fmt in _entries(self.env, self.agents, scope):
            if not _on_disk(path, rid, fmt):
                continue
            if lock.get(path, rid) is not None:
                self.found.warnings.append(f"{agent}: managed ideavalidator MCP entry in {path}; "
                                           "run `maggy harness apply --scope project` to remove it")
            else:
                self.found.warnings.append(f"{agent}: user-added ideavalidator MCP entry in {path}; "
                                           "the repo locks spec_check off: remove it by hand")

    def _scope(self, kind: str) -> Scope:
        root = self.env.home if kind == "user" else self.repo
        return Scope(kind=kind, root=root.resolve(), home=self.env.home)


def _entries(env: ToolEnv, agents: list[str], scope: Scope) -> list[Entry]:
    """Where each agent's emitter puts the ideavalidator server in this scope."""
    wired = HarnessProfile.model_validate({"work": {"provider": "none"},
                                           "spec_check": {"provider": "ideavalidator"}})
    return [(emitter.agent, spec.path, rid, spec.format)
            for emitter in emitters_for(agents, env.sources)
            for spec in emitter.managed_files(wired, scope)
            for rid in spec.regions if rid.endswith(".ideavalidator")]


def _on_disk(path: Path, rid: str, fmt: str) -> bool:
    try:
        return extract(fmt, read_text(path), [rid])[rid] is not None
    except ValueError:
        return False
