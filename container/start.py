#!/usr/bin/env python3
"""The factory container's entry point (SPEC-016): clone the factory and its projects, run the loop in the mode
it was given, and exit when that mode's work is done.

Everything it needs comes from the environment and a read-only /config folder, never from the image:

  FACTORY_MODE           watch, once or issue
  FACTORY_REPO           the factory's own repository, an https URL
  FACTORY_PROJECTS       optional: name=url pairs, space-separated, each cloned into projects/<name>
  FACTORY_ISSUE          issue mode: the issue's number
  FACTORY_ISSUE_PROJECT  issue mode, optional: the project the issue is in
  FACTORY_FOR            watch mode, optional: how long to run, as loop.py run --for takes it
  FACTORY_OWN_LOOP       watch and once modes, optional: on runs the factory's own loop beside the projects'
  FACTORY_GIT_NAME       optional: the name on the loop's commits, Sanvio Factory unless set
  FACTORY_GIT_EMAIL      optional: the email on the loop's commits, factory@sanvio-factory.invalid unless set

and the sign-ins: GH_TOKEN and the agent's, which it only checks are there, and Azure DevOps' service
principal, AZURE_CLIENT_ID and AZURE_TENANT_ID with AZURE_CLIENT_SECRET or AZURE_CLIENT_CERTIFICATE_PATH, which it
signs az in with before it clones anything.
/config holds loop.json, which is required, and company/, which an Azure Repos project needs.

Standard library only, as scripts/ is. FACTORY_HOME, FACTORY_CONFIG and FACTORY_STATE move /factory, /config
and /state, for the tests.
"""
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

MODES = ("watch", "once", "issue")
# The loop's roles, each a command or a name such as claude, codex or ollama:<model> (scripts/loop.py DEFAULTS).
ROLES = ("agent", "tester_agent", "reader_agent", "review_agent", "step_back_agent")
DEFAULT_AGENT = "claude"
# Each agent that signs in, and the variables any one of which signs it in, as the loop passes them to agents.
SIGN_INS = {"claude": ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"),
            "codex": ("OPENAI_API_KEY", "CODEX_API_KEY")}
PROJECT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
HTTPS_URL = re.compile(r"https://[A-Za-z0-9.-]+(?::[0-9]+)?/[^\s@?#]+")
# Git's credential helpers, by host, given to git through GIT_CONFIG_COUNT so no clone's config holds one. The
# empty helper first clears any a config file names, so none is asked for a token or handed one to store.
HELPERS = (("credential.helper", ""), ("credential.https://github.com.helper", "!gh auth git-credential"))
# Azure Repos' hosts, which get container/git-credential-azure when a service principal signed in.
AZURE_HOSTS = ("https://dev.azure.com", "https://*.visualstudio.com")
AZURE_HELPER = Path(__file__).resolve().parent / "git-credential-azure"
GIT_NAME, GIT_EMAIL = "Sanvio Factory", "factory@sanvio-factory.invalid"
EMAIL = re.compile(r"[^\s@<>]+@[^\s@<>]+")
IDENTITY_NEEDS = ("FACTORY_GIT_NAME must be one line and FACTORY_GIT_EMAIL an email address, as git's user.name and "
                  "user.email")
AZURE_NEEDS = "AZURE_CLIENT_ID needs AZURE_TENANT_ID, and AZURE_CLIENT_SECRET or AZURE_CLIENT_CERTIFICATE_PATH"


class Refused(Exception):
    """Input the container can't start on. Its message is the one line it prints; never a value read."""


def paths(environ):
    return (Path(environ.get("FACTORY_HOME") or "/factory"), Path(environ.get("FACTORY_CONFIG") or "/config"),
            Path(environ.get("FACTORY_STATE") or "/state"))


def agent_name(value):
    """claude, codex or another agent's name, from a role's value: a name with an optional :model, or a command."""
    words = (value or "").split()
    if not words:
        return None
    name = os.path.basename(words[0].partition(":")[0])
    return name[:-4] if name.lower().endswith(".exe") else name


def agents_named(cfg):
    """Every agent name cfg's roles start, its projects' entries included. An empty role falls back to agent."""
    names = set()
    for scope in [cfg] + [entry for entry in (cfg.get("projects") or {}).values() if isinstance(entry, dict)]:
        for role in ROLES:
            value = scope.get(role)
            if isinstance(value, str) and value.strip():
                names.add(agent_name(value))
    if not isinstance(cfg.get("agent"), str) or not cfg["agent"].strip():
        names.add(DEFAULT_AGENT)
    return names


def read_inputs(environ):
    """The container's inputs from environ and /config, or Refused naming the first that's missing or wrong."""
    home, config, state = paths(environ)
    mode = environ.get("FACTORY_MODE", "")
    if mode not in MODES:
        raise Refused("FACTORY_MODE must be watch, once or issue")
    issue = None
    if mode == "issue":
        raw = environ.get("FACTORY_ISSUE", "")
        if not raw.isdigit() or int(raw) < 1:
            raise Refused("FACTORY_ISSUE must be the issue's number in issue mode")
        issue = int(raw)
    repo = environ.get("FACTORY_REPO", "")
    if not HTTPS_URL.fullmatch(repo):
        raise Refused("FACTORY_REPO must be the factory's https URL, with no user name or token in it")
    projects = {}
    for pair in environ.get("FACTORY_PROJECTS", "").split():
        name, _, url = pair.partition("=")
        if not PROJECT_NAME.fullmatch(name) or not HTTPS_URL.fullmatch(url) or name in projects:
            raise Refused("FACTORY_PROJECTS must be name=https-url pairs, each name once, with no user name or token"
                          " in a URL")
        projects[name] = url
    issue_project = environ.get("FACTORY_ISSUE_PROJECT") or None
    if mode == "issue" and issue_project is not None and issue_project not in projects:
        raise Refused("FACTORY_ISSUE_PROJECT must name one of FACTORY_PROJECTS")
    try:
        cfg = json.loads((config / "loop.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Refused("{} must hold the factory's loop.json".format(config / "loop.json"))
    if not isinstance(cfg, dict):
        raise Refused("{} must hold a JSON object".format(config / "loop.json"))
    for name in sorted(agents_named(cfg)):
        wanted = SIGN_INS.get(name)
        if wanted and not any(environ.get(var) for var in wanted):
            raise Refused("loop.json runs {}, which needs one of {} set".format(name, ", ".join(wanted)))
    git_name = environ.get("FACTORY_GIT_NAME") or GIT_NAME
    git_email = environ.get("FACTORY_GIT_EMAIL") or GIT_EMAIL
    if not git_name.isprintable() or not git_name.strip() or not EMAIL.fullmatch(git_email):
        raise Refused(IDENTITY_NEEDS)
    azure = bool(environ.get("AZURE_CLIENT_ID"))
    if azure and not (environ.get("AZURE_TENANT_ID") and (
            environ.get("AZURE_CLIENT_SECRET") or environ.get("AZURE_CLIENT_CERTIFICATE_PATH"))):
        raise Refused(AZURE_NEEDS)
    return {"azure": azure, "git_name": git_name, "git_email": git_email, "mode": mode, "issue": issue, "repo": repo, "projects": projects, "issue_project": issue_project,
            "for": environ.get("FACTORY_FOR") or None, "own_loop": environ.get("FACTORY_OWN_LOOP") == "on",
            "home": home, "config": config, "state": state, "cfg": cfg}


def config_pairs(environ, pairs):
    """environ with each (key, value) added as git's GIT_CONFIG_KEY_n and GIT_CONFIG_VALUE_n after any it holds,
    as scripts/loop.py's config_pairs() does. Unlike a config file, nothing here outlives the process."""
    try:
        count = max(int(environ.get("GIT_CONFIG_COUNT") or 0), 0)
    except ValueError:
        count = 0
    for key, value in pairs:
        environ["GIT_CONFIG_KEY_{}".format(count)], environ["GIT_CONFIG_VALUE_{}".format(count)] = key, value
        count += 1
    environ["GIT_CONFIG_COUNT"] = str(count)
    return environ


def git_environ(environ, azure=False):
    """The environment git, and every loop after it, runs with: the helpers, and nothing that asks a person."""
    environ = dict(environ)
    environ.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    helpers = HELPERS
    if azure:
        command = "!{} {}".format(shlex.quote(sys.executable), shlex.quote(str(AZURE_HELPER)))
        helpers += tuple(("credential.{}.helper".format(host), command) for host in AZURE_HOSTS)
    return config_pairs(environ, helpers + (("credential.interactive", "false"),))


def azure_sign_in(environ):
    """Sign az in as the service principal, or Refused. az keeps its sign-in in the container's own home, never in
    /state or /config, and a secret goes no further than az: it's taken out of the environment every loop gets.
    az's words aren't printed, since they can quote the tenant or the principal."""
    environ = dict(environ)
    environ["AZURE_CONFIG_DIR"] = str(Path(environ.get("HOME") or Path.home()) / ".azure")
    command = ["az", "login", "--service-principal", "--username", environ["AZURE_CLIENT_ID"],
               "--tenant", environ["AZURE_TENANT_ID"], "--allow-no-subscriptions", "--output", "none"]
    if environ.get("AZURE_CLIENT_CERTIFICATE_PATH"):
        command += ["--certificate", environ["AZURE_CLIENT_CERTIFICATE_PATH"]]
    else:
        command += ["--password", environ["AZURE_CLIENT_SECRET"]]
    try:
        done = subprocess.run(command, env=environ, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=300)
        why = "az exited {}".format(done.returncode) if done.returncode else None
    except (OSError, subprocess.SubprocessError):
        why = "az didn't answer"
    if why:
        raise Refused("couldn't sign in to Azure as the service principal in AZURE_CLIENT_ID ({})".format(why))
    environ.pop("AZURE_CLIENT_SECRET", None)
    return environ


def hold_state(state):
    """Lock /state for this container's life, or Refused if another container holds it, then clear the loops' own
    lock files there. Each of those holds a pid, and pids start again in every container, so one a killed
    container left can name a live process of this one, even the loop that reads it, which would then refuse to
    start. With this lock held, no other container is using them. The file handle is returned to be kept open:
    closing it, or the process ending, lets the lock go."""
    import fcntl
    state.mkdir(parents=True, exist_ok=True)
    handle = open(state / "container.lock", "a")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise Refused("another container is using {}: give each running container a /state volume of its own"
                      .format(state))
    for lock in [state / "lock"] + sorted((state / "projects").glob("*/lock")):
        if lock.is_file() and not lock.is_symlink():
            lock.unlink()
    return handle


def set_identity(inputs, environ):
    """Give git a name and an email in the container's own global config, for the loop's and its agents' commits.
    A new container has none, and git won't commit without them. Older git won't make a missing home folder."""
    home = Path(environ.get("HOME") or Path.home())
    home.mkdir(parents=True, exist_ok=True)
    for key, value in (("user.name", inputs["git_name"]), ("user.email", inputs["git_email"])):
        # From the home folder, not wherever this started: git looks for a repository even here, and refuses one
        # another user owns.
        done = subprocess.run(["git", "config", "--global", key, value], cwd=str(home), env=environ,
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if done.returncode != 0:
            raise Refused("couldn't set git's {} (git exited {})".format(key, done.returncode))


def clone(url, dest, environ):
    """Clone url into dest, or Refused. git's own output isn't printed: an error can quote a URL or a helper's
    words, and the line names the repository and git's exit code instead."""
    done = subprocess.run(["git", "clone", "--quiet", url, str(dest)], env=environ, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if done.returncode != 0:
        raise Refused("couldn't clone {} (git exited {})".format(url, done.returncode))


def clone_all(inputs, environ):
    """The factory into its home, then each project into projects/<name>, where the loop looks for it."""
    home = inputs["home"]
    if home.exists() and any(home.iterdir()):
        raise Refused("{} must be empty, since the factory is cloned there: start a new container rather than "
                      "this one again (docker compose down, then up)".format(home))
    clone(inputs["repo"], home, environ)
    for name, url in inputs["projects"].items():
        clone(url, home / "projects" / name, environ)


def lay_out(inputs):
    """Copy /config's loop.json, and its company/ where there is one, into the clone, and point the clone's .loop/
    at /state, where a volume keeps the loop's records from one container to the next. Copied, not used in place,
    so the mount, a Windows folder on Docker Desktop, never becomes part of a repository. A private factory may
    commit its own company/: /config's takes its place whole, so no file is left from a record nobody mounted."""
    home, config, state = inputs["home"], inputs["config"], inputs["state"]
    shutil.copyfile(config / "loop.json", home / "loop.json")
    if (config / "company").is_dir():
        committed = home / "company"
        if committed.is_symlink() or committed.is_file():
            committed.unlink()
        elif committed.is_dir():
            shutil.rmtree(committed)
        shutil.copytree(config / "company", committed, symlinks=False)
    state.mkdir(parents=True, exist_ok=True)
    (home / ".loop").symlink_to(state, target_is_directory=True)


def loops_for(inputs):
    """[(label, arguments to scripts/loop.py)], one for each loop this container runs."""
    mode = inputs["mode"]
    if mode == "issue":
        args = ["run-one", "--issue", str(inputs["issue"])]
        name = inputs["issue_project"]
        return [("projects/" + name, args + ["--project", "projects/" + name])] if name else [("factory", args)]
    args = ["run"] + (["--once"] if mode == "once" else [])
    if mode == "watch" and inputs["for"]:
        args += ["--for", inputs["for"]]
    loops = [("projects/" + name, args + ["--project", "projects/" + name]) for name in inputs["projects"]]
    if inputs["own_loop"] or not loops:
        loops.insert(0, ("factory", args))
    return loops


def relay(process, prefix):
    """Each line the loop prints, to stdout as it comes, after prefix."""
    for line in process.stdout:
        sys.stdout.write(prefix + line)
        sys.stdout.flush()


def start_loop(home, label, args, environ, prefix):
    process = subprocess.Popen([sys.executable, "scripts/loop.py"] + args, cwd=str(home), env=environ,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, encoding="utf-8", errors="replace", bufsize=1)
    reader = threading.Thread(target=relay, args=(process, prefix), daemon=True)
    reader.start()
    return {"label": label, "args": args, "process": process, "reader": reader, "code": None}


def project_args(loop):
    args = loop["args"]
    return args[args.index("--project"):args.index("--project") + 2] if "--project" in args else []


def stop_loop(home, loop, environ):
    """Ask a running loop to end at its next step, as loop.py stop does from a terminal."""
    subprocess.run([sys.executable, "scripts/loop.py", "stop"] + project_args(loop), cwd=str(home), env=environ,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class Loops:
    """The loops one container runs, and the rules for when it ends."""

    def __init__(self, inputs, environ):
        self.inputs, self.environ = inputs, environ
        # stopping: the loops were told to stop; asked: by docker stop, not because one of them ended.
        self.running, self.stopping, self.asked, self.first = [], False, False, None
        self.lock = threading.Lock()

    def start(self):
        loops = loops_for(self.inputs)
        several = len(loops) > 1
        for label, args in loops:
            if self.asked:  # stopped while the others were starting: start no more
                break
            self.running.append(start_loop(self.inputs["home"], label, args, self.environ,
                                           "[{}] ".format(label) if several else ""))

    def asked_to_stop(self, signum=None, frame=None):
        """docker stop's SIGTERM, or Ctrl-C: every loop ends at its next step. Off the signal handler's own thread,
        so it never waits on a lock the interrupted code holds."""
        self.asked = True
        threading.Thread(target=self.stop_all, daemon=True).start()

    def stop_all(self):
        """Every loop still running ends at its next step. Safe to call twice."""
        with self.lock:
            if self.stopping:
                return
            self.stopping = True
        for loop in self.running:
            if loop["process"].poll() is None:
                stop_loop(self.inputs["home"], loop, self.environ)

    def wait(self):
        """Wait for every loop. In watch mode the first to exit stops the rest. The exit code is the first exited
        loop's in watch mode, and in the others the first non-zero in the order they started, else 0."""
        if not self.running:  # stopped before any loop started
            return 0
        watch = self.inputs["mode"] == "watch"
        pending = list(self.running)
        while pending:
            for loop in list(pending):
                code = loop["process"].poll()
                if code is None:
                    continue
                loop["code"] = code
                loop["reader"].join(5)
                pending.remove(loop)
                if self.first is None:
                    self.first = loop
                    if watch and pending and not self.stopping:
                        # A loop that ended at FACTORY_FOR's time isn't news: the others end at it too.
                        if code != 0 or not self.inputs["for"]:
                            print("factory: {}'s loop exited {}, so the others stop at their next step".format(
                                loop["label"], code), flush=True)
                        self.stop_all()
            if pending:
                time.sleep(0.1)
        if watch:
            code = self.first["code"]
            if code == 0 and not self.asked and not self.inputs["for"]:
                print("factory: {}'s loop ended though nothing asked it to".format(self.first["label"]), flush=True)
                return 1
            return code
        return next((loop["code"] for loop in self.running if loop["code"]), 0)


def summary(inputs, loops, code):
    """The run's last line: the mode, the issue where there is one, each loop's exit code, and the container's."""
    issue = ", issue #{}".format(inputs["issue"]) if inputs["issue"] else ""
    each = ", ".join("{} exited {}".format(loop["label"], loop["code"]) for loop in loops.running)
    return "factory: {} mode{}: {}; exit {}".format(inputs["mode"], issue, each or "no loop started", code)


def run_loops(inputs, environ):
    loops = Loops(inputs, environ)
    signal.signal(signal.SIGTERM, loops.asked_to_stop)
    signal.signal(signal.SIGINT, loops.asked_to_stop)
    loops.start()
    code = loops.wait()
    print(summary(inputs, loops, code), flush=True)
    return code


def main(environ=None):
    environ = dict(os.environ if environ is None else environ)
    try:
        inputs = read_inputs(environ)
        held = hold_state(inputs["state"])  # noqa: F841, kept open until the container exits
        if inputs["azure"]:
            environ = azure_sign_in(environ)
        environ = git_environ(environ, inputs["azure"])
        set_identity(inputs, environ)
        clone_all(inputs, environ)
        lay_out(inputs)
    except Refused as why:
        print("factory: {}".format(why), file=sys.stderr, flush=True)
        return 1
    return run_loops(inputs, environ)


if __name__ == "__main__":
    sys.exit(main())
