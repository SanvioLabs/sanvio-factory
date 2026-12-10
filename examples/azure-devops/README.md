# Example: an Azure DevOps connector

Ask the agent what work item 412 says, or what changed in a pull request, and
it reads the answer from your Azure DevOps instead of waiting for you to paste
it in. It reads work items, queries, repositories, pull requests and their
comment threads, branches, files, commits, wiki pages and search, and nothing
else: no tool that creates, changes or deletes anything runs, and only the
projects your `company/DATA.md` clears can be read.

The connector is Microsoft's own MCP server, `@azure-devops/mcp`, run on your
machine through `npx` at a pinned version and signed in with your `az login`.
This folder holds its config for an invented organisation,
`fabrikam-example`. It works in a Claude Code session. The loop doesn't work
Azure DevOps issues or open pull requests there yet: that comes in a later part
of [SPEC-011](../../docs/specs/011-azure-devops-connector/SPEC.md).

![How the Azure DevOps connector fits. On the left, a Claude Code session started at the factory's root. Each call it makes to the azure-devops MCP server passes the factory's guard first, which allows only the lookup tools and only for a project a company/DATA.md row clears with yes. Anything else is refused, never asked. In the middle, Microsoft's @azure-devops/mcp server, run through npx at a pinned version, loading only the core, work-items, repositories, wiki and search domains. It signs in with your az login. On the right, your Azure DevOps organisation. The identity you sign in as sees only the cleared projects, which is the hard boundary; the guard's check of each call's project is a second layer.](how-it-fits.svg)

## Set it up

Run each step from the factory's root.

1. **Sign in as an identity that sees only the projects you'll clear.**

   ```sh
   az login
   ```

   That identity's own permissions are the hard boundary. The server can reach
   a work item, a pull request or a file by its ID alone, so a project the
   identity can see is a project the agent could reach. The guard's check of
   each call's project is a second layer, not the first. Ask your
   organisation's admin for an account added to those projects only, with read
   access. The server signs in through `az` and keeps no token in a file, and
   the guard refuses the commands that would print one.

2. **Clear each project in `company/DATA.md`,** one row a project, in the table
   `/orientation` writes there. The Source cell is
   `Azure DevOps: <organisation>/<project>` and the Cleared cell is `yes`:

   | Source | What's there | How you reach it | Cleared for this tool | Owner | Quality | Last checked |
   |---|---|---|---|---|---|---|
   | Azure DevOps: fabrikam-example/Website | Work items, repos, wiki | azure-devops MCP server, read-only | yes | Delivery lead | source of record | 2026-12-10 |

   A customer's project needs that customer's agreement in writing before its
   row says `yes`, the same as any other tool
   ([`steering/data-and-tools.md`](../../steering/data-and-tools.md)).

3. **Add the server to `.mcp.json`** at the factory's root. Copy the block in
   [`mcp-config.json`](mcp-config.json) and put your organisation where it says
   `fabrikam-example`. The guard reads the organisation from there, so a
   config passed with `--mcp-config` alone leaves it refusing every call.
   `.mcp.json` now names your organisation, so keep it out of git:

   ```sh
   echo .mcp.json >> .git/info/exclude
   ```

   Each argument is there for a reason:

   | Argument | Why |
   |---|---|
   | `@azure-devops/mcp@2.11.1` | An exact version, so the code that runs is the code someone read. See *Raising the version* |
   | `fabrikam-example` | Your organisation, right after the package |
   | `-a azcli` | Sign in with your `az login`, so no token sits in a config file |
   | `-d core work-items repositories wiki search` | Load only the domains its lookups live in. With no `-d` the server loads every domain, pipelines and test plans included |

   The server's name has to be `azure-devops`: that's the name the guard holds
   to its lookups.

4. **Add `azure-devops` to Approved tools** in
   [`steering/data-and-tools.md`](../../steering/data-and-tools.md), with the plan
   behind your sign-in and the date you checked it.

5. **Check it:**

   ```sh
   python3 scripts/check_setup.py
   ```

   Its `azure-devops:` line passes when the server is named, pinned, signed in
   with `azcli` and held to the five domains, a `company/DATA.md` row clears a
   project of its organisation, and `az account show` says you're signed in. It
   warns, with the fix, on each one that isn't.

6. **Start a new session at the root.** Claude Code asks before it starts a
   server `.mcp.json` names, and before each tool's first run. Name the project
   when you ask: "what does work item 412 in the Website project say?" A call
   that names no project is refused.

## What it can read

The guard allows these tools of the `azure-devops` server, and only with a
project a `company/DATA.md` row clears. Each one reads; the server's writes are
separate tools. Read against `TOOLSET.md` at v2.11.1 on 2026-12-10.

| Tool | Reads |
|---|---|
| `core_list_project_teams` | The teams in a project |
| `wit_work_item` | A work item or several by ID, its comments and revisions, the work items in an iteration, a work item type |
| `wit_query` | A saved query and its results, or a WIQL query |
| `search_workitem` | Work items by text and filters |
| `repo_repository` | A repository, or the repositories in a project |
| `repo_branch` | A branch, or a repository's branches |
| `repo_file` | A file's text at a branch, tag or commit, or a folder's contents |
| `repo_search_commits` | Commits, by text, author or date |
| `repo_pull_request` | A pull request, or a repository's pull requests |
| `repo_pull_request_thread` | A pull request's comment threads and their comments |
| `search_code` | Code across a project's repositories |
| `wiki` | Wikis, their pages, and a page's content |
| `search_wiki` | Wiki pages by keywords |

## What it can't do

Every other tool of the server is refused, never asked, whatever the session's
permissions say. Among them:

- **Anything that writes:** `wit_work_item_write`, `wit_work_item_comment_write`
  and `wit_work_item_link_write` (work items, comments and links),
  `repo_pull_request_write` and `repo_pull_request_thread_write` (pull
  requests, reviewers, votes and comments), `repo_file_write` (a commit),
  `repo_create_branch`, `wiki_upsert_page`, and `work_iteration_write`.
- **Tools whose names read but which change or save something:** `wit_backlog`
  can reorder a backlog, `wit_work_item_attachment` saves a file to disk, and
  `wit_work_item_attachment_upload` uploads one.
- **Tools that take no project:** `core_list_projects`, `core_get_identity_ids`
  and `repo_pull_request_org` reach across the whole organisation.

A lookup naming no project, or a project no row clears, is refused too. The
pipelines, test plans, advanced security and `work` domains aren't loaded at
all.

## Raising the version

A later release could add a write under a lookup's name, and the guard decides
by name. So before you raise the pin:

1. Read that release's `docs/TOOLSET.md` in
   [microsoft/azure-devops-mcp](https://github.com/microsoft/azure-devops-mcp).
2. Check that each tool in *What it can read* still only reads, in every
   action it takes, and still takes a `project`.
3. Change the version in your `.mcp.json`, and in this folder's
   [`mcp-config.json`](mcp-config.json) and the date above if you're updating
   the example.

## The hosted server

Microsoft also runs the server for you at
`https://mcp.dev.azure.com/<organisation>`, in preview. It needs no install,
but it signs in through Claude Code rather than `az`, and the guard reads the
organisation from the local server's arguments. With the hosted server, the
guard refuses every call it makes. This example uses the local one.

## Files

| File | Does |
|---|---|
| [`mcp-config.json`](mcp-config.json) | The server's block, for an invented organisation, to copy into `.mcp.json` |
| [`how-it-fits.svg`](how-it-fits.svg) | The figure above |
