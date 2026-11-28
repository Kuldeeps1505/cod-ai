'use client';
import { useState, useRef } from 'react';
import {
  RefreshCw, GitCompare, TrendingUp, Upload,
  Loader2, Download, Sparkles, CheckCircle, AlertCircle
} from 'lucide-react';
import { runRefinementLoop, runABTest, runTrendGenerate, runBatchAgent } from '@/lib/api';

import { assetUrl, errorMessage, saveVariantPreference, type RefinementResult, type VariantResult, type TrendResult, type BatchResult } from '@/lib/api';

const IMG = assetUrl;

type Tab = 'refine' | 'ab' | 'trend' | 'batch';

// ── Shared helpers ─────────────────────────────────────────────────────────

function PromptInput({
  value, onChange, placeholder, disabled,
}: { value: string; onChange: (v: string) => void; placeholder: string; disabled?: boolean }) {
  return (
    <textarea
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
      <img src={src} alt={label ?? 'Generated design'} className="w-full h-auto object-cover" />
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
      className="w-full flex items-center justify-center gap-2 py-3 rounded-xl bg-gradient-to-r from-indigo-600 to-purple-600 text-white font-semibold text-sm shadow-md hover:from-indigo-700 hover:to-purple-700 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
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
    } catch (e) {
      setError(errorMessage(e, 'Agent failed. Check the backend console.'));
    } finally { setLoading(false); }
  };

  return (
    <div className="space-y-5">
      <div className="bg-indigo-50 border border-indigo-100 rounded-xl p-4 text-sm text-indigo-800 leading-relaxed">
        <strong>How it works:</strong> The agent generates an image, then asks the LLM
        to self-critique and improve the prompt, then generates again — up to <em>N</em> times.
        You get every iteration so you can see the progression.
      </div>

      <div>
        <label className="block text-xs font-semibold text-gray-600 mb-1.5">Base Prompt</label>
        <PromptInput value={prompt} onChange={setPrompt}
          placeholder="e.g. a futuristic coffee shop logo, digital art" disabled={loading} />
      </div>

      <div>
        <label className="block text-xs font-semibold text-gray-600 mb-1.5">
          Iterations: <span className="text-indigo-600 font-bold">{iterations}</span>
        </label>
        <input type="range" min={1} max={4} value={iterations}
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
        <div className="flex items-center gap-2 text-red-600 text-sm bg-red-50 border border-red-200 rounded-xl p-3">
          <AlertCircle className="w-4 h-4 shrink-0" /> {error}
        </div>
      )}

      {result && (
        <div className="space-y-4">
          <p className="text-xs font-bold text-gray-500 uppercase tracking-widest">
            Results — {result.iterations.length} rounds
          </p>
          <div className="grid grid-cols-1 gap-4">
            {result.iterations.map((it) => (
              <div key={it.round} className="rounded-xl border border-gray-100 overflow-hidden bg-white shadow-sm">
                <div className="flex items-center gap-2 px-4 py-2 bg-gray-50 border-b border-gray-100">
                  <span className="text-xs font-bold text-indigo-600 uppercase">Round {it.round}</span>
                  {it.round === result.iterations.length && (
                    <span className="ml-auto flex items-center gap-1 text-xs text-green-700 font-semibold bg-green-50 px-2 py-0.5 rounded-full">
                      <CheckCircle className="w-3 h-3" /> Best
                    </span>
                  )}
                </div>
                <img src={IMG(it.image)} alt={`Round ${it.round}`} className="w-full h-auto" />
                <p className="text-xs text-gray-500 px-4 py-3 italic leading-relaxed border-t border-gray-100">
                  &ldquo;{it.prompt.slice(0, 160)}…&rdquo;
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
  const [result, setResult] = useState<VariantResult | null>(null);
  const [error, setError] = useState('');
  const [comment, setComment] = useState('');
  const [preference, setPreference] = useState('');

  const run = async () => {
    if (!prompt.trim()) return;
    setLoading(true); setError(''); setResult(null); setPreference('');
    try {
      const data = await runABTest(prompt);
      setResult(data);
    } catch (e) {
      setError(errorMessage(e, 'Agent failed. Check the backend console.'));
    } finally { setLoading(false); }
  };

  return (
    <div className="space-y-5">
      <div className="bg-purple-50 border border-purple-100 rounded-xl p-4 text-sm text-purple-800 leading-relaxed">
        <strong>How it works:</strong> The LLM creates two <em>conceptually different</em> interpretations
        of your brief (e.g. Minimalist vs Bold), then calls FLUX on both simultaneously.
        Compare side-by-side to pick the winner.
      </div>

      <div>
        <label className="block text-xs font-semibold text-gray-600 mb-1.5">Design Brief / Prompt</label>
        <PromptInput value={prompt} onChange={setPrompt}
          placeholder="e.g. logo for a wellness yoga brand" disabled={loading} />
      </div>

      <AgentButton onClick={run} loading={loading} disabled={!prompt.trim()}>
        Run A/B Test (generates 2 concepts)
      </AgentButton>

      {error && (
        <div className="flex items-center gap-2 text-red-600 text-sm bg-red-50 border border-red-200 rounded-xl p-3">
          <AlertCircle className="w-4 h-4 shrink-0" /> {error}
        </div>
      )}

      {result && (
        <div className="space-y-4">
          <p className="text-xs font-bold text-gray-500 uppercase tracking-widest">A/B Comparison</p>
          <label className="block text-xs">Comment on your preference<input maxLength={1000} value={comment}
            onChange={(event) => setComment(event.target.value)} className="mt-1 w-full rounded border p-2" /></label>
          {preference && <p role="status" className="text-xs text-indigo-700">Preference saved for {preference}.</p>}
          <div className="grid grid-cols-2 gap-4">
            {(['variant_a', 'variant_b'] as const).map((key, i) => {
              const v = result[key];
              return (
                <div key={key} className="rounded-xl border-2 border-gray-200 overflow-hidden bg-white shadow-sm hover:border-indigo-400 transition-colors">
                  <div className={`px-3 py-2 text-white text-xs font-bold uppercase tracking-wider ${i === 0 ? 'bg-indigo-600' : 'bg-purple-600'}`}>
                    {i === 0 ? 'A' : 'B'} — {v.concept}
                  </div>
                  <img src={IMG(v.image)} alt={v.concept} className="w-full h-auto" />
                  <p className="text-xs text-gray-400 italic px-3 py-2 leading-relaxed border-t border-gray-100">
                    {v.prompt.slice(0, 100)}…
                  </p>
                  <div className="space-y-2 px-3 pb-3">
                    <button className="w-full rounded-lg border border-indigo-200 py-2 text-xs text-indigo-700" type="button"
                      onClick={async () => {
                        try {
                          await saveVariantPreference(result.group_id, key, comment);
                          setPreference(i === 0 ? 'A' : 'B');
                        } catch (cause) { setError(errorMessage(cause, 'Could not save preference.')); }
                      }}>Prefer {i === 0 ? 'A' : 'B'}</button>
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
    } catch (e) {
      setError(errorMessage(e, 'Agent failed. Check the backend console.'));
    } finally { setLoading(false); }
  };

  return (
    <div className="space-y-5">
      <div className="bg-rose-50 border border-rose-100 rounded-xl p-4 text-sm text-rose-800 leading-relaxed">
        <strong>How it works:</strong> The agent fetches live trending design keywords from
        Google Trends and injects them into your prompt before generating — so your output
        feels fresh and contemporary.
      </div>

      <div>
        <label className="block text-xs font-semibold text-gray-600 mb-1.5">Base Prompt</label>
        <PromptInput value={prompt} onChange={setPrompt}
          placeholder="e.g. a poster for a music festival" disabled={loading} />
      </div>

      <AgentButton onClick={run} loading={loading} disabled={!prompt.trim()}>
        Generate with Live Trends
      </AgentButton>

      {error && (
        <div className="flex items-center gap-2 text-red-600 text-sm bg-red-50 border border-red-200 rounded-xl p-3">
          <AlertCircle className="w-4 h-4 shrink-0" /> {error}
        </div>
      )}

      {result && (
        <div className="space-y-4">
          <div className="bg-amber-50 border border-amber-200 rounded-xl p-4">
            <p className="text-xs font-bold text-amber-700 uppercase tracking-wider mb-2">{result.trend_source || 'Design references'}</p>
            <div className="flex flex-wrap gap-2">
              {result.trends_injected.map((t: string) => (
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
          <ImageCard src={IMG(result.image)} label="Trend-Boosted Output" />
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
  const fileRef = useRef<HTMLInputElement>(null);

  const run = async () => {
    if (!file) return;
    setLoading(true); setError(''); setResult(null);
    try {
      const data = await runBatchAgent(file);
      setResult(data);
    } catch (e) {
      setError(errorMessage(e, 'Agent failed. Check the backend console.'));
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
      <div className="bg-teal-50 border border-teal-100 rounded-xl p-4 text-sm text-teal-800 leading-relaxed">
        <strong>How it works:</strong> Upload a CSV where each row is a design brief.
        The agent generates one FLUX image per row and bundles them all into a ZIP for download.
      </div>

      <div>
        <div className="flex items-center justify-between mb-2">
          <label className="text-xs font-semibold text-gray-600">Upload CSV File</label>
          <button onClick={downloadSample} className="text-xs text-indigo-600 hover:underline font-medium flex items-center gap-1">
            <Download className="w-3 h-3" /> Sample CSV
          </button>
        </div>

        <div
          onClick={() => fileRef.current?.click()}
          className={`border-2 border-dashed rounded-xl p-6 text-center cursor-pointer transition-all ${file ? 'border-indigo-400 bg-indigo-50' : 'border-gray-300 bg-gray-50 hover:border-indigo-300 hover:bg-gray-100'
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
          <input ref={fileRef} type="file" accept=".csv" className="hidden"
            onChange={e => { if (e.target.files?.[0]) setFile(e.target.files[0]); }} />
        </div>
      </div>

      <AgentButton onClick={run} loading={loading} disabled={!file}>
        Run Batch Agent {file ? `(${file.name})` : ''}
      </AgentButton>

      {error && (
        <div className="flex items-center gap-2 text-red-600 text-sm bg-red-50 border border-red-200 rounded-xl p-3">
          <AlertCircle className="w-4 h-4 shrink-0" /> {error}
        </div>
      )}

      {result && (
        <div className="space-y-4">
          <div className="flex items-center gap-3 bg-green-50 border border-green-200 rounded-xl p-4">
            <CheckCircle className="w-5 h-5 text-green-600 shrink-0" />
            <div>
              <p className="text-sm font-bold text-green-800">
                {result.total} image{result.total !== 1 ? 's' : ''} generated!
              </p>
              <p className="text-xs text-green-600">Your batch bundle is ready to download.</p>
            </div>
          </div>

          <a href={assetUrl(result.zip_url, true)} download
            className="flex items-center justify-center gap-2 w-full py-3 rounded-xl bg-green-600 text-white font-bold text-sm hover:bg-green-700 transition-colors shadow-md">
            <Download className="w-4 h-4" /> Download All ({result.total} images)
          </a>

          <div className="space-y-2">
            <p className="text-xs font-bold text-gray-500 uppercase tracking-widest">Generated</p>
            {result.results.map((r, i) => (
              <div key={i} className="flex items-center gap-3 bg-white border border-gray-100 rounded-lg px-3 py-2.5 shadow-sm">
                <span className="text-xs font-bold text-gray-400 w-6">{i + 1}</span>
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-800 truncate">{r.subject}</p>
                  <p className="text-xs text-gray-400">{r.filename || r.error || 'Generation failed'}</p>
                </div>
                {r.filename ? <CheckCircle className="w-4 h-4 text-green-500 shrink-0" /> : <AlertCircle className="w-4 h-4 text-red-500 shrink-0" />}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

// ── Main AgentsPanel ───────────────────────────────────────────────────────

const TABS: { id: Tab; label: string; icon: React.ReactNode; color: string }[] = [
  { id: 'refine', label: 'Refine', icon: <RefreshCw className="w-3.5 h-3.5" />, color: 'from-indigo-500 to-blue-600' },
  { id: 'ab', label: 'A/B Test', icon: <GitCompare className="w-3.5 h-3.5" />, color: 'from-purple-500 to-violet-600' },
  { id: 'trend', label: 'Trends', icon: <TrendingUp className="w-3.5 h-3.5" />, color: 'from-rose-500 to-pink-600' },
  { id: 'batch', label: 'Batch', icon: <Upload className="w-3.5 h-3.5" />, color: 'from-teal-500 to-emerald-600' },
];

export default function AgentsPanel() {
  const [activeTab, setActiveTab] = useState<Tab>('refine');
  const active = TABS.find(t => t.id === activeTab)!;

  return (
    <div className="fixed right-0 top-0 h-screen w-[640px] bg-white border-l border-gray-200 shadow-2xl flex flex-col z-10">
      {/* Header */}
      <div className={`bg-gradient-to-r ${active.color} p-5 text-white shrink-0`}>
        <div className="flex items-center gap-2 mb-1">
          <Sparkles className="w-5 h-5" />
          <h2 className="font-bold text-lg">Agent Studio</h2>
        </div>
        <p className="text-xs text-white/70">Autonomous design pipelines powered by FLUX + LLM</p>
      </div>

      {/* Tabs */}
      <div className="flex border-b border-gray-200 bg-gray-50 shrink-0">
        {TABS.map(tab => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`flex-1 flex flex-col items-center gap-1 py-3 px-2 text-xs font-semibold transition-all border-b-2 ${activeTab === tab.id
                ? 'border-indigo-600 text-indigo-700 bg-white'
                : 'border-transparent text-gray-500 hover:text-gray-700 hover:bg-gray-100'
              }`}
          >
            {tab.icon}
            {tab.label}
          </button>
        ))}
      </div>

      {/* Panel Content */}
      <div className="flex-1 overflow-y-auto p-5">
        {activeTab === 'refine' && <RefinementTab />}
        {activeTab === 'ab' && <ABTestTab />}
        {activeTab === 'trend' && <TrendTab />}
        {activeTab === 'batch' && <BatchTab />}
      </div>
    </div>
  );
}
