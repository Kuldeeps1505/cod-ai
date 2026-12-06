import axios from 'axios';

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';

export const api = axios.create({
  baseURL: API_BASE_URL,
});

export interface DesignBrief {
  subject?: string;
  use_case?: string;
  style?: string;
  palette?: string;
  aspect_ratio?: string;
  medium: string;
  mood?: string;
  text_to_include?: string;
}

export interface ChatRequest {
  session_id: string;
  message: string;
  trial_id?: string;
}

export interface ChatResponse {
  session_id: string;
  reply: string;
  is_complete: boolean;
  brief: DesignBrief;
  generated_image_url?: string;
  generated_image_urls?: string[];
  study_output_ids?: string[];
}

export interface StudyTrial {
  trial_id: string;
  session_id: string;
  condition: 'A' | 'B';
  t_start: string;
}

export interface StudyGeneration {
  image: string;
  study_output_id: string;
  provider_status: 'success' | 'failure';
  mock_flag: boolean;
}

export interface DesignReview {
  summary: string;
  current_state: string;
  visual_observations: string[];
  requirement_checks: {
    requirement: string;
    status: 'addressed' | 'partially addressed' | 'not visible' | 'unclear';
    notes: string;
  }[];
  feedback: {
    priority: 'high' | 'medium' | 'low';
    suggestion: string;
    reason: string;
  }[];
  supplied_views: string[];
  constraints_provided: string[];
  unknowns: string[];
  limitations: string[];
}

export interface DesignReviewResponse {
  design_id: string;
  review: DesignReview;
}

export type DesignCategory = 'general' | 'house_layout' | 'branding' | 'graphic_design';

export interface ProjectBrief {
  intended_use: string;
  audience: string;
  requirements: string[];
  constraints: string[];
  assumptions: string[];
  unknowns: string[];
  style_direction: string;
}

export interface ProjectVersion {
  id: string;
  version_number: number;
  label: string;
  change_notes: string;
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  review: DesignReview | null;
  feedback: ReviewerFeedback[];
  active_review_link: { id: string; created_at: string } | null;
  created_at: string;
}

export interface ReviewerFeedback {
  id: string;
  reviewer_name: string;
  clarity: number;
  usability: number;
  requirement_fit: number;
  visual_appeal: number;
  comment: string;
  created_at: string;
}

export interface RevisionItem {
  id: string;
  version_id: string;
  source_type: 'ai_suggestion' | 'reviewer_feedback' | 'owner';
  source_id: string;
  instruction: string;
  reason: string;
  decision: 'pending' | 'accepted' | 'dismissed';
  final_instruction: string;
  created_at: string;
  updated_at: string;
}

export interface SharedReview {
  project_title: string;
  category: DesignCategory;
  version_id: string;
  version_number: number;
  label: string;
  review: DesignReview | null;
}

export interface DesignProject {
  id: string;
  title: string;
  category: DesignCategory;
  brief: ProjectBrief;
  current_version: number | null;
  created_at: string;
  updated_at: string;
  versions: ProjectVersion[];
  access_token?: string;
}

export interface ProjectAccess {
  id: string;
  title: string;
  access_token: string;
}

const projectHeaders = (accessToken: string) => ({ 'X-Project-Token': accessToken });

export const createDesignProject = async (
  title: string,
  category: DesignCategory
): Promise<DesignProject> => {
  const response = await api.post<DesignProject>('/projects', {
    title,
    category,
    brief: {
      intended_use: '',
      audience: '',
      requirements: [],
      constraints: [],
      assumptions: [],
      unknowns: [],
      style_direction: '',
    },
  });
  return response.data;
};

export const getDesignProject = async (id: string, accessToken: string): Promise<DesignProject> => {
  const response = await api.get<DesignProject>(`/projects/${id}`, {
    headers: projectHeaders(accessToken),
  });
  return response.data;
};

export const updateDesignProject = async (
  project: Pick<DesignProject, 'id' | 'title' | 'category' | 'brief'>,
  accessToken: string
): Promise<void> => {
  await api.put(`/projects/${project.id}`, {
    title: project.title,
    category: project.category,
    brief: project.brief,
  }, {
    headers: projectHeaders(accessToken),
  });
};

export const deleteDesignProject = async (id: string, accessToken: string): Promise<void> => {
  await api.delete(`/projects/${id}`, { headers: projectHeaders(accessToken) });
};

export const uploadProjectVersion = async (
  projectId: string,
  accessToken: string,
  file: File,
  label: string,
  changeNotes: string
): Promise<ProjectVersion> => {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('label', label);
  formData.append('change_notes', changeNotes);
  const response = await api.post<ProjectVersion>(`/projects/${projectId}/versions`, formData, {
    headers: projectHeaders(accessToken),
  });
  return response.data;
};

export const reviewProjectVersion = async (
  projectId: string,
  versionId: string,
  accessToken: string
): Promise<DesignReview> => {
  const response = await api.post<DesignReview>(
    `/projects/${projectId}/versions/${versionId}/review`,
    {},
    { headers: projectHeaders(accessToken) }
  );
  return response.data;
};

export const getProjectVersionImage = async (
  projectId: string,
  versionId: string,
  accessToken: string
): Promise<Blob> => {
  const response = await api.get<Blob>(
    `/projects/${projectId}/versions/${versionId}/image`,
    { headers: projectHeaders(accessToken), responseType: 'blob' }
  );
  return response.data;
};

export const createReviewLink = async (
  projectId: string,
  versionId: string,
  accessToken: string
): Promise<{ id: string; created_at: string; url_path: string }> => {
  const response = await api.post(`/projects/${projectId}/review-links`, { version_id: versionId }, {
    headers: projectHeaders(accessToken),
  });
  return response.data;
};

export const revokeReviewLink = async (
  projectId: string,
  linkId: string,
  accessToken: string
): Promise<void> => {
  await api.delete(`/projects/${projectId}/review-links/${linkId}`, {
    headers: projectHeaders(accessToken),
  });
};

export const getSharedReview = async (token: string): Promise<SharedReview> => {
  const response = await api.get<SharedReview>(`/reviews/${encodeURIComponent(token)}`);
  return response.data;
};

export const getSharedReviewImage = async (token: string): Promise<Blob> => {
  const response = await api.get<Blob>(`/reviews/${encodeURIComponent(token)}/image`, {
    responseType: 'blob',
  });
  return response.data;
};

export const submitReviewerFeedback = async (
  token: string,
  feedback: Omit<ReviewerFeedback, 'id' | 'created_at'>
): Promise<void> => {
  await api.post(`/reviews/${encodeURIComponent(token)}/feedback`, feedback);
};

export const syncRevisionItems = async (
  projectId: string,
  accessToken: string
): Promise<RevisionItem[]> => {
  const response = await api.post<{ items: RevisionItem[] }>(
    `/projects/${projectId}/revision-items/sync`,
    {},
    { headers: projectHeaders(accessToken) }
  );
  return response.data.items;
};

export const decideRevisionItem = async (
  projectId: string,
  itemId: string,
  accessToken: string,
  decision: 'accepted' | 'dismissed',
  instruction: string
): Promise<RevisionItem> => {
  const response = await api.put<RevisionItem>(
    `/projects/${projectId}/revision-items/${itemId}`,
    { decision, instruction },
    { headers: projectHeaders(accessToken) }
  );
  return response.data;
};

export const sendChatMessage = async (
  session_id: string,
  message: string,
  trial_id?: string
): Promise<ChatResponse> => {
  const response = await api.post<ChatResponse>('/chat', { session_id, message, trial_id });
  return response.data;
};

export const startStudyTrial = async (input: {
  participant_pseudonym: string;
  session_id: string;
  condition: 'A' | 'B';
  task_id: string;
  task_set: string;
  period: number;
}): Promise<StudyTrial> => {
  const response = await api.post<StudyTrial>('/study/trials', input);
  return response.data;
};

export const generateStudyDirectPrompt = async (
  trial_id: string,
  prompt: string
): Promise<{ images: StudyGeneration[] }> => {
  const response = await api.post<{ images: StudyGeneration[] }>('/study/direct-generate', { trial_id, prompt });
  return response.data;
};

export const acceptStudyOutput = async (trial_id: string, output_id: string) => {
  const response = await api.post(`/study/trials/${trial_id}/accept`, { output_id });
  return response.data;
};

export const saveStudyTrialVersion = async (
  trialId: string,
  outputId: string,
  projectId: string,
  accessToken: string
): Promise<ProjectVersion> => {
  const response = await api.post<ProjectVersion>(
    `/study/trials/${trialId}/save-version`,
    { output_id: outputId, project_id: projectId },
    { headers: projectHeaders(accessToken) }
  );
  return response.data;
};

export const reviewUploadedDesign = async (
  file: File,
  category: 'general' | 'house_layout' | 'branding' | 'graphic_design',
  brief: string
): Promise<DesignReviewResponse> => {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('category', category);
  formData.append('brief', brief);
  const response = await api.post<DesignReviewResponse>('/design/review', formData);
  return response.data;
};

export const createPlatformPack = async (image_path: string, presets: string[]) => {
  const response = await api.post('/action/platform-pack', { image_path, presets });
  return response.data;
};

export const addTextOverlay = async (
  image_path: string,
  heading: string,
  subheading?: string,
  position: string = 'bottom',
  font_size: number = 80,
  text_color: string = '#FFFFFF',
  add_backplate: boolean = true
) => {
  const response = await api.post('/action/text-overlay', {
    image_path, heading, subheading, position, font_size, text_color, add_backplate
  });
  return response.data;
};

export const getDriveStatus = async (): Promise<{ authorized: boolean }> => {
  const response = await api.get('/drive/status');
  return response.data;
};

export const getDriveAuthUrl = async (): Promise<{ auth_url: string }> => {
  const response = await api.get('/drive/auth-url');
  return response.data;
};

export const uploadToDrive = async (image_path: string) => {
  const response = await api.post('/action/drive-upload', { image_path });
  return response.data;
};

export const generateCampaignPack = async (image_path: string, main_heading: string, sub_heading?: string) => {
  const response = await api.post('/action/campaign-pipeline', { image_path, main_heading, sub_heading });
  return response.data;
};

export const removeBackground = async (image_path: string) => {
  const response = await api.post('/action/remove-bg', { image_path });
  return response.data;
};

// ── Agent APIs ─────────────────────────────────────────────────────────────

export const runRefinementLoop = async (prompt: string, iterations: number = 3) => {
  const response = await api.post('/agent/refine', { prompt, iterations });
  return response.data;
};

export const runABTest = async (prompt: string) => {
  const response = await api.post('/agent/ab-test', { prompt });
  return response.data;
};

export const runTrendGenerate = async (prompt: string) => {
  const response = await api.post('/agent/trend-generate', { prompt });
  return response.data;
};

export const runBatchAgent = async (csvFile: File) => {
  const formData = new FormData();
  formData.append('file', csvFile);
  const response = await api.post('/agent/batch', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  return response.data;
};
