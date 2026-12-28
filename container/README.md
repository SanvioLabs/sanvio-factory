# The factory in a container

A Linux container that runs the loop with no one at a keyboard. Start it and it clones the factory and your projects, works the issues labelled for the loop, opens pull requests, and either keeps watching or exits when its work is done. It runs the same on Docker Desktop for Windows or macOS and on a Linux server, and nothing needs installing on the machine but Docker.

It's for a server, a scheduler or a pipeline. To work on the factory by hand in VS Code, use the [dev container](../.devcontainer/README.md) instead.

Alt text: you start the container with settings and sign-ins as environment variables. A read-only folder from your machine, /config, gives it loop.json and company/. At start it signs in to Azure if a service principal is set, clones the factory into /factory and each project into /factory/projects, then runs one loop per project. The loops read issues and open pull requests on GitHub or Azure DevOps, send their agents' prompts to the model's provider, and write their records to /state, a volume that outlives the container.

```mermaid
flowchart LR
  subgraph host["Your machine"]
    env["Settings and sign-ins<br/>(environment variables)"]
    cfg["config folder:<br/>loop.json, company/"]
  end
  subgraph box["Container, user factory"]
    start["start.py"]
    clones["/factory: the factory<br/>and projects/name"]
    loops["One loop per project"]
  end
  state[("/state volume:<br/>the loop's records")]
  host_git["GitHub or Azure DevOps"]
  model["The model's provider"]
  env --> start
  cfg -- "read-only" --> start
  start -- "clones" --> clones
  start --> loops
  loops -- "issues, branches, pull requests" --> host_git
  loops -- "agents' prompts" --> model
  loops --> state
```

## Build it

From a clone of this repository:

```
docker build -t sanvio-factory container
```

Everything in the image is pinned: the base image by digest, Node and `gh` by version and checksum, `az` by version from Microsoft's signed package source, Claude Code and Codex by version. A new version of any of them is a change to [`Dockerfile`](Dockerfile) and a new build. The image is about 2.7 GB, most of it `az`. It holds Python 3.12, git, Node 24, `gh`, `az`, Claude Code and Codex. If your projects' tests need anything else, such as Java or .NET, build your own image `FROM sanvio-factory` and add it.

`docker compose build`, run in this folder, builds the same image.

## Start it

Put the factory's `loop.json` in a folder called `config` beside [`compose.yaml`](compose.yaml), with `company/` next to it if a project is on Azure Repos. If your factory's repository has a `company/` of its own, the one in `config` is used instead. Git ignores the `config` folder. To keep it somewhere else, set `FACTORY_CONFIG_DIR` to its path. Each project still needs its own `loop.json` with a `test_command`, in its own repository, as [`HOW-IT-WORKS.md`](../HOW-IT-WORKS.md) says.

Then set the settings and the sign-ins in the shell that starts it, and pick a mode:

| Mode | Command | What it does | Exits with |
|---|---|---|---|
| watch | `docker compose up -d` | Works every labelled issue, then keeps polling for new ones, until stopped or until `FACTORY_FOR` runs out | 0 when stopped or when `FACTORY_FOR` ends; 1 if a loop ends with nothing asking it to |
| once | `docker compose run --rm -e FACTORY_MODE=once factory` | Works the issues labelled now, then exits | 0 when the pass finished, even if it blocked an issue; the first loop's non-zero code if one failed. For a code per issue, use issue mode |
| issue | `docker compose run --rm -e FACTORY_MODE=issue -e FACTORY_ISSUE=12 factory` | Works issue 12 alone, then exits | 0 a pull request, 2 blocked, 3 over budget, 1 anything else |

The settings:

| Variable | Needed | What it is |
|---|---|---|
| `FACTORY_MODE` | yes | `watch`, `once` or `issue`. The compose file sets `watch` unless you say otherwise |
| `FACTORY_REPO` | yes | Your copy of the factory, as an https URL with no user name or token in it |
| `FACTORY_PROJECTS` | no | Your projects, as `name=url` pairs separated by spaces, such as `app=https://github.com/acme/app.git api=https://dev.azure.com/acme/shop/_git/api`. Each is cloned into `projects/<name>` and gets a loop of its own |
| `FACTORY_ISSUE` | issue mode | The issue's number |
| `FACTORY_ISSUE_PROJECT` | no | In issue mode, the project the issue is in. Without it, the issue is on the factory's own repository |
| `FACTORY_FOR` | no | In watch mode, how long to run, such as `8h`, as `loop.py run --for` takes it |
| `FACTORY_OWN_LOOP` | no | `on` runs a loop for the factory's own repository beside the projects'. Off unless there are no projects |
| `FACTORY_GIT_NAME`, `FACTORY_GIT_EMAIL` | no | The name and email on the loop's commits. `Sanvio Factory` and `factory@sanvio-factory.invalid` unless set. To have GitHub show the commits as your bot account's, use that account's name and its `noreply` address from its email settings |

With `docker run` instead of compose, pass the same variables with `-e NAME` (no value, so it comes from your shell), mount a volume at `/state` and your config folder at `/config:ro`, and give `--stop-timeout 7200`.

`docker logs` shows what the loops did, each line prefixed with its project's name when there's more than one. The last line names the mode, the issue, each loop's exit code and the container's, such as `factory: issue mode, issue #12: projects/app exited 0; exit 0`. The loops' records, `status.json`, `loop.log` and each issue's plan, test output and review, are on the `/state` volume and survive the container.

If a setting is missing or wrong, the container exits 1 before it clones anything, with one line naming it.

Each running container needs its own `/state` volume. A second one started on a volume another is using exits 1 at once, saying so. So stop the watching container before you `docker compose run` an issue on the same volume, or give the run a volume of its own with `-v factory-issue:/state`.

## Stop it

`docker compose down`, or `docker stop` for a container started with `docker run`. Each loop finishes the round it's on and stops before its next round, as `loop.py stop` does, and then the container exits. A round that has already built can still push and open a pull request. Most rounds take minutes, but one can hold a step-back, the build, the tests and the review, each allowed 30 minutes by default, so the compose file gives Docker 2 hours before it kills the container. If you raise `agent_timeout` or `test_timeout` in `loop.json`, raise `stop_grace_period` with them.

`down` removes the stopped container and keeps the `/state` volume, so the next `docker compose up` starts a new container with fresh clones and the loops' records where they were. Each start needs a new container: one stopped with `docker compose stop` and started again refuses, since its `/factory` already holds the last run's clones. `docker run --rm` removes the container for you.

To keep a loop from picking an issue straight back up next time, take the ready label off the issue before you stop, as the [`loop-control`](../skills/loop-control/SKILL.md) skill describes. `docker kill` stops at once and can leave a half-made branch behind.

In watch mode, when one project's loop exits, the container stops the others the same way and exits, naming the project whose loop ended first.

## Sign-ins

Each is an environment variable, passed by name from the shell, a scheduler's secret store or a pipeline's secrets. None goes in the image, [`compose.yaml`](compose.yaml), `loop.json` or any file in a repository. `az` keeps its sign-in in the container's own home folder, never on `/state`, so it goes when the container is removed.

**GitHub: `GH_TOKEN`.** A fine-grained personal access token, limited to the factory's repository and your projects', with a short expiry. Give it these repository permissions: Contents read and write, Pull requests read and write, Issues read and write, Commit statuses read, and Metadata read. GitHub doesn't offer a fine-grained token a Checks permission, and issue mode doesn't need one. If your organisation signs in through SAML SSO, authorize the token for the organisation on its settings page, or GitHub refuses it. The loop runs as the token's owner, so a bot account made for the factory keeps its pull requests apart from a person's. A GitHub App's token doesn't work yet: the loop asks GitHub who it is, which an App can't answer.

**Azure DevOps: `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, and `AZURE_CLIENT_SECRET` or `AZURE_CLIENT_CERTIFICATE_PATH`.** A service principal: an app registration in Entra ID, which your identity team creates and can revoke like any other. Add it to the Azure DevOps organisation as a user, with access to only the projects the factory works, and permission to read and update work items and to push branches and open pull requests in those repositories. Give it a client secret, or better a certificate: mount the PEM file read-only into the container and set `AZURE_CLIENT_CERTIFICATE_PATH` to its path there. At start the container runs `az login --service-principal` with them, before it clones anything, and git then gets its Azure Repos sign-in from `az` through [`git-credential-azure`](git-credential-azure). A secret is passed to `az login` on its command line for the second it runs, and is then taken out of the environment the loops get. A failed sign-in exits 1 with one line, and nothing from `az`.

**The agent: one of `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` or `CLAUDE_CODE_OAUTH_TOKEN` for Claude Code, or `OPENAI_API_KEY` or `CODEX_API_KEY` for Codex.** Set the one for the agent `loop.json` names; the container refuses to start without it. An API key from the provider's console works anywhere. Where your company signs in to Claude through SSO on a Team or Enterprise plan, a person signs in once on their own machine and runs `claude setup-token`, which prints a long-lived token for `CLAUDE_CODE_OAUTH_TOKEN`. That token acts as that person's account, so make it for an account meant for the factory and revoke it when the factory stops using it.

## The loop's sandbox

On a Mac the loop can run its agents' shell commands in Claude Code's sandbox, set by `network_allow` in `loop.json`. That sandbox can't start inside a container, so set `"network_allow": null` in the `loop.json` you give it; with a list, the loop logs an `ERROR` and takes no issue. Test, setup and generate commands also run without `sandbox-exec`, which only macOS has, and the loop says so in one `WARN` line when it starts.

So the container is the boundary. The next section says what that does and doesn't hold.

## What the container doesn't stop

It keeps the machine it runs on out of reach: no SSH keys, no cloud credentials, no files but the ones you mount. It doesn't limit what runs inside it. Anything running in the container, whether an agent, a test command or a dependency's install script, can:

- read the sign-ins it was given. The loop doesn't put `GH_TOKEN` or the Azure secret in an agent's environment, but an agent's shell runs as the same user as the loop and can read them anyway. So their scope is the protection: a token limited to the repositories the factory works, a service principal with access to only its projects, and an agent account meant for the factory;
- read and change every file in `/factory` and the `/state` volume;
- reach any address on the network. There is no egress firewall, so it can send what it reads anywhere. Docker's own network settings, or a firewall in front of the host, are where to limit that.

Run one container per team or customer, each with its own sign-ins, and never two teams' repositories in one container.

## The agent's account

Every issue's text, your code and your test output go to the model the agent runs on. Use an account whose terms bar the provider from training on it: an API key, or a business or enterprise plan. A personal plan leaves training to a setting the provider controls. Record the plan, and the date you checked it, in the *Approved tools* table of [`steering/data-and-tools.md`](../steering/data-and-tools.md), as you would for an agent on a laptop.

## What leaves the container

- To GitHub or Azure DevOps: branches, pull requests, comments and labels, as the loop makes them anywhere.
- To the model's provider: each agent's prompts, which hold the issue, the code it reads and the output of the commands it runs.
- To the `/state` volume: the loop's records, which stay on the Docker host.
- Whatever your projects' own setup and test commands send, such as a package install.

Nothing else is sent by the factory. Its log goes to `docker logs` on the host.

## Not yet tried

GitHub with Claude Code has worked real issues end to end: issue mode, with a pull request and a block, and watch mode with two projects, a stop and a restart, on macOS; once mode on Windows 10 with Docker Desktop. Two paths are built and checked by tests with stand-ins, but haven't run against the real service yet:

- **Codex** as the agent, signed in with `OPENAI_API_KEY` or `CODEX_API_KEY`.
- **Azure DevOps**, with a service principal: the sign-in, cloning and pushing to Azure Repos, and reading work items.

Until each has, try it on a repository that doesn't matter first, and open an issue on the factory's repository saying what you found.
