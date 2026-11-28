'use client';

import { useState, useRef, useEffect } from 'react';
import axios from 'axios';
import { Send, Sparkles, LayoutDashboard, Upload } from 'lucide-react';
import {
  assetUrl,
  errorMessage,
  listBrandKits,
  regenerateVersion,
  restoreVersion,
  saveAssetVersion,
  type BrandKit,
  claimProject,
  createReviewLink,
  createDesignProject,
  decideRevisionItem,
  deleteDesignProject,
  DesignBrief,
  DesignCategory,
  DesignProject,
  DesignReview,
  getConversation,
  getDesignProject,
  getProjectVersionImage,
  listProjects,
  ProjectAccess,
  RevisionItem,
  reviewProjectVersion,
  revokeReviewLink,
  sendChatMessage,
  syncRevisionItems,
  updateDesignProject,
  uploadProjectVersion,
} from '@/lib/api';
import ChatMessage, { type Message } from './ChatMessage';
import AgentsPanel from './AgentsPanel';
import VersionCollaboration from './VersionCollaboration';

const welcomeMessage: Message = {
  id: 'welcome', role: 'assistant',
  text: 'What would you like to design today?',
};

export default function Chat() {
  const [messages, setMessages] = useState<Message[]>([welcomeMessage]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  const [brief, setBrief] = useState<DesignBrief | null>(null);
  const [agentsPanelOpen, setAgentsPanelOpen] = useState(false);
  const [selectedDesignFile, setSelectedDesignFile] = useState<File | null>(null);
  const [reviewCategory, setReviewCategory] = useState<DesignCategory>('general');
  const [reviewError, setReviewError] = useState('');
  const [projectAccess, setProjectAccess] = useState<ProjectAccess[]>([]);
  const [legacyProjects, setLegacyProjects] = useState<(ProjectAccess & { access_token: string })[]>([]);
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
  const [brandKits, setBrandKits] = useState<BrandKit[]>([]);
  const [brandKitId, setBrandKitId] = useState('');
  const [collaborationVersion, setCollaborationVersion] = useState('');
  const [candidate, setCandidate] = useState<{ project: string; version: string; asset: string }>();
  const [compareVersionId, setCompareVersionId] = useState('');
  const [revisionItems, setRevisionItems] = useState<RevisionItem[]>([]);
  const [revisionDrafts, setRevisionDrafts] = useState<Record<string, string>>({});
  const [reviewLinkUrls, setReviewLinkUrls] = useState<Record<string, string>>({});
  const [shareBusyVersionId, setShareBusyVersionId] = useState('');
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const designUploadInputRef = useRef<HTMLInputElement>(null);
  const currentProject = activeProject?.id === selectedProjectId ? activeProject : null;
  const sessionId = selectedProjectId || 'studio';

  useEffect(() => {
    let cancelled = false;
    listBrandKits().then((kits) => { if (!cancelled) setBrandKits(kits); }).catch(() => {});
    listProjects().then((projects) => {
      if (cancelled) return;
      setProjectAccess(projects);
      const requested = new URLSearchParams(window.location.search).get('project');
      setSelectedProjectId(projects.find((project) => project.id === requested)?.id || projects[0]?.id || '');
      const stored = localStorage.getItem('codai-project-access-v1');
      const saved: unknown = stored ? JSON.parse(stored) : [];
      if (Array.isArray(saved)) {
        setLegacyProjects(saved.filter((item) => item && typeof item.id === 'string'
          && typeof item.title === 'string' && typeof item.access_token === 'string'));
      }
    }).catch((error: unknown) => {
      if (!cancelled) setProjectError(error instanceof Error ? error.message : 'Projects could not be loaded.');
    });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    let active = true;
    getConversation(sessionId).then((conversation) => {
      if (!active) return;
      setBrief(conversation.messages.length ? conversation.brief : null);
      setMessages(conversation.messages.length ? conversation.messages.flatMap((item) => [
        { id: `user-${item.revision}`, role: 'user' as const, text: item.user_message },
        { id: `assistant-${item.revision}`, role: 'assistant' as const, text: item.reply },
      ]) : [welcomeMessage]);
    }).catch(() => {});
    return () => { active = false; };
  }, [sessionId]);

  const handleClaimProject = async (project: ProjectAccess & { access_token: string }) => {
    setIsProjectBusy(true);
    setProjectError('');
    try {
      await claimProject(project.id, project.access_token);
      setProjectAccess(await listProjects());
      const remaining = legacyProjects.filter((legacy) => legacy.id !== project.id);
      setLegacyProjects(remaining);
      localStorage.setItem('codai-project-access-v1', JSON.stringify(remaining));
      setSelectedProjectId(project.id);
    } catch (error) {
      setProjectError(error instanceof Error ? error.message : 'The project could not be claimed.');
    } finally {
      setIsProjectBusy(false);
    }
  };

  useEffect(() => {
    if (!selectedProjectId) return;

    let cancelled = false;
    getDesignProject(selectedProjectId).then((project) => {
      if (cancelled) return;
      setActiveProject(project);
      setProjectTitleDraft(project.title);
      setBrandKitId(project.brand_kit_id || '');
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
          const blob = await getProjectVersionImage(activeProject.id, version.id);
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
      const response = await sendChatMessage(sessionId, userMessage.text, currentProject?.id);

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
          text: errorMessage(error, 'The generation request failed.'),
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
    if (!activeProject || activeProject.id !== selectedProjectId) {
      setReviewError('Create or select a project before uploading a version.');
      setIsLoading(false);
      return;
    }
    try {
      const version = await uploadProjectVersion(
        activeProject.id,
        selectedDesignFile,
        versionLabel.trim() || selectedDesignFile.name,
        versionNotes
      );
      const imageUrl = URL.createObjectURL(selectedDesignFile);
      let review: DesignReview | undefined;
      let reviewFailure = '';
      try {
        review = await reviewProjectVersion(activeProject.id, version.id);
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
      const refreshedProject = await getDesignProject(activeProject.id);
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
      setProjectAccess((previous) => [...previous, { id: created.id, title: created.title }]);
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
    if (!activeProject || activeProject.id !== selectedProjectId || isProjectBusy) return;
    setIsProjectBusy(true);
    setProjectError('');
    try {
      await updateDesignProject({
        id: activeProject.id,
        title: projectTitleDraft.trim(),
        brand_kit_id: brandKitId || null,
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
      });
      const refreshed = await getDesignProject(activeProject.id);
      setActiveProject(refreshed);
      const updatedAccess = projectAccess.map((project) =>
        project.id === refreshed.id ? { ...project, title: refreshed.title } : project
      );
      setProjectAccess(updatedAccess);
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
    if (!activeProject || activeProject.id !== selectedProjectId || isProjectBusy || !window.confirm('Delete this project, its versions, and stored image files? This cannot be undone.')) return;
    setIsProjectBusy(true);
    setProjectError('');
    try {
      await deleteDesignProject(activeProject.id);
      const remaining = projectAccess.filter((project) => project.id !== activeProject.id);
      setProjectAccess(remaining);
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
    if (!currentProject || shareBusyVersionId) return;
    setShareBusyVersionId(versionId);
    setProjectError('');
    try {
      const link = await createReviewLink(currentProject.id, versionId);
      const url = `${window.location.origin}${link.url_path}`;
      setReviewLinkUrls((previous) => ({ ...previous, [versionId]: url }));
      try {
        await navigator.clipboard.writeText(url);
      } catch {
        setProjectError('The review link was created, but your browser could not copy it. Copy the displayed link instead.');
      }
      setActiveProject(await getDesignProject(currentProject.id));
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
    if (!currentProject || shareBusyVersionId) return;
    setShareBusyVersionId(versionId);
    setProjectError('');
    try {
      await revokeReviewLink(currentProject.id, linkId);
      setReviewLinkUrls((previous) => {
        const updated = { ...previous };
        delete updated[versionId];
        return updated;
      });
      setActiveProject(await getDesignProject(currentProject.id));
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
    if (!currentProject || isProjectBusy) return;
    setIsProjectBusy(true);
    setProjectError('');
    try {
      const items = await syncRevisionItems(currentProject.id);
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
    if (!currentProject || isProjectBusy) return;
    setIsProjectBusy(true);
    setProjectError('');
    try {
      const saved = await decideRevisionItem(
        currentProject.id,
        item.id,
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

  const applyVersionChange = async (change: () => Promise<void>, projectId: string) => {
    setIsProjectBusy(true);
    setProjectError('');
    try {
      await change();
      setActiveProject(await getDesignProject(projectId));
    } catch (cause) {
      setProjectError(cause instanceof Error ? cause.message : 'Could not update the version.');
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
    projectStyle !== currentProject.brief.style_direction || brandKitId !== (currentProject.brand_kit_id || '')
  );

  return (
    <div className="flex h-[calc(100dvh-3rem)] bg-gray-50 text-gray-900 overflow-hidden">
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
              disabled={isLoading}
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
          {legacyProjects.length > 0 && (
            <details className="rounded-lg border border-gray-200 p-2 text-sm">
              <summary className="cursor-pointer">Claim a legacy project</summary>
              {legacyProjects.map((project) => (
                <button key={project.id} type="button" disabled={isProjectBusy}
                  className="my-1 block text-indigo-700 underline" onClick={() => void handleClaimProject(project)}>
                  Claim {project.title}
                </button>
              ))}
            </details>
          )}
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
                <label className="block text-xs">Brand kit<select className="w-full rounded border border-gray-300 p-2"
                  value={brandKitId} onChange={(event) => setBrandKitId(event.target.value)}>
                  <option value="">No brand kit</option>
                  {brandKits.filter((kit) => (kit.workspace_id || null) === (currentProject.workspace_id || null)).map((kit) =>
                    <option key={kit.id} value={kit.id}>{kit.name}</option>)}
                </select></label>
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
                    <div className="mt-2 flex flex-wrap gap-2 text-indigo-700">
                      {version.version_number !== currentProject.current_version &&
                        <button className="underline" type="button" disabled={isProjectBusy} onClick={() =>
                          void applyVersionChange(() => restoreVersion(currentProject.id, version.id), currentProject.id)}>
                          Restore v{version.version_number}
                        </button>}
                      <button className="underline" type="button" aria-expanded={collaborationVersion === version.id}
                        onClick={() => setCollaborationVersion(collaborationVersion === version.id ? '' : version.id)}>
                        Annotations and approvals
                      </button>
                      {revisionItems.some((item) => item.version_id === version.id && item.decision === 'accepted') &&
                        <button className="underline" type="button" disabled={isProjectBusy} onClick={() =>
                          void applyVersionChange(async () => {
                            const result = await regenerateVersion(currentProject.id, version.id);
                            setCandidate({ project: currentProject.id, version: version.id, asset: result.asset_id });
                          }, currentProject.id)}>Generate approved revision</button>}
                    </div>
                    {collaborationVersion === version.id &&
                      <VersionCollaboration key={version.id} project={currentProject.id} version={version.id} image={versionImageUrls[version.id]} />}
                    {candidate?.project === currentProject.id && candidate.version === version.id &&
                      <div className="mt-2 space-y-1">
                        <a className="block text-indigo-700 underline" href={assetUrl(candidate.asset)} target="_blank" rel="noreferrer">Preview generated revision</a>
                        <button className="text-indigo-700 underline" type="button" disabled={isProjectBusy} onClick={() =>
                          void applyVersionChange(async () => {
                            const notes = revisionItems.filter((item) => item.version_id === version.id && item.decision === 'accepted')
                              .map((item) => item.final_instruction).join('\n').slice(0, 2000);
                            await saveAssetVersion(currentProject.id, candidate.asset, 'Generated revision', notes);
                            setCandidate(undefined);
                          }, currentProject.id)}>Save as a new version</button>
                      </div>}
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
          {!currentProject && <p className="text-xs text-gray-500">Projects and upload history are available from your account.</p>}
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
          {messages.map((message) => (
            <ChatMessage key={message.id} msg={message} isLoading={isLoading || isProjectBusy}
              onRegenerate={() => void sendMessage('Regenerate with a different composition.')}
              onSelect={(index) => setMessages((existing) => existing.map((item) =>
                item.id === message.id ? { ...item, selectedImageIndex: index } : item))}
              onSave={currentProject ? (assetId) => void applyVersionChange(async () => {
                await saveAssetVersion(currentProject.id, assetId, 'Generated design', '');
              }, currentProject.id) : undefined} />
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
            <p className="mt-2 text-xs text-gray-500">PNG, JPEG, or WebP, up to 10 MB. Reviewer links grant temporary access to the selected version. AI observations are not professional or regulatory approval.</p>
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
