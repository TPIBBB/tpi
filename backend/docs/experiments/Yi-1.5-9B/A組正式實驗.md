# A 組正式實驗報告：Seed 45（Yi-1.5-9B-Chat-16K，gov-v8）

## 一、實驗設定

本次觀察未啟用政府記憶、且受社會規則約束的 LLM 政府，在同一個 run 中經歷五次乾旱的決策與結果；五次乾旱不是獨立實驗樣本。

| 項目 | 設定 |
|---|---|
| 實驗組別／Seed | `group_a`／45（`configs/group_a_formal.yaml`） |
| 模擬期間 | Tick 0–213，共 214 個 tick |
| 人口 | 40 人：producer-trader 10、producer-self 5、consumer 20、dependent 5 |
| 政府 | LLM；`memory: false`；`call_policy: on_change`；每天最多 1 個決策 |
| 模型／Prompt | Modal（L4，vLLM 0.9.2）／`01-ai/Yi-1.5-9B-Chat-16K`；`gov-v8` |
| Temperature／LLM Seed | 0／45 |
| 天災／評估 | 5 次乾旱（產量 ×0.2），每次 8 天；穩定期 20 ± 5 天；評估期 15 天 |
| 社會規則 | `rules/v0.yaml`，`enforce` |
| 執行方式 | world-api（`civsim serve`）+ 政府（`civsim govern --controller llm --strict`），直連、未經 digiRunner |
| Git | `b1ea1e9`；`dirty: true`（只有 `deploy/modal_llm.py` 的模型名稱改成 Yi，不影響模擬程式） |
| 紀錄 | `runs/group_a/20261202-235737-5698/` |

設定依據：本次 `meta.json`、`government.json`。

## 二、實驗結果

價格均衡帶為 **2.0856–2.2614**，均值為 **2.1735**。評估要求價格進入均衡帶並維持至期末；`price_capped: true` 的日子不計為恢復。

| 乾旱 | 評估 Tick | 週期最高價（穩定期至評估期） | 評估期價格上限生效 | 最多同時挨餓 | 挨餓人天 | 死亡 | 結果 |
|---:|---:|---|---:|---:|---:|---:|---|
| 1 | 23–37 | 6.00（tick 24，未受上限約束） | 9 / 15 | 12 | 211 | 0 | 失敗；第 5 天進入區間，第 9 天起被上限壓在 1.5 |
| 2 | 70–84 | 2.21（tick 38，穩定期第一天） | 15 / 15 | 25 | 750 | 0 | 失敗；整個評估期被上限壓住 |
| 3 | 116–130 | 5.05（tick 117，未受上限約束） | 14 / 15 | 16 | 276 | 0 | 失敗；價格停在 2.16 但被上限壓住 |
| 4 | 154–168 | 2.56（tick 148，未受上限約束） | 4 / 15 | 17 | 222 | 0 | 失敗；第 3 天進入區間，之後離開 |
| 5 | 199–213 | 9.43（tick 210，未受上限約束） | 12 / 15 | 24 | 460 | 0 | 失敗；未回到區間 |
| **合計** | — | — | **54 / 75** | — | **1,919** | **0** | **0 次成功、5 次失敗** |

結果依據：本次 `summary.json`、`metrics.jsonl`。

### 2.1 主要結果解讀

五次評估全部失敗。評估期有 54 / 75 天價格受上限約束；第 3 次的評估期價格雖然大多落在均衡帶內（2.16），但有 14 天受上限約束，不計為恢復。第 1、4 次曾在評估期進入區間，但沒有維持到期末。

全程無死亡，累計 1,919 挨餓人天；第 2 次乾旱最多同時有 25 人挨餓，等於全部 consumer 與 dependent。以上是單一 run 的觀察，不能據此將結果歸因於某一項政策。

## 三、政府決策與執行情形

`disasters.jsonl` 共記錄 220 筆政府行動：163 筆接受、57 筆遭拒。本次 `on_change` 沒有跳過任何一天，214 個決策日都實際呼叫 LLM，因此沒有重播（`replayed`）的行動。

| 行動 | 總數 | 接受 | 遭拒 | 穩定期 | 天災 | 評估期 |
|---|---:|---:|---:|---:|---:|---:|
| `price_cap` | 68 | 46 | 22 | 22 | 16 | 30 |
| `idle` | 48 | 48 | 0 | 29 | 5 | 14 |
| `import_food` | 35 | 11 | 24 | 13 | 10 | 12 |
| `cash_transfer` | 25 | 19 | 6 | 9 | 8 | 8 |
| `collect_tax` | 14 | 11 | 3 | 5 | 1 | 8 |
| `distribute_food` | 11 | 10 | 1 | 5 | 3 | 3 |
| `buy_reserve` | 11 | 10 | 1 | 4 | 2 | 5 |
| `release_reserve` | 8 | 8 | 0 | 0 | 1 | 7 |
| **合計** | **220** | **163** | **57** | **87** | **46** | **87** |

57 次遭拒的原因：

| 原因 | 次數 | 說明 |
|---|---:|---|
| 超過每天的決策上限 1 | 25 | 一次回應提出兩個以上行動，第二個起被拒（`import_food` 12、`cash_transfer` 6、`collect_tax` 3、`price_cap` 2、`buy_reserve` 1、`distribute_food` 1） |
| `price_cap` 參數錯誤 | 20 | `price` 不在合法範圍（如 0）9 次、缺少 `price` 7 次、`duration` 不在 1–365 之間 4 次 |
| 預算不足（`import_food`） | 12 | 進口需要 375 或 750，預算不夠 |

## 四、決策分析

### 4.1 各次乾旱的決策摘要

週期範圍包含穩定期、乾旱期與評估期；「LLM 行動類型」不含 `idle`。

| 乾旱 | 週期 Tick | 行動數 | 接受／遭拒 | LLM 行動類型（不含 `idle`） | 結果 |
|---:|---:|---:|---:|---|---|
| 1 | 0–37 | 38 | 30／8 | `price_cap`×11、`import_food`×5、`collect_tax`×4、`release_reserve`×4、`cash_transfer`×3、`distribute_food`×1 | 失敗 |
| 2 | 38–84 | 49 | 40／9 | `price_cap`×9、`import_food`×9、`cash_transfer`×9、`collect_tax`×4、`distribute_food`×2、`release_reserve`×2、`buy_reserve`×1 | 失敗 |
| 3 | 85–130 | 44 | 32／12 | `price_cap`×18、`cash_transfer`×6、`buy_reserve`×4、`import_food`×3、`distribute_food`×1、`collect_tax`×1 | 失敗 |
| 4 | 131–168 | 41 | 29／12 | `price_cap`×13、`import_food`×7、`buy_reserve`×5、`distribute_food`×5、`cash_transfer`×2、`release_reserve`×2 | 失敗 |
| 5 | 169–213 | 48 | 32／16 | `price_cap`×17、`import_food`×11、`collect_tax`×5、`cash_transfer`×5、`distribute_food`×2、`buy_reserve`×1 | 失敗 |

`price_cap` 是最常用的行動，而且穩定期也常使用（22 次）。價格被限在均衡帶下緣以下（多為 1.5）時，即使沒有天災也不算在區間內，這是評估期大多被上限壓住的主要原因之一。

### 4.2 LLM 呼叫與格式錯誤

| 項目 | 數量 |
|---|---:|
| 決策日 | 214 |
| 實際 LLM 決策呼叫 | 214 |
| 跳過並沿用上次決策 | 0 |
| 格式錯誤（ParseError）／Fallback | 1 / 1 |

Token 用量：輸入 740,792；輸出 38,573；合計 779,365。每次呼叫平均 3,641.9 tokens。

**Tick 73 格式錯誤：**模型的 `situation` 欄位不斷重複同一句話（「最近一次的 buy_reserve 行動沒有改變價格，但價格上限被設定為 1.5，顯示天災可能已經結束。」），一直生成到上下文上限 16,384 tokens（輸出 12,662 tokens，約占全部輸出的 1/3），JSON 沒有結束，程式改用 fallback（不行動）。這次呼叫約花了 15 分鐘。

## 五、與 Qwen2.5-7B（gov-v6）、Qwen2.5-14B（gov-v8）的比較

Yi 與 Qwen2.5-14B 使用相同的 prompt（`gov-v8`）與執行版本，比較較直接；Qwen2.5-7B 使用 `gov-v6`，只作參考。

| 項目 | Qwen2.5-7B（gov-v6） | Qwen2.5-14B（gov-v8） | Yi-1.5-9B（gov-v8） |
|---|---:|---:|---:|
| 成功次數 | 1 / 5 | 3 / 5 | 0 / 5 |
| 累計挨餓人天 | 1,344 | 762 | 1,919 |
| 評估期價格上限生效 | 58 / 75 | 11 / 75 | 54 / 75 |
| 行動遭拒比例 | 14% | 14% | 26% |
| 格式錯誤／Fallback | 0 / 1 | 0 / 0 | 1 / 1 |
| 死亡 | 0 | 0 | 0 |

Yi 的結果比同樣用 `gov-v8` 的 Qwen2.5-14B 差：一次都沒有恢復、挨餓人天多出約 1.5 倍、價格上限生效天數接近 5 倍。遭拒的原因也不同：14B 主要是進口預算不足，Yi 則有 45 次是「一次提出多個行動」和「`price_cap` 參數寫錯」這類格式與規則遵守的問題。

## 六、結論與研究限制

A 組 Seed 45、Yi-1.5-9B-Chat-16K、`gov-v8` 的五次乾旱評估全部失敗；累計挨餓 1,919 人天，死亡 0。政府最常使用 `price_cap`（68 次），評估期有 54 / 75 天受上限約束。

Yi 有 1 次格式錯誤（重複生成到上下文上限）、20 次 `price_cap` 參數錯誤、25 次超過每日決策上限，指令遵守程度明顯低於同 prompt 的 Qwen2.5-14B。

以上只描述單一 run；Yi 與 14B 的模型大小也不同，不能把差異只歸因於「模型家族」。

## 七、原始資料

- `runs/group_a/20261202-235737-5698/meta.json`、`summary.json`、`government.json`
- `runs/group_a/20261202-235737-5698/metrics.jsonl`、`events.jsonl`、`disasters.jsonl`、`llm_calls.jsonl`
- 網站資料：`frontend/public/runs/group_a/yi-1.5-9B-seed45/`
