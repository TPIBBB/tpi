import { useEffect, useState } from "react";
import { listModels, listRuns, loadRun, parseJsonl, runModel, type PublishedRun } from "./api/client";
import { PHASE_LABEL, type DisasterReport, type EquilibriumBand, type TickMetrics } from "./api/types";
import { AgentTable } from "./components/AgentTable";
import { DecisionPanel } from "./components/DecisionPanel";
import { EventTimeline } from "./components/EventTimeline";
import { MarketPanel } from "./components/MarketPanel";
import { MetricsPanel } from "./components/MetricsPanel";
import { PriceChart } from "./components/PriceChart";
import { ResultsPanel } from "./components/ResultsPanel";
import { useWorld } from "./useWorld";

// 靜態網站（GitHub Pages）沒有後端：不讀即時狀態，只看 public/runs/ 裡已發布的實驗
const STATIC = import.meta.env.VITE_STATIC === "1";

function runFromUrl(): string | null {
  return new URLSearchParams(window.location.search).get("run");
}

export default function App() {
  const [offlineFile, setOfflineFile] = useState<string | null>(null);
  const [offlineBand, setOfflineBand] = useState<EquilibriumBand | null>(null);
  const [reports, setReports] = useState<DisasterReport[]>([]);
  const [runs, setRuns] = useState<PublishedRun[]>([]);
  const [runId, setRunId] = useState<string | null>(runFromUrl());
  const [runError, setRunError] = useState<string | null>(null);
  const offline = STATIC || offlineFile !== null || runId !== null;
  const { state, metrics, events, error, setMetrics } = useWorld(offline);

  useEffect(() => {
    listRuns()
      .then((list) => {
        setRuns(list);
        if (STATIC && runId === null && list.length > 0) setRunId(list[0].id);
      })
      .catch(() => setRuns([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (runId === null) return;
    const url = new URL(window.location.href);
    url.searchParams.set("run", runId);
    window.history.replaceState(null, "", url);
    setRunError(null);
    setReports([]); // 先清空，避免載入中或讀取失敗時還顯示上一個實驗的決策
    loadRun(runId)
      .then(({ metrics, band, reports }) => {
        setMetrics(metrics);
        setOfflineBand(band);
        setReports(reports);
        setOfflineFile(null);
      })
      .catch((err) => {
        setReports([]);
        setRunError(`讀不到實驗 ${runId}：${err}`);
      });
  }, [runId, setMetrics]);

  async function loadFile(file: File) {
    setMetrics(parseJsonl<TickMetrics>(await file.text()));
    setOfflineBand(null);
    setReports([]);
    setOfflineFile(file.name);
    setRunId(null);
  }

  /** 點結果卡片：切換到那一組，並捲到下方的糧價圖 */
  function selectRun(id: string) {
    setRunId(id);
    document.getElementById("detail")?.scrollIntoView({ behavior: "smooth" });
  }

  function backToLive() {
    setOfflineFile(null);
    setReports([]);
    setRunId(null);
    const url = new URL(window.location.href);
    url.searchParams.delete("run");
    window.history.replaceState(null, "", url);
  }

  const live = !offline;
  return (
    <main>
      <header>
        <h1>Multi-Agent 文明模擬器</h1>
        {runs.length > 0 && (
          <select value={runId ?? ""} onChange={(e) => (e.target.value ? setRunId(e.target.value) : backToLive())}>
            {!STATIC && <option value="">即時（連後端）</option>}
            {listModels(runs).map((m) => (
              <optgroup key={m} label={m}>
                {runs
                  .filter((r) => runModel(r) === m)
                  .map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.label}
                    </option>
                  ))}
              </optgroup>
            ))}
          </select>
        )}
        {offlineFile && <span>離線紀錄：{offlineFile}</span>}
        {!STATIC && offline && <button onClick={backToLive}>回到即時</button>}
        {live && state && <span>第 {state.tick} 回合・{PHASE_LABEL[state.phase] ?? state.phase}</span>}
        <label className="file">
          載入離線紀錄（metrics.jsonl）
          <input
            type="file"
            accept=".jsonl"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) loadFile(file);
            }}
          />
        </label>
      </header>

      {runError && <p className="error">{runError}</p>}
      {live && error && <p className="error">連不到後端：{error}（請先在後端執行 civsim serve）</p>}
      {runs.length > 0 && <ResultsPanel runs={runs} selectedId={runId} onSelect={selectRun} />}

      {live && state && (
        <div className="grid">
          <MarketPanel state={state} />
          <EventTimeline events={events} />
        </div>
      )}
      <div id="detail" />
      <PriceChart metrics={metrics} band={live ? (state?.band ?? null) : offlineBand} />
      {runId !== null && <DecisionPanel reports={reports} />}
      <MetricsPanel metrics={metrics} />
      {live && state && <AgentTable citizens={state.citizens} />}
    </main>
  );
}
