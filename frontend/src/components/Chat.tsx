'use client';

import { useState, useRef, useEffect } from 'react';
import axios from 'axios';
import { Send, Sparkles, LayoutDashboard, Upload } from 'lucide-react';
import {
  createReviewLink,
  createDesignProject,
  decideRevisionItem,
  deleteDesignProject,
  DesignBrief,
  DesignCategory,
  DesignProject,
  DesignReview,
  getDesignProject,
  getProjectVersionImage,
  ProjectAccess,
  RevisionItem,
  reviewProjectVersion,
  revokeReviewLink,
  sendChatMessage,
  syncRevisionItems,
  updateDesignProject,
  uploadProjectVersion,
} from '@/lib/api';
import ActionPanel from './ActionPanel';
import AgentsPanel from './AgentsPanel';

interface Message {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  imageUrl?: string;
  imageUrls?: string[];
  selectedImageIndex?: number;
  designReview?: DesignReview;
  designId?: string;
}

export default function Chat() {
  const [messages, setMessages] = useState<Message[]>([
    {
      id: 'welcome',
      role: 'assistant',
      text: 'Hi! I am CoD AI, your conversational design assistant. What would you like to design today?',
    }
  ]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [sessionId] = useState(() => crypto.randomUUID());
  const [brief, setBrief] = useState<DesignBrief | null>(null);
  const [agentsPanelOpen, setAgentsPanelOpen] = useState(false);
  const [selectedDesignFile, setSelectedDesignFile] = useState<File | null>(null);
  const [reviewCategory, setReviewCategory] = useState<DesignCategory>('general');
  const [reviewError, setReviewError] = useState('');
  const [projectAccess, setProjectAccess] = useState<ProjectAccess[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState('');
  const [activeProject, setActiveProject] = useState<DesignProject | null>(null);
  const [projectTitle, setProjectTitle] = useState('');
  const [projectTitleDraft, setProjectTitleDraft] = useState('');
  const [projectRequirements, setProjectRequirements] = useState('');
  const [projectConstraints, setProjectConstraints] = useState('');
  const [projectUse, setProjectUse] = useState('');
  const [projectAudience, setProjectAudience] = useState('');
  const [projectStyle, setProjectStyle] = useState('');
  const [projectAssumptions, setProjectAssumptions] = useState('');
  const [projectUnknowns, setProjectUnknowns] = useState('');
  const [newProjectCategory, setNewProjectCategory] = useState<DesignCategory>('general');
  const [projectError, setProjectError] = useState('');
  const [isProjectBusy, setIsProjectBusy] = useState(false);
  const [versionLabel, setVersionLabel] = useState('');
  const [versionNotes, setVersionNotes] = useState('');
  const [versionImageUrls, setVersionImageUrls] = useState<Record<string, string>>({});
  const [compareVersionId, setCompareVersionId] = useState('');
  const [revisionItems, setRevisionItems] = useState<RevisionItem[]>([]);
  const [revisionDrafts, setRevisionDrafts] = useState<Record<string, string>>({});
  const [reviewLinkUrls, setReviewLinkUrls] = useState<Record<string, string>>({});
  const [shareBusyVersionId, setShareBusyVersionId] = useState('');
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const designUploadInputRef = useRef<HTMLInputElement>(null);
  const currentProject = activeProject?.id === selectedProjectId ? activeProject : null;

  useEffect(() => {
    void Promise.resolve().then(() => {
      try {
        const stored = localStorage.getItem('codai-project-access-v1');
        if (!stored) return;
        const parsed: unknown = JSON.parse(stored);
        if (!Array.isArray(parsed) || !parsed.every((item) =>
          item && typeof item.id === 'string' &&
          typeof item.title === 'string' &&
          typeof item.access_token === 'string'
        )) {
          throw new Error('Saved project access data has an invalid format.');
        }
        const projects = parsed as ProjectAccess[];
        setProjectAccess(projects);
        if (projects.length) setSelectedProjectId(projects[0].id);
      } catch (error) {
        console.error('Unable to read saved project access:', error);
        setProjectError('Saved projects could not be loaded from this browser.');
      }
    });
  }, []);

  useEffect(() => {
    if (!selectedProjectId) return;
    const access = projectAccess.find((project) => project.id === selectedProjectId);
    if (!access) return;

    let cancelled = false;
    getDesignProject(access.id, access.access_token).then((project) => {
      if (cancelled) return;
      setActiveProject(project);
      setProjectTitleDraft(project.title);
      setReviewCategory(project.category);
      setProjectRequirements(project.brief.requirements.join('\n'));
      setProjectConstraints(project.brief.constraints.join('\n'));
      setProjectUse(project.brief.intended_use);
      setProjectAudience(project.brief.audience);
      setProjectStyle(project.brief.style_direction);
      setProjectAssumptions(project.brief.assumptions.join('\n'));
      setProjectUnknowns(project.brief.unknowns.join('\n'));
      setCompareVersionId(project.versions[1]?.id || '');
    }).catch((error: unknown) => {
      if (cancelled) return;
      const message = axios.isAxiosError<{ detail?: string }>(error)
        ? error.response?.data?.detail || error.message
        : error instanceof Error ? error.message : 'Project could not be loaded.';
      setProjectError(message);
      setActiveProject(null);
    });
    return () => { cancelled = true; };
  }, [selectedProjectId, projectAccess]);

  useEffect(() => {
    if (!activeProject) return;
    let cancelled = false;
    const createdUrls: string[] = [];
    const loadVersionImages = async () => {
      try {
        const entries = await Promise.all(activeProject.versions.map(async (version) => {
          const access = projectAccess.find((project) => project.id === activeProject.id);
          if (!access) throw new Error('Project access token is unavailable.');
          const blob = await getProjectVersionImage(activeProject.id, version.id, access.access_token);
          const url = URL.createObjectURL(blob);
          createdUrls.push(url);
          return [version.id, url] as const;
        }));
        if (!cancelled) {
          setVersionImageUrls(Object.fromEntries(entries));
        }
      } catch (error) {
        if (!cancelled) {
          const message = error instanceof Error ? error.message : 'Project versions could not be loaded.';
          setProjectError(message);
        }
      }
    };
    void loadVersionImages();
    return () => {
      cancelled = true;
      createdUrls.forEach((url) => URL.revokeObjectURL(url));
    };
  }, [activeProject, projectAccess]);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const sendMessage = async (text: string) => {
    if (!text.trim() || isLoading) return;

    const userMessage: Message = {
      id: crypto.randomUUID(),
      role: 'user',
      text: text.trim(),
    };

    setMessages((prev) => [...prev, userMessage]);
    setIsLoading(true);

    try {
      const response = await sendChatMessage(sessionId, userMessage.text);
      
      const assistantMessage: Message = {
        id: crypto.randomUUID(),
        role: 'assistant',
        text: response.reply,
        imageUrl: response.generated_image_url,
        imageUrls: response.generated_image_urls,
        selectedImageIndex: 0,
      };

      setMessages((prev) => [...prev, assistantMessage]);
      setBrief(response.brief);
    } catch (error) {
      console.error('Failed to send message:', error);
      setMessages((prev) => [
        ...prev,
        {
          id: crypto.randomUUID(),
          role: 'assistant',
          text: 'Sorry, I encountered an error. Is the FastAPI backend running?',
        },
      ]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleSend = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!input.trim()) return;
    const currentInput = input;
    setInput('');
    await sendMessage(currentInput);
  };

  const handleReviewUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedDesignFile || isLoading) return;

    setIsLoading(true);
    setReviewError('');
    const access = projectAccess.find((project) => project.id === selectedProjectId);
    if (!activeProject || activeProject.id !== selectedProjectId || !access) {
      setReviewError('Create or select a project before uploading a version.');
      setIsLoading(false);
      return;
    }
    try {
      const version = await uploadProjectVersion(
        activeProject.id,
        access.access_token,
        selectedDesignFile,
        versionLabel.trim() || selectedDesignFile.name,
        versionNotes
      );
      const imageUrl = URL.createObjectURL(selectedDesignFile);
      let review: DesignReview | undefined;
      let reviewFailure = '';
      try {
        review = await reviewProjectVersion(activeProject.id, version.id, access.access_token);
      } catch (error) {
        reviewFailure = axios.isAxiosError<{ detail?: string }>(error)
          ? error.response?.data?.detail || error.message
          : error instanceof Error ? error.message : 'AI review could not be completed.';
      }
      setMessages((prev) => [
        ...prev,
        {
          id: crypto.randomUUID(),
          role: 'assistant',
          text: review
            ? `Uploaded and reviewed version ${version.version_number}: ${version.label}`
            : `Saved version ${version.version_number}: ${version.label}. AI review failed: ${reviewFailure}`,
          imageUrl,
          designReview: review,
          designId: version.id,
        },
      ]);
      setSelectedDesignFile(null);
      if (designUploadInputRef.current) designUploadInputRef.current.value = '';
      setVersionLabel('');
      setVersionNotes('');
      setReviewError('');
      setCompareVersionId(activeProject.versions[0]?.id || '');
      const refreshedProject = await getDesignProject(activeProject.id, access.access_token);
      setActiveProject(refreshedProject);
    } catch (error) {
      const message = axios.isAxiosError<{ detail?: string }>(error)
        ? error.response?.data?.detail || error.message
        : error instanceof Error ? error.message : 'Design review failed.';
      setReviewError(message);
    } finally {
      setIsLoading(false);
    }
  };

  const splitBriefItems = (value: string) => value.split(/\n|,/).map((item) => item.trim()).filter(Boolean);

  const handleCreateProject = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!projectTitle.trim() || isProjectBusy) return;
    setIsProjectBusy(true);
    setProjectError('');
    try {
      const created = await createDesignProject(projectTitle.trim(), newProjectCategory);
      if (!created.access_token) throw new Error('Project was created without an access token.');
      const access: ProjectAccess = {
        id: created.id,
        title: created.title,
        access_token: created.access_token,
      };
      const updated = [...projectAccess, access];
      setProjectAccess(updated);
      localStorage.setItem('codai-project-access-v1', JSON.stringify(updated));
      setSelectedProjectId(created.id);
      setProjectTitle('');
    } catch (error) {
      const message = axios.isAxiosError<{ detail?: string }>(error)
        ? error.response?.data?.detail || error.message
        : error instanceof Error ? error.message : 'Project could not be created.';
      setProjectError(message);
    } finally {
      setIsProjectBusy(false);
    }
  };

  const handleSaveProjectBrief = async (event: React.FormEvent) => {
    event.preventDefault();
    const access = projectAccess.find((project) => project.id === activeProject?.id);
    if (!activeProject || activeProject.id !== selectedProjectId || !access || isProjectBusy) return;
    setIsProjectBusy(true);
    setProjectError('');
    try {
      await updateDesignProject({
        id: activeProject.id,
        title: projectTitleDraft.trim(),
        category: reviewCategory,
        brief: {
          ...activeProject.brief,
          intended_use: projectUse,
          audience: projectAudience,
          requirements: splitBriefItems(projectRequirements),
          constraints: splitBriefItems(projectConstraints),
          assumptions: splitBriefItems(projectAssumptions),
          unknowns: splitBriefItems(projectUnknowns),
          style_direction: projectStyle,
        },
      }, access.access_token);
      const refreshed = await getDesignProject(activeProject.id, access.access_token);
      setActiveProject(refreshed);
      const updatedAccess = projectAccess.map((project) =>
        project.id === refreshed.id ? { ...project, title: refreshed.title } : project
      );
      setProjectAccess(updatedAccess);
      localStorage.setItem('codai-project-access-v1', JSON.stringify(updatedAccess));
    } catch (error) {
      const message = axios.isAxiosError<{ detail?: string }>(error)
        ? error.response?.data?.detail || error.message
        : error instanceof Error ? error.message : 'Project brief could not be saved.';
      setProjectError(message);
    } finally {
      setIsProjectBusy(false);
    }
  };

  const handleDeleteProject = async () => {
    const access = projectAccess.find((project) => project.id === activeProject?.id);
    if (!activeProject || activeProject.id !== selectedProjectId || !access || isProjectBusy || !window.confirm('Delete this project, its versions, and stored image files? This cannot be undone.')) return;
    setIsProjectBusy(true);
    setProjectError('');
    try {
      await deleteDesignProject(activeProject.id, access.access_token);
      const remaining = projectAccess.filter((project) => project.id !== activeProject.id);
      setProjectAccess(remaining);
      localStorage.setItem('codai-project-access-v1', JSON.stringify(remaining));
      setSelectedProjectId(remaining[0]?.id || '');
      setActiveProject(null);
      setMessages((previous) => previous.filter((message) => message.designId === undefined));
    } catch (error) {
      const message = axios.isAxiosError<{ detail?: string }>(error)
        ? error.response?.data?.detail || error.message
        : error instanceof Error ? error.message : 'Project could not be deleted.';
      setProjectError(message);
    } finally {
      setIsProjectBusy(false);
    }
  };

  const handleCreateShareLink = async (versionId: string) => {
    const access = projectAccess.find((project) => project.id === currentProject?.id);
    if (!currentProject || !access || shareBusyVersionId) return;
    setShareBusyVersionId(versionId);
    setProjectError('');
    try {
      const link = await createReviewLink(currentProject.id, versionId, access.access_token);
      const url = `${window.location.origin}${link.url_path}`;
      setReviewLinkUrls((previous) => ({ ...previous, [versionId]: url }));
      try {
        await navigator.clipboard.writeText(url);
      } catch {
        setProjectError('The review link was created, but your browser could not copy it. Copy the displayed link instead.');
      }
      setActiveProject(await getDesignProject(currentProject.id, access.access_token));
    } catch (error) {
      const message = axios.isAxiosError<{ detail?: string }>(error)
        ? error.response?.data?.detail || error.message
        : error instanceof Error ? error.message : 'Review link could not be created.';
      setProjectError(message);
    } finally {
      setShareBusyVersionId('');
    }
  };

  const copyReviewLink = async (url: string) => {
    try {
      await navigator.clipboard.writeText(url);
    } catch {
      setProjectError('Your browser could not copy the link. Select and copy the displayed URL instead.');
    }
  };

  const handleRevokeShareLink = async (versionId: string, linkId: string) => {
    const access = projectAccess.find((project) => project.id === currentProject?.id);
    if (!currentProject || !access || shareBusyVersionId) return;
    setShareBusyVersionId(versionId);
    setProjectError('');
    try {
      await revokeReviewLink(currentProject.id, linkId, access.access_token);
      setReviewLinkUrls((previous) => {
        const updated = { ...previous };
        delete updated[versionId];
        return updated;
      });
      setActiveProject(await getDesignProject(currentProject.id, access.access_token));
    } catch (error) {
      const message = axios.isAxiosError<{ detail?: string }>(error)
        ? error.response?.data?.detail || error.message
        : error instanceof Error ? error.message : 'Review link could not be revoked.';
      setProjectError(message);
    } finally {
      setShareBusyVersionId('');
    }
  };

  const handleBuildRevisionList = async () => {
    const access = projectAccess.find((project) => project.id === currentProject?.id);
    if (!currentProject || !access || isProjectBusy) return;
    setIsProjectBusy(true);
    setProjectError('');
    try {
      const items = await syncRevisionItems(currentProject.id, access.access_token);
      setRevisionItems(items);
      setRevisionDrafts(Object.fromEntries(items.map((item) => [
        item.id,
        item.final_instruction || item.instruction,
      ])));
    } catch (error) {
      const message = axios.isAxiosError<{ detail?: string }>(error)
        ? error.response?.data?.detail || error.message
        : error instanceof Error ? error.message : 'Revision list could not be loaded.';
      setProjectError(message);
    } finally {
      setIsProjectBusy(false);
    }
  };

  const handleRevisionDecision = async (
    item: RevisionItem,
    decision: 'accepted' | 'dismissed'
  ) => {
    const access = projectAccess.find((project) => project.id === currentProject?.id);
    if (!currentProject || !access || isProjectBusy) return;
    setIsProjectBusy(true);
    setProjectError('');
    try {
      const saved = await decideRevisionItem(
        currentProject.id,
        item.id,
        access.access_token,
        decision,
        revisionDrafts[item.id] || item.instruction
      );
      setRevisionItems((previous) => previous.map((existing) => existing.id === saved.id ? saved : existing));
    } catch (error) {
      const message = axios.isAxiosError<{ detail?: string }>(error)
        ? error.response?.data?.detail || error.message
        : error instanceof Error ? error.message : 'Revision decision could not be saved.';
      setProjectError(message);
    } finally {
      setIsProjectBusy(false);
    }
  };

  const acceptedInstructions = revisionItems
    .filter((item) => item.decision === 'accepted' && item.final_instruction)
    .map((item) => item.final_instruction);

  const addApprovedInstructionsToNotes = () => {
    if (acceptedInstructions.length) {
      setVersionNotes((previous) => [previous.trim(), ...acceptedInstructions].filter(Boolean).join('\n'));
    }
  };

  const projectBriefDirty = currentProject !== null && (
    projectTitleDraft.trim() !== currentProject.title ||
    reviewCategory !== currentProject.category ||
    projectUse !== currentProject.brief.intended_use ||
    projectAudience !== currentProject.brief.audience ||
    splitBriefItems(projectRequirements).join('\n') !== currentProject.brief.requirements.join('\n') ||
    splitBriefItems(projectConstraints).join('\n') !== currentProject.brief.constraints.join('\n') ||
    splitBriefItems(projectAssumptions).join('\n') !== currentProject.brief.assumptions.join('\n') ||
    splitBriefItems(projectUnknowns).join('\n') !== currentProject.brief.unknowns.join('\n') ||
    projectStyle !== currentProject.brief.style_direction
  );

  return (
    <div className="flex h-screen bg-gray-50 text-gray-900 overflow-hidden">
      {/* Left Sidebar (Brief Transparency) */}
      <div className="w-80 bg-white border-r border-gray-200 flex flex-col p-6 overflow-y-auto">
        <div className="flex items-center justify-between mb-8">
          <div className="flex items-center gap-2">
            <Sparkles className="text-indigo-600" />
            <h1 className="text-xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-indigo-600 to-purple-600">CoD AI</h1>
          </div>
          <button
            onClick={() => setAgentsPanelOpen(v => !v)}
            title="Agent Studio"
            className={`p-2 rounded-lg transition-colors ${
              agentsPanelOpen ? 'bg-indigo-600 text-white' : 'bg-gray-100 text-gray-500 hover:bg-gray-200'
            }`}
          >
            <LayoutDashboard className="w-4 h-4" />
          </button>
        </div>
        
        <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-4">Design Brief</h2>
        <section className="mb-6 space-y-3 border-b border-gray-100 pb-5">
          <label className="block text-xs font-semibold text-gray-500">
            PROJECT
            <select
              value={selectedProjectId}
              onChange={(event) => {
                setProjectError('');
                setSelectedProjectId(event.target.value);
              }}
              className="mt-1 w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm font-normal text-gray-900"
            >
              <option value="">Select a project</option>
              {projectAccess.map((project) => <option key={project.id} value={project.id}>{project.title}</option>)}
            </select>
          </label>
          {!currentProject && (
            <form onSubmit={handleCreateProject} className="space-y-2">
              <input
                value={projectTitle}
                onChange={(event) => setProjectTitle(event.target.value)}
                maxLength={120}
                placeholder="New project name"
                className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm"
              />
              <select
                value={newProjectCategory}
                onChange={(event) => setNewProjectCategory(event.target.value as DesignCategory)}
                aria-label="New project design category"
                className="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm"
              >
                <option value="general">General 2D design</option>
                <option value="house_layout">House layout</option>
                <option value="branding">Branding</option>
                <option value="graphic_design">Graphic design</option>
              </select>
              <button type="submit" disabled={!projectTitle.trim() || isProjectBusy} className="w-full rounded-lg bg-indigo-600 px-3 py-2 text-sm font-semibold text-white disabled:opacity-50">
                {isProjectBusy ? 'Creating…' : 'Create project'}
              </button>
            </form>
          )}
          {currentProject && (
            <>
              <form onSubmit={handleSaveProjectBrief} className="space-y-2">
                <input
                  value={projectTitleDraft}
                  onChange={(event) => setProjectTitleDraft(event.target.value)}
                  maxLength={120}
                  aria-label="Project title"
                  className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm font-semibold"
                />
                <select
                  value={reviewCategory}
                  onChange={(event) => setReviewCategory(event.target.value as DesignCategory)}
                  aria-label="Project design category"
                  className="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="general">General 2D design</option>
                  <option value="house_layout">House layout</option>
                  <option value="branding">Branding</option>
                  <option value="graphic_design">Graphic design</option>
                </select>
                <input value={projectUse} onChange={(event) => setProjectUse(event.target.value)} placeholder="Intended use" className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm" />
                <input value={projectAudience} onChange={(event) => setProjectAudience(event.target.value)} placeholder="Audience" className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm" />
                <textarea value={projectRequirements} onChange={(event) => setProjectRequirements(event.target.value)} rows={2} placeholder="Requirements (one per line)" className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm" />
                <textarea value={projectConstraints} onChange={(event) => setProjectConstraints(event.target.value)} rows={2} placeholder="Constraints (one per line)" className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm" />
                <textarea value={projectAssumptions} onChange={(event) => setProjectAssumptions(event.target.value)} rows={2} placeholder="Assumptions (one per line)" className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm" />
                <textarea value={projectUnknowns} onChange={(event) => setProjectUnknowns(event.target.value)} rows={2} placeholder="Unknowns (one per line)" className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm" />
                <input value={projectStyle} onChange={(event) => setProjectStyle(event.target.value)} placeholder="Style direction" className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm" />
                <button type="submit" disabled={isProjectBusy || !projectTitleDraft.trim()} className="w-full rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-2 text-sm font-semibold text-indigo-700 disabled:opacity-50">
                  Save project brief
                </button>
              </form>
              <button type="button" onClick={() => void handleDeleteProject()} disabled={isProjectBusy} className="w-full rounded-lg border border-red-200 px-3 py-2 text-sm text-red-700 disabled:opacity-50">
                Delete project and uploads
              </button>
              <div className="space-y-2 pt-2">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500">Version history</h3>
                {currentProject.versions.length === 0 && <p className="text-xs text-gray-400">No versions yet.</p>}
                {currentProject.versions.map((version) => (
                  <div key={version.id} className="rounded-lg border border-gray-200 p-2 text-xs">
                    {versionImageUrls[version.id] && (
                      <img src={versionImageUrls[version.id]} alt={`Project version ${version.version_number}`} className="mb-2 max-h-24 w-full rounded object-contain bg-gray-50" />
                    )}
                    <p className="font-semibold">v{version.version_number}: {version.label}{version.version_number === currentProject.current_version ? ' · Current' : ''}</p>
                    {version.change_notes && <p className="mt-1 text-gray-600">{version.change_notes}</p>}
                    <p className="mt-1 text-gray-500">{new Date(version.created_at).toLocaleString()}</p>
                    <div className="mt-2 border-t border-gray-100 pt-2">
                      {version.active_review_link ? (
                        <div className="space-y-1">
                          <p className="font-medium text-green-700">Private review link active</p>
                          {reviewLinkUrls[version.id] && <button type="button" onClick={() => void copyReviewLink(reviewLinkUrls[version.id])} className="w-full rounded border border-gray-300 px-2 py-1 text-left text-[10px] text-indigo-700">Copy link</button>}
                          {!reviewLinkUrls[version.id] && <button type="button" disabled={shareBusyVersionId === version.id} onClick={() => void handleCreateShareLink(version.id)} className="w-full rounded border border-indigo-200 px-2 py-1 text-indigo-700 disabled:opacity-50">Create replacement link</button>}
                          <button type="button" disabled={shareBusyVersionId === version.id} onClick={() => void handleRevokeShareLink(version.id, version.active_review_link!.id)} className="w-full rounded border border-red-200 px-2 py-1 text-red-700 disabled:opacity-50">Revoke link</button>
                        </div>
                      ) : (
                        <button type="button" disabled={shareBusyVersionId === version.id} onClick={() => void handleCreateShareLink(version.id)} className="w-full rounded border border-indigo-200 px-2 py-1 font-medium text-indigo-700 disabled:opacity-50">
                          {shareBusyVersionId === version.id ? 'Creating link…' : 'Create private review link'}
                        </button>
                      )}
                      {reviewLinkUrls[version.id] && <p className="mt-1 break-all text-[10px] text-gray-600">{reviewLinkUrls[version.id]}</p>}
                    </div>
                    {version.feedback.length > 0 && (
                      <div className="mt-2 border-t border-gray-100 pt-2">
                        <p className="font-semibold">Reviewer feedback ({version.feedback.length})</p>
                        {version.feedback.map((feedback) => (
                          <div key={feedback.id} className="mt-2 rounded bg-gray-50 p-2">
                            <p>{feedback.reviewer_name || 'Reviewer'} · clarity {feedback.clarity}/5 · usability {feedback.usability}/5 · fit {feedback.requirement_fit}/5 · appeal {feedback.visual_appeal}/5</p>
                            {feedback.comment && <p className="mt-1 whitespace-pre-wrap text-gray-700">{feedback.comment}</p>}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
              <div className="space-y-2 border-t border-gray-100 pt-3">
                <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500">Feedback to revision</h3>
                <button type="button" onClick={() => void handleBuildRevisionList()} disabled={isProjectBusy || currentProject.versions.length === 0} className="w-full rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-2 text-sm font-semibold text-indigo-700 disabled:opacity-50">
                  Build / refresh change list
                </button>
                {revisionItems.map((item) => (
                  <div key={item.id} className="space-y-2 rounded-lg border border-gray-200 p-3 text-xs">
                    <p className="font-semibold capitalize">{item.source_type.replace('_', ' ')} · {item.decision}</p>
                    <p>{item.reason}</p>
                    <textarea
                      value={revisionDrafts[item.id] ?? item.instruction}
                      onChange={(event) => setRevisionDrafts((previous) => ({ ...previous, [item.id]: event.target.value }))}
                      maxLength={2000}
                      rows={3}
                      aria-label="Edit proposed revision instruction"
                      className="w-full rounded border border-gray-300 px-2 py-1"
                    />
                    <div className="flex gap-2">
                      <button type="button" disabled={isProjectBusy || (item.decision === 'accepted' && (revisionDrafts[item.id] || item.instruction) === item.final_instruction)} onClick={() => void handleRevisionDecision(item, 'accepted')} className="flex-1 rounded bg-green-100 px-2 py-1 font-semibold text-green-800 disabled:opacity-50">{item.decision === 'accepted' ? 'Save edit' : 'Accept instruction'}</button>
                      <button type="button" disabled={isProjectBusy || item.decision === 'dismissed'} onClick={() => void handleRevisionDecision(item, 'dismissed')} className="flex-1 rounded bg-gray-100 px-2 py-1 font-semibold text-gray-700 disabled:opacity-50">Dismiss</button>
                    </div>
                  </div>
                ))}
                {acceptedInstructions.length > 0 && (
                  <button type="button" onClick={addApprovedInstructionsToNotes} className="w-full rounded-lg bg-indigo-600 px-3 py-2 text-sm font-semibold text-white">
                    Add accepted changes to next version notes
                  </button>
                )}
              </div>
              {currentProject.versions.length > 1 && (
                <div className="space-y-2 pt-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-gray-500">Compare with current</h3>
                  <select value={compareVersionId} onChange={(event) => setCompareVersionId(event.target.value)} className="w-full rounded-lg border border-gray-300 bg-white px-2 py-2 text-xs">
                    {currentProject.versions.filter((version) => version.version_number !== currentProject.current_version).map((version) => (
                      <option key={version.id} value={version.id}>v{version.version_number}: {version.label}</option>
                    ))}
                  </select>
                  {compareVersionId && (
                    <div className="grid grid-cols-2 gap-2">
                      {[currentProject.versions.find((version) => version.id === compareVersionId), currentProject.versions.find((version) => version.version_number === currentProject.current_version)].map((version, index) => version && (
                        <div key={version.id}>
                          <p className="truncate text-[10px] font-semibold">{index === 0 ? 'Previous' : 'Current'} · v{version.version_number}</p>
                          {versionImageUrls[version.id] && <img src={versionImageUrls[version.id]} alt={`${index === 0 ? 'Previous' : 'Current'} project version`} className="mt-1 h-20 w-full rounded object-contain bg-gray-50" />}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </>
          )}
          {projectError && <p role="alert" className="text-xs text-red-700">{projectError}</p>}
          {!currentProject && <p className="text-xs text-gray-500">Projects and upload history are saved on this device. Keep your project access token private.</p>}
        </section>
        {brief ? (
          <div className="space-y-4">
            {Object.entries(brief).map(([key, value]) => {
              if (value === null || value === undefined) return null;
              return (
                <div key={key} className="bg-gray-50 rounded-lg p-3 border border-gray-100">
                  <span className="text-xs text-gray-500 capitalize block mb-1">{key.replace('_', ' ')}</span>
                  <span className="font-medium text-sm text-gray-800">{value}</span>
                </div>
              );
            })}
          </div>
        ) : (
          <p className="text-sm text-gray-400 italic">No brief established yet. Start chatting!</p>
        )}
      </div>

      {/* Main Chat Area */}
      <div className="flex-1 flex flex-col">
        {/* Chat History */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {messages.map((msg) => (
            <div key={msg.id} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              <div className={`max-w-2xl rounded-2xl px-6 py-4 ${
                msg.role === 'user' 
                  ? 'bg-indigo-600 text-white shadow-md' 
                  : 'bg-white border border-gray-200 shadow-sm'
              }`}>
                <p className="whitespace-pre-wrap">{msg.text}</p>

                {msg.designReview && (
                  <div className="mt-4 space-y-4 text-sm text-gray-800">
                    {msg.designId && <p className="text-xs text-gray-500">Saved design ID: {msg.designId}</p>}
                    {msg.imageUrl && (
                      <img src={msg.imageUrl} alt="Uploaded design under review" className="max-h-96 w-full rounded-lg border border-gray-200 object-contain bg-gray-50" />
                    )}
                    <section className="rounded-lg border border-indigo-100 bg-indigo-50 p-4">
                      <h3 className="font-semibold text-indigo-900">Summary</h3>
                      <p className="mt-1">{msg.designReview.summary}</p>
                      <h4 className="mt-3 font-semibold text-indigo-900">Current state</h4>
                      <p className="mt-1">{msg.designReview.current_state}</p>
                    </section>
                    <section>
                      <h3 className="font-semibold">Visible observations</h3>
                      <ul className="mt-1 list-disc space-y-1 pl-5">
                        {msg.designReview.visual_observations.map((item, index) => <li key={index}>{item}</li>)}
                      </ul>
                    </section>
                    <section>
                      <h3 className="font-semibold">Requirements check</h3>
                      {msg.designReview.requirement_checks.length ? (
                        <ul className="mt-1 space-y-2">
                          {msg.designReview.requirement_checks.map((item, index) => (
                            <li key={index} className="rounded-md border border-gray-200 p-2">
                              <span className="font-medium">{item.requirement} — {item.status}</span>
                              <p>{item.notes}</p>
                            </li>
                          ))}
                        </ul>
                      ) : <p className="mt-1 text-gray-600">No stated requirements were available to check.</p>}
                    </section>
                    <section>
                      <h3 className="font-semibold">Suggested improvements</h3>
                      <ul className="mt-1 space-y-2">
                        {msg.designReview.feedback.map((item, index) => (
                          <li key={index} className="rounded-md border border-gray-200 p-2">
                            <span className="font-medium capitalize">{item.priority} priority: {item.suggestion}</span>
                            <p>{item.reason}</p>
                          </li>
                        ))}
                      </ul>
                    </section>
                    <section className="grid gap-3 sm:grid-cols-2">
                      <div>
                        <h3 className="font-semibold">Views identified</h3>
                        <p>{msg.designReview.supplied_views.length ? msg.designReview.supplied_views.join(', ') : 'No view could be identified with confidence.'}</p>
                      </div>
                      <div>
                        <h3 className="font-semibold">Constraints noted</h3>
                        <p>{msg.designReview.constraints_provided.length ? msg.designReview.constraints_provided.join('; ') : 'No constraints were supplied.'}</p>
                      </div>
                      <div>
                        <h3 className="font-semibold">Unknowns</h3>
                        <ul className="list-disc pl-5">
                          {msg.designReview.unknowns.map((item, index) => <li key={index}>{item}</li>)}
                        </ul>
                      </div>
                      <div>
                        <h3 className="font-semibold">Limitations</h3>
                        <ul className="list-disc pl-5">
                          {msg.designReview.limitations.map((item, index) => <li key={index}>{item}</li>)}
                        </ul>
                      </div>
                    </section>
                  </div>
                )}
                
                {/* Render Variations if available */}
                {msg.imageUrls && msg.imageUrls.length > 0 && (
                  <div className="mt-4 bg-gray-50 rounded-xl p-4 border border-gray-100">
                    {msg.imageUrls.length > 1 && (
                      <div className="mb-4 flex items-center justify-between">
                        <p className="text-sm font-semibold text-gray-700">Select a variation:</p>
                        <button 
                          onClick={() => sendMessage("Regenerate this with a slightly different style and composition to give me more options")}
                          disabled={isLoading}
                          className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-indigo-600 bg-indigo-50 border border-indigo-100 rounded-lg hover:bg-indigo-100 transition-colors disabled:opacity-50"
                        >
                          <Sparkles className="w-3.5 h-3.5" />
                          Regenerate Variants
                        </button>
                      </div>
                    )}
                    {msg.imageUrls.length > 1 && (
                      <div className="flex gap-3 overflow-x-auto pb-2 mb-4">
                          {msg.imageUrls.map((url, idx) => (
                            <button
                              key={idx}
                              onClick={() => {
                                const newMessages = [...messages];
                                const msgIndex = newMessages.findIndex(m => m.id === msg.id);
                                if (msgIndex !== -1) {
                                  newMessages[msgIndex].selectedImageIndex = idx;
                                  setMessages(newMessages);
                                }
                              }}
                              className={`relative rounded-lg overflow-hidden border-2 transition-all shrink-0 ${
                                msg.selectedImageIndex === idx ? 'border-indigo-600 shadow-md scale-105' : 'border-transparent hover:border-gray-300 opacity-70 hover:opacity-100'
                              }`}
                            >
                              <img 
                                src={`http://localhost:8000/outputs/${url.split(/[\\/]/).pop()}`} 
                                alt={`Variation ${idx + 1}`} 
                                className="w-24 h-24 object-cover"
                              />
                            </button>
                          ))}
                        </div>
                    )}
                    
                    <div className="border border-gray-200 rounded-xl overflow-hidden bg-white">
                      <img 
                        src={`http://localhost:8000/outputs/${msg.imageUrls[msg.selectedImageIndex || 0].split(/[\\/]/).pop()}`} 
                        alt="Selected generated design" 
                        className="w-full h-auto"
                      />
                      <div className="p-4 border-t border-gray-100">
                        <ActionPanel imagePath={msg.imageUrls[msg.selectedImageIndex || 0].split(/[\\/]/).pop() || ""} />
                      </div>
                    </div>
                  </div>
                )}
                
                {/* Fallback for old single images */}
                {msg.imageUrl && !msg.imageUrls && (
                  <div className="mt-4 border rounded-xl overflow-hidden bg-gray-50 p-4">
                    <img 
                      src={`http://localhost:8000/outputs/${msg.imageUrl.split(/[\\/]/).pop()}`} 
                      alt="Generated design" 
                      className="w-full max-w-md h-auto rounded-lg shadow-sm mb-4"
                    />
                    <ActionPanel imagePath={msg.imageUrl.split(/[\\/]/).pop() || msg.imageUrl} />
                  </div>
                )}
              </div>
            </div>
          ))}
          
          {isLoading && (
            <div className="flex justify-start">
              <div className="bg-white border border-gray-200 rounded-2xl px-6 py-4 shadow-sm flex items-center gap-2">
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" />
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce delay-100" />
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce delay-200" />
              </div>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Input Area */}
        <div className="p-6 bg-white border-t border-gray-200">
          <form onSubmit={handleReviewUpload} className="max-w-4xl mx-auto mb-4 rounded-xl border border-gray-200 bg-gray-50 p-4">
            <div className="flex flex-wrap items-center gap-3">
              <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm font-medium hover:bg-gray-100">
                <Upload className="h-4 w-4" />
                {selectedDesignFile ? selectedDesignFile.name : 'Choose a design image'}
                <input
                  type="file"
                  ref={designUploadInputRef}
                  accept="image/png,image/jpeg,image/webp"
                  className="sr-only"
                  onChange={(event) => setSelectedDesignFile(event.target.files?.[0] || null)}
                />
              </label>
              <span className="text-sm text-gray-600">
                {currentProject ? `Project: ${currentProject.title} (${currentProject.category.replace('_', ' ')})` : 'Create or select a project first'}
              </span>
              <button
                type="submit"
                disabled={!selectedDesignFile || !currentProject || projectBriefDirty || isLoading}
                className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {projectBriefDirty ? 'Save the project brief first' : 'Save version and review'}
              </button>
            </div>
            <label className="mt-3 block text-sm text-gray-600">
              Version label
              <input value={versionLabel} onChange={(event) => setVersionLabel(event.target.value)} maxLength={120} placeholder="Optional: first draft, revised layout, final logo..." className="mt-1 w-full rounded-lg border border-gray-300 bg-white p-3 text-gray-900" />
            </label>
            <label className="mt-2 block text-sm text-gray-600">
              What changed in this version?
              <textarea value={versionNotes} onChange={(event) => setVersionNotes(event.target.value)} maxLength={2000} rows={2} placeholder="Optional change notes" className="mt-1 w-full rounded-lg border border-gray-300 bg-white p-3 text-gray-900" />
            </label>
            {reviewError && <p role="alert" className="mt-2 text-sm text-red-700">{reviewError}</p>}
            <p className="mt-2 text-xs text-gray-500">PNG, JPEG, or WebP, up to 10 MB. Reviewer links grant access to that version until revoked. AI observations are not professional or regulatory approval.</p>
          </form>
          <form onSubmit={handleSend} className="max-w-4xl mx-auto flex gap-4">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="E.g., Create a poster for an AI hackathon..."
              className="flex-1 bg-gray-50 border border-gray-200 rounded-xl px-6 py-4 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent transition-all shadow-inner"
              disabled={isLoading}
            />
            <button
              type="submit"
              disabled={isLoading || !input.trim()}
              className="bg-indigo-600 text-white rounded-xl px-8 py-4 font-semibold hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 transition-all disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2 shadow-md hover:shadow-lg"
            >
              <span>Send</span>
              <Send className="w-4 h-4" />
            </button>
          </form>
        </div>
      </div>

      {/* Agent Studio slide-in panel */}
      {agentsPanelOpen && <AgentsPanel />}
    </div>
  );
}
