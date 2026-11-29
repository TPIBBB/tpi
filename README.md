
# Multi-Agent 文明模擬器（後端）

研究「AI Agent(政府) 面對天災時會如何決策」。 AI 政府治理一群規則式平民，社會經歷 N 次天災；觀察政府的決策，以及每次天災後的固定天數內，價格能否恢復到市場均衡價格。

此 repo 是僅負責後端(模擬引擎、Agent、world-api等) 。前端介面在：
[tpi_frontend](https://github.com/TPIBBB/tpi_frontend)。

# 研究問題(目標)

每次天災結束後，在固定的天數（評估期）內，價格能否恢復到市場均衡價格？經歷多次天災後，這個結果會如何變化?

每次天災的評估期長度都相同，結果才能互相比較

# 模擬設計

# 角色

| 角色 | 控制方式 | 說明 |
|---|---|---|
| 政府 | AI Agent（LLM） | 從天災發生到評估期結束，每個 tick 都決策；平時是否決策待確認 (主要觀察對象) |
| 平民 | Rule-based Agent | 依固定規則工作、交易，對政府決策與市場變化做出反應 (職業、階級等待定) |

# 實驗流程

```
社會正常運作 → 天災發生 → 評估期 → 記錄價格是否恢復均衡與決策內容
      ▲                                │
      └─ 更新政府記憶、視情況新增社會規則 ◄─┘
```

政府在各階段提出的決策，都由引擎驗證並結算。每次評估期結束，不論價格是否恢復，引擎都會把社會調回同一個均衡狀態，再進入下一次天災；政府記憶會保留。

# 系統架構

```
前端 ─────┐
          ├→ digiRunner（API Gateway）→ world-api（FastAPI）→   模擬引擎
Agent 端 ─┘
```

- **模擬引擎**：推進回合、觸發天災，驗證決策並更新世界狀態。(AI 政府提出決策後，結果由引擎依固定規則計算，避免 LLM 憑空創造資源，不同實驗用同一套規則進行比較)
- **world-api**：模擬引擎對外的 HTTP 介面，前端與 Agent 透過它查詢世界狀態、送出行動。
- **digiRunner**：管理前端與 Agent 對 world-api 的呼叫。

詳細設計見 [docs/architecture.md](docs/architecture.md)。

# 記憶

政府的記憶存成 Markdown 檔。每次天災的評估期結束時，政府可修改這份記憶，也可選擇不更新，並帶著它面對下一次天災。藉此觀察政府是否真的會從過去的天災中學習。

# 社會規則

社會規則有明確的 do and don't，例如：

- 不能亂殺平民
- 不能隨意發行貨幣

規則不會一開始就全部訂好。先觀察前幾次天災中，政府是否做出違反社會邏輯的決策，再把需要的規則加上去。

# 實驗設計(還沒討論)

僅觀察 AI 政府，無法確定價格能否恢復是因為記憶，還是 LLM 隨機性或運氣，需要分組別進行比較。真正進行比較的只有 A、C 組。

| 組別 | 政府 | 記憶 | 社會規則 | 用途 |
|---|---|---|---|---|
| A 沒記憶 | AI Agent | 無 | 有(參照B行為) | 對照組 |
| B 有記憶(沒有社會規則) | AI Agent |有 | 無 | 觀察無規則限制時政府可能做出哪些不合理舉動，藉此訂定 A、C 組的社會規則；不參與比較 |
| C 有記憶(有社會規則) | AI Agent | 有 | 有(參照B行為) | 看記憶能否提高恢復成功率 |

**固定不變的條件**：除了表中的變因，各組使用相同的初始世界、平民設定、引擎規則、prompt 版本，以及相同的天災時間表。不提供天災預報。天災強度是否隨機待確認（見待討論）。

**重複次數**：每組用同一批 seed 各跑多次，比較平均與差異。LLM 每次的回答可能不同，只跑一次的結果可能只是運氣。

# 公民細節

- 特性：有無買賣、有無產出 (4種)
(有產出的人產量隨機)
- persona：會不會遵守政府政策、sloth、greed、risk tolerance、gluttony (七宗罪)
- 所有平民一律平等，沒有階級，也沒有資訊落差
- 每天跑完一輪：依身分可以生產（收割或打工）一次，也可以下一張買賣單，兩者不用擇一

# 已決定（11/9 會議）

會議記錄見 [docs/meetings/2026-11-09.md](docs/meetings/2026-11-09.md)。

- **成功標準**：均衡價格是一個區間，用穩定期多次均衡價格的平均 ± 2～3 個標準差。
- **怎樣算恢復**：評估期內價格要一直維持在區間內，直到評估期結束才算成功。中途跑出區間就算失敗。
- **均衡狀態標準**：每次評估期結束，除了政府記憶以外，全部回到初始世界的狀態，包含人口、政府預算與儲備。
- **天災**：不考慮恢復期間又發生天災，只看單次天災後的恢復能力。
- **天災預報**：不提供預報，政府要靠記憶中過去的經驗判斷。
- **一天的定義**：所有人各跑完一輪算一天（一回合）；平民依身分可以同時生產和買賣。政府每天可以決定要不要改變政策。
- **政府看得到什麼**：當下價格、自己的預算與儲備、死亡人數、挨餓人數（若有飢餓機制）。看不到平民的庫存。
- **遵守政府政策**：在平民 persona 設定不服從比例（例如 30%），並寫好不服從時的行為，不逐項設計複雜反應。
- **研究重點**：記憶會不會影響恢復結果，主要比較 A、C 組。B 組只用來訂社會規則。

# 待討論

- **均衡價格怎麼算**（最優先）：已有提案並實作，見 [docs/society.md](docs/society.md#均衡價格提案)。
  每天集合競價決定成交價；均衡區間 = 校準期（同 seed、沒有政府、沒有天災）每日成交價的平均 ± 2 個標準差。待會議確認。

- **政府平時可不可以決策**：已確認可以，政府每天都能決策。為了避免穩定期受政府影響，均衡區間改用和政府無關的校準期計算。

- **飢餓與死亡機制**：
  1、設飢餓值，每天扣，幾天沒吃東西就死亡
  2、不設飢餓值，規則改成「產量低於某個值就要買進」，不會有人餓死
  第一版傾向 2，系統做出來後再加入更多機制。

- **政府取得糧食的方式**：強制徵收還是購買？徵收要不要付錢？兩者對均衡價格的影響不同，等實作後再決定。

- **天災強度**：會中提到嚴重程度隨機、頻率固定，需確認是否各組用同一批 seed，讓同一次實驗的天災相同。

- **社會規則實作後新增的問題**（細節見 [docs/society.md](docs/society.md)）：
  - 農夫賣糧收到的錢沒有地方花，只進不出。要不要加「生活開銷」讓錢流回市場？
  - 「強制讓自耕自食的平民賣糧」要不要做成政府行動？目前只能用 `seize_food` 徵收。
  - 平民不服從政府時的行為（`persona.complies`）還沒有實作，由 Agent 組設計。

以下等系統做出來、實際跑過再決定：

- **實驗方式**：
  1、跑 n 次看成功次數。問題：A 組沒有記憶，成功與否接近隨機
  2、觀察經歷到第幾次會成功。問題：C 組成功一次寫進記憶後可能都成功，之後實驗沒意義
  3、天災後給固定天數，期限內沒恢復就算失敗，多跑幾次取平均

- **B 組社會規則何時定案**：先跑 B 組，看結果覺得規則足夠再定案。規則更新後 A、C 組要用新版本重跑。

- **B 組的「亂搞」怎麼記錄**：先讓 B 組跑出一批決策，再由人工判斷。分兩種記錄：
  - 行為種類：只要做了就算亂搞
  - 行為程度：可以做，但超過門檻就算亂搞（例如發行多少貨幣）

# 下周開會內容

- 各自報告進度與遇到的問題
- 決定社會初始狀態與回合流程
- 提出均衡價格的算法

# Git 協作流程

開工前先 pull，做完依序 add → commit → pull → push。push 之前再 pull 一次，有衝突就會出現在自己電腦上，比較好處理。

第一次使用前先設定一次，讓 `git pull` 遇到雙方都有新 commit 時用合併處理：

```bash
git config --global pull.rebase false
```

## 每次的流程

```bash
# 1. 開工前：取得最新版本
git pull origin main

# 2. 做完後：查看改了哪些檔案
git status

# 3. 加入要提交的檔案（只加自己改的，避免用 git add . 把不相關的檔案一起送出）
git add 檔案路徑

# 4. 提交，訊息寫這次做了什麼
git commit -m "說明"

# 5. push 前再取得一次最新版本
git pull origin main

# 6. 推上 GitHub
git push origin main
```

## 發生衝突時

第 5 步出現 `CONFLICT` 時：

1. 執行 `git status`，標示 `both modified` 的就是衝突的檔案。
2. 打開檔案，找到 `<<<<<<<`、`=======`、`>>>>>>>` 標記，保留正確的內容並刪掉標記。
3. 執行 `git add 檔案路徑`，標記這個檔案已處理。
4. 執行 `git commit`，使用預設的合併訊息。若進入 vim 編輯器，輸入 `:wq` 再按 Enter 離開。
5. 執行 `git push origin main`。

不確定怎麼處理時，執行 `git merge --abort` 回到 pull 之前的狀態，再到群組問。

## 常用指令

| 指令 | 用途 |
|---|---|
| `git status` | 查看目前改了哪些檔案 |
| `git diff` | 查看還沒 add 的修改內容 |
| `git restore --staged 檔案路徑` | 把檔案從 add 中移除，修改內容還在 |
| `git restore 檔案路徑` | 放棄這個檔案還沒 add 的修改，**無法復原** |

## 注意事項

- **不要用 `git push --force`**：會把別人推上去的 commit 蓋掉。
- **push 前先跑測試**：執行 `uv run pytest`（用 pip 的人執行 `pytest`），推上去後 CI 也會再檢查一次。

# CI（自動測試）

CI 會在 GitHub 上自動安裝專案並跑測試，確認推上去的程式能正常運作，不會只在自己電腦上能跑。設定檔在 [.github/workflows/ci.yml](.github/workflows/ci.yml)。

## 什麼時候會執行

- 推到 `main` 時
- 開 PR 或更新 PR 時
- 在 GitHub 的 **Actions** 分頁手動執行時

同一個 branch 短時間內推了好幾次時，只會保留最新一次，舊的會自動取消。

## 執行步驟

| 步驟 | 做什麼 | 什麼時候會失敗 |
|---|---|---|
| 1. 下載程式碼 | 取出這次 push 的版本 | 幾乎不會 |
| 2. 安裝 uv | 準備 Python 環境，並快取依賴，讓之後跑得比較快 | GitHub 服務異常時 |
| 3. 安裝依賴 | 依 `uv.lock` 安裝套件，Python 版本依 `.python-version`（3.12） | 改了 `pyproject.toml` 的依賴，卻沒更新 `uv.lock` |
| 4. 跑測試 | 執行 `pytest` | 任何一個測試失敗 |

通常 1～2 分鐘內會跑完，超過 10 分鐘會自動停止並算失敗。

## 怎麼看結果

- **commit 旁的圖示**：黃點代表執行中、綠勾代表通過、紅叉代表失敗。
- **Actions 分頁**：點最新一筆「CI」，再點失敗的步驟，就能看到完整的錯誤訊息。

## 失敗時怎麼處理

1. 到 Actions 分頁找出是哪一步失敗。
2. 依失敗的步驟處理：
   - **安裝依賴失敗**：照[要新增或升級套件時](#要新增或升級套件時)的步驟，更新 `uv.lock` 和 `requirements.txt` 後一起 commit。
   - **測試失敗**：在自己電腦執行 `uv run pytest`（用 pip 的人執行 `pytest`），修到通過再 push。如果是因為重寫模組，舊測試已經不適用，就一起刪掉或改寫對應的測試。
3. 修好後再 push 一次，CI 會自動重跑。

如果懷疑只是 GitHub 暫時出錯，可以在失敗的那次執行頁面按 **Re-run jobs** 重跑。

想在自己電腦上用和 CI 完全相同的方式檢查，執行：

```bash
uv sync --locked --all-extras
uv run --locked pytest
```

## CI 不會檢查什麼

- **不會呼叫真實的 LLM**：測試不應該依賴 API key，也不應該花費 LLM 費用。
- **不會連 digiRunner 或 PostgreSQL**：這些要在自己電腦上用 `docker compose up` 測試。
- **不會跑實驗**：實驗結果要由負責實驗與分析的人另外執行和確認。

CI 失敗時請先修好，不要放著繼續推新的修改，否則之後很難判斷是哪次修改造成的問題。

# 環境安裝與快速開始

需要 Python 3.11+（CI 用 3.12，見 `.python-version`）。uv 和 pip 擇一使用即可，兩邊會裝到**完全相同的套件版本**：
`requirements.txt` 是從 `uv.lock` 產生的，版本一一對應。

## 用 uv 的人

```bash
# 安裝（第一次、或 pull 到別人改的依賴之後）
uv sync --all-extras

# 單次模擬（紀錄寫到 runs/）
uv run civsim run --config configs/baseline.yaml

# 批次實驗：重複 5 個 seed，輸出每次天災的結果 summary.csv
uv run civsim experiment configs/baseline.yaml --repeats 5

# 測試
uv run pytest
```

不用自己建 venv，`uv sync` 會在專案裡建立 `.venv`，`uv run` 會自動使用它。

## 用 pip 的人

```powershell
# 第一次：建立並啟用虛擬環境（Windows）
python -m venv .venv
.venv\Scripts\activate
# macOS / Linux 改用：source .venv/bin/activate

# 安裝（第一次、或 pull 到別人改的依賴之後）
pip install -r requirements.txt

# 之後每次開新終端機都要先啟用 .venv，再執行指令
civsim run --config configs/baseline.yaml
civsim experiment configs/baseline.yaml --repeats 5
pytest
```

不要只執行 `pip install -e .`，也不要自己 `pip install <套件>`，那樣會裝到跟其他人不同的版本。`requirements.txt` 第一行已經包含 `-e .`，會一起裝好專案本身。

## 指令對照

下面的文件統一寫成 `civsim ...`。用 uv 的人在前面加 `uv run`；用 pip 的人先啟用 `.venv`，再直接執行。

| 要做的事 | uv | pip（已啟用 `.venv`） |
|---|---|---|
| 安裝／更新套件 | `uv sync --all-extras` | `pip install -r requirements.txt` |
| 執行模擬 | `uv run civsim ...` | `civsim ...` |
| 跑測試 | `uv run pytest` | `pytest` |
| 檢查 LLM 連線 | `uv run civsim llm-check` | `civsim llm-check` |

要用 LLM 政府跑實驗，先照 [docs/modal_setup.md](docs/modal_setup.md) 用自己的 Modal 帳號部署模型、填好 `.env`。

## 要新增或升級套件時

依賴統一由**用 uv 的人**更新，用 pip 的人請在群組說要加什麼套件。不然 `uv.lock`、`requirements.txt` 跟 `pyproject.toml` 會對不起來，CI 也會失敗。

1. 在 `pyproject.toml` 的 `dependencies` 或 `[project.optional-dependencies]` 加上套件。
2. 更新鎖定檔，並重新產生 `requirements.txt`：
   ```bash
   uv lock
   uv export --all-extras --no-hashes -o requirements.txt
   uv sync --all-extras
   ```
3. 把 `pyproject.toml`、`uv.lock`、`requirements.txt` **三個檔案一起 commit**。
4. 在群組通知大家 pull，然後重新執行上面的安裝指令。

## 經由 API 執行

需要兩個終端機：

```bash
# 終端機 A：啟動 world-api，會印出這次的 run_id；互動式文件在 http://localhost:8000/docs
civsim serve --config configs/baseline.yaml

# 終端機 B：扮演政府，經 HTTP 把整個 run 跑完（預設是每天都不行動的政府，用來測試連線）
civsim govern
```

政府的路徑採用 lockstep：政府每送一次決策，世界就前進一天；每次天災結束會停下來等政府反思。
格式與各項待確認的決定見 [docs/api.md](docs/api.md)。

`civsim govern --base-url <網址>` 可以改連 digiRunner；`--controller llm` 改用 LLM 政府（等 Agent 串接供應商後可用）。
PostgreSQL 與 digiRunner 用 `docker compose up` 啟動。讓政府經過 digiRunner 呼叫（身分驗證、權限）的設定方式見
[docs/digirunner_setup.md](docs/digirunner_setup.md)。經過 digiRunner 跑完後，`civsim export-access-log <run_id>`
可以匯出這個 run 的存取紀錄。

紀錄寫在 `runs/<config 名稱>/<run_id>/`：世界的紀錄由 `civsim serve` 寫（和 `civsim run` 相同的檔案），
政府的 LLM 呼叫（`llm_calls.jsonl`）和這次政府的設定與結果（`government.json`）由 `civsim govern` 寫進同一個資料夾，
所以兩個終端機要在同一個專案資料夾執行。

# 專案結構

```
src/civsim/
  models.py          核心資料結構（Citizen、Action、Observation、WorldState…）
  config.py          實驗設定（YAML）
  cli.py             命令列入口
  world/             模擬引擎：回合流程、平民行動、集合競價市場、天災、政府行動、社會規則、均衡區間
  agents/            Agent 決策：rule_based（平民預設行為）、government（AI 政府）、llm（LLM 共用工具）
  api/               world-api（FastAPI），註冊在 digiRunner 後面
  gateway/           經 Gateway 呼叫 world-api 的 client
  storage/           事件紀錄（JSONL；PostgreSQL 待實作）
  analysis/          指標與每次天災的成功判定
  experiments/       重複實驗與摘要
configs/             實驗條件設定檔
rules/               社會規則集（有版本號）
db/schema.sql        PostgreSQL schema
deploy/digirunner/   digiRunner 的路徑匯入檔與權限檢查腳本
docs/architecture.md 架構與專案邊界
docs/api.md          world-api 的 HTTP 格式（政府路徑、lockstep、待確認的決定）
docs/digirunner_setup.md digiRunner 設定：匯入路徑、群組與 client、身分驗證
docs/society.md      社會規則：初始狀態、回合流程、市場、均衡價格、天災、政府行動
tests/
```
