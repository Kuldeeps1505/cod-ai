import { API_BASE_URL, api } from './api/client';
import { postOperation, type Job, type PageResult } from './api/jobs';

export { api, ApiIssue, errorMessage } from './api/client';
export * from './api/jobs';

export function assetUrl(id: string, download = false): string {
  return `${API_BASE_URL}/assets/${encodeURIComponent(id)}${download ? '?download=true' : ''}`;
}

export interface Account {
  id: string;
  display_name: string;
  email: string;
}

export const getAccount = async (signal?: AbortSignal) => (await api.get<Account>('/users/me', { signal })).data;
export const signIn = async (email: string, password: string) => {
  await api.post('/auth/login', { email, password });
  return getAccount();
};
export const register = async (email: string, password: string, display_name: string) => {
  await api.post('/auth/register', { email, password, display_name });
  return signIn(email, password);
};
export const signOut = async () => { await api.post('/auth/logout'); };

export interface DesignBrief {
  subject?: string;
  use_case?: string;
  style?: string;
  palette?: string;
  aspect_ratio?: string;
  medium: string;
  mood?: string;
  text_to_include?: string;
  target_platform?: string;
  brand_requirements?: string;
}

export interface ChatRequest {
  session_id: string;
  message: string;
}

export interface ChatResponse {
  session_id: string;
  revision?: number;
  reply: string;
  is_complete: boolean;
  brief: DesignBrief;
  generated_image_url?: string;
  generated_image_urls?: string[];
  job?: Job;
  mock?: boolean;
  generation_prompt?: string;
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
  workspace_id?: string | null;
  brand_kit_id?: string | null;
}

export interface ProjectAccess {
  id: string;
  title: string;
  category?: DesignCategory;
  workspace_id?: string | null;
  updated_at?: string;
  current_version?: number | null;
  preview_version_id?: string | null;
}

export async function listProjects(signal?: AbortSignal): Promise<ProjectAccess[]> {
  const projects: ProjectAccess[] = [];
  let after = '';
  do {
    const { data } = await api.get<{ items: ProjectAccess[]; next_cursor: string | null }>('/projects', {
      params: { after, limit: 100 }, signal,
    });
    projects.push(...data.items);
    after = data.next_cursor ?? '';
  } while (after);
  return projects;
}

export const claimProject = async (id: string, token: string) => {
  await api.post(`/projects/${encodeURIComponent(id)}/claim`, { token });
};

export const createDesignProject = async (
  title: string,
  category: DesignCategory,
  workspace_id?: string
): Promise<DesignProject> => {
  const response = await api.post<DesignProject>('/projects', {
    title,
    category,
    workspace_id,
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

export const getDesignProject = async (id: string, signal?: AbortSignal): Promise<DesignProject> => {
  const response = await api.get<DesignProject>(`/projects/${id}`, { signal });
  return response.data;
};

export const updateDesignProject = async (
  project: Pick<DesignProject, 'id' | 'title' | 'category' | 'brief' | 'brand_kit_id'>
): Promise<void> => {
  await api.put(`/projects/${project.id}`, {
    title: project.title,
    category: project.category,
    brief: project.brief,
    brand_kit_id: project.brand_kit_id,
  });
};

export const deleteDesignProject = async (id: string): Promise<void> => {
  await api.delete(`/projects/${id}`);
};

export const uploadProjectVersion = async (
  projectId: string,
  file: File,
  label: string,
  changeNotes: string
): Promise<ProjectVersion> => {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('label', label);
  formData.append('change_notes', changeNotes);
  const response = await api.post<ProjectVersion>(`/projects/${projectId}/versions`, formData);
  return response.data;
};

export const reviewProjectVersion = async (
  projectId: string,
  versionId: string
): Promise<DesignReview> => {
  return postOperation<DesignReview>(`/projects/${projectId}/versions/${versionId}/review`, {});
};

export const getProjectVersionImage = async (
  projectId: string,
  versionId: string
): Promise<Blob> => {
  const response = await api.get<Blob>(
    `/projects/${projectId}/versions/${versionId}/image`,
    { responseType: 'blob' }
  );
  return response.data;
};

export const createReviewLink = async (
  projectId: string,
  versionId: string
): Promise<{ id: string; created_at: string; url_path: string }> => {
  const response = await api.post(`/projects/${projectId}/review-links`, { version_id: versionId });
  return response.data;
};

export const revokeReviewLink = async (
  projectId: string,
  linkId: string
): Promise<void> => {
  await api.delete(`/projects/${projectId}/review-links/${linkId}`);
};

export const getSharedReview = async (token: string, signal?: AbortSignal): Promise<SharedReview> => {
  const response = await api.get<SharedReview>(`/reviews/${encodeURIComponent(token)}`, { signal });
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
  projectId: string
): Promise<RevisionItem[]> => {
  const response = await api.post<{ items: RevisionItem[] }>(
    `/projects/${projectId}/revision-items/sync`,
    {}
  );
  return response.data.items;
};

export const listRevisionItems = async (projectId: string, signal?: AbortSignal): Promise<RevisionItem[]> =>
  (await api.get<{ items: RevisionItem[] }>(`/projects/${projectId}/revision-items`, { signal })).data.items;

export const decideRevisionItem = async (
  projectId: string,
  itemId: string,
  decision: 'accepted' | 'dismissed',
  instruction: string
): Promise<RevisionItem> => {
  const response = await api.put<RevisionItem>(
    `/projects/${projectId}/revision-items/${itemId}`,
    { decision, instruction }
  );
  return response.data;
};

export const sendChatMessage = async (session_id: string, message: string, project_id?: string): Promise<ChatResponse> => {
  return postOperation<ChatResponse>('/chat', { session_id, message, project_id });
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
  return postOperation<DesignReviewResponse>('/design/review', formData);
};

export const createPlatformPack = async (asset_id: string, presets: string[]) => {
  return postOperation<{ success: boolean; generated_files: string[]; zip_path: string }>('/action/platform-pack', { asset_id, presets });
};

export const addTextOverlay = async (
  asset_id: string,
  heading: string,
  subheading?: string,
  position: string = 'bottom',
  font_size: number = 80,
  text_color: string = '#FFFFFF',
  add_backplate: boolean = true
) => {
  return postOperation<{ success: boolean; new_image_path: string }>('/action/text-overlay', {
    asset_id, heading, subheading, position, font_size, text_color, add_backplate
  });
};

export const getDriveStatus = async (): Promise<{ authorized: boolean }> => {
  const response = await api.get('/drive/status');
  return response.data;
};

export const getDriveAuthUrl = async (): Promise<{ auth_url: string }> => {
  const response = await api.post('/drive/auth-url');
  return response.data;
};

export const disconnectDrive = async () => { await api.delete('/drive'); };

export const uploadToDrive = async (asset_id: string) => {
  return postOperation<{ success: boolean; file_id: string; web_view_link: string | null }>('/action/drive-upload', { asset_id });
};

export const generateCampaignPack = async (asset_id: string, main_heading: string, sub_heading?: string) => {
  return postOperation<{ success: boolean; campaign_zip_url: string; files_generated: number }>('/action/campaign-pipeline', { asset_id, main_heading, sub_heading });
};

export const removeBackground = async (asset_id: string) => {
  return postOperation<{ success: boolean; new_image_path: string }>('/action/remove-bg', { asset_id });
};

// ── Agent APIs ─────────────────────────────────────────────────────────────

export const runRefinementLoop = async (prompt: string, iterations: number = 3) => {
  return postOperation<RefinementResult>('/agent/refine', { prompt, iterations });
};

export const runABTest = async (prompt: string) => {
  return postOperation<VariantResult>('/agent/ab-test', { prompt });
};

export const runTrendGenerate = async (prompt: string) => {
  return postOperation<TrendResult>('/agent/trend-generate', { prompt });
};

export const runBatchAgent = async (csvFile: File) => {
  const formData = new FormData();
  formData.append('file', csvFile);
  return postOperation<BatchResult>('/agent/batch', formData);
};


export interface RefinementResult {
  success: boolean;
  iterations: { round: number; prompt: string; image: string; score?: number }[];
  best_image: string;
  all_prompts: string[];
}

interface Variant {
  concept: string;
  prompt: string;
  image: string;
}
export interface VariantResult {
  success: boolean;
  group_id: string;
  variant_a: Variant;
  variant_b: Variant;
}

export interface TrendResult {
  success: boolean;
  image: string;
  enriched_prompt: string;
  trends_injected: string[];
  trend_source?: string;
}

export interface BatchResult {
  success: boolean;
  zip_url: string;
  total: number;
  results: { subject: string; filename: string | null; error?: string }[];
}

export interface Conversation {
  brief: DesignBrief;
  revision: number;
  messages: { revision: number; user_message: string; reply: string; job_id?: string | null; output?: { generated_image_urls: string[]; mock?: boolean; generation_prompt?: string } | null }[];
}
export const getConversation = async (id: string, signal?: AbortSignal) =>
  (await api.get<Conversation>(`/conversations/${encodeURIComponent(id)}`, { signal })).data;
export const submitChat = async (body: ChatRequest & { project_id?: string; brand_kit_id?: string; aspect_ratio?: string; target_platform?: string }, key: string, signal?: AbortSignal) =>
  (await api.post<ChatResponse>('/chat', body, { signal, headers: { 'Idempotency-Key': key } })).data;

export interface GalleryAsset { id: string; mime_type: string; size_bytes: number; created_at: string; title: string; width?: number; height?: number; archived_at?: string }
export const assetPage = async (params: { search?: string; after?: string; kind?: string; sort?: string; archived?: boolean; limit?: number }, signal?: AbortSignal) =>
  (await api.get<PageResult<GalleryAsset>>('/asset-library', { params: { ...params, after: params.after || undefined }, signal })).data;
export const archiveAsset = async (id: string, archived: boolean) => { await api.patch(`/asset-library/${id}`, { archived }); };
export const versionImageUrl = (project: string, id: string) => `${API_BASE_URL}/projects/${encodeURIComponent(project)}/versions/${encodeURIComponent(id)}/image`;
export interface Workspace { id: string; name: string; role: string }
export const listWorkspaces = async (signal?: AbortSignal) => (await api.get<Workspace[]>('/workspaces', { signal })).data;
export const newWorkspace = async (name: string) => (await api.post<Workspace>('/workspaces', { name })).data;
export const addWorkspaceMember = async (id: string, email: string, role: string) => { await api.put(`/workspaces/${id}/members`, { email, role }); };
export const updateAccount = async (display_name: string) => (await api.patch<Account>('/users/me', { display_name })).data;
export interface BrandKit {
  id: string; name: string; workspace_id?: string | null; palette: string[];
  typography: string; guidelines: string; audience: string;
  preferred_styles?: string[]; prohibited_elements?: string[]; logo_asset_id?: string | null;
}
export interface ReviewActivity {
  id: string; title: string; project_id?: string; reviewer_name: string; version_number: number; created_at: string;
}
export interface Annotation { id: string; x: number; y: number; comment: string; display_name: string }
interface VersionCollaboration {
  annotations: Annotation[];
  approvals: { decision: 'approved' | 'changes_requested'; display_name: string }[];
}
export const listAssets = async () => (await api.get<GalleryAsset[]>('/assets')).data;
export const listBrandKits = async (signal?: AbortSignal) => (await api.get<BrandKit[]>('/brand-kits', { signal })).data;
export const createBrandKit = async (kit: Omit<BrandKit, 'id'>) => (await api.post<BrandKit>('/brand-kits', kit)).data;
export const updateBrandKit = async (id: string, kit: Omit<BrandKit, 'id'>) => (await api.put<BrandKit>(`/brand-kits/${id}`, kit)).data;
export const recentReviewActivity = async (signal?: AbortSignal) => (await api.get<ReviewActivity[]>('/reviews-activity', { signal })).data;
export const saveVariantPreference = async (id: string, preference: 'variant_a' | 'variant_b', comment: string) => {
  await api.put(`/variant-groups/${id}/preference`, { preference, comment });
};
export const reviewImageAsset = (asset_id: string) =>
  postOperation<DesignReviewResponse>('/design/review-asset', { asset_id });
export const regenerateVersion = (project: string, version: string) =>
  postOperation<{ asset_id: string }>(`/projects/${project}/versions/${version}/regenerate`, {});
export const saveAssetVersion = async (project: string, asset_id: string, label: string, change_notes: string) =>
  (await api.post<ProjectVersion>(`/projects/${project}/versions/from-asset`, { asset_id, label, change_notes })).data;
export const restoreVersion = async (project: string, version: string) => {
  await api.post(`/projects/${project}/versions/${version}/restore`);
};
export const getVersionCollaboration = async (project: string, version: string, signal?: AbortSignal) =>
  (await api.get<VersionCollaboration>(`/projects/${project}/versions/${version}/collaboration`, { signal })).data;
export const annotateVersion = async (project: string, version: string, annotation: Pick<Annotation, 'x' | 'y' | 'comment'>) => {
  await api.post(`/projects/${project}/versions/${version}/annotations`, annotation);
};
export const decideApproval = async (project: string, version: string, decision: 'approved' | 'changes_requested') => {
  await api.put(`/projects/${project}/versions/${version}/approval`, { decision });
};

export interface EditorLayer {
  id: string; type: 'image' | 'text' | 'shape'; x: number; y: number; width: number; height: number;
  color: string; text: string; font_size: number; font: 'sans-serif' | 'serif' | 'monospace';
  fit: 'cover' | 'contain'; asset_id: string | null;
  rotation?: number; opacity?: number; hidden?: boolean; locked?: boolean;
}
export interface EditorDocument { width: number; height: number; layers: EditorLayer[] }
export const loadEditor = async (project: string, signal?: AbortSignal) =>
  (await api.get<{ document: EditorDocument; revision: number }>(`/projects/${project}/editor`, { signal })).data;
export const saveEditor = async (project: string, document: EditorDocument, expected_revision: number) =>
  (await api.put<{ revision: number }>(`/projects/${project}/editor`, { document, expected_revision })).data;
export const uploadAsset = async (file: File): Promise<string> => {
  const form = new FormData();
  form.append('file', file);
  return (await api.post<{ asset_id: string }>('/assets', form)).data.asset_id;
};

export interface ConversationSummary { id: string; project_id: string | null; title: string | null; updated_at: string }
export const listConversations = async (signal?: AbortSignal) => (await api.get<ConversationSummary[]>('/conversations', { signal })).data;

export const reviewImageUrl = (token: string) => `${API_BASE_URL}/reviews/${encodeURIComponent(token)}/image`;
