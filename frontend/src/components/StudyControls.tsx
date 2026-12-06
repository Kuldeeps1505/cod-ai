'use client';

import { useState } from 'react';
import axios from 'axios';
import { acceptStudyOutput, generateStudyDirectPrompt, startStudyTrial, StudyGeneration } from '@/lib/api';
import { ActiveStudyTrial, saveActiveStudyTrial } from '@/lib/study';

interface StudyControlsProps {
  activeTrial: ActiveStudyTrial | null;
  onTrialStarted: (trial: ActiveStudyTrial) => void;
}

export default function StudyControls({ activeTrial, onTrialStarted }: StudyControlsProps) {
  const [participant, setParticipant] = useState('');
  const [taskId, setTaskId] = useState('');
  const [taskSet, setTaskSet] = useState('');
  const [period, setPeriod] = useState('');
  const [condition, setCondition] = useState<'A' | 'B'>('B');
  const [prompt, setPrompt] = useState('');
  const [generations, setGenerations] = useState<StudyGeneration[]>([]);
  const [selectedGeneration, setSelectedGeneration] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [accepted, setAccepted] = useState(false);

  const canStart = Boolean(participant.trim() && taskId.trim() && taskSet.trim() && period);

  const startTrial = async () => {
    if (!canStart || busy) return;
    setBusy(true);
    setError('');
    setGenerations([]);
    setAccepted(false);
    try {
      const trial = await startStudyTrial({
        participant_pseudonym: participant.trim(),
        session_id: crypto.randomUUID(),
        condition,
        task_id: taskId.trim(),
        task_set: taskSet.trim(),
        period: Number(period),
      });
      const context: ActiveStudyTrial = { ...trial };
      saveActiveStudyTrial(context);
      onTrialStarted(context);
    } catch (cause) {
      setError(getError(cause));
    } finally {
      setBusy(false);
    }
  };

  const generate = async () => {
    if (!activeTrial || activeTrial.condition !== 'A' || !prompt.trim() || busy) return;
    setBusy(true);
    setError('');
    setGenerations([]);
    setAccepted(false);
    try {
      const result = await generateStudyDirectPrompt(activeTrial.trial_id, prompt.trim());
      setGenerations(result.images);
      setSelectedGeneration(0);
    } catch (cause) {
      setError(getError(cause));
    } finally {
      setBusy(false);
    }
  };

  const accept = async () => {
    const generation = generations[selectedGeneration];
    if (!activeTrial || !generation || busy) return;
    setBusy(true);
    setError('');
    try {
      await acceptStudyOutput(activeTrial.trial_id, generation.study_output_id);
      setAccepted(true);
      saveActiveStudyTrial({ ...activeTrial, accepted: true });
    } catch (cause) {
      setError(getError(cause));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="mx-auto mb-4 w-full max-w-5xl rounded-xl border border-amber-300 bg-amber-50 p-4" aria-label="Study controls">
      <h2 className="text-sm font-bold text-amber-950">Study mode</h2>
      <p className="mt-1 text-xs text-amber-900">
        Start a trial with the researcher-provided identifiers. For condition B, create or select a project, use the normal design chat, then save and review the selected output before accepting it.
      </p>
      <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
        <label className="text-xs font-medium text-gray-700">
          Participant pseudonym
          <input value={participant} onChange={(event) => setParticipant(event.target.value)} maxLength={80} className="mt-1 w-full rounded border p-2" />
        </label>
        <label className="text-xs font-medium text-gray-700">
          Task ID
          <input value={taskId} onChange={(event) => setTaskId(event.target.value)} maxLength={120} className="mt-1 w-full rounded border p-2" />
        </label>
        <label className="text-xs font-medium text-gray-700">
          Task set
          <input value={taskSet} onChange={(event) => setTaskSet(event.target.value)} maxLength={20} placeholder="X or Y" className="mt-1 w-full rounded border p-2" />
        </label>
        <label className="text-xs font-medium text-gray-700">
          Period
          <input type="number" min="1" value={period} onChange={(event) => setPeriod(event.target.value)} className="mt-1 w-full rounded border p-2" />
        </label>
        <label className="text-xs font-medium text-gray-700">
          Condition
          <select value={condition} onChange={(event) => setCondition(event.target.value as 'A' | 'B')} className="mt-1 w-full rounded border p-2">
            <option value="A">A — direct prompt</option>
            <option value="B">B — CoD AI workflow</option>
          </select>
        </label>
      </div>
      <button type="button" onClick={() => void startTrial()} disabled={!canStart || busy || Boolean(activeTrial && !activeTrial.accepted)} className="mt-3 rounded bg-amber-800 px-3 py-2 text-sm font-semibold text-white disabled:opacity-50">
        {busy && !activeTrial ? 'Starting…' : 'Start trial'}
      </button>
      {activeTrial && (
        <p className="mt-2 text-xs text-amber-950">
          Active trial: {activeTrial.trial_id} · Condition {activeTrial.condition}
          {activeTrial.accepted ? ' · accepted' : ''}
        </p>
      )}
      {activeTrial?.condition === 'A' && !activeTrial.accepted && (
        <div className="mt-3 space-y-2">
          <label className="block text-xs font-medium text-gray-700" htmlFor="study-direct-prompt">Direct image-generation prompt</label>
          <textarea id="study-direct-prompt" value={prompt} onChange={(event) => setPrompt(event.target.value)} maxLength={5000} rows={3} className="w-full rounded border p-2 text-sm" />
          <button type="button" onClick={() => void generate()} disabled={!prompt.trim() || busy} className="rounded bg-indigo-700 px-3 py-2 text-sm font-semibold text-white disabled:opacity-50">
            {busy ? 'Generating…' : 'Generate direct-prompt image'}
          </button>
        </div>
      )}
      {generations.length > 0 && (
        <div className="mt-3 max-w-md rounded-lg border bg-white p-3">
          {generations.length > 1 && (
            <div className="mb-2 flex gap-2">
              {generations.map((item, index) => (
                <button type="button" key={item.study_output_id} onClick={() => setSelectedGeneration(index)} aria-pressed={selectedGeneration === index} className="rounded border-2 p-1 aria-pressed:border-indigo-700">
                  <img src={`http://localhost:8000/outputs/${item.image}`} alt={`Condition A output ${index + 1}`} className="h-16 w-16 object-cover" />
                </button>
              ))}
            </div>
          )}
          <img src={`http://localhost:8000/outputs/${generations[selectedGeneration].image}`} alt="Condition A generated design" className="w-full rounded" />
          <button type="button" onClick={() => void accept()} disabled={busy || accepted} className="mt-2 rounded bg-green-700 px-3 py-2 text-sm font-semibold text-white disabled:opacity-50">
            {accepted ? 'Output accepted' : 'Accept this output'}
          </button>
        </div>
      )}
      {error && <p role="alert" className="mt-2 text-sm text-red-700">{error}</p>}
    </section>
  );
}

function getError(error: unknown): string {
  if (axios.isAxiosError<{ detail?: string }>(error) && typeof error.response?.data?.detail === 'string') {
    return error.response.data.detail;
  }
  return error instanceof Error ? error.message : 'The study request could not be completed.';
}
