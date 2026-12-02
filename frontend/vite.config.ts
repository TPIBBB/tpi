import { defineConfig, loadEnv, type ProxyOptions } from "vite";
import react from "@vitejs/plugin-react";

// GitHub Pages 的網址是 https://tpibbb.github.io/tpi/，部署時由 workflow 用 --base=/tpi/ 指定
//
// 經過 digiRunner（只在 npm run dev 時有作用）：frontend/.env 寫好下面三行，網頁改成呼叫 /api/...，
// 由 Vite 在電腦這端用前端帳號換 token，再轉送給 digiRunner。帳密只留在 Vite（Node）這端，不會進到網頁裡。
//   VITE_API_BASE_URL=/api
//   DIGIRUNNER_FRONTEND_CLIENT_ID=civsim-frontend
//   DIGIRUNNER_FRONTEND_CLIENT_SECRET=<後端 .env 裡同名的那一行>
// 帳密的名稱不能用 VITE_ 開頭：VITE_ 開頭的變數會被打包進網頁。沒有寫帳密時，和原本一樣直連 world-api。
// digiRunner 的設定見 backend/docs/digirunner_setup.md。
const DIGIRUNNER_URL = "http://localhost:31080";
const TOKEN_REFRESH_MS = 12 * 60 * 60 * 1000; // token 有效 1 天，每 12 小時換一次
const TOKEN_RETRY_MS = 30 * 1000; // 換不到（例如 digiRunner 還沒開）就 30 秒後再試

function digiRunnerProxy(id: string, secret: string): ProxyOptions {
  // digiRunner 的 Client Credentials：Basic Base64(帳號 + ":" + Base64(密碼))
  const basic = btoa(`${id}:${btoa(secret)}`);
  let token = "";
  let timer: ReturnType<typeof setTimeout> | undefined;

  function schedule(ms: number) {
    clearTimeout(timer);
    timer = setTimeout(() => void refresh(), ms);
  }

  async function refresh() {
    try {
      const res = await fetch(`${DIGIRUNNER_URL}/oauth/token`, {
        method: "POST",
        headers: { Authorization: `Basic ${basic}`, "Content-Type": "application/x-www-form-urlencoded" },
        body: "grant_type=client_credentials",
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      token = ((await res.json()) as { access_token?: string }).access_token ?? "";
      if (!token) throw new Error("回應裡沒有 access_token");
      console.log(`[digiRunner] 以 ${id} 換到 token，網頁的 /api/... 會經過 digiRunner`);
      schedule(TOKEN_REFRESH_MS);
    } catch (err) {
      token = "";
      console.warn(`[digiRunner] 換 token 失敗（${err}），${TOKEN_RETRY_MS / 1000} 秒後再試。digiRunner 有開嗎？帳密對嗎？`);
      schedule(TOKEN_RETRY_MS);
    }
  }
  void refresh();

  return {
    target: DIGIRUNNER_URL,
    changeOrigin: true,
    rewrite: (path) => path.replace(/^\/api/, ""),
    configure: (proxy) => {
      // 專案沒有裝 @types/node，proxy 的事件型別在這裡自己寫，npm run build（tsc）才不會失敗
      const events = proxy as unknown as { on(event: string, listener: (arg: never) => void): void };
      events.on("proxyReq", (proxyReq: { setHeader(name: string, value: string): void }) => {
        if (token) proxyReq.setHeader("Authorization", `Bearer ${token}`);
      });
      events.on("proxyRes", (proxyRes: { statusCode?: number }) => {
        if (proxyRes.statusCode === 401) void refresh(); // token 過期或 digiRunner 重開過：馬上換新的
      });
    },
  };
}

export default defineConfig(({ command, mode }) => {
  // 第三個參數 "" = 連沒有 VITE_ 開頭的變數也讀進來；只在這裡（Node 端）用，不會進網頁
  const env = loadEnv(mode, ".", "");
  const id = env.DIGIRUNNER_FRONTEND_CLIENT_ID;
  const secret = env.DIGIRUNNER_FRONTEND_CLIENT_SECRET;
  const viaDigiRunner = command === "serve" && Boolean(id && secret);
  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: viaDigiRunner ? { "/api": digiRunnerProxy(id, secret) } : undefined,
    },
  };
});
