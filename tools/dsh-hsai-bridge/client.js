// 浏览器侧：轮询桥接路由，拿到待办后在对应工作区开会话并预填草稿。
// 软取 uiWorkspace，缺它就报错不硬卡插件激活。
window.__ModuleLoader__.load({
  id: "dsh-hsai-bridge",
  factory: (require) => {
    let exports = {};

    exports.inject = ["workspaces"];

    function normalizePath(p) {
      if (typeof p !== "string") return p;
      return p.replace(/[\\/]+/g, "/").replace(/\/$/, "").toLowerCase();
    }

    async function poll(ctx) {
      let pending;
      try {
        const resp = await fetch("/api/hsai/open-session", {
          credentials: "same-origin",
          cache: "no-store",
        });
        if (!resp.ok) return;
        pending = await resp.json();
      } catch {
        return; // 路由还没起来或网络瞬断，下一轮再试。
      }
      if (!pending || pending.pending !== true) return;
      try {
        const workspaces = ctx.get("workspaces");
        const uiWorkspace = ctx.get("uiWorkspace");
        if (!workspaces || !uiWorkspace) {
          // 缺服务不硬卡：记到控制台，等下一轮再看。
          console.warn("dsh-hsai-bridge: workspaces/uiWorkspace not ready");
          return;
        }
        const items = workspaces.list?.getSnapshot?.().items ?? [];
        let target = items.find(
          (w) => normalizePath(w.path) === normalizePath(pending.path),
        );
        if (!target) {
          target = await workspaces.create({ path: pending.path });
        }
        uiWorkspace.startSession(target.workspaceId, {
          prompt: pending.prompt,
          whenDraftExists: "append",
        });
      } catch (err) {
        console.warn("dsh-hsai-bridge: startSession failed", err);
      } finally {
        // 无论成败都 ack，避免同一份待办反复开会话。
        try {
          await fetch("/api/hsai/open-session", {
            method: "POST",
            credentials: "same-origin",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({ id: pending.id }),
          });
        } catch {
          /* ack 失败下轮重试，路由会按 id 幂等处理 */
        }
      }
    }

    exports.apply = (ctx) => {
      ctx.effect(() => {
        const timer = setInterval(() => poll(ctx), 1000);
        poll(ctx);
        return () => clearInterval(timer);
      });
    };

    return exports;
  },
});
