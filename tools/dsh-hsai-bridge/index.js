// 桥接：本地炉石助手把待补清单写进桥接文件，这里暴露路由给浏览器客户端轮询。
//
// 为什么是「文件 + 浏览器轮询」而不是 Python 直接 POST：
// Python 没有浏览器 cookie 也没有 API token，会被 webServer 的 connection 鉴权
// 栅栏拦下（401/403）。浏览器客户端有 cookie，走同源 fetch 能过栅栏，由它去开
// 会话、预填草稿。host 只做「读文件、发出去、收到 ack 删文件」三件事。
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export const name = "dsh-hsai-bridge";
export const inject = ["webServer", "connection"];

const ROUTE = "/api/hsai/open-session";
const MAX_BODY_BYTES = 64 * 1024;

// Python 侧与这里各自独立推导同一个落点，不经过任何配置。
function bridgeFile() {
  return path.join(os.homedir(), ".dsh", "hsai-bridge-request.json");
}

function sendJson(res, status, payload) {
  const body = JSON.stringify(payload);
  res.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    "content-length": Buffer.byteLength(body),
  });
  res.end(body);
}

async function readBoundedBody(req) {
  let size = 0;
  const chunks = [];
  for await (const chunk of req) {
    const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
    size += buf.length;
    if (size > MAX_BODY_BYTES) return null;
    chunks.push(buf);
  }
  if (chunks.length === 0) return "";
  return Buffer.concat(chunks, size).toString("utf8");
}

function readPending() {
  const file = bridgeFile();
  try {
    if (!fs.existsSync(file)) return { pending: false };
    const raw = fs.readFileSync(file, "utf8");
    const data = JSON.parse(raw);
    if (!data || typeof data.id !== "string" || typeof data.path !== "string") {
      return { pending: false };
    }
    return { pending: true, id: data.id, path: data.path, prompt: data.prompt ?? "" };
  } catch {
    // 文件被写了一半或 JSON 坏了：当没有待办，下一轮 Python 会再写。
    return { pending: false };
  }
}

function ack(id) {
  const file = bridgeFile();
  try {
    if (!fs.existsSync(file)) return true;
    const data = JSON.parse(fs.readFileSync(file, "utf8"));
    if (!data || data.id !== id) return true;
    fs.rmSync(file, { force: true });
    return true;
  } catch {
    return false;
  }
}

export function apply(ctx) {
  ctx.effect(
    () =>
      ctx.webServer.register({
        kind: "exact",
        path: ROUTE,
        handler: async (req, res) => {
          // 同款栅栏：host/origin 越界与未登录直接拒，不落到业务逻辑。
          const rejection = ctx.connection?.requestRejection?.(req);
          if (rejection !== undefined) {
            res.statusCode = rejection;
            res.end();
            return;
          }
          if (req.method === "GET") {
            sendJson(res, 200, readPending());
            return;
          }
          if (req.method === "POST") {
            if ((req.headers["content-type"] ?? "").split(";")[0].trim() !== "application/json") {
              res.statusCode = 415;
              res.end();
              return;
            }
            const body = await readBoundedBody(req);
            if (body === null) {
              res.statusCode = 413;
              res.end();
              return;
            }
            let id;
            try {
              id = JSON.parse(body).id;
            } catch {
              res.statusCode = 400;
              res.end();
              return;
            }
            if (typeof id !== "string") {
              res.statusCode = 400;
              res.end();
              return;
            }
            sendJson(res, 200, { ok: ack(id) });
            return;
          }
          res.statusCode = 405;
          res.setHeader("allow", "GET, POST");
          res.end();
        },
      }),
    `dsh-hsai-bridge: ${ROUTE}`,
  );
}
