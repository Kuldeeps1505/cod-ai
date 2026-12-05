'use client';
import { useState } from 'react';
import axios from 'axios';
import {
  RefreshCw, GitCompare, TrendingUp, Upload,
  Loader2, Download, Sparkles, CheckCircle, AlertCircle
} from 'lucide-react';
import { AssetInfo, assetSourceLabel, runRefinementLoop, runABTest, runTrendGenerate, runBatchAgent } from '@/lib/api';

const IMG = (filename: string) => `http://localhost:8000/outputs/${filename}`;

type Tab = 'refine' | 'ab' | 'trend' | 'batch';
type RefinementResult = { iterations: { round: number; prompt: string; image: string; asset: AssetInfo }[]; best_image: string };
type Variant = { concept: string; prompt: string; image: string; asset: AssetInfo };
type ComparisonResult = { variant_a: Variant; variant_b: Variant };
type TrendResult = { image: string; asset: AssetInfo; enriched_prompt: string; trends_injected: string[] };
type BatchResult = { total: number; zip_url: string; results: { subject: string; filename: string; asset: AssetInfo }[] };

function agentError(error: unknown) {
  if (axios.isAxiosError<{ detail?: string }>(error) && typeof error.response?.data?.detail === 'string') {
    return error.response.data.detail;
  }
  return 'The agent could not finish. Try again.';
}

// ── Shared helpers ─────────────────────────────────────────────────────────

function PromptInput({
  value, onChange, placeholder, disabled, id,
}: { value: string; onChange: (v: string) => void; placeholder: string; disabled?: boolean; id: string }) {
  return (
    <textarea
      id={id}
      value={value}
      onChange={e => onChange(e.target.value)}
      placeholder={placeholder}
      disabled={disabled}
      rows={3}
      className="w-full border border-gray-200 bg-gray-50 rounded-xl px-4 py-3 text-sm focus:ring-2 focus:ring-indigo-400 outline-none resize-none shadow-inner"
    />
  );
}

function ImageCard({ src, label, badge }: { src: string; label?: string; badge?: string }) {
  return (
    <div className="rounded-xl overflow-hidden border border-gray-200 bg-white shadow-sm">
      {badge && (
        <div className="px-3 py-1.5 bg-indigo-600 text-white text-xs font-bold tracking-wider uppercase">
          {badge}
        </div>
      )}
      <img src={src} alt={label ?? 'Generated design'} className="w-full h-auto object-cover" loading="lazy" />
      {label && <p className="text-xs text-center text-gray-500 py-2 font-medium">{label}</p>}
    </div>
  );
}

function AgentButton({
  onClick, disabled, loading, children,
}: { onClick: () => void; disabled?: boolean; loading?: boolean; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      disabled={disabled || loading}
      className="studio-button studio-button-primary w-full"
    >
      {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
      {loading ? 'Agent is running…' : children}
    </button>
  );
}

// ── Tab: Iterative Refinement ──────────────────────────────────────────────

function RefinementTab() {
  const [prompt, setPrompt] = useState('');
  const [iterations, setIterations] = useState(3);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<RefinementResult | null>(null);
  const [error, setError] = useState('');

  const run = async () => {
    if (!prompt.trim()) return;
    setLoading(true); setError(''); setResult(null);
    try {
      const data = await runRefinementLoop(prompt, iterations);
      setResult(data);
    } catch (error) {
      setError(agentError(error));
    } finally { setLoading(false); }
  };

  return (
    <div className="space-y-5">
      <div className="bg-indigo-50 border border-indigo-100 rounded-xl p-4 text-sm text-indigo-800 leading-relaxed">
Generate a design, then refine the prompt between rounds. Review and download the image from each iteration.
      </div>

      <div>
        <label htmlFor="agent-prompt" className="block text-sm font-semibold text-gray-600 mb-1.5">Base prompt</label>
        <PromptInput id="agent-prompt" value={prompt} onChange={setPrompt}
          placeholder="e.g. a futuristic coffee shop logo, digital art" disabled={loading} />
      </div>

      <div>
        <label htmlFor="agent-iterations" className="block text-sm font-semibold text-gray-600 mb-1.5">
          Iterations: <span className="text-indigo-600 font-bold">{iterations}</span>
        </label>
        <input id="agent-iterations" type="range" min={1} max={4} value={iterations}
          onChange={e => setIterations(Number(e.target.value))}
          className="w-full accent-indigo-600" disabled={loading} />
        <div className="flex justify-between text-xs text-gray-400 mt-1">
          <span>1 (fast)</span><span>4 (thorough)</span>
        </div>
      </div>

      <AgentButton onClick={run} loading={loading} disabled={!prompt.trim()}>
        Run Refinement Loop ({iterations}x)
      </AgentButton>

      {error && (
        <div className="flex items-center gap-2 text-red-700 text-sm bg-red-50 border border-red-200 rounded-xl p-3" role="alert">
          <AlertCircle className="w-4 h-4 shrink-0" /> {error}
        </div>
      )}

      {result && (
        <div className="space-y-4">
          <p className="text-xs font-bold text-gray-500 uppercase tracking-widest">
            Results — {result.iterations.length} rounds
          </p>
          <div className="grid grid-cols-1 gap-4">
            {result.iterations.map(it => (
              <div key={it.round} className="rounded-xl border border-gray-100 overflow-hidden bg-white shadow-sm">
                <div className="flex items-center gap-2 px-4 py-2 bg-gray-50 border-b border-gray-100">
                  <span className="text-xs font-bold text-indigo-600 uppercase">Round {it.round} · {assetSourceLabel(it.asset.source)}</span>
                  {it.image === result.best_image && (
                    <span className="ml-auto flex items-center gap-1 text-xs text-green-700 font-semibold bg-green-50 px-2 py-0.5 rounded-full">
                      <CheckCircle className="w-3 h-3" /> Best
                    </span>
                  )}
                </div>
                <img src={IMG(it.image)} alt={`Round ${it.round}`} className="w-full h-auto" />
                <p className="text-xs text-gray-500 px-4 py-3 italic leading-relaxed border-t border-gray-100">
                  “{it.prompt.slice(0, 160)}…”
                </p>
                <div className="px-4 pb-4">
                  <a href={IMG(it.image)} download
                    className="flex items-center justify-center gap-1.5 w-full py-2 rounded-lg bg-gray-100 text-gray-700 text-xs font-semibold hover:bg-gray-200 transition-colors">
                    <Download className="w-3.5 h-3.5" /> Download Round {it.round}
                  </a>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

// ── Tab: A/B Test ──────────────────────────────────────────────────────────

function ABTestTab() {
  const [prompt, setPrompt] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<ComparisonResult | null>(null);
  const [error, setError] = useState('');

  const run = async () => {
    if (!prompt.trim()) return;
    setLoading(true); setError(''); setResult(null);
    try {
      const data = await runABTest(prompt);
      setResult(data);
    } catch (error) {
      setError(agentError(error));
    } finally { setLoading(false); }
  };

  return (
    <div className="space-y-5">
      <div className="bg-indigo-50 border border-indigo-100 rounded-xl p-4 text-sm text-indigo-800 leading-relaxed">
Generate two interpretations of the same brief and compare the results side by side.
      </div>

      <div>
        <label htmlFor="agent-prompt" className="block text-sm font-semibold text-gray-600 mb-1.5">Design brief or prompt</label>
        <PromptInput id="agent-prompt" value={prompt} onChange={setPrompt}
          placeholder="e.g. logo for a wellness yoga brand" disabled={loading} />
      </div>

      <AgentButton onClick={run} loading={loading} disabled={!prompt.trim()}>
        Run A/B Test (generates 2 concepts)
      </AgentButton>

      {error && (
        <div className="flex items-center gap-2 text-red-700 text-sm bg-red-50 border border-red-200 rounded-xl p-3" role="alert">
          <AlertCircle className="w-4 h-4 shrink-0" /> {error}
        </div>
      )}

      {result && (
        <div className="space-y-4">
          <p className="text-xs font-bold text-gray-500 uppercase tracking-widest">A/B Comparison</p>
          <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,12rem),1fr))] gap-4">
            {(['variant_a', 'variant_b'] as const).map((key, i) => {
              const v = result[key];
              return (
                <div key={key} className="rounded-xl border-2 border-gray-200 overflow-hidden bg-white shadow-sm hover:border-indigo-400 transition-colors">
                  <div className={`px-3 py-2 text-white text-xs font-bold uppercase tracking-wider ${i === 0 ? 'bg-indigo-600' : 'bg-purple-600'}`}>
                    {i === 0 ? 'A' : 'B'} — {v.concept}
                  </div>
                  <img src={IMG(v.image)} alt={v.concept} className="w-full h-auto" />
                  <p className="px-3 pt-2 text-xs text-gray-600">{assetSourceLabel(v.asset.source)}</p>
                  <p className="text-xs text-gray-400 italic px-3 py-2 leading-relaxed border-t border-gray-100">
                    {v.prompt.slice(0, 100)}…
                  </p>
                  <div className="px-3 pb-3">
                    <a href={IMG(v.image)} download
                      className="flex items-center justify-center gap-1 w-full py-2 rounded-lg bg-gray-100 text-gray-700 text-xs font-semibold hover:bg-gray-200 transition-colors">
                      <Download className="w-3 h-3" /> Download Variant {i === 0 ? 'A' : 'B'}
                    </a>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}

// ── Tab: Trend-Aware Generate ──────────────────────────────────────────────

function TrendTab() {
  const [prompt, setPrompt] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<TrendResult | null>(null);
  const [error, setError] = useState('');

  const run = async () => {
    if (!prompt.trim()) return;
    setLoading(true); setError(''); setResult(null);
    try {
      const data = await runTrendGenerate(prompt);
      setResult(data);
    } catch (error) {
      setError(agentError(error));
    } finally { setLoading(false); }
  };

  return (
    <div className="space-y-5">
      <div className="bg-indigo-50 border border-indigo-100 rounded-xl p-4 text-sm text-indigo-800 leading-relaxed">
Add current design keywords from Google Trends to your prompt before generating an image.
      </div>

      <div>
        <label htmlFor="agent-prompt" className="block text-sm font-semibold text-gray-600 mb-1.5">Base prompt</label>
        <PromptInput id="agent-prompt" value={prompt} onChange={setPrompt}
          placeholder="e.g. a poster for a music festival" disabled={loading} />
      </div>

      <AgentButton onClick={run} loading={loading} disabled={!prompt.trim()}>
        Generate with Live Trends
      </AgentButton>

      {error && (
        <div className="flex items-center gap-2 text-red-700 text-sm bg-red-50 border border-red-200 rounded-xl p-3" role="alert">
          <AlertCircle className="w-4 h-4 shrink-0" /> {error}
        </div>
      )}

      {result && (
        <div className="space-y-4">
          <div className="bg-amber-50 border border-amber-200 rounded-xl p-4">
            <p className="text-xs font-bold text-amber-700 uppercase tracking-wider mb-2">Trends Injected</p>
            <div className="flex flex-wrap gap-2">
              {result.trends_injected.map(t => (
                <span key={t} className="px-2.5 py-1 bg-amber-100 text-amber-800 text-xs font-medium rounded-full border border-amber-200">
                  #{t}
                </span>
              ))}
            </div>
          </div>
          <div className="bg-gray-50 border border-gray-100 rounded-xl p-3">
            <p className="text-xs font-bold text-gray-500 uppercase tracking-wider mb-1.5">Enriched Prompt</p>
            <p className="text-xs text-gray-600 italic leading-relaxed">{result.enriched_prompt}</p>
          </div>
          <ImageCard src={IMG(result.image)} label={assetSourceLabel(result.asset.source)} />
          <a href={IMG(result.image)} download
            className="flex items-center justify-center gap-2 w-full py-2.5 rounded-xl bg-indigo-600 text-white font-semibold text-sm hover:bg-indigo-700 transition-colors shadow">
            <Download className="w-4 h-4" /> Download
          </a>
        </div>
      )}
    </div>
  );
}

// ── Tab: Batch Design Agent ────────────────────────────────────────────────

const SAMPLE_CSV = `subject,use_case,style,palette,aspect_ratio,mood
Coffee Shop Brand,logo,minimalist,warm earthy,1:1,cozy
AI Hackathon 2025,poster,cyberpunk,neon dark,9:16,energetic
Summer Solstice Festival,flyer,vibrant retro,pastel sunset,2:3,playful`;

function BatchTab() {
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<BatchResult | null>(null);
  const [error, setError] = useState('');

  const run = async () => {
    if (!file) return;
    setLoading(true); setError(''); setResult(null);
    try {
      const data = await runBatchAgent(file);
      setResult(data);
    } catch (error) {
      setError(agentError(error));
    } finally { setLoading(false); }
  };

  const downloadSample = () => {
    const blob = new Blob([SAMPLE_CSV], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a'); a.href = url; a.download = 'sample_briefs.csv'; a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-5">
      <div className="bg-indigo-50 border border-indigo-100 rounded-xl p-4 text-sm text-indigo-800 leading-relaxed">
Upload a CSV with one design brief per row. Download the generated images together as a ZIP.
      </div>

      <div>
        <div className="flex items-center justify-between mb-2">
          <span className="text-sm font-semibold text-gray-600">Upload CSV file</span>
          <button onClick={downloadSample} className="text-xs text-indigo-600 hover:underline font-medium flex items-center gap-1">
            <Download className="w-3 h-3" /> Sample CSV
          </button>
        </div>

        <label
          className={`block border-2 border-dashed rounded-xl p-6 text-center cursor-pointer transition-all focus-within:ring-2 focus-within:ring-indigo-500 ${file ? 'border-indigo-400 bg-indigo-50' : 'border-gray-300 bg-gray-50 hover:border-indigo-300 hover:bg-gray-100'
            }`}
        >
          <Upload className={`w-8 h-8 mx-auto mb-2 ${file ? 'text-indigo-500' : 'text-gray-400'}`} />
          {file ? (
            <p className="text-sm font-semibold text-indigo-700">{file.name}</p>
          ) : (
            <>
              <p className="text-sm font-medium text-gray-600">Click to upload CSV</p>
              <p className="text-xs text-gray-400 mt-1">Columns: subject, use_case, style, palette, aspect_ratio, mood</p>
            </>
          )}
          <input type="file" accept=".csv" className="sr-only" aria-label="Upload CSV file"
            onChange={e => setFile(e.target.files?.[0] ?? null)} />
        </label>
      </div>

      <AgentButton onClick={run} loading={loading} disabled={!file}>
        Run Batch Agent {file ? `(${file.name})` : ''}
      </AgentButton>

      {error && (
        <div className="flex items-center gap-2 text-red-700 text-sm bg-red-50 border border-red-200 rounded-xl p-3" role="alert">
          <AlertCircle className="w-4 h-4 shrink-0" /> {error}
        </div>
      )}

      {result && (
        <div className="space-y-4">
          <div className="flex items-center gap-3 bg-green-50 border border-green-200 rounded-xl p-4">
            <CheckCircle className="w-5 h-5 text-green-600 shrink-0" />
            <div>
              <p className="text-sm font-bold text-green-800">
                {result.total} image{result.total !== 1 ? 's' : ''} ready
              </p>
              <p className="text-xs text-green-600">Your batch bundle is ready to download.</p>
            </div>
          </div>

          <a href={`http://localhost:8000/outputs/${result.zip_url}`} download
            className="flex items-center justify-center gap-2 w-full py-3 rounded-xl bg-green-600 text-white font-bold text-sm hover:bg-green-700 transition-colors shadow-md">
            <Download className="w-4 h-4" /> Download All ({result.total} images)
          </a>

          <div className="space-y-2">
            <p className="text-xs font-bold text-gray-500 uppercase tracking-widest">Batch results</p>
            {result.results.map((r, i) => (
              <div key={i} className="flex items-center gap-3 bg-white border border-gray-100 rounded-lg px-3 py-2.5 shadow-sm">
                <span className="text-xs font-bold text-gray-400 w-6">{i + 1}</span>
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-800 truncate">{r.subject}</p>
                  <p className="text-xs text-gray-400">{assetSourceLabel(r.asset.source)} · {r.filename}</p>
                </div>
                <CheckCircle className="w-4 h-4 text-green-500 shrink-0" />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

// ── Main AgentsPanel ───────────────────────────────────────────────────────

const TABS = [
  { id: 'refine', label: 'Refine', icon: RefreshCw },
  { id: 'ab', label: 'A/B Test', icon: GitCompare },
  { id: 'trend', label: 'Trends', icon: TrendingUp },
  { id: 'batch', label: 'Batch', icon: Upload },
] as const;

export default function AgentsPanel() {
  const [activeTab, setActiveTab] = useState<Tab>('refine');

  return (
    <div className="agents-panel space-y-4">
      <div className="tool-tabs" role="group" aria-label="Agent tools">
        {TABS.map(({ id, label, icon: Icon }) => (
          <button key={id} type="button" aria-pressed={activeTab === id} onClick={() => setActiveTab(id)}>
            <Icon size={16} aria-hidden="true" /> {label}
          </button>
        ))}
      </div>
      {activeTab === 'refine' && <RefinementTab />}
      {activeTab === 'ab' && <ABTestTab />}
      {activeTab === 'trend' && <TrendTab />}
      {activeTab === 'batch' && <BatchTab />}
    </div>
  );
}
