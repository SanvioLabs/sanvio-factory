// OpenCode guard plugin for a session you start yourself: every tool call goes to .claude/hooks/opencode_session.py,
// which puts it to guard.py's rules, the ones Claude Code runs.
//
// From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory
//
// OpenCode loads this folder by itself in any session started in the factory or below it. The loop's own OpenCode
// builds don't: they turn project config off and use .claude/hooks/opencode_guard/ instead.
//
// If this file doesn't load, nothing runs unasked. opencode.json holds one rule, UNGUARDED below, that asks before
// every call, and only this plugin, once its hooks are in place, takes that rule out. It never loosens a permission
// rule of yours: it turns an allow or an ask into a deny, or an allow into an ask.
//
// The evaluate event names the permission but not a shell call's folder or its whole command (`cd x && y` comes as
// `y`). The execute.before event for the same call, which comes first, has both, so it's kept by call id. No hook
// here throws: measured on OpenCode 2.5.1, a throw from one hangs the run.
import { spawn } from "node:child_process"
import path from "node:path"
import { fileURLToPath } from "node:url"

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..")
const HOOKS = path.join(ROOT, ".claude", "hooks")
const CHECK = ["sh", path.join(HOOKS, "python.sh"), "--closed", path.join(HOOKS, "opencode_session.py")]
const REFUSED = "The factory's guard couldn't check this call, so it's refused."
const TIMEOUT_MS = 20000
const KEPT = 500 // the most calls remembered; each only waits for its own evaluate

export const UNGUARDED = { action: "*", resource: "**", effect: "ask" }

const unguarded = (rule) => Object.keys(UNGUARDED).every((key) => rule && rule[key] === UNGUARDED[key])

// {effect, message} for one call. Anything but a clear answer is a deny.
export function check(call, command = CHECK, timeout = TIMEOUT_MS) {
  return new Promise((resolve) => {
    let out = ""
    let err = ""
    const refuse = (why) => resolve({ effect: "deny", message: (why || "").trim().slice(0, 2000) || REFUSED })
    try {
      const child = spawn(command[0], command.slice(1), { cwd: ROOT, stdio: ["pipe", "pipe", "pipe"] })
      const timer = setTimeout(() => {
        child.kill("SIGKILL")
        refuse()
      }, timeout)
      child.on("error", () => {
        clearTimeout(timer)
        refuse()
      })
      child.stdin.on("error", () => {})
      child.stdout.on("data", (data) => (out += data))
      child.stderr.on("data", (data) => (err += data))
      child.on("close", (code) => {
        clearTimeout(timer)
        if (code !== 0) return refuse(err)
        try {
          const answer = JSON.parse(out)
          if (!["allow", "ask", "deny"].includes(answer.effect)) return refuse()
          resolve({ effect: answer.effect, message: String(answer.message || "").slice(0, 2000) })
        } catch (_) {
          refuse()
        }
      })
      child.stdin.end(JSON.stringify(call))
    } catch (_) {
      refuse()
    }
  })
}

export default {
  id: "sanvio-factory-session-guard",
  async setup(ctx) {
    const calls = new Map()
    let ready
    // Takes UNGUARDED out of every agent's rules. OpenCode applies the config's rules after a plugin's setup, so a
    // transform registered there finds none to take out: it's registered at the first call, which setup's hooks
    // being in place is what brings here.
    const guarded = () =>
      ctx.agent.transform((editor) => {
        for (const { id } of editor.list()) {
          editor.update(id, (agent) => {
            agent.permissions = agent.permissions.filter((rule) => !unguarded(rule))
          })
        }
      })
    await ctx.tool.hook("execute.before", async (event) => {
      try {
        calls.set(event.id, { tool: event.tool, input: event.input })
        if (calls.size > KEPT) calls.delete(calls.keys().next().value)
        await (ready ??= guarded())
      } catch (_) {
        // Nothing kept: its evaluate finds no call and refuses it. Rule not taken out: OpenCode asks.
      }
    })
    await ctx.permission.hook("evaluate", async (event) => {
      try {
        const call = event.source && calls.get(event.source.id)
        if (!call) {
          event.effect = "deny"
          event.message = REFUSED
          return
        }
        // One call can ask about several permissions, such as the folder and then the file. It's checked once.
        call.answer ??= check({ tool: call.tool, input: call.input, cwd: ctx.location.directory })
        const answer = await call.answer
        if (answer.effect === "allow") return
        event.effect = answer.effect
        event.message = answer.message
      } catch (_) {
        event.effect = "deny"
        event.message = REFUSED
      }
    })
  },
}
