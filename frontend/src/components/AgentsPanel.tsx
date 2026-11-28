'use client';
import { useState, useRef } from 'react';
import { Button, Callout, Preview } from '@/components/ui';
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
  value, onChange, placeholder, disabled, label,
}: { value: string; onChange: (v: string) => void; placeholder: string; disabled?: boolean; label: string }) {
  return (
    <textarea
      aria-label={label}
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
      <Preview src={src} alt={label ?? 'Generated design'} fit="contain" />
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
      {loading ? 'Generating…' : children}
    </button>
  );
}

// ── Tab: Iterative Refinement ──────────────────────────────────────────────

function RefinementTab({ initialPrompt }: { initialPrompt: string }) {
  const [prompt, setPrompt] = useState(initialPrompt);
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
      setError(errorMessage(e, 'Generation failed. Try again.'));
    } finally { setLoading(false); }
  };

  return (
    <div className="space-y-5">


      <div>
        <label className="block text-xs font-semibold text-gray-600 mb-1.5">Base Prompt</label>
        <PromptInput label="Design brief" value={prompt} onChange={setPrompt}
          placeholder="e.g. a futuristic coffee shop logo, digital art" disabled={loading} />
      </div>

      <div>
        <label className="block text-xs font-semibold text-gray-600 mb-1.5">
          Iterations: <span className="text-indigo-600 font-bold">{iterations}</span>
        </label>
        <input aria-label="Refinement rounds" type="range" min={1} max={4} value={iterations}
          onChange={e => setIterations(Number(e.target.value))}
          className="w-full accent-indigo-600" disabled={loading} />
        <div className="flex justify-between text-xs text-gray-400 mt-1">
          <span>1 (fast)</span><span>4 (thorough)</span>
        </div>
      </div>

      <AgentButton onClick={run} loading={loading} disabled={!prompt.trim()}>
        Improve design
      </AgentButton>

      {error && (
        <Callout tone="error">{error}</Callout>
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
                  {it.image === result.best_image && (
                    <span className="ml-auto flex items-center gap-1 text-xs text-green-700 font-semibold bg-green-50 px-2 py-0.5 rounded-full">
                      <CheckCircle className="w-3 h-3" /> Best
                    </span>
                  )}
                </div>
                <Preview src={IMG(it.image)} alt={`Round ${it.round}`} fit="contain" />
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
      setError(errorMessage(e, 'Generation failed. Try again.'));
    } finally { setLoading(false); }
  };

  return (
    <div className="space-y-5">


      <div>
        <label className="block text-xs font-semibold text-gray-600 mb-1.5">Design Brief / Prompt</label>
        <PromptInput label="Design brief" value={prompt} onChange={setPrompt}
          placeholder="e.g. logo for a wellness yoga brand" disabled={loading} />
      </div>

      <AgentButton onClick={run} loading={loading} disabled={!prompt.trim()}>
        Generate two concepts
      </AgentButton>

      {error && (
        <Callout tone="error">{error}</Callout>
      )}

      {result && (
        <div className="space-y-4">
          <p className="text-xs font-bold text-gray-500 uppercase tracking-widest">Concept comparison</p>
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
                  <Preview src={IMG(v.image)} alt={v.concept} fit="contain" />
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
      setError(errorMessage(e, 'Generation failed. Try again.'));
    } finally { setLoading(false); }
  };

  return (
    <div className="space-y-5">


      <div>
        <label className="block text-xs font-semibold text-gray-600 mb-1.5">Base Prompt</label>
        <PromptInput label="Design brief" value={prompt} onChange={setPrompt}
          placeholder="e.g. a poster for a music festival" disabled={loading} />
      </div>

      <AgentButton onClick={run} loading={loading} disabled={!prompt.trim()}>
        Explore styles
      </AgentButton>

      {error && (
        <Callout tone="error">{error}</Callout>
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
      setError(errorMessage(e, 'Generation failed. Try again.'));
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


      <div>
        <div className="flex items-center justify-between mb-2">
          <label className="text-xs font-semibold text-gray-600">Upload CSV File</label>
          <button onClick={downloadSample} className="text-xs text-indigo-600 hover:underline font-medium flex items-center gap-1">
            <Download className="w-3 h-3" /> Sample CSV
          </button>
        </div>

        <button type="button" aria-label="Choose CSV file"
          onClick={() => fileRef.current?.click()}
          className={`w-full border-2 border-dashed rounded-xl p-6 text-center cursor-pointer transition-all ${file ? 'border-indigo-400 bg-indigo-50' : 'border-gray-300 bg-gray-50 hover:border-indigo-300 hover:bg-gray-100'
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
        </button>
        <input ref={fileRef} type="file" accept=".csv" className="hidden" aria-label="CSV file"
          onChange={e => { if (e.target.files?.[0]) setFile(e.target.files[0]); }} />
      </div>

      <AgentButton onClick={run} loading={loading} disabled={!file}>
        Run Batch Agent {file ? `(${file.name})` : ''}
      </AgentButton>

      {error && (
        <Callout tone="error">{error}</Callout>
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

const tools = [
  { id: 'refine', label: 'Improve design', Icon: RefreshCw },
  { id: 'ab', label: 'Compare concepts', Icon: GitCompare },
  { id: 'trend', label: 'Explore styles', Icon: TrendingUp },
  { id: 'batch', label: 'Bulk generation', Icon: Upload },
] as const;

export default function AgentsPanel({ initialPrompt = '' }: { initialPrompt?: string }) {
  const [active, setActive] = useState<Tab>('refine');

  return <div className="stacked">
    <div className="inline-actions">
      {tools.map(({ id, label, Icon }) => <Button key={id} aria-pressed={active === id} onClick={() => setActive(id)}>
        <Icon /> {label}
      </Button>)}
    </div>
    {active === 'refine' && <RefinementTab initialPrompt={initialPrompt} />}
    {active === 'ab' && <ABTestTab />}
    {active === 'trend' && <TrendTab />}
    {active === 'batch' && <BatchTab />}
  </div>;
}
