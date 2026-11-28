'use client';
import { useState, useEffect } from 'react';
import { Callout, Preview } from '@/components/ui';
import { Download, Type, LayoutGrid, Loader2, CheckCircle, CloudUpload, ExternalLink, Sparkles, Scissors } from 'lucide-react';
import { assetUrl, disconnectDrive, errorMessage, createPlatformPack, addTextOverlay, getDriveStatus, getDriveAuthUrl, uploadToDrive, generateCampaignPack, removeBackground } from '@/lib/api';

interface ActionPanelProps {
  imagePath: string;
}

const PRESET_OPTIONS = [
  { id: "instagram_post",    label: "Instagram Post",   size: "1080×1080" },
  { id: "instagram_story",   label: "Instagram Story",  size: "1080×1920" },
  { id: "linkedin_post",     label: "LinkedIn Post",    size: "1200×627"  },
  { id: "x_post",            label: "X / Twitter",      size: "1200×675"  },
  { id: "youtube_thumbnail", label: "YouTube Thumb",    size: "1280×720"  },
];

export default function ActionPanel({ imagePath }: ActionPanelProps) {
  const [activeTab, setActiveTab] = useState<'campaign' | 'pack' | 'text' | 'drive'>('campaign');
  const [isLoading, setIsLoading] = useState(false);
  const [issue, setIssue] = useState('');
  const [bgRemovedUrl, setBgRemovedUrl] = useState<string | null>(null);

  // Platform Pack state
  const [selectedPresets, setSelectedPresets] = useState<string[]>(PRESET_OPTIONS.map(p => p.id));
  const [resultZip, setResultZip] = useState<string | null>(null);

  // Text Overlay state
  const [heading, setHeading]     = useState('');
  const [subheading, setSubheading] = useState('');
  const [position, setPosition]   = useState('bottom');
  const [fontSize, setFontSize]   = useState(80);
  const [textColor, setTextColor] = useState('#FFFFFF');
  const [addBackplate, setAddBackplate] = useState(true);
  const [resultImage, setResultImage] = useState<string | null>(null);

  // Drive state
  const [driveAuthorized, setDriveAuthorized] = useState<boolean | null>(null);
  const [driveLoading, setDriveLoading] = useState(false);
  const [driveResult, setDriveResult] = useState<{ file_id: string; web_view_link: string | null } | null>(null);

  // Check Drive status when Drive tab is opened
  useEffect(() => {
    if (activeTab === 'drive' && driveAuthorized === null) {
      getDriveStatus().then(res => setDriveAuthorized(res.authorized)).catch(() => setDriveAuthorized(false));
    }
  }, [activeTab, driveAuthorized]);

  const handleCampaignGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    setIssue('');
    setIsLoading(true);
    setResultZip(null);
    try {
      const res = await generateCampaignPack(imagePath, heading || "Coming Soon", subheading || "Stay Tuned");
      if (res.success) {
        setResultZip(assetUrl(res.campaign_zip_url, true));
      }
    } catch (err) {
      setIssue(errorMessage(err, 'Failed to run campaign.'));
    } finally {
      setIsLoading(false);
    }
  };

  const handleRemoveBackground = async () => {
    setIssue('');
    setIsLoading(true);
    try {
      const res = await removeBackground(imagePath);
      if (res.success) {
        setBgRemovedUrl(assetUrl(res.new_image_path));
      }
    } catch (err) {
      setIssue(errorMessage(err, 'Failed to remove background.'));
    } finally {
      setIsLoading(false);
    }
  };

  const handleConnectDrive = async () => {
    try {
      const { auth_url } = await getDriveAuthUrl();
      window.location.assign(auth_url);
    } catch (err) {
      setIssue(errorMessage(err, 'Could not connect Google Drive.'));
    }
  };

  const handleDisconnectDrive = async () => {
    try {
      await disconnectDrive();
      setDriveResult(null);
      setDriveAuthorized(false);
    } catch (err) {
      setIssue(errorMessage(err, 'Could not disconnect Google Drive.'));
    }
  };

  const handleDriveUpload = async () => {
    setIssue('');
    setDriveLoading(true);
    setDriveResult(null);
    try {
      const res = await uploadToDrive(imagePath);
      if (res.success) setDriveResult(res);
    } catch (err) {
      setIssue(errorMessage(err, 'Upload failed.'));
    } finally {
      setDriveLoading(false);
    }
  };

  const togglePreset = (id: string) => {
    setSelectedPresets(prev =>
      prev.includes(id) ? prev.filter(p => p !== id) : [...prev, id]
    );
  };

  const handleCreatePack = async () => {
    if (!selectedPresets.length) return setIssue('Select at least one platform.');
    setIssue('');
    setIsLoading(true);
    setResultZip(null);
    try {
      const res = await createPlatformPack(imagePath, selectedPresets);
      if (res.success) setResultZip(assetUrl(res.zip_path, true));
    } catch (err) {
      setIssue(errorMessage(err, 'Failed to create pack. Try again.'));
    } finally {
      setIsLoading(false);
    }
  };

  const handleAddText = async (e: React.FormEvent) => {
    e.preventDefault();
    setIssue('');
    setIsLoading(true);
    setResultImage(null);
    try {
      const res = await addTextOverlay(imagePath, heading, subheading || undefined, position, fontSize, textColor, addBackplate);
      if (res.success) setResultImage(assetUrl(res.new_image_path));
    } catch (err) {
      setIssue(errorMessage(err, 'Failed to add text. Try again.'));
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="mt-5 border-t border-gray-200 pt-5">
      {issue && <Callout tone="error">{issue}</Callout>}

      {/* Global Quick Actions */}
      <div className="flex gap-2 mb-4">
        {bgRemovedUrl ? (
          <a href={bgRemovedUrl} download className="flex-1 flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-green-50 text-green-700 text-sm font-semibold border border-green-200 shadow-sm hover:bg-green-100 transition-colors">
            <Download className="w-4 h-4" /> Download transparent image
          </a>
        ) : (
          <button
            onClick={handleRemoveBackground}
            disabled={isLoading}
            className="flex-1 flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-white text-gray-700 text-sm font-semibold border border-gray-200 shadow-sm hover:bg-gray-50 transition-colors disabled:opacity-50"
          >
            {isLoading && !bgRemovedUrl ? <Loader2 className="w-4 h-4 animate-spin" /> : <Scissors className="w-4 h-4" />}
            Remove Background
          </button>
        )}
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-1 mb-4 bg-gray-100 p-1 rounded-xl w-fit">
        <button
          onClick={() => setActiveTab('campaign')}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition-all ${activeTab === 'campaign' ? 'bg-gradient-to-r from-purple-500 to-indigo-600 text-white shadow-md' : 'text-gray-500 hover:text-gray-700'}`}
        >
          <Sparkles className="w-3.5 h-3.5" /> Create campaign
        </button>
        <button
          onClick={() => setActiveTab('pack')}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition-all ${activeTab === 'pack' ? 'bg-white text-indigo-700 shadow-sm' : 'text-gray-500 hover:text-gray-700'}`}
        >
          <LayoutGrid className="w-3.5 h-3.5" /> Resize for platforms
        </button>
        <button
          onClick={() => setActiveTab('text')}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition-all ${activeTab === 'text' ? 'bg-white text-indigo-700 shadow-sm' : 'text-gray-500 hover:text-gray-700'}`}
        >
          <Type className="w-3.5 h-3.5" /> Text
        </button>
        <button
          onClick={() => setActiveTab('drive')}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition-all ${activeTab === 'drive' ? 'bg-white text-indigo-700 shadow-sm' : 'text-gray-500 hover:text-gray-700'}`}
        >
          <CloudUpload className="w-3.5 h-3.5" /> Drive
        </button>
      </div>

      {/* === AUTO CAMPAIGN TAB === */}
      {activeTab === 'campaign' && (
        <form onSubmit={handleCampaignGenerate} className="space-y-4 bg-gradient-to-br from-indigo-50 to-purple-50 p-4 rounded-xl border border-indigo-100">
          <p className="text-xs text-indigo-800 mb-2 leading-relaxed">
            <strong>Agentic Pipeline:</strong> Automatically resizes for 5 platforms and intelligently applies text overlays based on the format (e.g., top-aligned for Stories, center-aligned for Thumbnails).
          </p>
          <div>
            <label className="block text-xs font-semibold text-gray-600 mb-1">Campaign Main Heading</label>
            <input
              type="text" aria-label="Heading" value={heading} onChange={e => setHeading(e.target.value)}
              className="w-full border border-gray-200 bg-white rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-400 outline-none shadow-sm"
              placeholder="e.g. Summer Sale" required
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-gray-600 mb-1">Subheading</label>
            <input
              type="text" aria-label="Subheading" value={subheading} onChange={e => setSubheading(e.target.value)}
              className="w-full border border-gray-200 bg-white rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-400 outline-none shadow-sm"
              placeholder="e.g. 50% Off Everything" required
            />
          </div>

          {resultZip ? (
            <a href={resultZip} download className="flex items-center justify-center gap-2 w-full py-2.5 rounded-xl bg-green-600 text-white font-semibold text-sm hover:bg-green-700 transition-colors shadow">
              <Download className="w-4 h-4" /> Download Campaign Bundle (ZIP)
            </a>
          ) : (
            <button
              type="submit"
              disabled={isLoading}
              className="flex items-center justify-center gap-2 w-full py-2.5 rounded-xl bg-gradient-to-r from-purple-600 to-indigo-600 text-white font-semibold text-sm hover:from-purple-700 hover:to-indigo-700 transition-all shadow-md disabled:opacity-50"
            >
              {isLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
              {isLoading ? 'Running Agent Pipeline…' : 'Run campaign'}
            </button>
          )}
        </form>
      )}

      {/* === PLATFORM PACK TAB === */}
      {activeTab === 'pack' && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-2">
            {PRESET_OPTIONS.map(p => (
              <button
                key={p.id}
                onClick={() => togglePreset(p.id)}
                className={`flex items-center justify-between px-3 py-2 rounded-lg border text-left text-sm transition-all ${
                  selectedPresets.includes(p.id)
                    ? 'border-indigo-400 bg-indigo-50 text-indigo-700'
                    : 'border-gray-200 bg-white text-gray-600 hover:border-gray-300'
                }`}
              >
                <span className="font-medium">{p.label}</span>
                <span className="text-xs opacity-60">{p.size}</span>
                {selectedPresets.includes(p.id) && <CheckCircle className="w-3.5 h-3.5 ml-1 text-indigo-500 shrink-0" />}
              </button>
            ))}
          </div>

          {resultZip ? (
            <a href={resultZip} download className="flex items-center justify-center gap-2 w-full py-2.5 rounded-xl bg-green-600 text-white font-semibold text-sm hover:bg-green-700 transition-colors shadow">
              <Download className="w-4 h-4" /> Download ZIP ({selectedPresets.length} sizes)
            </a>
          ) : (
            <button
              onClick={handleCreatePack}
              disabled={isLoading || !selectedPresets.length}
              className="flex items-center justify-center gap-2 w-full py-2.5 rounded-xl bg-indigo-600 text-white font-semibold text-sm hover:bg-indigo-700 transition-colors shadow disabled:opacity-50"
            >
              {isLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
              {isLoading ? 'Creating…' : 'Generate ZIP Pack'}
            </button>
          )}
        </div>
      )}

      {/* === ADD TEXT TAB === */}
      {activeTab === 'text' && (
        <form onSubmit={handleAddText} className="space-y-3">
          <div>
            <label className="block text-xs font-semibold text-gray-600 mb-1">Heading <span className="text-red-400">*</span></label>
            <input
              type="text" aria-label="Heading" value={heading} onChange={e => setHeading(e.target.value)}
              className="w-full border border-gray-200 bg-white rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-400 outline-none shadow-sm"
              placeholder="e.g. AI Hackathon 2026" required
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-gray-600 mb-1">Subheading</label>
            <input
              type="text" aria-label="Subheading" value={subheading} onChange={e => setSubheading(e.target.value)}
              className="w-full border border-gray-200 bg-white rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-400 outline-none shadow-sm"
              placeholder="e.g. Build. Learn. Ship."
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-gray-600 mb-1">Position</label>
              <select
                aria-label="Position" value={position} onChange={e => setPosition(e.target.value)}
                className="w-full border border-gray-200 bg-white rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-400 outline-none shadow-sm"
              >
                <option value="top">Top</option>
                <option value="center">Center</option>
                <option value="bottom">Bottom</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-gray-600 mb-1">Font Size: {fontSize}px</label>
              <input
                type="range" min={40} max={180} aria-label="Font size" value={fontSize}
                onChange={e => setFontSize(Number(e.target.value))}
                className="w-full accent-indigo-600 mt-2"
              />
            </div>
          </div>

          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <label className="text-xs font-semibold text-gray-600">Text Color</label>
              <input
                type="color" aria-label="Text color" value={textColor} onChange={e => setTextColor(e.target.value)}
                className="w-8 h-8 rounded-lg border border-gray-200 cursor-pointer"
              />
              <span className="text-xs text-gray-400 font-mono">{textColor}</span>
            </div>
            <label className="flex items-center gap-2 text-xs font-semibold text-gray-600 cursor-pointer">
              <input
                type="checkbox" checked={addBackplate} onChange={e => setAddBackplate(e.target.checked)}
                className="accent-indigo-600 w-4 h-4 rounded"
              />
              Dark backplate
            </label>
          </div>

          <button
            type="submit" disabled={isLoading}
            className="flex items-center justify-center gap-2 w-full py-2.5 rounded-xl bg-indigo-600 text-white font-semibold text-sm hover:bg-indigo-700 transition-colors shadow disabled:opacity-50"
          >
            {isLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Type className="w-4 h-4" />}
            {isLoading ? 'Applying…' : 'Apply Text Overlay'}
          </button>

          {resultImage && (
            <div className="rounded-xl overflow-hidden border border-gray-200 shadow-sm mt-2">
              <Preview src={resultImage} alt="With text overlay" fit="contain" />
              <div className="px-3 py-2 bg-gray-50 flex justify-between items-center">
                <span className="text-xs text-gray-500">Text overlay applied ✓</span>
                <a href={resultImage} download target="_blank" rel="noreferrer"
                   className="text-xs font-semibold text-indigo-600 hover:underline flex items-center gap-1">
                  <Download className="w-3 h-3" /> Download
                </a>
              </div>
            </div>
          )}
        </form>
      )}

      {/* === GOOGLE DRIVE TAB === */}
      {activeTab === 'drive' && (
        <div className="space-y-4">
          {driveAuthorized === null && (
            <div className="flex items-center gap-2 text-gray-400 text-sm">
              <Loader2 className="w-4 h-4 animate-spin" /> Checking Drive connection…
            </div>
          )}

          {driveAuthorized === false && (
            <div className="bg-yellow-50 border border-yellow-200 rounded-xl p-4 space-y-3">
              <p className="text-sm text-yellow-800 font-medium">Connect your Google Drive to upload designs directly.</p>
              <p className="text-xs text-yellow-700">Make sure <code className="bg-yellow-100 px-1 rounded">GOOGLE_CLIENT_ID</code> and <code className="bg-yellow-100 px-1 rounded">GOOGLE_CLIENT_SECRET</code> are set in your <code className="bg-yellow-100 px-1 rounded">.env</code> file.</p>
              <button
                onClick={handleConnectDrive}
                className="flex items-center gap-2 px-4 py-2 bg-white border border-yellow-300 text-yellow-800 rounded-lg text-sm font-semibold hover:bg-yellow-100 transition-colors shadow-sm"
              >
                <ExternalLink className="w-4 h-4" /> Connect Google Drive
              </button>
            </div>
          )}

          {driveAuthorized === true && (
            <div className="space-y-3">
              <div className="flex items-center gap-2 text-green-600 text-sm font-medium">
                <CheckCircle className="w-4 h-4" /> Google Drive connected
              </div>

              {driveResult ? (
                <div className="bg-green-50 border border-green-200 rounded-xl p-4 space-y-2">
                  <p className="text-sm text-green-800 font-semibold">✓ Uploaded: {driveResult.file_id}</p>
                  <a
                    href={driveResult.web_view_link || undefined}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 text-sm text-indigo-600 font-semibold hover:underline"
                  >
                    <ExternalLink className="w-3.5 h-3.5" /> Open in Google Drive
                  </a>
                </div>
              ) : (
                <button
                  onClick={handleDriveUpload}
                  disabled={driveLoading}
                  className="flex items-center justify-center gap-2 w-full py-2.5 rounded-xl bg-indigo-600 text-white font-semibold text-sm hover:bg-indigo-700 transition-colors shadow disabled:opacity-50"
                >
                  {driveLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <CloudUpload className="w-4 h-4" />}
                  {driveLoading ? 'Uploading…' : 'Upload to Google Drive'}
                </button>
              )}
              <button type="button" onClick={handleDisconnectDrive} className="text-sm text-indigo-700 underline">
                Disconnect Google Drive
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
