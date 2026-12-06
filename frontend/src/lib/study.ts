export const STUDY_MODE = process.env.NEXT_PUBLIC_CODAI_STUDY_MODE === 'true';

const ACTIVE_TRIAL_KEY = 'codai-active-study-trial';
const STUDY_TRIAL_EVENT = 'codai-study-trial-updated';

export interface ActiveStudyTrial {
  trial_id: string;
  session_id: string;
  condition: 'A' | 'B';
  t_start: string;
  accepted?: boolean;
}

export function readActiveStudyTrial(): ActiveStudyTrial | null {
  if (typeof window === 'undefined') return null;
  const raw = window.localStorage.getItem(ACTIVE_TRIAL_KEY);
  if (!raw) return null;

  const parsed: unknown = JSON.parse(raw);
  if (
    !parsed ||
    typeof parsed !== 'object' ||
    !('trial_id' in parsed) ||
    typeof parsed.trial_id !== 'string' ||
    !('session_id' in parsed) ||
    typeof parsed.session_id !== 'string' ||
    !('condition' in parsed) ||
    (parsed.condition !== 'A' && parsed.condition !== 'B') ||
    !('t_start' in parsed) ||
    typeof parsed.t_start !== 'string'
  ) {
    throw new Error('Saved study-trial context has an invalid format.');
  }
  return parsed as ActiveStudyTrial;
}

export function saveActiveStudyTrial(trial: ActiveStudyTrial): void {
  window.localStorage.setItem(ACTIVE_TRIAL_KEY, JSON.stringify(trial));
  window.dispatchEvent(new CustomEvent(STUDY_TRIAL_EVENT, { detail: trial }));
}

export function markActiveStudyTrialAccepted(): ActiveStudyTrial | null {
  const trial = readActiveStudyTrial();
  if (!trial) return null;
  const acceptedTrial = { ...trial, accepted: true };
  saveActiveStudyTrial(acceptedTrial);
  return acceptedTrial;
}

export const studyTrialUpdatedEvent = STUDY_TRIAL_EVENT;
