import { useEffect, useState } from "react";
import { listModels, loadRun, runModel, type PublishedRun } from "../api/client";
import type { DisasterReport, TickMetrics } from "../api/types";

interface RunResult {
  run: PublishedRun;
  reports: DisasterReport[];
  metrics: TickMetrics[];
}

/** 「A 組試跑：沒有記憶、…」只取冒號前面當卡片標題 */
function shortLabel(label: string) {
  return label.split("：")[0];
}

/** 第 i 次天災的週期：從上一次評估期結束的隔天開始，第一次從第 0 回合開始 */
function cycleStart(reports: DisasterReport[], i: number) {
  return i === 0 ? 0 : reports[i - 1].window_end + 1;
}

/** 週期內最嚴重的那天有幾個人在挨餓 */
function maxHungry(metrics: TickMetrics[], start: number, end: number): number | null {
  const days = metrics.filter((m) => m.tick >= start && m.tick <= end);
  return days.length === 0 ? null : Math.max(...days.map((m) => m.hungry));
}

/** 和同一組上一次天災比較：數字變小是進步（↓ 綠色），變大是退步（↑ 紅色） */
function Trend({ now, prev }: { now: number | null; prev: number | null | undefined }) {
  if (now === null || prev === null || prev === undefined || now === prev) return null;
  return now < prev ? <span className="better"> ↓</span> : <span className="worse"> ↑</span>;
}

interface CardProps {
  r: DisasterReport;
  prev?: DisasterReport;
  hungry: number | null;
  prevHungry?: number | null;
  selected: boolean;
  onClick: () => void;
}

function ResultCard({ r, prev, hungry, prevHungry, selected, onClick }: CardProps) {
  return (
    <div
      className={`card clickable ${r.success ? "ok" : "fail"}${selected ? " selected" : ""}`}
      onClick={onClick}
      title="點一下，在下方查看這組的糧價與決策"
    >
      <div className="card-title">{r.success ? "✅ 有恢復" : "❌ 沒有恢復"}</div>
      <dl>
        <dt>最高糧價</dt>
        <dd>
          {r.peak_price?.toFixed(2) ?? "-"}
          <Trend now={r.peak_price} prev={prev?.peak_price} />
        </dd>
        <dt title="這次天災中，最嚴重的那天有幾個人在挨餓">最多同時挨餓</dt>
        <dd>
          {hungry === null ? "-" : `${hungry} 人`}
          <Trend now={hungry} prev={prevHungry} />
        </dd>
        <dt title="每天挨餓的人數加總，例如 5 人餓 2 天 = 10 人次">累計挨餓人次</dt>
        <dd>
          {r.hungry_person_days}
          <Trend now={r.hungry_person_days} prev={prev?.hungry_person_days} />
        </dd>
        <dt>死亡</dt>
        <dd>
          {r.deaths}
          <Trend now={r.deaths} prev={prev?.deaths} />
        </dd>
      </dl>
    </div>
  );
}

/** 同時讀所有已發布的實驗，選一個模型後，每次天災一列、該模型的每組一欄，比較結果 */
interface ResultsPanelProps {
  runs: PublishedRun[];
  selectedId: string | null; // 下方正在顯示的實驗，卡片會加上外框
  onSelect: (id: string) => void;
}

export function ResultsPanel({ runs, selectedId, onSelect }: ResultsPanelProps) {
  const [allResults, setAllResults] = useState<RunResult[]>([]);
  const [error, setError] = useState<string | null>(null);
  const models = listModels(runs);
  const [model, setModel] = useState<string | null>(null);

  useEffect(() => {
    Promise.all(runs.map((run) => loadRun(run.id).then(({ reports, metrics }) => ({ run, reports, metrics }))))
      .then(setAllResults)
      .catch((err) => setError(`讀不到實驗結果：${err}`));
  }, [runs]);

  // 從上方選單或網址換到別的模型的實驗時，比較表也切到那個模型
  useEffect(() => {
    const run = runs.find((r) => r.id === selectedId);
    if (run) setModel(runModel(run));
  }, [selectedId, runs]);

  if (error) return <p className="error">{error}</p>;
  const current = model !== null && models.includes(model) ? model : models[0];
  const results = allResults.filter((x) => runModel(x.run) === current);
  if (results.length === 0) return null;

  const rounds = Math.max(...results.map((x) => x.reports.length));
  return (
    <section>
      <h2>實驗結果比較</h2>
      {models.length > 1 && (
        <div className="model-tabs" role="tablist" aria-label="選擇模型">
          {models.map((m) => (
            <button
              key={m}
              role="tab"
              aria-selected={m === current}
              className={m === current ? "active" : ""}
              onClick={() => setModel(m)}
            >
              {m}
            </button>
          ))}
        </div>
      )}
      <p className="hint">↓ 比同一組上一次天災低（進步）　↑ 比上一次高（退步）　滑鼠移到項目名稱上可以看說明　點卡片可以在下方查看那一組</p>
      <div className="results" style={{ gridTemplateColumns: `5rem repeat(${results.length}, 1fr)` }}>
        <div />
        {results.map((x) => (
          <div key={x.run.id} className="results-head">
            {shortLabel(x.run.label)}
          </div>
        ))}
        {Array.from({ length: rounds }, (_, i) => (
          <div key={i} className="results-row">
            <div className="results-head">天災 {i + 1}</div>
            {results.map((x) => {
              const r = x.reports[i];
              if (!r) {
                return (
                  <div key={x.run.id} className="card empty">
                    這組沒有第 {i + 1} 次天災
                  </div>
                );
              }
              const prev = x.reports[i - 1];
              return (
                <ResultCard
                  key={x.run.id}
                  r={r}
                  prev={prev}
                  hungry={maxHungry(x.metrics, cycleStart(x.reports, i), r.window_end)}
                  prevHungry={prev ? maxHungry(x.metrics, cycleStart(x.reports, i - 1), prev.window_end) : undefined}
                  selected={x.run.id === selectedId}
                  onClick={() => onSelect(x.run.id)}
                />
              );
            })}
          </div>
        ))}
      </div>
    </section>
  );
}
