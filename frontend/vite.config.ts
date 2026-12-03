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
const TOKEN_RETRY_MS = 30 * 1000; // 連不上 digiRunner（例如還沒開）時，30 秒後再試
const REFRESH_COOLDOWN_MS = 30 * 1000; // 兩次換 token 之間至少隔 30 秒

// digiRunner 密碼錯 3 次就會鎖住帳號（issue #11）。所以帳密被拒時不自動重試，只有「連不上」才重試：
// 連不上代表密碼根本沒送出去，不會累積錯誤次數。
function digiRunnerProxy(id: string, secret: string): ProxyOptions {
  // digiRunner 的 Client Credentials：Basic Base64(帳號 + ":" + Base64(密碼))
  const basic = btoa(`${id}:${btoa(secret)}`);
  let token = "";
  let stopped = false; // 帳密被拒：停止自動換 token，修正 .env 後重開 npm run dev
  let refreshing: Promise<void> | undefined; // 同一時間只發一個換 token 的請求
  let lastAttempt = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;

  function schedule(ms: number) {
    clearTimeout(timer);
    timer = setTimeout(() => void refresh(), ms);
  }

  function refresh(): Promise<void> {
    if (stopped) return Promise.resolve();
    if (refreshing) return refreshing;
    const wait = lastAttempt + REFRESH_COOLDOWN_MS - Date.now();
    if (wait > 0) {
      schedule(wait); // 剛換過：等冷卻結束再換，不馬上再送一次帳密
      return Promise.resolve();
    }
    lastAttempt = Date.now();
    refreshing = requestToken().finally(() => {
      refreshing = undefined;
    });
    return refreshing;
  }

  async function requestToken() {
    let res: Response;
    try {
      res = await fetch(`${DIGIRUNNER_URL}/oauth/token`, {
        method: "POST",
        headers: { Authorization: `Basic ${basic}`, "Content-Type": "application/x-www-form-urlencoded" },
        body: "grant_type=client_credentials",
      });
    } catch (err) {
      token = "";
      console.warn(`[digiRunner] 連不到 digiRunner（${err}），${TOKEN_RETRY_MS / 1000} 秒後再試。digiRunner 有開嗎？`);
      schedule(TOKEN_RETRY_MS);
      return;
    }
    if (res.status === 400 || res.status === 401 || res.status === 403) {
      token = "";
      stopped = true;
      clearTimeout(timer);
      const why =
        res.status === 403
          ? "帳號可能被鎖了：到 digiRunner 後台「用戶端維護」→ civsim-frontend 的「安全性」→「狀態管理」改回「啟用」"
          : "帳號或密碼錯誤：檢查 frontend/.env 和後端 .env 是否一樣";
      console.error(
        `[digiRunner] 換 token 被拒（HTTP ${res.status}）。${why}。` +
          "為了避免帳號被鎖，不會自動重試；修正後重開 npm run dev",
      );
      return;
    }
    const body = res.ok ? ((await res.json().catch(() => ({}))) as { access_token?: string }) : {};
    if (!body.access_token) {
      token = "";
      console.warn(`[digiRunner] 換不到 token（HTTP ${res.status}），${TOKEN_RETRY_MS / 1000} 秒後再試`);
      schedule(TOKEN_RETRY_MS);
      return;
    }
    token = body.access_token;
    console.log(`[digiRunner] 以 ${id} 換到 token，網頁的 /api/... 會經過 digiRunner`);
    schedule(TOKEN_REFRESH_MS);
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
        // 只有原本有 token 時才重換（token 過期或 digiRunner 重開過）。沒有 token 時每個請求都會收到 401，
        // 如果每次都重換，網頁每秒的請求就會一直送出錯的密碼，帳號很快就被鎖（issue #11）
        if (proxyRes.statusCode === 401 && token) {
          token = "";
          void refresh();
        }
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
