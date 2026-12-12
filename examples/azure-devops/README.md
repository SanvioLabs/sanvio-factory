# Example: an Azure DevOps connector

Ask the agent what work item 412 in the Website project says, or what changed
in a pull request there, and it reads the answer from your Azure DevOps instead
of waiting for you to paste it in. It reads work items, queries, repositories,
pull requests and their comment threads, branches, files, commits, wiki pages
and search. No tool that creates, changes or deletes anything runs.

Two things keep it to the projects you mean. Every call has to name a project
your `company/DATA.md` clears, or the factory's guard refuses it. And the
account it signs in as can see only those projects, which keeps out anything a
call reaches some other way, such as a work item fetched by its ID alone.

The connector is Microsoft's own MCP server, `@azure-devops/mcp`, run on your
machine through `npx` at a pinned version and signed in through the Azure CLI.
This folder holds its config for an invented organisation,
`fabrikam-example`. It works in a Claude Code session. The loop works Azure
DevOps too, through its own client rather than this server: *The loop on
Azure Repos* below.

![How the Azure DevOps connector fits. On the left, a Claude Code session started at the factory's root. Each call it makes to the azure-devops MCP server passes the factory's guard first, which allows only the 13 lookup tools and only for a project a company/DATA.md row clears with yes. Anything else is refused, never asked. In the middle, Microsoft's @azure-devops/mcp server, run through npx at a pinned version, loading only the core, work-items, repositories, wiki and search domains. It signs in with your az login. On the right, your Azure DevOps organisation. The identity you sign in as sees only the cleared projects, which is the hard boundary; the guard's check of each call's project is a second layer. Underneath: it reads only work items, queries, repositories, branches, files, commits, pull requests and their threads, wiki pages and search, and nothing that creates, changes or deletes runs.](how-it-fits.svg)

## You need

- The Azure CLI, `az`.
- Node.js, for `npx`.
- On Windows itself, rather than WSL, Claude Code starts an `npx` server
  through `cmd /c`: make the command `"cmd"` and put `"/c", "npx"` before the
  other args.

## Set it up

Run each step from the factory's root.

1. **Get an account that sees only the projects you'll clear.** Ask your
   organisation's admin for one with the Basic access level, added as a Reader
   to those projects and no others. Stakeholder access can't read the code in
   a private project, so `repo_file` and the pull request tools would come
   back empty.

   This account is the hard boundary. The server can fetch a work item, a pull
   request or a file by its ID alone, and a WIQL query in `wit_query` can name
   another project in its text, so whatever the account can see, the agent
   could reach. The guard's check of each call's project is a second layer.

   Sign in as it:

   ```sh
   az login --allow-no-subscriptions
   ```

   `--allow-no-subscriptions` is there because an account made for Azure
   DevOps usually has no Azure subscription, and without it the sign-in stops
   there. Add `--tenant <tenant-id>` if the account is a guest in your
   organisation's directory.

   The server asks `az` for a token as it needs one, so no token sits in a
   config file. The guard refuses the commands that print one, and the files
   under `~/.azure/` where `az` keeps them.

2. **Clear each project in `company/DATA.md`,** one row a project, in the table
   `/orientation` writes there:

   | Source | What's there | How you reach it | Cleared for this tool | Owner | Quality | Last checked |
   |---|---|---|---|---|---|---|
   | Azure DevOps: fabrikam-example/Website | Work items, repos, wiki; approved in the SOW, section 7.5 | azure-devops MCP server, read-only | yes | Delivery lead | source of record | 2026-12-10 |

   The guard reads two cells exactly. Source is
   `Azure DevOps: <organisation>/<project>`, first in the row. Cleared is `yes`
   and nothing else: "yes, per the SOW" doesn't count. Say where the approval
   is in *What's there*. A customer's project needs that customer's agreement
   in writing before its row says `yes`, the same as any other tool
   ([`steering/data-and-tools.md`](../../steering/data-and-tools.md)).
   This file and `.mcp.json` set what the connector may read, so the guard
   asks you before an agent changes either one, and the loop can't change
   them at all.

3. **Add the server to `.mcp.json`** at the factory's root. Copy the block in
   [`mcp-config.json`](mcp-config.json) and put your organisation where it says
   `fabrikam-example`. The guard reads the organisation from there. A server
   passed with `--mcp-config`, or added with `claude mcp add` without
   `--scope project` (which writes to your home folder), leaves the guard
   unable to read it, and it refuses every call. Configure it in `.mcp.json`
   and nowhere else: if your home folder's config also has a server named
   `azure-devops`, Claude Code may start that one, for an organisation the
   guard never checked.

   `.mcp.json` now names your organisation, so keep it out of git:

   ```sh
   echo .mcp.json >> .git/info/exclude
   ```

   In PowerShell, use `Add-Content .git/info/exclude .mcp.json`, since `>>`
   there can write a file git won't read.

   Each argument is there for a reason:

   | Argument | Why |
   |---|---|
   | `-y` | Lets `npx` fetch the package without asking |
   | `@azure-devops/mcp@2.11.1` | An exact version, so the code that runs is the code someone read. See *Raising the version* |
   | `fabrikam-example` | Your organisation, right after the package |
   | `-a azcli` | Sign in through `az`, so no token sits in a config file |
   | `-d core work-items repositories wiki search` | Load only the domains its lookups live in. With no `-d` the server loads every domain, pipelines and test plans included |

   **Name the server `azure-devops`.** That name is what the guard holds to its
   lookups and its cleared projects. Under any other name the guard treats it
   like any other server: it checks no project, lets the searches through, and
   asks you before a write instead of refusing it.

4. **Add `azure-devops` to Approved tools** in
   [`steering/data-and-tools.md`](../../steering/data-and-tools.md). The Tool cell
   is exactly `azure-devops`. In Plan, put the account's access level, such as
   Basic, and in Checked, the date you confirmed what it can see.

5. **Check it:**

   ```sh
   python3 scripts/check_setup.py
   ```

   Two lines matter. `mcp:` passes once Approved tools lists the server.
   `azure-devops:` passes when the server is named `azure-devops`, pinned,
   signed in with `azcli`, and loads none but the five domains, a
   `company/DATA.md` row clears a project of its organisation, `npx` is
   installed, and `az account show` says you're signed in. Each warns, with the fix, on
   anything that isn't.

   The check can't see which projects the account reaches. Run
   `az account show` yourself and confirm it's the restricted account. After
   any `az login` as someone else, for other work, sign back in as it before
   your next session: the agent reaches whatever the current sign-in can.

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

A wiki page asked for by its url is read only when the url is on
`dev.azure.com` and its project segment is a cleared project. An older
`*.visualstudio.com` url is refused.

## What it can't do

Every other tool of the `azure-devops` server is refused, never asked,
whatever the session's permissions say. Among them:

- **Anything that writes:** `wit_work_item_write`, `wit_work_item_comment_write`
  and `wit_work_item_link_write` (work items, comments and links),
  `repo_pull_request_write` and `repo_pull_request_thread_write` (pull
  requests, reviewers, votes and comments), `repo_file_write` (a commit),
  `repo_create_branch` and `wiki_upsert_page`.
- **Tools whose names read but which change or save something:** `wit_backlog`
  can reorder a backlog, `wit_work_item_attachment` saves a file to disk, and
  `wit_work_item_attachment_upload` uploads one.
- **Tools that take no project:** `core_list_projects`, `core_get_identity_ids`
  and `repo_pull_request_org` reach across the whole organisation.

A lookup naming no project, or a project no row clears, is refused too. The
pipelines, test plans, advanced security and `work` domains aren't loaded at
all.

## The loop on Azure Repos

The loop builds work items from a project cloned into [`projects/`](../../projects/) whose
origin is on Azure Repos, and opens a pull request for each, linked to the
work item. It doesn't use this server: it calls Azure DevOps' REST API
itself, from a fixed list of calls, signed in through `az`. A person
completes every pull request. [`HOW-IT-WORKS.md`](../../HOW-IT-WORKS.md) (*On a project on Azure
Repos*) has what it does and what it refuses.

1. **Clear the project.** The same `company/DATA.md` row as for this server:
   Source `Azure DevOps: <organisation>/<project>`, Cleared `yes`, once the
   customer has approved in writing that its work items go to a model. The
   loop refuses the project without it.
2. **Get the loop an identity of its own.** The loop changes things, so it
   needs the permissions in the table below, where this server's account is a
   Reader. Give it its own `az` sign-in, so the session's stays read-only:

       AZURE_CONFIG_DIR="$HOME/.azure-loop" az login

   Start the loop with the same `AZURE_CONFIG_DIR`. The loop's sandbox denies
   that folder to the commands it runs, as it does `~/.azure`.
3. **Let git reach the repository.** The loop pushes with `git push`, using
   your own Git credential, and never puts a token on git's command line.
   [Git Credential Manager](https://github.com/git-ecosystem/git-credential-manager) is the usual one. It comes with Git for
   Windows. Sign it in as the same identity.
4. **Clone the repository into `projects/<name>`,** with a `loop.json` that
   sets `test_command`, as for any project.
5. **Run the setup check with the loop's profile:**

       AZURE_CONFIG_DIR="$HOME/.azure-loop" python3 scripts/check_setup.py

   Its `azure-devops loop` line names the `az` profile it read, says what the
   loop would refuse, and whether `az` and git can reach the repository. It
   also warns when the sign-in sees more projects than `company/DATA.md`
   clears, giving how many.
6. **Tag a work item `loop-ready`** in Azure Boards, then run
   `python3 scripts/loop.py run --once --project projects/<name>`.

What the loop's identity needs, which the customer's admin grants:

| What the loop does | Permission |
|---|---|
| Find and read work items | Work items: *View work items in this node*, on the project's area path |
| Tag and comment on a work item, link it to a pull request | Work items: *Edit work items in this node* |
| Make the two tags, if the project doesn't have them yet | Project: *Create tag definition*, which Contributors have by default. Or a person makes the tags first |
| Push a branch | Repository: *Contribute* and *Create branch* |
| Open a pull request and comment on it | Repository: *Contribute to pull requests* |
| Read the project and its policy evaluations | Project: *View project-level information* |

It never needs the repository's *Bypass policies*, *Force push*, *Manage
permissions*, *Edit policies* or *Delete repository*, anything at the
organisation level, or any project `company/DATA.md` doesn't clear. Before
each run it reads the three repository permissions through Azure DevOps'
permission evaluation and stops, with one line, on any it lacks. Before it
takes a work item, it asks Azure DevOps whether it could change that work
item's tags, without saving the change, and passes over one it can't, with
one line.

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
organisation from the local server's arguments. Named `azure-devops`, the
hosted server has every call refused; under another name, the guard doesn't
hold it at all, and the setup check doesn't see it. This example uses the
local one.

## Files

| File | Does |
|---|---|
| [`mcp-config.json`](mcp-config.json) | The server's block, for an invented organisation, to copy into `.mcp.json` |
| [`how-it-fits.svg`](how-it-fits.svg) | The figure above |
