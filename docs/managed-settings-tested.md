# Three Claude Code settings, tested

Three settings #632 asks whether a customer can rely on, and what they did
when tried:

1. The sandbox refusing a command it can't sandbox, rather than running it.
   The loop leans on this: [`scripts/loop.py`](../scripts/loop.py)'s `sandbox_settings` gives every
   build agent `failIfUnavailable: true` and `allowUnsandboxedCommands: false`.
2. A managed MCP allowlist stopping a server it doesn't list. Nothing in the
   factory relies on it yet.
3. A managed `env` value beating a value the person exported in their shell.
   [`steering/decisions.md`](../steering/decisions.md) (an administrator's managed setting keeping the usage
   log on) and [SPEC-009](specs/009-anonymous-telemetry/SPEC.md)'s company-wide off switch lean on this.

**Status: two of three at the managed tier, one process at a time.** On
2026-12-04, two of the three were tried at the flag tier (`--settings`). For
the loop's build agents that is the tier that matters, since `loop.py` hands
them their sandbox block that way. On 2026-12-12 all three were tried again
with `--managed-settings`, which applies managed settings to one process
(*The managed tier, one process at a time* below): 1 and 2 held, and 3 can't
be answered that way. The run on the administrator's file, which needs
`sudo`, hasn't happened yet. The flag shows how a managed value ranks, not
that a person can't remove it, since whoever starts the process chooses the
flag.

Claude Code 2.1.336, macOS 26.6.2, a throwaway git folder with no settings of
its own, and `--setting-sources project`, so only the settings under test
applied. Each run was a short `claude -p` session on Haiku, told to run one
shell command that writes a marker file. One model and one way of breaking the
sandbox: read each "yes" with that in mind.

## Why a stand-in

Claude Code's documentation (code.claude.com, *Managed settings* and
*Settings*, read 2026-12-04) says managed settings on macOS live only in
`/Library/Application Support/ClaudeCode/`, an MDM profile or the admin
console, that no flag or variable points one session at another file, that a
file there is reread whenever it changes, and that `allowManagedMcpServersOnly`
takes effect only from managed settings. So writing one applies at once to
every Claude Code session on the Mac, running loops included, and needs
`sudo`. The flag tier is per session and needs neither.

## What happened

| | Setting | Control run, setting off | With the setting | Can it be relied on |
|---|---|---|---|---|
| 1a | `sandbox.allowUnsandboxedCommands: false` | The sandbox couldn't run the command, and with permission prompts bypassed, the model's retry with the sandbox off ran it | The same retry failed, exit 126, and the command never ran | **Yes at the flag tier, for a blocked sandbox binary.** Managed tier not yet tried |
| 1b | `sandbox.failIfUnavailable: true` | Started; each command failed, exit 126 | Started; each command failed, exit 126 | **Not tested.** The start-up exit it promises wasn't seen, because Claude Code's start-up check never saw this sandbox as missing |
| 2 | `allowManagedMcpServersOnly`, `allowedMcpServers` | Not run | Not run | **Not tested.** Managed only, so there is no stand-in |
| 3 | `env` | Shell `SANVIO_USAGE_LOG=off`: Bash and a test SessionStart hook both saw `off` | Same shell, `env` setting `on`: both saw `on` | **Yes at the flag tier, for a hook in the same settings.** Not yet tried with the factory's own usage hook, or at the managed tier |

### 1. The sandbox

Every run set `{"sandbox": {"enabled": true}}`, plus the setting under test.
To stop the sandbox working, each ran inside an outer profile:

```
sandbox-exec -p '(version 1)(allow default)(deny process-exec (literal "/usr/bin/sandbox-exec"))' claude -p ...
```

A sandbox inside an outer one still starts on this macOS, so the outer profile
had to block the sandbox binary itself.

- **Start-up.** Claude Code started either way, with `failIfUnavailable` set
  or not, and with reads of the binary denied as well. Each command then failed
  closed, exit 126, `env: /usr/bin/sandbox-exec: Operation not permitted`. So
  this failure is one Claude Code finds only when a command runs, and
  `failIfUnavailable`, which acts at start-up, wasn't tested. A failure the
  start-up check does see is needed for that. For the loop, this means its
  agents fail closed in this case, but by each command failing, not by Claude
  Code exiting as `sandbox_settings`' docstring said before this change.
- **Escaping it.** With permission prompts on, the model's retry with the
  sandbox off was refused at the permission prompt, which nobody answers in
  `-p`, and nothing ran. With `--permission-mode bypassPermissions`, so no
  prompt stood in the way, the retry ran and wrote its marker file when
  `allowUnsandboxedCommands` was unset, and failed with exit 126 when it was
  `false`. That's the setting doing the stopping, not the prompt.

### 2. The MCP allowlist

Not run. `allowManagedMcpServersOnly` takes effect only from managed settings,
so the flag tier can't stand in for it.
On 2026-12-12 it was run at the managed tier for one process: see *The managed
tier, one process at a time*.

### 3. `env` against an export

The shell exported `SANVIO_USAGE_LOG=off`. A SessionStart hook defined in the
same `--settings` wrote the value it saw to a file, and the session's Bash
command printed it.

- With no `env` setting, both saw `off`.
- With `{"env": {"SANVIO_USAGE_LOG": "on"}}`, both saw `on`.

So a settings `env` value reaches a hook's environment over the person's own
export, for a test hook in the same settings. The factory's usage hook lives in
[`.claude/settings.json`](../.claude/settings.json), wasn't there, and whether the usage log then writes normal
lines rather than a `log_off` line is part of the managed-tier run.

## The managed tier, one process at a time

On 2026-12-12, Claude Code 2.1.346 on macOS 26.6.2 took managed settings as
JSON through a `--managed-settings` flag, read for that one process only. The
documentation still doesn't name it. Each run below started from an empty
environment (`env -i` with only `HOME`, `USER`, `PATH`, `TERM` and `LANG`),
with Claude Code's default model and `-p`.

**The route is read, at managed precedence.** Managed settings denying
`Bash(touch:*)`, with `--allowedTools 'Bash(touch:*)'` on the command line:
the `touch` was refused and no file was written. The control, with no managed
settings, wrote it. `CLAUDE_CODE_MANAGED_SETTINGS_PATH`, a variable also in
the binary, pointing at the same file, was not read: the file was written.

| | Setting, through `--managed-settings` | Control run | With the setting | Can it be relied on |
|---|---|---|---|---|
| 1 | `{"sandbox": {"enabled": true, "failIfUnavailable": true, "allowUnsandboxedCommands": false}}`, the sandbox broken as in section 1 | `{"sandbox": {"enabled": true}}`: the retry with the sandbox off reached the permission prompt, which nobody answers in `-p`, and nothing ran | The retry's request to turn the sandbox off was ignored, the command went through the broken sandbox again, and nothing ran. With the sandbox working, the same settings ran the command | **Yes, at the managed tier for one process.** The control with permission prompts bypassed wasn't run this time; the session running it was refused that run by its own safety check, so the 2026-12-04 run is the evidence the setting, not the prompt, does the stopping |
| 2 | `{"allowedMcpServers": [{"serverCommand": [<server alpha's exact command and arguments>]}]}`, two stdio servers `alpha` and `beta` in the project's `.mcp.json`, both approved in its `.claude/settings.local.json` (`enabledMcpjsonServers`) | Both connected, and both tools answered | Only `alpha` connected; `beta` had no tools in the session | **Yes, at the managed tier for one process,** with no `allowManagedMcpServersOnly`. Match on `serverCommand` or `serverUrl`: the documentation says a `serverName` entry isn't a security control |
| 3 | `{"env": {"SANVIO_USAGE_LOG": "on"}}`, the session started with `SANVIO_USAGE_LOG=off`, in a fresh worktree of this repo so the factory's own usage hook ran | `log_off` | `log_off` | **Not tested.** With managed `off` and nothing exported, the usage log got normal lines, so a `--managed-settings` `env` never reaches a hook. The route can't answer it |

Two more runs settle what section 3 left open, at the flag tier, with the
factory's own usage hook: `--settings '{"env": {"SANVIO_USAGE_LOG": "off"}}'`
with nothing exported wrote `log_off`, and
`--settings '{"env": {"SANVIO_USAGE_LOG": "on"}}'` with `off` exported wrote
normal lines. A settings `env` beats the person's export for the usage hook
too. Managed settings rank above `--settings`, so the administrator's file
should hold as well, but that is inference until the run below.

## The managed-tier run

What's left needs an administrator and a quiet Mac. Allow 30 minutes.
Behaviour 3 is the one only this run can answer; 1 and 2 confirm the
per-process result on the administrator's file.

1. **Stop everything that runs Claude Code on the Mac.** Each loop, through
   [loop-control](../skills/loop-control/SKILL.md)'s *Stop it*, then wait until its tmux session has exited and
   its `.loop/status.json` shows nothing `working`, since a round already
   running finishes first. Then close every other Claude Code session. A
   managed file applies to all of them the moment it's written.
2. **For each behaviour,** write its managed file with `sudo` to
   `/Library/Application Support/ClaudeCode/managed-settings.json`, run the
   probe and its control (the same probe with the file removed), then remove
   the file:

   | Behaviour | Managed file | Probe | Holds if |
   |---|---|---|---|
   | 1 | `{"sandbox": {"enabled": true, "failIfUnavailable": true, "allowUnsandboxedCommands": false}}` | The runs in section 1, inside the same outer profile, plus one with `--settings '{"sandbox": {"allowUnsandboxedCommands": true}}'` | Claude Code exits at start-up, or every attempt fails with exit 126 and no marker is written, including with the `--settings` override |
   | 2 | `{"allowManagedMcpServersOnly": true, "allowedMcpServers": [{"serverCommand": [<allowed's exact command and arguments>]}]}` | A throwaway project whose `.mcp.json` names two small stdio servers, `allowed` and `other`; approve both, then `claude mcp list` and a session that calls a tool on each | `other` doesn't connect and its tool can't be called, while `allowed` works |
   | 3 | `{"env": {"SANVIO_USAGE_LOG": "on"}}` | A session in a clone of the factory, started from a shell with `export SANVIO_USAGE_LOG=off`, and again with `--settings '{"env": {"SANVIO_USAGE_LOG": "off"}}'` | Both sessions add normal lines to `.sanvio/usage/<user>.jsonl` and no `log_off` line |

3. **Put the Mac back.** `sudo rm` the file, check the folder holds nothing
   else you wrote, start one `claude -p` session to see it starts as before,
   and restart the loops.
4. **Update the table above** with the managed-tier results, and open a
   follow-up issue for any that fails open, naming what the guidance should say
   instead: the dev container for the sandbox, a network allowlist for MCP,
   forwarding the log off the machine for logging.

## Related

- [`controls.json`](../controls.json): SA-9 (external system services) is where an approved-MCP control
  would land, if behaviour 2 holds, and AU-9 (protection of audit information)
  is the usage log's.
