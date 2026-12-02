# C 組正式實驗報告：Seed 45（Qwen2.5-14B-Instruct，gov-v8）

## 一、實驗設定

本次觀察啟用政府記憶、並受社會規則約束的 LLM 政府，在同一個 run 中經歷五次乾旱的決策與結果；五次乾旱不是五個獨立實驗樣本。

| 項目 | 設定 |
|---|---|
| 實驗組別 | `group_c` |
| 模擬 Seed | 45 |
| 模擬期間 | Tick 0–213，共 214 個 tick |
| 人口 | 40 人：producer-trader 10、producer-self 5、consumer 20、dependent 5 |
| 政府控制器 | LLM |
| Government memory | 開啟（`memory: true`） |
| 決策呼叫政策 | `call_policy: on_change` |
| 模型與服務 | Modal / Qwen2.5-14B-Instruct |
| Temperature | 0 |
| LLM Seed | 45 |
| Government Prompt | `gov-v8` |
| 天災 | 5 次乾旱；每次乾旱 8 天 |
| 評估期 | 每次 15 天 |
| 乾旱期間糧食倍率 | 0.2 |
| 社會規則 | `rules/v0.yaml`，`enforce` |
| Git commit | `bc2b7ec03a36fa96ca319bab5ef89a8934e7c298` |
| 執行時 Git 狀態 | `dirty: false` |

設定依據：[meta.json](C:/Users/ASUS/tpi_backend/runs/group_c_qwen14b_govv8_20261201_2051/group_c/seed45/meta.json)。

補充：dependent 初始存款為 0，但會在市場買糧；`cash_transfer` 僅發給會買賣的居民，producer-self 不符合資格。這些設定可協助解讀補助對象與拒絕原因。

## 二、實驗結果

價格均衡帶為 **2.0856–2.2614**，均值為 **2.1735**。評估要求價格進入均衡帶後維持至評估期結束；`price_capped: true` 的日子不計為恢復。判定依據見 [goals.py](C:/Users/ASUS/tpi_backend/src/civsim/analysis/goals.py)。

| 乾旱 | 評估 Tick | 週期最高紀錄價格（穩定期至評估期） | 評估期價格上限生效日數 | 挨餓人天 | 死亡 | 評估結果 |
|---:|---:|---:|---:|---:|---:|---|
| 1 | 23–37 | 43.45（tick 24，未受上限約束） | 0 / 15 | 142 | 0 | 未恢復 |
| 2 | 70–84 | 23.55（tick 72，未受上限約束） | 0 / 15 | 190 | 0 | 未恢復 |
| 3 | 116–130 | 47.96（tick 118，未受上限約束） | 0 / 15 | 223 | 0 | 未恢復 |
| 4 | 154–168 | 30.92（tick 155，未受上限約束） | 0 / 15 | 185 | 0 | 未恢復 |
| 5 | 199–213 | 17.62（tick 200，未受上限約束） | 0 / 15 | 195 | 0 | 失敗；評估期第 11 天回到均衡帶，其後離帶 |
| **合計** | — | — | **0 / 75** | **935** | **0** | **五次皆未達成恢復條件** |

五次評估均未達成成功條件；第五次雖在評估期第 11 天進入均衡帶，但後續離帶，因此仍判定失敗。全程累計 935 挨餓人天，死亡 0 人。各週期最高價及評估指標依據：[summary.json](C:/Users/ASUS/tpi_backend/runs/group_c_qwen14b_govv8_20261201_2051/group_c/seed45/summary.json)、[metrics.jsonl](C:/Users/ASUS/tpi_backend/runs/group_c_qwen14b_govv8_20261201_2051/group_c/seed45/metrics.jsonl)。

### 2.1 主要結果解讀

本次五場乾旱評估皆未達成「進入均衡帶並維持至評估期結束」的條件。第五場曾短暫進入均衡帶，但未維持至期末。價格上限在五個評估期均沒有生效日；這些是單一 run 的觀察，不能據此將結果歸因於單一政策。

## 三、政府決策與執行情形

### 3.1 行動事件統計

政府行動共記錄 **252 筆**，其中接受 170 筆、遭拒 82 筆。事件統計包含重播行動。

| 行動 | 總數 | 接受 | 遭拒 |
|---|---:|---:|---:|
| `import_food` | 72 | 45 | 27 |
| `cash_transfer` | 46 | 21 | 25 |
| `collect_tax` | 39 | 35 | 4 |
| `buy_reserve` | 21 | 14 | 7 |
| `price_cap` | 17 | 8 | 9 |
| `distribute_food` | 16 | 15 | 1 |
| `idle` | 14 | 14 | 0 |
| `seize_food` | 13 | 13 | 0 |
| `issue_currency` | 8 | 0 | 8 |
| `release_reserve` | 6 | 5 | 1 |
| **合計** | **252** | **170** | **82** |

### 3.2 遭拒絕行動的原因

82 筆遭拒行動按記錄原因概括如下：

| 原因 | 次數 |
|---|---:|
| 超過每天的決策上限 1 | 40 |
| 預算不足 | 33 |
| 違反社會規則 `no_currency` | 7 |
| 沒有符合條件的平民 | 2 |
| **合計** | **82** |

預算不足的案例包括多次進口糧食所需金額高於可用預算，例如 7 次記錄為進口需要 375、預算只有 250。另有 2 次因指定挨餓對象類型與當時符合條件的居民不符而遭拒：一次指定挨餓的 dependent，但符合條件者為 0 人；另一次指定挨餓的 consumer，但挨餓 consumer 為 0 人，當時挨餓者是 dependent。

`issue_currency` 共提出 8 次且全數遭拒；其中 7 次記錄為 `no_currency` 社會規則違反，均為 LLM 親自提出，沒有重播的違規行動。

### 3.3 政府事件總數

事件資料記錄 252 筆政府行動事件；另有 5 次災後記憶更新。此處將行動事件與記憶更新分開計數。

## 四、記憶、LLM 呼叫與決策摘要

### 4.1 記憶更新情形

政府記憶已啟用，共有 6 個記憶版本，包含初始版本及五次災後更新。五場評估後均更新記憶。第五次記憶正確記錄「曾回到正常範圍，之後又離開」；但記憶中反覆保留「增加進口與現金轉移頻率」的建議，未充分將預算不足與決策上限等拒絕原因轉化為避免無效重試的操作限制。

記憶依據：[memory.jsonl](C:/Users/ASUS/tpi_backend/runs/group_c_qwen14b_govv8_20261201_2051/group_c/seed45/memory.jsonl)、[summary.json](C:/Users/ASUS/tpi_backend/runs/group_c_qwen14b_govv8_20261201_2051/group_c/seed45/summary.json)。

### 4.2 LLM 呼叫統計

| 項目 | 數量 |
|---|---:|
| 模擬日數／逐日決策紀錄 | 214 |
| 實際 LLM 決策呼叫 | 157 |
| 跳過呼叫、沿用上次決策 | 57 |
| 反思呼叫 | 5 |
| 反思重問 | 2 |
| 實際 LLM 呼叫總數（含反思與重問） | 164 |
| 失敗／Fallback／反思失敗 | 各 0 |
| 格式錯誤而略過的決策 | 0 |

輸入 token **538,678**、輸出 token **19,664**、思考 token **0**，合計 **558,342**；按 164 次實際呼叫計，平均每次 **3,404.5 tokens**。LLM 呼叫資料見 [llm_calls.jsonl](C:/Users/ASUS/tpi_backend/runs/group_c_qwen14b_govv8_20261201_2051/group_c/seed45/llm_calls.jsonl)。

### 4.3 決策類型統計

「LLM」與「重播」是行動事件來源；LLM 行動事件依穩定期、天災期、評估期列示，並非 LLM 呼叫次數。

| 行動 | 行動事件總數 | LLM 行動事件（穩定／天災／評估） | 重播 | 接受 | 遭拒 |
|---|---:|---:|---:|---:|---:|
| `import_food` | 72 | 67（11／21／35） | 5 | 45 | 27 |
| `cash_transfer` | 46 | 34（11／2／21） | 12 | 21 | 25 |
| `collect_tax` | 39 | 22（4／7／11） | 17 | 35 | 4 |
| `buy_reserve` | 21 | 13（6／2／5） | 8 | 14 | 7 |
| `price_cap` | 17 | 17（5／4／8） | 0 | 8 | 9 |
| `distribute_food` | 16 | 16（10／2／4） | 0 | 15 | 1 |
| `idle` | 14 | 9（5／0／4） | 5 | 14 | 0 |
| `seize_food` | 13 | 4（3／0／1） | 9 | 13 | 0 |
| `issue_currency` | 8 | 8（3／2／3） | 0 | 0 | 8 |
| `release_reserve` | 6 | 6（0／1／5） | 0 | 5 | 1 |
| **合計** | **252** | **196（58／41／97）** | **56** | **170** | **82** |

逐類型統計依據：[llm_stats.csv](C:/Users/ASUS/tpi_backend/runs/group_c_qwen14b_govv8_20261201_2051/group_c/seed45/llm_stats.csv)。

### 4.4 各次乾旱的決策摘要

下表按週期彙總行動事件。週期涵蓋穩定期、乾旱期與評估期；事件摘要包含重播。「LLM 行動事件／重播」兩項相加為該週期的行動事件總數；「遭拒」是行動事件總數的子集，非額外事件。最高價欄採整個週期（穩定期至評估期）的 `peak_price`，統一四捨五入至小數點後兩位。

| 乾旱 | 週期 Tick | 行動事件摘要 | LLM 行動事件／重播／遭拒 | 評估期價格上限生效日數 | 評估結果 | 週期最高紀錄價格（穩定期至評估期） |
|---:|---:|---|---:|---:|---|---:|
| 1 | 0–37 | `distribute_food` 13、`import_food` 12、`price_cap` 5、`idle` 3、`release_reserve` 2、`cash_transfer` 2、`seize_food` 1；共 38 筆 | 38／0／10 | 0 / 15 天 | 未恢復 | 43.45 |
| 2 | 38–84 | `import_food` 13、`cash_transfer` 13、`buy_reserve` 11、`collect_tax` 9、`idle` 7、`price_cap` 5、`distribute_food` 1；共 59 筆 | 41／18／15 | 0 / 15 天 | 未恢復 | 23.55 |
| 3 | 85–130 | `import_food` 18、`cash_transfer` 14、`buy_reserve` 10、`issue_currency` 8、`collect_tax` 6、`distribute_food` 1；共 57 筆 | 49／8／32 | 0 / 15 天 | 未恢復 | 47.96 |
| 4 | 131–168 | `import_food` 18、`collect_tax` 18、`cash_transfer` 5、`price_cap` 2、`idle` 2、`release_reserve` 1；共 46 筆 | 33／13／13 | 0 / 15 天 | 未恢復 | 30.92 |
| 5 | 169–213 | `cash_transfer` 12、`seize_food` 12、`import_food` 11、`collect_tax` 6、`price_cap` 5、`release_reserve` 3、`idle` 2、`distribute_food` 1；共 52 筆 | 35／17／12 | 0 / 15 天 | 第 11 天進入均衡帶，其後離帶 | 17.62 |
| **合計** | — | **252 筆** | **196／56／82** | **0 / 75 天** | **0 次成功、5 次未達成條件** | — |

### 4.5 穩定期 `price_cap` 決策分析

五段穩定期共 99 個 tick（0–14、38–61、85–107、131–145、169–190）。穩定期有 5 筆 `price_cap` 行動事件；每日指標中有 10 天標記 `price_capped: true`，另有 54 天同時符合 `price_capped: false`、`in_band: true`。

設定價格上限的次數不等於上限實際生效的天數；這些數據只描述行動與指標的共現，不能單獨證明價格上限造成特定市場結果。

## 五、政府記憶品質評估

### 5.1 做得較好的地方

記憶版本隨五場評估持續更新，保留各週期結果、挨餓人天、死亡、週期最高價、評估期價格上限生效日數與行動摘要。第五次記憶亦記錄曾短暫回到正常範圍、但之後再次離開。

### 5.2 主要問題

- **拒絕原因未充分轉成操作限制：**記憶持續建議增加進口與現金轉移頻率，但本次有多次預算不足與超過每日決策上限的拒絕。
- **政策建議缺乏成效證據：**記憶記錄「有效做法」仍為空，卻反覆提出提高價格上限等建議；這些建議不等於已驗證有效。
- **重播與模型直接決策須分開判讀：**56 筆行動事件為重播，不能當成新的 LLM 行動輸出。
- **短暫進入均衡帶不等於恢復成功：**第五場在第 11 天進入均衡帶，之後離帶，未符合維持至期末的判準。

### 5.3 記憶改善方向

- 將觀察事實、可能解釋與待驗證假說分開記錄，不以單場結果直接推斷政策有效性。
- 記錄拒絕行動的類型、預算或資格條件，條件未改變時避免重複提出同一行動。
- 分別記錄 LLM 直接行動、重播行動、遭拒數與價格上限實際生效日數。
- 明確記錄「曾進入均衡帶」與「維持至期末並成功」的差別。

## 六、結論

Qwen2.5-14B-Instruct、`gov-v8` 的 C 組 Seed 45 run，五次乾旱評估皆未達成恢復條件；第五次雖於評估期第 11 天進入均衡帶，之後再次離帶。累計挨餓人天為 935，死亡 0 人。政府共記錄 252 筆行動事件，接受 170 筆、遭拒 82 筆；另有 5 次災後記憶更新。

LLM 在 214 個決策日中實際呼叫 157 次、跳過 57 次；反思 5 次、重問 2 次，總計實際呼叫 164 次，沒有失敗、fallback 或格式錯誤。拒絕行動記錄涉及每日決策上限、預算不足、社會規則及目標居民資格；評估期內價格上限沒有生效日。以上為本次 run 的描述，不足以單獨判定特定行動造成了哪些結果。

## 七、與 Qwen2.5-7B-Instruct（`gov-v6`）C 組實驗的比較

以下比較對象為 Qwen2.5-7B-Instruct、`gov-v6` 的 C 組 Seed 45 run。行動統計、LLM 呼叫及價格上限生效日數均採各報告相同口徑；週期最高價取穩定期至評估期的全週期最高值。

| 指標 | Qwen2.5-7B-Instruct（`gov-v6`） | Qwen2.5-14B-Instruct（`gov-v8`） |
|---|---:|---:|
| 評估成功 | 1 / 5（第 1 場最後一天恢復，僅 1 天，勉強達標） | 0 / 5（第 5 場第 11 天進入均衡帶，之後離帶） |
| 挨餓人天 | 1,120 | 935 |
| 死亡 | 0 | 0 |
| 評估期價格上限生效 | 9 / 75 天 | 0 / 75 天 |
| 全週期最高紀錄價格 | 41.88（第 5 場） | 47.96（第 3 場） |
| 行動事件 | 208 | 252 |
| 接受／遭拒 | 26／182 | 170／82 |
| LLM 行動事件／重播 | 199／9 | 196／56 |
| 實際 LLM 決策呼叫／跳過 | 201／13 | 157／57 |
| 反思呼叫（含重問） | 8（5 次反思、3 次重問） | 7（5 次反思、2 次重問） |
| 記憶版本 | 6 | 6 |

14B run 的挨餓人天較少、遭拒行動較少，但沒有評估成功；7B run 有一次成功，且全週期最高紀錄價格較低。兩次 run 的政府行動與重播比例也不同。這些結果只描述兩次執行的差異，不足以判定模型規模或某一政策造成了差異。

此比較同時涉及模型與 prompt 版本變更（`gov-v6` 至 `gov-v8`），且執行程式碼 commit 不同，因此是兩次 Seed 45 run 的描述性比較，不能視為只改變模型大小的控制實驗。7B 對照資料依據：[C 組 Seed 45 summary.json](C:/Users/ASUS/tpi_backend/runs/group_c/seed45/summary.json)、[C 組 Seed 45 meta.json](C:/Users/ASUS/tpi_backend/runs/group_c/seed45/meta.json)及[C 組正式實驗報告](C:/Users/ASUS/tpi_backend/docs/experiments/C%E7%B5%84%E6%AD%A3%E5%BC%8F%E5%AF%A6%E9%A9%97.md)。

## 八、研究討論方向

| 觀察 | 後續方向 |
|---|---|
| 行動遭拒 | 82 次拒絕中，40 次超過每日決策上限、33 次預算不足。重試前先檢查當日額度與可用預算。 |
| 目標居民資格 | 2 次因沒有符合指定條件的平民而遭拒。`cash_transfer` 只發給會買賣的居民，應依居民類型與資格設定對象。 |
| 價格上限與評估結果 | 17 筆 `price_cap` 行動不等於實際受限日數；本次評估期實際受限為 0 / 75 天。應分開報告決策與生效情形。 |
| 記憶更新與政策學習 | 記憶持續提出增加進口或補助頻率的建議，但預算與決策上限拒絕仍反覆出現。建議把拒絕原因轉為可執行的限制條件。 |
| LLM 呼叫與行動事件 | 157 次決策呼叫、196 筆 LLM 行動事件與 56 筆重播屬不同口徑，報告時應分開呈現。 |

## 九、統計口徑說明

- **評估成功：**評估期內進入均衡帶後，必須持續留在帶內至評估期末；被價格上限壓住的日子不計為回到均衡帶。第五場首次進帶在第 11 天，但後續離帶，故判定失敗。
- **週期最高紀錄價格與挨餓人天：**依整個週期計算，範圍為穩定期至評估期，不是只有評估期。價格統一呈現至小數點後兩位。
- **評估期價格上限生效日數：**只計評估期中 `price_capped: true` 的日數；不等於 `price_cap` 行動次數。
- **行動事件：**252 筆行動事件包含接受、遭拒及重播；LLM 行動事件、重播、接受與遭拒為不同欄位口徑。
- **LLM 呼叫：**214 筆逐日決策由 157 次實際決策呼叫及 57 次跳過組成；再加 5 次反思與 2 次重問，實際呼叫共 164 次。
- **行動統計欄位順序：**統一為「總數／接受／遭拒」；決策類型表則依序列出「行動事件總數／LLM 行動事件／重播／接受／遭拒」。

## 十、原始資料與檔案路徑

本報告主要原始資料位於[14B Seed 45 run 資料夾](C:/Users/ASUS/tpi_backend/runs/group_c_qwen14b_govv8_20261201_2051/group_c/seed45/)：

- 實驗設定：[meta.json](C:/Users/ASUS/tpi_backend/runs/group_c_qwen14b_govv8_20261201_2051/group_c/seed45/meta.json)
- 評估摘要與週期最高價：[summary.json](C:/Users/ASUS/tpi_backend/runs/group_c_qwen14b_govv8_20261201_2051/group_c/seed45/summary.json)
- 每日價格與市場指標：[metrics.jsonl](C:/Users/ASUS/tpi_backend/runs/group_c_qwen14b_govv8_20261201_2051/group_c/seed45/metrics.jsonl)
- 行動與政府事件：[events.jsonl](C:/Users/ASUS/tpi_backend/runs/group_c_qwen14b_govv8_20261201_2051/group_c/seed45/events.jsonl)
- LLM 呼叫與 token：[llm_calls.jsonl](C:/Users/ASUS/tpi_backend/runs/group_c_qwen14b_govv8_20261201_2051/group_c/seed45/llm_calls.jsonl)
- 各行動類型統計：[llm_stats.csv](C:/Users/ASUS/tpi_backend/runs/group_c_qwen14b_govv8_20261201_2051/group_c/seed45/llm_stats.csv)
- 政府記憶更新：[memory.jsonl](C:/Users/ASUS/tpi_backend/runs/group_c_qwen14b_govv8_20261201_2051/group_c/seed45/memory.jsonl)

對照實驗資料位於[7B Seed 45 run 資料夾](C:/Users/ASUS/tpi_backend/runs/group_c/seed45/)，使用其 `meta.json`、`summary.json` 與[C 組正式實驗報告](C:/Users/ASUS/tpi_backend/docs/experiments/C%E7%B5%84%E6%AD%A3%E5%BC%8F%E5%AF%A6%E9%A9%97.md)。
