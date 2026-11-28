import { useState } from "react";
import { DECISION_LABEL, type DisasterReport, type GovDecision } from "../api/types";

/** 把決策參數排成好讀的文字，例如 price=4、duration=10 */
function formatParams(params: Record<string, unknown>) {
  const entries = Object.entries(params);
  if (entries.length === 0) return "-";
  return entries.map(([k, v]) => `${k}=${String(v)}`).join("、");
}

function DecisionRow({ d }: { d: GovDecision }) {
  return (
    <tr className={d.accepted ? undefined : "rejected"}>
      <td>{d.tick}</td>
      <td>
        {DECISION_LABEL[d.type] ?? d.type}
        {d.replayed && <span className="tag">沿用</span>}
      </td>
      <td>{formatParams(d.params)}</td>
      <td>{d.reason}</td>
      <td>{d.accepted ? "✅ 執行" : `❌ 被拒：${d.rejected_reason ?? ""}`}</td>
    </tr>
  );
}

export function DecisionPanel({ reports }: { reports: DisasterReport[] }) {
  const [hideIdle, setHideIdle] = useState(true);
  if (reports.length === 0) return null;

  return (
    <section>
      <h2>政府決策</h2>
      <p className="hint">
        「沿用」：政府沿用上一次的決策，當天沒有呼叫 LLM。政府當天沒有提出決策時不會有紀錄。
      </p>
      <label className="hint">
        <input type="checkbox" checked={hideIdle} onChange={(e) => setHideIdle(e.target.checked)} />
        隱藏「不行動」
      </label>
      {reports.map((r, i) => {
        // 這個天災週期從上一次評估期結束的隔天開始，第一次從第 0 回合開始
        const cycleStart = i === 0 ? 0 : reports[i - 1].window_end + 1;
        const shown = hideIdle ? r.decisions.filter((d) => d.type !== "idle") : r.decisions;
        const rejected = r.decisions.filter((d) => !d.accepted).length;
        const replayed = r.decisions.filter((d) => d.replayed).length;
        return (
          <div key={r.disaster_id}>
            <h3>
              天災 {r.disaster_id}：第 {cycleStart}～{r.window_end} 回合（評估期 {r.window_start}～{r.window_end}）・
              共 {r.decisions.length} 個決策，沿用 {replayed} 個，被拒 {rejected} 個
            </h3>
            {shown.length === 0 ? (
              <p className="hint">這次天災政府都選擇不行動</p>
            ) : (
              <table>
                <thead>
                  <tr>
                    <th>回合</th><th>決策</th><th>參數</th><th>理由</th><th>結果</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.map((d, j) => (
                    <DecisionRow key={`${d.tick}-${j}`} d={d} />
                  ))}
                </tbody>
              </table>
            )}
          </div>
        );
      })}
    </section>
  );
}
