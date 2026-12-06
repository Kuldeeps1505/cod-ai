'use client';

import { useState, useRef, useEffect } from 'react';
import axios from 'axios';
import {
  BookOpen, ChevronRight, FileImage, FolderOpen, Layers3, MessageSquare,
  PanelRight, Paperclip, Plus, Send, Sparkles, Upload,
} from 'lucide-react';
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
  acceptStudyOutput,
  saveStudyTrialVersion,
  syncRevisionItems,
  updateDesignProject,
  uploadProjectVersion,
} from '@/lib/api';
import ActionPanel from './ActionPanel';
import AgentsPanel from './AgentsPanel';
import StudioDialog from './StudioDialog';
import StudioWelcome from './StudioWelcome';
import StudyControls from './StudyControls';
import { ActiveStudyTrial, markActiveStudyTrialAccepted, readActiveStudyTrial, studyTrialUpdatedEvent, STUDY_MODE } from '@/lib/study';

interface Message {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  imageUrl?: string;
  imageUrls?: string[];
  selectedImageIndex?: number;
  studyOutputIds?: string[];
  studyVersionId?: string;
  studyVersionOutputId?: string;
  studyVersionProjectId?: string;
  designReview?: DesignReview;
  designId?: string;
}

export default function Chat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [sessionId] = useState(() => crypto.randomUUID());
  const [studyTrial, setStudyTrial] = useState<ActiveStudyTrial | null>(null);
  const [studyAcceptError, setStudyAcceptError] = useState('');
  const [studyBusyMessageId, setStudyBusyMessageId] = useState('');
  const [brief, setBrief] = useState<DesignBrief | null>(null);
  const [openDialog, setOpenDialog] = useState<'agents' | 'upload' | null>(null);
  const [inspectorTab, setInspectorTab] = useState<'brief' | 'projects'>('brief');
  const [compactInspectorOpen, setCompactInspectorOpen] = useState(false);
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
  const [revisionProjectId, setRevisionProjectId] = useState('');
  const [revisionDrafts, setRevisionDrafts] = useState<Record<string, string>>({});
  const [reviewLinkUrls, setReviewLinkUrls] = useState<Record<string, string>>({});
  const [shareBusyVersionId, setShareBusyVersionId] = useState('');
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const projectNameRef = useRef<HTMLInputElement>(null);
  const inspectorRef = useRef<HTMLDivElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const designUploadInputRef = useRef<HTMLInputElement>(null);
  const currentProject = activeProject?.id === selectedProjectId ? activeProject : null;

  const saveAndReviewStudyOutput = async (msg: Message) => {
    if (!STUDY_MODE || !studyTrial || studyTrial.condition !== 'B' || studyTrial.accepted) return;
    const outputId = msg.studyOutputIds?.[msg.selectedImageIndex ?? 0];
    if (!outputId) return;
    const access = projectAccess.find((project) => project.id === selectedProjectId);
    if (!currentProject || !access) {
      setStudyAcceptError('Create or select a project before saving and reviewing this output.');
      return;
    }

    setStudyBusyMessageId(msg.id);
    setStudyAcceptError('');
    try {
      let versionId = msg.studyVersionId;
      if (
        !versionId ||
        msg.studyVersionOutputId !== outputId ||
        msg.studyVersionProjectId !== currentProject.id
      ) {
        const version = await saveStudyTrialVersion(
          studyTrial.trial_id,
          outputId,
          currentProject.id,
          access.access_token,
        );
        versionId = version.id;
        setMessages((previous) => previous.map((item) => item.id === msg.id
          ? {
            ...item,
            studyVersionId: version.id,
            studyVersionOutputId: outputId,
            studyVersionProjectId: currentProject.id,
            designReview: undefined,
          }
          : item));
      }
      const review = await reviewProjectVersion(currentProject.id, versionId, access.access_token);
      setMessages((previous) => previous.map((item) => item.id === msg.id
        ? { ...item, designReview: review }
        : item));
      const refreshedProject = await getDesignProject(currentProject.id, access.access_token);
      setActiveProject(refreshedProject);
    } catch (error) {
      const detail = axios.isAxiosError<{ detail?: string }>(error)
        ? error.response?.data?.detail || error.message
        : error instanceof Error ? error.message : 'The study output could not be saved and reviewed.';
      setStudyAcceptError(detail);
    } finally {
      setStudyBusyMessageId('');
    }
  };

  const acceptGeneratedOutput = async (msg: Message) => {
    if (!STUDY_MODE || !studyTrial || !msg.studyOutputIds || studyTrial.accepted) return;
    const outputId = msg.studyOutputIds[msg.selectedImageIndex ?? 0];
    if (!outputId) return;
    if (studyTrial.condition === 'B' && (
      msg.studyVersionOutputId !== outputId || !msg.studyVersionId || !msg.designReview
    )) {
      setStudyAcceptError('Save and review the selected output before accepting it.');
      return;
    }

    setStudyBusyMessageId(msg.id);
    setStudyAcceptError('');
    try {
      await acceptStudyOutput(studyTrial.trial_id, outputId);
      setStudyTrial(markActiveStudyTrialAccepted());
    } catch (error) {
      const detail = axios.isAxiosError<{ detail?: string }>(error)
        ? error.response?.data?.detail || error.message
        : error instanceof Error ? error.message : 'The study output could not be accepted.';
      setStudyAcceptError(detail);
    } finally {
      setStudyBusyMessageId('');
    }
  };

  useEffect(() => {
    if (!STUDY_MODE) return;
    const syncStudyTrial = () => {
      try {
        setStudyTrial(readActiveStudyTrial());
      } catch (error) {
        console.error('Unable to read saved study-trial context:', error);
        setStudyTrial(null);
        setStudyAcceptError('Saved study-trial context is invalid. Contact the study administrator before continuing.');
      }
    };
    syncStudyTrial();
    window.addEventListener(studyTrialUpdatedEvent, syncStudyTrial);
    return () => window.removeEventListener(studyTrialUpdatedEvent, syncStudyTrial);
  }, []);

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

  useEffect(() => {
    if (messages.length || isLoading) {
      messagesEndRef.current?.scrollIntoView({ block: 'end' });
    }
  }, [messages.length, isLoading]);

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
      if (STUDY_MODE && (!studyTrial || studyTrial.condition !== 'B' || studyTrial.accepted)) {
        throw new Error('Start an active Condition B trial before using design chat.');
      }
      const response = await sendChatMessage(
        STUDY_MODE && studyTrial?.condition === 'B' ? studyTrial.session_id : sessionId,
        userMessage.text,
        STUDY_MODE && studyTrial?.condition === 'B' ? studyTrial.trial_id : undefined,
      );

      const assistantMessage: Message = {
        id: crypto.randomUUID(),
        role: 'assistant',
        text: response.reply,
        imageUrl: response.generated_image_url,
        imageUrls: response.generated_image_urls,
        studyOutputIds: response.study_output_ids,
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
          text: 'Your message could not be processed. Please try again.',
        },
      ]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleSend = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!input.trim() || isLoading) return;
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
        versionNotes,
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
      setOpenDialog((current) => current === 'upload' ? null : current);
      setInspectorTab('brief');
      setCompactInspectorOpen(false);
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
      setRevisionProjectId(currentProject.id);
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

  const projectRevisionItems = revisionProjectId === currentProject?.id ? revisionItems : [];

  const acceptedInstructions = projectRevisionItems
    .filter((item) => item.decision === 'accepted' && item.final_instruction)
    .map((item) => item.final_instruction);

  const addApprovedInstructionsToNotes = () => {
    if (acceptedInstructions.length) {
      setVersionNotes((previous) => [previous.trim(), ...acceptedInstructions].filter(Boolean).join('\n'));
      setOpenDialog('upload');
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

  const projectsOpen = inspectorTab === 'projects';
  const goToChat = () => {
    setCompactInspectorOpen(false);
    setInspectorTab('brief');
  };

  const showInspector = (tab: 'brief' | 'projects') => {
    setInspectorTab(tab);
    setCompactInspectorOpen(true);
    window.requestAnimationFrame(() => inspectorRef.current?.focus({ preventScroll: true }));
  };

  const selectProject = (id: string) => {
    setProjectError('');
    setSelectedProjectId(id);
    setInspectorTab('projects');
    setCompactInspectorOpen(true);
  };

  const startProject = () => {
    selectProject('');
    setOpenDialog(null);
    window.requestAnimationFrame(() => projectNameRef.current?.focus());
  };

  const choosePrompt = (prompt: string) => {
    setInput(prompt);
    composerRef.current?.focus();
  };

  const openUpload = () => {
    setReviewError('');
    setOpenDialog('upload');
  };

  return (
    <div className={`studio-shell${compactInspectorOpen ? ' inspector-open' : ''}${projectsOpen ? ' projects-open' : ''}`}>
      <aside className="studio-rail" aria-label="Workspace">
        <div className="studio-brand">
          <span className="brand-mark"><Sparkles size={22} aria-hidden="true" /></span>
          <span><strong>CoD AI</strong><small>Design Studio</small></span>
        </div>
        <nav className="studio-nav" aria-label="Workspace navigation">
          <p className="studio-label">Workspace</p>
          <button
            type="button"
            className="nav-item"
            aria-current={projectsOpen ? undefined : 'page'}
            onClick={goToChat}
          >
            <MessageSquare size={17} aria-hidden="true" /> Design chat
          </button>
          <button
            type="button"
            className="nav-item"
            aria-current={projectsOpen ? 'page' : undefined}
            onClick={() => showInspector('projects')}
          >
            <FolderOpen size={18} aria-hidden="true" /> Projects
          </button>
          {!STUDY_MODE && (
            <button type="button" className="nav-item" aria-haspopup="dialog" onClick={() => setOpenDialog('agents')}>
              <Layers3 size={17} aria-hidden="true" /> Agent Studio
            </button>
          )}
        </nav>
        <section className="rail-projects" aria-label="Saved projects">
          <div className="rail-projects-heading">
            <span className="studio-label">Saved projects</span>
            <button type="button" className="icon-button" onClick={startProject} aria-label="New project" title="New project">
              <Plus size={17} aria-hidden="true" />
            </button>
          </div>
          {projectAccess.length ? (
            <ul>
              {projectAccess.map((project) => (
                <li key={project.id}>
                  <button type="button" className="nav-item" data-active={inspectorTab === 'projects' && selectedProjectId === project.id} onClick={() => selectProject(project.id)}>
                    <FolderOpen size={17} aria-hidden="true" /> <span>{project.title}</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : <p>Your projects will appear here.</p>}
        </section>
      </aside>

      <header className="studio-topbar">
        <div className="studio-breadcrumb">
          <span>Workspace</span><ChevronRight size={15} aria-hidden="true" />
          <strong>{projectsOpen ? 'Projects' : 'Design chat'}</strong>
        </div>
        <div className="topbar-actions">
          {!STUDY_MODE && (
            <button type="button" className="studio-button studio-button-secondary" aria-haspopup="dialog" onClick={openUpload}>
              <Upload size={16} aria-hidden="true" /> <span>Upload design</span>
            </button>
          )}
          <button
            type="button"
            className="icon-button compact-brief-button"
            aria-label={compactInspectorOpen ? 'Back to design chat' : 'Show design brief'}
            title={compactInspectorOpen ? 'Back to design chat' : 'Show design brief'}
            aria-controls="studio-inspector"
            aria-expanded={compactInspectorOpen}
            onClick={() => compactInspectorOpen ? goToChat() : showInspector('brief')}
          >
            <PanelRight size={19} aria-hidden="true" /> <span>{compactInspectorOpen ? 'Chat' : 'Brief'}</span>
          </button>
        </div>
      </header>

      <main className="studio-main" aria-label="Design chat">
        {STUDY_MODE && (
          <StudyControls
            activeTrial={studyTrial}
            onTrialStarted={(trial) => {
              setStudyTrial(trial);
              setMessages([]);
              setBrief(null);
              setStudyAcceptError('');
            }}
          />
        )}
        <div className="studio-canvas">
          {messages.length === 0 ? <StudioWelcome onChoose={choosePrompt} /> : (
            <div className="conversation" role="log" aria-label="Conversation" aria-relevant="additions">
              {messages.map((msg) => (
                <div key={msg.id} className={`message-row message-row-${msg.role}`}>
                  {msg.role === 'assistant' && <span className="studio-icon message-icon"><Sparkles size={16} aria-hidden="true" /></span>}
                  <article className={`message-bubble message-bubble-${msg.role}`} aria-label={msg.role === 'user' ? 'You' : 'CoD AI'}>
                    <p className="whitespace-pre-wrap">{msg.text}</p>

                    {msg.designId && msg.imageUrl && (
                      <img src={msg.imageUrl} alt="Uploaded design" className="mt-4 max-h-96 w-full rounded-lg border border-gray-200 object-contain bg-gray-50" />
                    )}
                    {msg.designReview && (
                      <div className="mt-4 space-y-4 text-sm text-gray-800">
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
                          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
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
                                      newMessages[msgIndex] = {
                                        ...newMessages[msgIndex],
                                        selectedImageIndex: idx,
                                        studyVersionId: undefined,
                                        studyVersionOutputId: undefined,
                                        studyVersionProjectId: undefined,
                                        designReview: undefined,
                                      };
                                      setMessages(newMessages);
                                    }
                                  }}
                                  aria-pressed={msg.selectedImageIndex === idx}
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
                            {STUDY_MODE ? (
                              <div className="p-3">
                                {studyTrial?.condition === 'B' && (
                                  <button
                                    type="button"
                                    onClick={() => void saveAndReviewStudyOutput(msg)}
                                    disabled={studyBusyMessageId === msg.id || studyTrial.accepted}
                                    className="mr-2 rounded bg-indigo-700 px-3 py-2 text-sm font-semibold text-white disabled:opacity-50"
                                  >
                                    {studyBusyMessageId === msg.id
                                      ? 'Saving and reviewing…'
                                      : msg.designReview && msg.studyVersionOutputId === msg.studyOutputIds?.[msg.selectedImageIndex ?? 0]
                                        ? 'Review again'
                                        : 'Save and review selected output'}
                                  </button>
                                )}
                                <button
                                  type="button"
                                  onClick={() => void acceptGeneratedOutput(msg)}
                                  disabled={
                                    !msg.studyOutputIds ||
                                    studyBusyMessageId === msg.id ||
                                    studyTrial?.accepted ||
                                    (studyTrial?.condition === 'B' && (
                                      !msg.designReview ||
                                      msg.studyVersionOutputId !== msg.studyOutputIds[msg.selectedImageIndex ?? 0]
                                    ))
                                  }
                                  className="rounded bg-green-700 px-3 py-2 text-sm font-semibold text-white disabled:opacity-50"
                                >
                                  {studyTrial?.accepted ? 'Output accepted' : 'Accept this output'}
                                </button>
                                {studyAcceptError && <p role="alert" className="mt-2 text-sm text-red-700">{studyAcceptError}</p>}
                              </div>
                            ) : (
                              <ActionPanel key={msg.selectedImageIndex} imagePath={msg.imageUrls[msg.selectedImageIndex || 0].split(/[\\/]/).pop() || ""} />
                            )}
                          </div>
                        </div>
                      </div>
                    )}

                    {/* Fallback for old single images */}
                    {msg.imageUrl && !msg.designId && !msg.imageUrls?.length && (
                      <div className="mt-4 border rounded-xl overflow-hidden bg-gray-50 p-4">
                        <img
                          src={`http://localhost:8000/outputs/${msg.imageUrl.split(/[\\/]/).pop()}`}
                          alt="Generated design"
                          className="w-full max-w-md h-auto rounded-lg shadow-sm mb-4"
                        />
                        {!STUDY_MODE && <ActionPanel imagePath={msg.imageUrl.split(/[\\/]/).pop() || msg.imageUrl} />}
                      </div>
                    )}
                  </article>
                </div>
              ))}

              {isLoading && (
                <p className="message-loading" role="status">
                  <Sparkles size={17} aria-hidden="true" /> CoD AI is working…
                </p>
              )}
              <div ref={messagesEndRef} />
            </div>
          )}
        </div>
        <div className="studio-composer-area">
          <form onSubmit={handleSend} className="studio-composer">
            <label className="sr-only" htmlFor="studio-prompt">Your design prompt</label>
            <textarea
              id="studio-prompt"
              ref={composerRef}
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault();
                  void handleSend();
                }
              }}
              placeholder={STUDY_MODE && studyTrial?.condition === 'A' ? 'Condition A uses the direct-prompt study panel above.' : 'Describe the design you have in mind…'}
              rows={2}
              disabled={isLoading || (STUDY_MODE && (studyTrial?.condition !== 'B' || studyTrial.accepted))}
            />
            <div className="composer-toolbar">
              {!STUDY_MODE && (
                <button type="button" className="icon-button attach-button" aria-label="Attach a design for review" title="Attach a design for review" aria-haspopup="dialog" onClick={openUpload}>
                  <Paperclip size={19} aria-hidden="true" />
                </button>
              )}
              <button type="submit" className="studio-button studio-button-primary" disabled={isLoading || !input.trim()}>
                Send <Send size={16} aria-hidden="true" />
              </button>
            </div>
          </form>
          <p className="composer-hint">Enter to send <span aria-hidden="true">·</span> Shift + Enter for a new line</p>
        </div>
      </main>

      <div id="studio-inspector" ref={inspectorRef} tabIndex={-1} className="studio-inspector" role={projectsOpen ? 'main' : 'complementary'} aria-label={projectsOpen ? 'Projects' : 'Design details'}>
        <div className="inspector-tabs" role="group" aria-label="Design details view">
          <button type="button" aria-pressed={inspectorTab === 'brief'} onClick={() => setInspectorTab('brief')}><BookOpen size={16} aria-hidden="true" /> Brief</button>
          <button type="button" aria-pressed={inspectorTab === 'projects'} onClick={() => setInspectorTab('projects')}><FolderOpen size={16} aria-hidden="true" /> Projects</button>
        </div>
        <div className="inspector-content">
          {inspectorTab === 'brief' ? (
            <>
              <header className="inspector-heading">
                <h2>Design brief</h2>
                <p>Details from your conversation.</p>
              </header>
              {brief && Object.values(brief).some(Boolean) ? (
                <dl className="brief-list">
                  {Object.entries(brief).filter(([, value]) => value).map(([key, value]) => (
                    <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{value}</dd></div>
                  ))}
                </dl>
              ) : (
                <div className="brief-empty">
                  <span className="studio-icon"><BookOpen size={22} aria-hidden="true" /></span>
                  <h3>No brief yet</h3>
                  <p>Start a conversation to capture details like subject, style, and color palette.</p>
                </div>
              )}
              <section className="inspector-project" aria-label="Current project">
                <h3 className="studio-label">Current project</h3>
                <button type="button" className="project-shortcut" onClick={() => showInspector('projects')}>
                  <FolderOpen size={19} aria-hidden="true" />
                  <span><strong>{currentProject?.title || 'No project selected'}</strong><small>{currentProject ? 'Manage brief and versions' : 'Create or select a project'}</small></span>
                  <ChevronRight size={16} aria-hidden="true" />
                </button>
              </section>
            </>
          ) : (
            <>
              <header className="inspector-heading project-heading">
                <div>
                  <h1>Projects</h1>
                  <p>Manage briefs, versions, and feedback.</p>
                </div>
                <button type="button" className="icon-button" onClick={startProject} aria-label="Create a new project" title="Create a new project"><Plus size={18} aria-hidden="true" /></button>
              </header>
              <section className="project-controls space-y-4">
                <label className="project-selector block text-sm font-semibold text-gray-700">
                  Saved project
                  <select
                    value={selectedProjectId}
                    onChange={(event) => selectProject(event.target.value)}
                    className="mt-1 w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm font-normal text-gray-900"
                  >
                    <option value="">Select a project</option>
                    {projectAccess.map((project) => <option key={project.id} value={project.id}>{project.title}</option>)}
                  </select>
                </label>
                {!selectedProjectId && (
                  <form onSubmit={handleCreateProject} className="project-detail project-form">
                    <h2>New project</h2>
                    <label className="project-field">
                      Project name
                      <input
                        ref={projectNameRef}
                        value={projectTitle}
                        onChange={(event) => setProjectTitle(event.target.value)}
                        maxLength={120}
                        className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm"
                      />
                    </label>
                    <label className="project-field">
                      Design category
                      <select
                        value={newProjectCategory}
                        onChange={(event) => setNewProjectCategory(event.target.value as DesignCategory)}
                        className="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm"
                      >
                        <option value="general">General 2D design</option>
                        <option value="house_layout">House layout</option>
                        <option value="branding">Branding</option>
                        <option value="graphic_design">Graphic design</option>
                      </select>
                    </label>
                    <button type="submit" disabled={!projectTitle.trim() || isProjectBusy} className="studio-button studio-button-primary">
                      {isProjectBusy ? 'Creating…' : 'Create project'}
                    </button>
                  </form>
                )}
                {currentProject && (
                  <>
                    <details className="project-detail" open>
                      <summary>Project brief</summary>
                      <form onSubmit={handleSaveProjectBrief} className="project-form">
                        <label className="project-field">
                          Project title
                          <input
                            value={projectTitleDraft}
                            onChange={(event) => setProjectTitleDraft(event.target.value)}
                            maxLength={120}
                            className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm font-semibold"
                          />
                        </label>
                        <label className="project-field">
                          Design category
                          <select
                            value={reviewCategory}
                            onChange={(event) => setReviewCategory(event.target.value as DesignCategory)}
                            className="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm"
                          >
                            <option value="general">General 2D design</option>
                            <option value="house_layout">House layout</option>
                            <option value="branding">Branding</option>
                            <option value="graphic_design">Graphic design</option>
                          </select>
                        </label>
                        <label className="project-field">
                          Intended use
                          <input value={projectUse} onChange={(event) => setProjectUse(event.target.value)} placeholder="Intended use" className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm" />
                        </label>
                        <label className="project-field">
                          Audience
                          <input value={projectAudience} onChange={(event) => setProjectAudience(event.target.value)} placeholder="Audience" className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm" />
                        </label>
                        <label className="project-field">
                          Requirements
                          <textarea value={projectRequirements} onChange={(event) => setProjectRequirements(event.target.value)} rows={2} placeholder="Requirements (one per line)" className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm" />
                        </label>
                        <label className="project-field">
                          Constraints
                          <textarea value={projectConstraints} onChange={(event) => setProjectConstraints(event.target.value)} rows={2} placeholder="Constraints (one per line)" className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm" />
                        </label>
                        <label className="project-field">
                          Assumptions
                          <textarea value={projectAssumptions} onChange={(event) => setProjectAssumptions(event.target.value)} rows={2} placeholder="Assumptions (one per line)" className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm" />
                        </label>
                        <label className="project-field">
                          Unknowns
                          <textarea value={projectUnknowns} onChange={(event) => setProjectUnknowns(event.target.value)} rows={2} placeholder="Unknowns (one per line)" className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm" />
                        </label>
                        <label className="project-field">
                          Style direction
                          <input value={projectStyle} onChange={(event) => setProjectStyle(event.target.value)} placeholder="Style direction" className="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm" />
                        </label>
                        <button type="submit" disabled={isProjectBusy || !projectTitleDraft.trim() || !projectBriefDirty} className="studio-button studio-button-primary">
                          {isProjectBusy ? 'Working…' : 'Save project brief'}
                        </button>
                      </form>
                      {projectBriefDirty && <p className="text-xs text-gray-600" role="status">Unsaved changes</p>}
                    </details>
                    <section className="project-detail space-y-3">
                      <div className="project-section-heading">
                        <h2>Version history</h2>
                        {!STUDY_MODE && (
                          <button type="button" className="studio-button studio-button-secondary" onClick={openUpload}><Upload size={15} aria-hidden="true" /> Upload version</button>
                        )}
                      </div>
                      {currentProject.versions.length === 0 && <p className="text-sm text-gray-500">Upload a design to create the first version.</p>}
                      <div className="version-grid">
                        {currentProject.versions.map((version) => (
                          <div key={version.id} className="rounded-lg border border-gray-200 p-3 text-sm">
                            {versionImageUrls[version.id] && (
                              <img src={versionImageUrls[version.id]} alt={`Project version ${version.version_number}`} className="mb-2 h-32 w-full rounded object-contain bg-gray-50" />
                            )}
                            <p className="font-semibold">v{version.version_number}: {version.label}{version.version_number === currentProject.current_version ? ' · Current' : ''}</p>
                            {version.change_notes && <p className="mt-1 text-gray-600">{version.change_notes}</p>}
                            <p className="mt-1 text-gray-500">{new Date(version.created_at).toLocaleString()}</p>
                            {!STUDY_MODE && (
                              <div className="mt-2 border-t border-gray-100 pt-2">
                              {version.active_review_link ? (
                                <div className="space-y-1">
                                  <p className="font-medium text-green-700">Private review link active</p>
                                  {reviewLinkUrls[version.id] && <button type="button" onClick={() => void copyReviewLink(reviewLinkUrls[version.id])} className="w-full rounded border border-gray-300 px-2 py-1 text-left text-xs text-indigo-700">Copy link</button>}
                                  {!reviewLinkUrls[version.id] && <button type="button" disabled={shareBusyVersionId === version.id} onClick={() => void handleCreateShareLink(version.id)} className="w-full rounded border border-indigo-200 px-2 py-1 text-indigo-700 disabled:opacity-50">Create replacement link</button>}
                                  <button type="button" disabled={shareBusyVersionId === version.id} onClick={() => void handleRevokeShareLink(version.id, version.active_review_link!.id)} className="w-full rounded border border-red-200 px-2 py-1 text-red-700 disabled:opacity-50">Revoke link</button>
                                </div>
                              ) : (
                                <button type="button" disabled={shareBusyVersionId === version.id} onClick={() => void handleCreateShareLink(version.id)} className="w-full rounded border border-indigo-200 px-2 py-1 font-medium text-indigo-700 disabled:opacity-50">
                                  {shareBusyVersionId === version.id ? 'Creating link…' : 'Create private review link'}
                                </button>
                              )}
                              {reviewLinkUrls[version.id] && <p className="mt-1 break-all text-xs text-gray-600">{reviewLinkUrls[version.id]}</p>}
                              </div>
                            )}
                            {!STUDY_MODE && version.feedback.length > 0 && (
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
                    </section>
                    <section className="project-detail space-y-3">
                      <h2>Feedback and revisions</h2>
                      <button type="button" onClick={() => void handleBuildRevisionList()} disabled={isProjectBusy || currentProject.versions.length === 0} className="w-full rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-2 text-sm font-semibold text-indigo-700 disabled:opacity-50">
                        Build / refresh change list
                      </button>
                      {projectRevisionItems.map((item) => (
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
                    </section>
                    {currentProject.versions.length > 1 && (
                      <section className="project-detail space-y-3">
                        <h2>Compare versions</h2>
                        <select aria-label="Version to compare" value={compareVersionId} onChange={(event) => setCompareVersionId(event.target.value)} className="w-full rounded-lg border border-gray-300 bg-white px-2 py-2 text-xs">
                          {currentProject.versions.filter((version) => version.version_number !== currentProject.current_version).map((version) => (
                            <option key={version.id} value={version.id}>v{version.version_number}: {version.label}</option>
                          ))}
                        </select>
                        {compareVersionId && (
                          <div className="grid grid-cols-2 gap-2">
                            {[currentProject.versions.find((version) => version.id === compareVersionId), currentProject.versions.find((version) => version.version_number === currentProject.current_version)].map((version, index) => version && (
                              <div key={version.id}>
                                <p className="truncate text-xs font-semibold">{index === 0 ? 'Previous' : 'Current'} · v{version.version_number}</p>
                                {versionImageUrls[version.id] && <img src={versionImageUrls[version.id]} alt={`${index === 0 ? 'Previous' : 'Current'} project version`} className="mt-1 h-32 w-full rounded object-contain bg-gray-50 sm:h-48" />}
                              </div>
                            ))}
                          </div>
                        )}
                      </section>
                    )}
                    <button type="button" onClick={() => void handleDeleteProject()} disabled={isProjectBusy} className="studio-button border border-red-200 bg-white text-red-700 hover:bg-red-50 disabled:opacity-50">
                      Delete project and uploads
                    </button>
                  </>
                )}
                {selectedProjectId && !currentProject && !projectError && <p role="status" className="text-sm text-gray-500">Loading project…</p>}
                {projectError && <p role="alert" className="text-xs text-red-700">{projectError}</p>}
                {!currentProject && <p className="text-xs text-gray-500">This browser remembers access to your projects.</p>}
              </section>
            </>
          )}
        </div>
      </div>

      {!STUDY_MODE && openDialog === 'agents' && (
        <StudioDialog title="Agent Studio" description="Refine designs, compare ideas, and generate in batches." icon={<Layers3 size={22} aria-hidden="true" />} onClose={() => setOpenDialog(null)}>
          <AgentsPanel />
        </StudioDialog>
      )}
      {!STUDY_MODE && openDialog === 'upload' && (
        <StudioDialog title="Upload design" description="Save a version to your project and request AI feedback." icon={<Upload size={21} aria-hidden="true" />} onClose={() => setOpenDialog(null)}>
          {currentProject ? (
            <form onSubmit={handleReviewUpload} className="upload-form">
              <p className="upload-project"><FolderOpen size={17} aria-hidden="true" /> {currentProject.title}</p>
              <label className="upload-file">
                <span className="studio-icon"><FileImage size={21} aria-hidden="true" /></span>
                <span className="upload-file-copy">
                  <strong>{selectedDesignFile ? selectedDesignFile.name : 'Choose a design image'}</strong>
                  <span>PNG, JPEG, or WebP up to 10 MB</span>
                </span>
                <input
                  type="file"
                  ref={designUploadInputRef}
                  accept="image/png,image/jpeg,image/webp"
                  className="sr-only"
                  aria-label="Choose a design image"
                  onChange={(event) => setSelectedDesignFile(event.target.files?.[0] || null)}
                />
              </label>
              <label className="mt-3 block text-sm text-gray-600">
                Version label (optional)
                <input value={versionLabel} onChange={(event) => setVersionLabel(event.target.value)} maxLength={120} placeholder="First draft, revised layout, or final logo" className="mt-1 w-full rounded-lg border border-gray-300 bg-white p-3 text-gray-900" />
              </label>
              <label className="mt-2 block text-sm text-gray-600">
                Change notes (optional)
                <textarea value={versionNotes} onChange={(event) => setVersionNotes(event.target.value)} maxLength={2000} rows={2} className="mt-1 w-full rounded-lg border border-gray-300 bg-white p-3 text-gray-900" />
              </label>
              {reviewError && <p role="alert" className="mt-2 text-sm text-red-700">{reviewError}</p>}
              {projectBriefDirty && <p className="text-sm text-gray-600">Save your project brief before requesting a review.</p>}
              <button type="submit" className="studio-button studio-button-primary" disabled={!selectedDesignFile || !currentProject || projectBriefDirty || isLoading}>
                {isLoading ? 'Working…' : 'Save version and review'}
              </button>
              <p className="text-xs text-gray-500">Reviewer links grant access to that version until revoked. AI observations are not professional or regulatory approval.</p>
            </form>
          ) : (
            <div className="upload-form">
              <div className="brief-empty">
                <span className="studio-icon"><FolderOpen size={22} aria-hidden="true" /></span>
                <h3>Choose a project first</h3>
                <p>Projects keep your design versions and feedback together.</p>
              </div>
              <button type="button" className="studio-button studio-button-primary" onClick={() => { setOpenDialog(null); showInspector('projects'); }}>
                Manage projects
              </button>
            </div>
          )}
        </StudioDialog>
      )}
    </div>
  );
}
