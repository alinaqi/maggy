# Spec check (ideavalidator)

Maggy can check a spec's acceptance criteria with the requirements check of
[ideavalidator](https://github.com/alinaqi/ideavalidator) before any code is planned.
The check reads the intent and the criteria. It returns findings: criteria that are wrong,
contradict each other, are unclear, cannot be tested, or are missing. Each finding has a
severity (`blocker`, `major`, `minor`) and often a question or suggested text.

The check runs in three places:

| Where | How |
|---|---|
| The runner's spec stage (`maggy run`) | REST call from the trusted runner process, after the spec reviewer says `ready` |
| The command line | `maggy spec check <spec.md or AWG ref>` |
| Interactive agents (Claude Code, Codex, OpenCode, pi) | the hosted `ideavalidator` MCP server's `check_requirements` tool |

## Opt in

The check is **off by default**. When it is on, spec text (title, description, criteria)
leaves your machine and goes to the hosted service run by Palgu.

1. Turn it on in your **personal** profile, `~/.maggy/harness.yaml`:

   ```yaml
   spec_check:
     provider: ideavalidator   # default: none
     mode: advisory            # advisory | required
   ```

   `maggy harness init` asks one question for this ("Check specs with ideavalidator?"). The
   default answer is no.
2. Store a Palgu API key for the runner and the CLI:

   ```bash
   maggy spec login                      # hidden prompt, or reads PALGU_API_KEY
   ```

   The key goes into `~/.maggy/tokens/palgu.token` with mode 0600 (directory 0700). It is never
   echoed. `PALGU_API_KEY` in the environment takes precedence over the file. A token file that
   other users can read is refused. `maggy spec logout` removes the file.
3. Run `maggy harness apply`, then `maggy harness doctor`. Doctor shows the provider, the mode,
   whether a repo lock turned the check off, whether the key file exists with mode 0600 (never
   its contents), the URL's host, and whether each agent has the MCP server wired.
   `maggy harness doctor --probe` also probes `HEAD <url>/health`.

All settings:

| Key | Default | Meaning |
|---|---|---|
| `provider` | `none` | `none` or `ideavalidator` |
| `url` | `https://ideavalidator-web.onrender.com` | https only; another host only from the personal profile |
| `mode` | `advisory` | `advisory` or `required` (see Modes) |
| `existing_app` | `auto` | `true`, `false`, or `auto` (the repo's default branch has commits) |
| `audience` | none | who the product is for, sent as context |
| `author_rounds` | `1` | author revisions driven by findings before a human is asked |
| `mcp` | `true` | wire the MCP server into interactive agents |

### Repo lock

A repo profile (`<repo>/.maggy/harness.yaml`) cannot turn the check on or change its URL. It
can turn it **off** for that repo:

```yaml
spec_check:
  provider: none
```

With this lock, the runner never calls the service, `maggy spec check` refuses even with
`--send`, and `harness apply` removes the MCP entries and the rule that Maggy manages for that
project (entries you added yourself are left alone; doctor reports them). The lock overrides a
personal `mode: required`, and doctor says so.

## Modes

In both modes, the spec reviewer decides first. The check runs only after the reviewer says
`ready`, and it never overrides a reviewer's `needs_clarification` or `blocked`.

When the verdict is `blocked` or `questions`, the author revises the draft with the findings.
The findings are passed as delimited, untrusted data. The reviewer re-reviews each revision,
and the new draft is checked again, up to `author_rounds` times. Then:

| Result after the rounds | `advisory` | `required` |
|---|---|---|
| `ok` | approved | approved |
| `questions` / `blocked` | approved, recorded as a gap | waiting for a human with **one** question |
| unavailable (HTTP error, timeout, redirect, malformed or wrong-contract reply, no key) | approved, recorded as a gap | waiting for a human: `requirements check unavailable: <reason>` |

The one question is the top-severity finding's question. If it has none, Maggy asks
`<req_id>: <message> How should this requirement change?`. Answer it as a comment on the AWG
item and set the item back to READY. The spec stage then drafts and reviews again, and checks
the new draft. A verdict is never reused for a different draft.

A check that did not run is never treated as `ok`. `mode: required` with `provider: none` is a
config error.

### What gets recorded

- Each check that ran is annotated on the item under `speccheck:<request_sha>:<response_sha>`
  with the request and the full response. `request_sha` is the sha256 of the canonical request
  JSON and `response_sha` that of the response, so re-checking the same request keeps every
  answer.
- The `spec-approved` DECISION gets a `spec_check` entry: verdict, counts by severity, model,
  contract, `request_sha`, `response_sha`, `criteria_sha`, url, mode and status (`ok`, `gap` or `unavailable`,
  with the reason).
- The draft PR's evidence table has a **Spec check** row: the verdict with counts and model, or
  `gap: unavailable (...)`, `gap: stale`, `gap: not checked`, `not configured` or
  `off (repo lock)`. The findings listed under it are those of the answer the DECISION names.

In `required` mode, the plan and verify stages accept only a fresh `ok` check: both shas must
still match the item. If the criteria, the intent or the context changed, or the item was
approved under advisory, the item goes back to `stage:spec` with the reason.

## Command line

```bash
maggy spec check docs/specs/coupon.md          # criteria from "- [AC1] text" lines
maggy spec check AWG-12                        # title, description and criteria of an AWG item
maggy spec check spec.md --json                # the contract response as JSON
maggy spec check spec.md --send                # send once although spec_check is off
maggy spec check spec.md --intent "..." --new-product
```

The intent is the spec's first heading plus its first plain paragraph, or `--intent`.
Exit codes: 0 ok, 1 questions, 2 blocked, 3 unavailable (including no key), 4 refused or usage
error.

## Interactive agents (MCP)

When `provider: ideavalidator` and `mcp: true`, `maggy harness apply` adds the remote MCP
server `ideavalidator` (`<url>/mcp`) as a managed entry for Claude Code, Codex, OpenCode and pi,
plus a shared `spec-check` rule. The rule tells agents to call `check_requirements` after
drafting acceptance criteria, fix blockers, ask you one question for majors, and fall back to
`maggy spec check <file>` when the tool is missing.

**Sign in inside the MCP session.** The first time, the agent calls the server's
`palgu_login` tool. It shows a code. Approve the code at palgu.ai, and the server holds the
key for that session and account. No Palgu key is written to any agent config, header,
environment variable or tool argument, and `check_requirements` takes no key parameter.

Worker sessions started by the runner never get this MCP server, and their environment is
scrubbed to an allowlist. Unattended runs use only the runner's REST call.

## Privacy

- Off by default. Nothing is sent until you set `provider: ideavalidator` in your personal
  profile, or pass `--send` to `maggy spec check`.
- What is sent: the item's title and description (capped at 4000 characters), its acceptance
  criteria, and context (project name, `audience`, `existing_app`). Code, diffs and secrets are
  not sent. The agents' rule tells them never to put secrets in a spec.
- The key is held in `PALGU_API_KEY` or the 0600 token file. It is never logged, never in
  argv, annotations, AWG records, PR bodies, worker environments or agent configs.
- The client uses https only and does not follow redirects, so the Bearer is never sent to a
  second host. It also caps the response size.
- Findings are untrusted data. They are delimited when fed back to the author, and the PR
  body's secret scan covers them.

## Tests

The exit test (`maggy/tests/test_spec_check_exit.py`) drives the runner's spec stage with the
real `awg` CLI and a local fake ideavalidator server. It skips when no suitable `awg` is
installed. One live test against the hosted service runs only with
`MAGGY_LIVE_SPECCHECK=1` and `PALGU_API_KEY` set; it spends Palgu credit.
