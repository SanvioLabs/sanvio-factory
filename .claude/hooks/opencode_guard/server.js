// OpenCode guard plugin: answers each ask an OpenCode build scripts/loop.py started makes, through opencode_guard.py.
//
// From Sanvio Factory by Sanvio Labs, MIT: https://github.com/SanvioLabs/sanvio-factory
//
// The loop names this folder in the plugins of the config it writes for one session (Loop.opencode_env() in
// scripts/loop.py), with options {python, guard, args}. That config denies every action but the few a build needs
// and sets those to ask. Nobody answers an ask in `opencode run`, so OpenCode rejects it unless this plugin answers
// first. This plugin answers allow only when opencode_guard.py exits 0 for the call, and deny, with its reason, on
// anything else. It never throws: measured on OpenCode 2.5.1, a throw from this hook hangs the run.
//
// OpenCode's evaluate event names the permission and what it's about, but not a shell call's working folder or a
// file call's whole input. The execute.before event for the same call, which comes first, carries both, so each one
// is kept by call id until its evaluate comes. A call with no execute.before is refused.
import { spawnSync } from "node:child_process"

const REFUSED = "The factory's guard couldn't check this call, so it's refused."
const KEPT = 200 // the most calls held waiting for their evaluate; a call only waits for its own

export default {
  id: "sanvio-factory-guard",
  async setup(ctx) {
    const options = ctx.options || {}
    const calls = new Map()
    await ctx.tool.hook("execute.before", (event) => {
      try {
        if (event && typeof event.id === "string") {
          calls.set(event.id, { tool: event.tool, input: event.input })
          if (calls.size > KEPT) calls.delete(calls.keys().next().value)
        }
      } catch (_) {
        // Nothing kept: its evaluate finds no call and refuses it.
      }
    })
    await ctx.permission.hook("evaluate", (event) => {
      try {
        // A deny is final and never reaches here. An allow, which the loop's config never sets but a rule from
        // somewhere else could, is checked the same as an ask.
        if (event.effect !== "ask" && event.effect !== "allow") return
        const id = event.source && event.source.id
        const call = typeof id === "string" ? calls.get(id) : undefined
        if (!call || typeof options.python !== "string" || typeof options.guard !== "string") {
          event.effect = "deny"
          event.message = REFUSED
          return
        }
        calls.delete(id)
        const done = spawnSync(options.python, [options.guard, ...(Array.isArray(options.args) ? options.args : [])], {
          input: JSON.stringify({
            tool: call.tool,
            input: call.input,
            action: event.action,
            resources: event.resources,
            cwd: process.cwd(),
          }),
          encoding: "utf-8",
          timeout: 10000,
          env: { ...process.env, SANVIO_UNATTENDED: "1" },
        })
        if (done.status === 0 && !done.error) {
          event.effect = "allow"
          return
        }
        event.effect = "deny"
        event.message = ((done.stderr || "").trim() || REFUSED).slice(0, 2000)
      } catch (_) {
        event.effect = "deny"
        event.message = REFUSED
      }
    })
  },
}
