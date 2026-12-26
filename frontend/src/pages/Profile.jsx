import React, { useState, useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { getEffectiveUser } from '../firebase';
import { exportUserData } from '../services/api';
import { v1Api } from '../services/v1Api';
import { useToast } from '../contexts/ToastContext';
import { AppShell } from '../components/layout/AppShell';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
import { Textarea } from '../components/ui/textarea';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../components/ui/select';
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card';
import {
  ChevronLeft,
  Save,
  Sparkles,
  Globe,
  Smartphone,
  Brain,
  BarChart3,
  Cloud,
  Shield,
  Settings,
  Gamepad2,
  Link2,
  Radio,
  Palette,
  Code2,
  Compass,
  Download,
  FolderUp,
  KeyRound,
  Network,
  Copy,
  Trash2
} from 'lucide-react';

const EDUCATION_LEVELS = [
  'High School',
  'Associate Degree',
  'Bachelor\'s Degree',
  'Master\'s Degree',
  'PhD',
  'Bootcamp',
  'Self-Taught',
  'Other'
];

const SKILL_OPTIONS = [
  { name: 'JavaScript', category: 'Languages' },
  { name: 'Python', category: 'Languages' },
  { name: 'Java', category: 'Languages' },
  { name: 'TypeScript', category: 'Languages' },
  { name: 'C++', category: 'Languages' },
  { name: 'C#', category: 'Languages' },
  { name: 'Go', category: 'Languages' },
  { name: 'Rust', category: 'Languages' },
  { name: 'PHP', category: 'Languages' },
  { name: 'Ruby', category: 'Languages' },
  { name: 'Swift', category: 'Languages' },
  { name: 'Kotlin', category: 'Languages' },

  { name: 'React', category: 'Frontend' },
  { name: 'Vue.js', category: 'Frontend' },
  { name: 'Angular', category: 'Frontend' },
  { name: 'Svelte', category: 'Frontend' },
  { name: 'Next.js', category: 'Frontend' },
  { name: 'HTML/CSS', category: 'Frontend' },
  { name: 'Tailwind CSS', category: 'Frontend' },

  { name: 'Node.js', category: 'Backend' },
  { name: 'Django', category: 'Backend' },
  { name: 'Flask', category: 'Backend' },
  { name: 'Spring Boot', category: 'Backend' },
  { name: 'Express.js', category: 'Backend' },
  { name: 'FastAPI', category: 'Backend' },
  { name: '.NET', category: 'Backend' },

  { name: 'SQL', category: 'Database' },
  { name: 'PostgreSQL', category: 'Database' },
  { name: 'MongoDB', category: 'Database' },
  { name: 'MySQL', category: 'Database' },
  { name: 'Redis', category: 'Database' },
  { name: 'Firebase', category: 'Database' },

  { name: 'AWS', category: 'Cloud/DevOps' },
  { name: 'Azure', category: 'Cloud/DevOps' },
  { name: 'GCP', category: 'Cloud/DevOps' },
  { name: 'Docker', category: 'Cloud/DevOps' },
  { name: 'Kubernetes', category: 'Cloud/DevOps' },
  { name: 'CI/CD', category: 'Cloud/DevOps' },
  { name: 'Git', category: 'Cloud/DevOps' },

  { name: 'Machine Learning', category: 'Data/AI' },
  { name: 'TensorFlow', category: 'Data/AI' },
  { name: 'PyTorch', category: 'Data/AI' },
  { name: 'Data Analysis', category: 'Data/AI' },
  { name: 'Pandas', category: 'Data/AI' },
  { name: 'NumPy', category: 'Data/AI' },
];

const DOMAIN_OPTIONS = [
  { name: 'Web Development', trending: true, icon: Globe },
  { name: 'Mobile Development', trending: true, icon: Smartphone },
  { name: 'AI/Machine Learning', trending: true, icon: Brain },
  { name: 'Data Science', trending: true, icon: BarChart3 },
  { name: 'Cloud Computing', trending: true, icon: Cloud },
  { name: 'Cybersecurity', trending: false, icon: Shield },
  { name: 'DevOps', trending: true, icon: Settings },
  { name: 'Game Development', trending: false, icon: Gamepad2 },
  { name: 'Blockchain', trending: false, icon: Link2 },
  { name: 'IoT', trending: false, icon: Radio },
  { name: 'UI/UX Design', trending: false, icon: Palette },
  { name: 'Full Stack Development', trending: true, icon: Code2 },
];

const Profile = () => {
  const [formData, setFormData] = useState({
    name: '',
    education: '',
    skills: [],
    interests: [],
    goals: '',
    experience: ''
  });
  const [customSkill, setCustomSkill] = useState('');
  const [customInterest, setCustomInterest] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [vaultBusy, setVaultBusy] = useState(false);
  const vaultFolderInputRef = useRef(null);
  const [mcpInfo, setMcpInfo] = useState({ mcp_url: '', keys: [] });
  const [mcpKeyName, setMcpKeyName] = useState('Google / Gemini MCP');
  const [newMcpToken, setNewMcpToken] = useState('');
  const [mcpBusy, setMcpBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const activeTab = searchParams.get('tab') === 'account' ? 'account' : 'profile';
  const toast = useToast();

  useEffect(() => {
    loadProfile();
    loadMcpKeys();
  }, []);

  const loadMcpKeys = async () => {
    try {
      const res = await v1Api.listMcpKeys();
      setMcpInfo({ mcp_url: res?.mcp_url || `${window.location.origin}/mcp`, keys: res?.keys || [] });
    } catch {}
  };

  const handleCreateMcpKey = async () => {
    setMcpBusy(true);
    try {
      const res = await v1Api.createMcpKey(mcpKeyName.trim() || 'Google / Gemini MCP');
      setNewMcpToken(res.token || '');
      setMcpInfo((prev) => ({
        mcp_url: res.mcp_url || prev.mcp_url,
        keys: [res, ...(prev.keys || [])],
      }));
      toast.success('Generated custom MCP key');
    } catch {
      toast.error('Failed to generate MCP key');
    } finally {
      setMcpBusy(false);
    }
  };

  const handleRevokeMcpKey = async (id) => {
    try {
      await v1Api.revokeMcpKey(id);
      setMcpInfo((prev) => ({ ...prev, keys: prev.keys.filter((k) => k.id !== id) }));
      toast.success('Revoked MCP key');
    } catch {
      toast.error('Failed to revoke key');
    }
  };

  const loadProfile = async () => {
    try {
      const data = await v1Api.getProfile();
      if (data && data.profile !== null) {
        const toList = (v) => (Array.isArray(v) ? v : typeof v === 'string' ? v.split(',').map((s) => s.trim()).filter(Boolean) : []);
        setFormData({
          name: data.name || '',
          education: data.education || '',
          skills: toList(data.skills),
          interests: toList(data.interests),
          goals: data.goals || data.target_role || '',
          experience: data.experience || ''
        });
      }
    } catch {
      // ignore initial empty profile
    } finally {
      setLoading(false);
    }
  };

  const toggleSkill = (skillName) => {
    setFormData(prev => ({
      ...prev,
      skills: prev.skills.includes(skillName)
        ? prev.skills.filter(s => s !== skillName)
        : [...prev.skills, skillName]
    }));
  };

  const addCustomSkill = () => {
    if (customSkill.trim() && !formData.skills.includes(customSkill.trim())) {
      setFormData(prev => ({
        ...prev,
        skills: [...prev.skills, customSkill.trim()]
      }));
      setCustomSkill('');
    }
  };

  const toggleInterest = (interestName) => {
    setFormData(prev => ({
      ...prev,
      interests: prev.interests.includes(interestName)
        ? prev.interests.filter(i => i !== interestName)
        : [...prev.interests, interestName]
    }));
  };

  const addCustomInterest = () => {
    if (customInterest.trim() && !formData.interests.includes(customInterest.trim())) {
      setFormData(prev => ({
        ...prev,
        interests: [...prev.interests, customInterest.trim()]
      }));
      setCustomInterest('');
    }
  };

  const handleSubmit = async () => {
    if (!formData.name.trim()) {
      toast.error('Please enter your name');
      return;
    }
    if (!formData.education) {
      toast.error('Please select your education level');
      return;
    }
    if (formData.skills.length === 0) {
      toast.error('Please select at least one skill');
      return;
    }
    if (formData.interests.length === 0) {
      toast.error('Please select at least one career interest');
      return;
    }
    if (!formData.goals.trim()) {
      toast.error('Please enter your career goals');
      return;
    }

    setIsSubmitting(true);
    try {
      if (!getEffectiveUser()) {
        toast.error('You must be logged in to save your profile');
        navigate('/login');
        return;
      }

      const profileData = {
        name: formData.name.trim(),
        education: formData.education,
        skills: formData.skills,
        interests: formData.interests,
        goals: formData.goals.trim(),
        target_role: formData.goals.trim(),
        experience: formData.experience ? formData.experience.trim() : ''
      };

      await v1Api.saveProfile(profileData);

      toast.success('Profile saved successfully!');
      navigate('/dashboard');
    } catch (error) {
      let errorMessage = 'Failed to save profile. ';

      if (error.response) {
        errorMessage += error.response.data.detail || error.response.data.message || 'Please try again.';
      } else if (error.request) {
        errorMessage += 'Unable to reach the server. Please check your connection.';
      } else {
        errorMessage += error.message || 'Please try again.';
      }

      toast.error(errorMessage);
    } finally {
      setIsSubmitting(false);
    }
  };

  const skillsByCategory = SKILL_OPTIONS.reduce((acc, skill) => {
    if (!acc[skill.category]) {
      acc[skill.category] = [];
    }
    acc[skill.category].push(skill.name);
    return acc;
  }, {});

  if (loading) {
    return (
      <AppShell>
        <div className="page-container flex items-center justify-center min-h-[60vh]">
          <div className="w-10 h-10 rounded-full border-2 border-indigo-600 border-t-transparent animate-spin" />
        </div>
      </AppShell>
    );
  }

  const handleExport = async () => {
    setExporting(true);
    try {
      const data = await exportUserData(getEffectiveUser()?.uid);
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'levelup-export.json';
      link.click();
      URL.revokeObjectURL(url);
      toast.success('Exported your data as JSON');
    } catch {
      toast.error('Failed to export data');
    } finally {
      setExporting(false);
    }
  };

  const handleExportVaultZip = async () => {
    setVaultBusy(true);
    try {
      const blob = await v1Api.exportVaultZip();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'levelup-vault.zip';
      link.click();
      URL.revokeObjectURL(url);
      toast.success('Exported full Knowledge Base (.zip)');
    } catch {
      toast.error('Failed to export Knowledge Base');
    } finally {
      setVaultBusy(false);
    }
  };

  const handleExportGraphJson = async () => {
    setVaultBusy(true);
    try {
      const fullGraph = await v1Api.getGraph('all');
      const blob = new Blob([JSON.stringify(fullGraph, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'levelup-knowledge-graph.json';
      link.click();
      URL.revokeObjectURL(url);
      toast.success('Exported Knowledge Graph (.json)');
    } catch {
      toast.error('Failed to export Knowledge Graph');
    } finally {
      setVaultBusy(false);
    }
  };

  const handleImportMdFolder = async (e) => {
    const files = Array.from(e.target.files || []).filter((f) => f.name.endsWith('.md'));
    if (!files.length) return;
    setVaultBusy(true);
    try {
      const payload = await Promise.all(
        files.map(async (f) => ({ file_path: f.webkitRelativePath || f.name, content: await f.text() }))
      );
      const res = await v1Api.syncVaultFiles(payload, false);
      toast.success(`Imported vault: +${res.added} added, ${res.updated} updated`);
    } catch (err) {
      toast.error(err?.response?.data?.detail || 'Vault import failed');
    } finally {
      setVaultBusy(false);
      e.target.value = '';
    }
  };

  return (
    <AppShell>
      <div className="page-container">
        <div className="page-header">
          <p className="page-eyebrow">Account</p>
          <h1 className="page-title">Account & Study Profile</h1>
          <p className="page-subtitle">Manage your self-study profile, target role, and portable data exports</p>
        </div>

        <div className="inline-flex p-1 rounded-2xl bg-secondary/80 border border-border gap-1 mb-6">
          <button
            type="button"
            onClick={() => setSearchParams({}, { replace: true })}
            className={`px-4 py-2 rounded-xl text-xs font-bold transition-all ${
              activeTab === 'profile' ? 'bg-card text-foreground shadow-2xs border border-border' : 'text-muted-foreground hover:text-foreground'
            }`}
          >
            Study Profile
          </button>
          <button
            type="button"
            onClick={() => setSearchParams({ tab: 'account' }, { replace: true })}
            className={`px-4 py-2 rounded-xl text-xs font-bold transition-all ${
              activeTab === 'account' ? 'bg-card text-foreground shadow-2xs border border-border' : 'text-muted-foreground hover:text-foreground'
            }`}
          >
            Data & Account
          </button>
        </div>

      {activeTab === 'account' ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-stretch">
          <div className="card-surface p-6 flex flex-col justify-between gap-4">
            <div className="space-y-1.5">
              <h3 className="text-base font-bold text-foreground">Knowledge Base Backup &amp; Sync</h3>
              <p className="text-xs sm:text-sm text-muted-foreground leading-relaxed">
                Export your entire Knowledge Graph Base (Markdown notes, uploaded images, roadmap, skills, and graph JSON) or import a local `.md` folder.
              </p>
            </div>
            <input
              ref={vaultFolderInputRef}
              id="account-vault-folder-upload"
              type="file"
              multiple
              accept=".md"
              webkitdirectory=""
              className="hidden"
              onChange={handleImportMdFolder}
            />
            <div className="pt-2 flex flex-wrap gap-2">
              <Button type="button" onClick={handleExportVaultZip} disabled={vaultBusy} className="bg-orange-600 hover:bg-orange-700 text-white rounded-xl text-xs">
                <Download className="w-3.5 h-3.5 mr-1.5" />
                {vaultBusy ? 'Working...' : 'Export Whole Base (.zip)'}
              </Button>
              <Button type="button" variant="outline" onClick={handleExportGraphJson} disabled={vaultBusy} className="rounded-xl border-border text-xs">
                <Network className="w-3.5 h-3.5 mr-1.5 text-indigo-500" />
                Export Graph (.json)
              </Button>
              <Button type="button" variant="outline" onClick={() => vaultFolderInputRef.current?.click()} disabled={vaultBusy} className="rounded-xl border-border text-xs">
                <FolderUp className="w-3.5 h-3.5 mr-1.5 text-orange-500" />
                Import .md Folder
              </Button>
            </div>
          </div>

          <div className="card-surface p-6 flex flex-col justify-between gap-4">
            <div className="space-y-1.5">
              <h3 className="text-base font-bold text-foreground">Skills &amp; Tasks Export + Account</h3>
              <p className="text-xs sm:text-sm text-muted-foreground leading-relaxed">
                Signed in as <span className="font-semibold text-foreground">{getEffectiveUser()?.email || 'dev@levelup.local'}</span>. Your skills, roadmap plans, and Cloud Vault stay synced across pages.
              </p>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
              <div className="flex flex-wrap gap-2 text-xs">
                <span className="px-3 py-1 rounded-full bg-secondary border border-border font-semibold text-foreground">
                  {formData.skills.length} Skills Selected
                </span>
                <span className="px-3 py-1 rounded-full bg-secondary border border-border font-semibold text-foreground">
                  {formData.interests.length} Interests
                </span>
              </div>
              <Button type="button" variant="outline" onClick={handleExport} disabled={exporting} className="rounded-xl border-border text-xs">
                <Download className="w-3.5 h-3.5 mr-1.5" />
                {exporting ? 'Exporting...' : 'Export Skills/Tasks (.json)'}
              </Button>
            </div>
          </div>

          <div className="lg:col-span-2 card-surface p-6 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="space-y-1">
                <h3 className="text-base font-bold text-foreground flex items-center gap-2">
                  <KeyRound className="w-4 h-4 text-orange-500" /> Custom MCP Server (Chrome Gemini / Web &amp; Mobile / CLI)
                </h3>
                <p className="text-xs sm:text-sm text-muted-foreground leading-relaxed">
                  Paste your public <code className="px-1 rounded bg-secondary">HTTPS</code> <code className="px-1 rounded bg-secondary">/mcp</code> URL in <strong>gemini.google.com → Connected Apps → Add a custom app</strong> (OAuth 2.1 + PKCE ready), or generate a Bearer key below for Gemini CLI / Antigravity.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {mcpInfo.mcp_url && (
                  <button
                    type="button"
                    onClick={() => { navigator.clipboard?.writeText(mcpInfo.mcp_url); toast.success('Copied MCP endpoint URL'); }}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-secondary border border-border text-xs font-mono text-foreground hover:bg-secondary/80"
                    title="Copy MCP URL"
                  >
                    <span>{mcpInfo.mcp_url}</span>
                    <Copy className="w-3.5 h-3.5 text-muted-foreground" />
                  </button>
                )}
                <button
                  type="button"
                  onClick={async () => {
                    const tok = await getEffectiveIdToken();
                    if (tok) {
                      navigator.clipboard?.writeText(tok);
                      toast.success('Copied session token for OAuth approval');
                    }
                  }}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-secondary/60 border border-border text-xs font-semibold text-foreground hover:bg-secondary"
                  title="Copy your Firebase session token if prompted during production OAuth login"
                >
                  <Copy className="w-3.5 h-3.5 text-orange-500" /> Copy Session Token
                </button>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <Input
                value={mcpKeyName}
                onChange={(e) => setMcpKeyName(e.target.value)}
                placeholder="Client label (e.g. Gemini CLI)"
                className="max-w-xs bg-background border-border text-xs h-9"
              />
              <Button type="button" onClick={handleCreateMcpKey} disabled={mcpBusy} className="bg-orange-600 hover:bg-orange-700 text-white rounded-xl text-xs h-9">
                <KeyRound className="w-3.5 h-3.5 mr-1.5" />
                {mcpBusy ? 'Generating...' : 'Generate MCP Key'}
              </Button>
            </div>

            {newMcpToken && (
              <div className="p-3.5 rounded-2xl bg-secondary/70 border border-orange-500/40 space-y-2 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-foreground">Copy your new Bearer Token (shown once):</span>
                  <button
                    type="button"
                    onClick={() => { navigator.clipboard?.writeText(newMcpToken); toast.success('Token copied'); }}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-orange-600 text-white font-semibold"
                  >
                    <Copy className="w-3 h-3" /> Copy Token
                  </button>
                </div>
                <pre className="p-2.5 rounded-xl bg-card border border-border font-mono text-[11px] overflow-x-auto text-foreground">
{JSON.stringify({
  mcpServers: {
    levelup: {
      httpUrl: mcpInfo.mcp_url || 'http://127.0.0.1:8000/mcp',
      headers: { Authorization: `Bearer ${newMcpToken}` },
    },
  },
}, null, 2)}
                </pre>
              </div>
            )}

            {mcpInfo.keys?.length > 0 && (
              <div className="space-y-1.5 pt-1">
                <span className="text-[11px] font-bold uppercase tracking-wider text-muted-foreground">Active MCP Keys</span>
                <div className="divide-y divide-border rounded-2xl border border-border bg-secondary/20">
                  {mcpInfo.keys.map((k) => (
                    <div key={k.id} className="flex items-center justify-between gap-3 px-3.5 py-2 text-xs">
                      <div className="flex items-center gap-3 min-w-0">
                        <span className="font-semibold text-foreground truncate">{k.name}</span>
                        <span className="font-mono text-muted-foreground">{k.key_prefix}…</span>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleRevokeMcpKey(k.id)}
                        className="p-1.5 rounded-lg text-muted-foreground hover:text-destructive hover:bg-destructive/10 transition-colors"
                        title="Revoke MCP key"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      ) : (
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* Left Column: Basic Info + Goals & Experience + Save */}
        <div className="xl:col-span-5 space-y-6">
          <div className="card-surface p-6 space-y-5">
            <div className="pb-3 border-b border-border">
              <h3 className="text-base font-bold text-foreground">Basic Information</h3>
              <p className="text-xs text-muted-foreground mt-0.5">Your name and education background for roadmap calibration.</p>
            </div>

            <div className="space-y-4">
              <div>
                <Label htmlFor="name" className="text-xs sm:text-sm font-bold text-foreground">Full Name</Label>
                <Input
                  id="name"
                  placeholder="Enter your name"
                  value={formData.name}
                  onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                  className="mt-1.5 bg-background border-border text-foreground placeholder:text-muted-foreground"
                />
              </div>

              <div>
                <Label htmlFor="education" className="text-xs sm:text-sm font-bold text-foreground">Education Level</Label>
                <Select value={formData.education} onValueChange={(value) => setFormData({ ...formData, education: value })}>
                  <SelectTrigger className="mt-1.5 bg-background border-border text-foreground">
                    <SelectValue placeholder="Select your education level" />
                  </SelectTrigger>
                  <SelectContent className="bg-card border-border">
                    {EDUCATION_LEVELS.map((level) => (
                      <SelectItem key={level} value={level} className="text-foreground focus:bg-secondary">
                        {level}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>
          </div>

          <div className="card-surface p-6 space-y-5">
            <div className="pb-3 border-b border-border">
              <h3 className="text-base font-bold text-foreground">Goals & Experience</h3>
              <p className="text-xs text-muted-foreground mt-0.5">Target role, timeline, and key achievements.</p>
            </div>

            <div className="space-y-4">
              <div>
                <Label htmlFor="goals" className="text-xs sm:text-sm font-bold text-foreground">Career Goals</Label>
                <Textarea
                  id="goals"
                  placeholder="What are your career goals? Where do you want to be in 2-3 years?"
                  value={formData.goals}
                  onChange={(e) => setFormData({ ...formData, goals: e.target.value })}
                  className="mt-1.5 min-h-[115px] bg-background border-border text-foreground placeholder:text-muted-foreground"
                />
              </div>

              <div>
                <Label htmlFor="experience" className="text-xs sm:text-sm font-bold text-foreground">Experience (Optional)</Label>
                <Textarea
                  id="experience"
                  placeholder="Tell us about your relevant experience, projects, or achievements..."
                  value={formData.experience}
                  onChange={(e) => setFormData({ ...formData, experience: e.target.value })}
                  className="mt-1.5 min-h-[115px] bg-background border-border text-foreground placeholder:text-muted-foreground"
                />
              </div>
            </div>

            <div className="flex justify-end gap-3 pt-4 border-t border-border">
              <Button
                variant="outline"
                onClick={() => navigate('/dashboard')}
                type="button"
                className="text-xs sm:text-sm px-4 rounded-xl border-border hover:bg-secondary"
              >
                Cancel
              </Button>
              <Button
                onClick={handleSubmit}
                disabled={isSubmitting}
                type="button"
                className="bg-orange-600 hover:bg-orange-700 text-white text-xs sm:text-sm px-6 rounded-xl shadow-xs"
              >
                {isSubmitting ? 'Saving...' : 'Save Changes'}
                <Save className="w-3.5 h-3.5 ml-2" />
              </Button>
            </div>
          </div>
        </div>

        {/* Right Column: Skills & Career Interests */}
        <div className="xl:col-span-7 space-y-6">
          <div className="card-surface p-6 space-y-5">
            <div className="flex items-center justify-between pb-3 border-b border-border">
              <div>
                <h3 className="text-base font-bold text-foreground">Technical Skills</h3>
                <p className="text-xs text-muted-foreground mt-0.5">Select skills you know or are actively building.</p>
              </div>
              {formData.skills.length > 0 && (
                <span className="px-2.5 py-1 rounded-full bg-orange-500/10 text-orange-600 dark:text-orange-400 border border-orange-500/20 text-xs font-bold">
                  {formData.skills.length} selected
                </span>
              )}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {Object.entries(skillsByCategory).map(([category, skills]) => (
                <div key={category} className="p-3.5 rounded-2xl bg-secondary/30 border border-border/70">
                  <h4 className="text-[11px] font-bold text-muted-foreground mb-2.5 uppercase tracking-wider">{category}</h4>
                  <div className="flex flex-wrap gap-1.5">
                    {skills.map((skill) => (
                      <button
                        key={skill}
                        type="button"
                        onClick={() => toggleSkill(skill)}
                        className={`px-2.5 py-1.5 rounded-xl text-xs font-semibold transition-all border ${formData.skills.includes(skill)
                          ? 'bg-orange-600 text-white shadow-2xs border-transparent'
                          : 'bg-card text-foreground/90 hover:bg-secondary border-border'
                          }`}
                      >
                        {skill}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>

            <div className="pt-3 border-t border-border">
              <Label htmlFor="custom-skill-input" className="text-xs font-bold text-foreground">Add Custom Skill</Label>
              <div className="flex gap-2 mt-1.5">
                <Input
                  id="custom-skill-input"
                  placeholder="Type a skill (e.g., GraphQL, Terraform)..."
                  value={customSkill}
                  onChange={(e) => setCustomSkill(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), addCustomSkill())}
                  className="bg-background border-border text-foreground placeholder:text-muted-foreground"
                />
                <Button onClick={addCustomSkill} type="button" variant="outline" className="rounded-xl border-border">Add</Button>
              </div>
            </div>
          </div>

          <div className="card-surface p-6 space-y-5">
            <div className="flex items-center justify-between pb-3 border-b border-border">
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-orange-500" />
                <div>
                  <h3 className="text-base font-bold text-foreground">Career Interests</h3>
                  <p className="text-xs text-muted-foreground mt-0.5">Choose domains for tailored AI roadmaps and project ideas.</p>
                </div>
              </div>
              {formData.interests.length > 0 && (
                <span className="px-2.5 py-1 rounded-full bg-orange-500/10 text-orange-600 dark:text-orange-400 border border-orange-500/20 text-xs font-bold">
                  {formData.interests.length} selected
                </span>
              )}
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2.5">
              {DOMAIN_OPTIONS.map((domain) => {
                const IconComponent = domain.icon;
                const isSelected = formData.interests.includes(domain.name);
                return (
                  <button
                    key={domain.name}
                    type="button"
                    onClick={() => toggleInterest(domain.name)}
                    className={`relative p-3 rounded-2xl text-xs font-semibold transition-all border flex flex-col items-center justify-center gap-1.5 min-h-[82px] ${isSelected
                      ? 'border-orange-500 bg-orange-500/10 text-foreground shadow-2xs ring-1 ring-orange-500/30'
                      : 'border-border bg-secondary/20 hover:bg-secondary/50 hover:border-orange-500/40 text-foreground/90'
                      }`}
                  >
                    {domain.trending && (
                      <span className="absolute top-1.5 right-1.5 px-1.5 py-0.5 rounded-full text-[9px] font-bold bg-orange-500/15 text-orange-600 dark:text-orange-400">
                        Hot
                      </span>
                    )}
                    <IconComponent className={`w-5 h-5 ${isSelected ? 'text-orange-600 dark:text-orange-400' : 'text-muted-foreground'}`} />
                    <span className="text-center leading-tight">{domain.name}</span>
                  </button>
                );
              })}
            </div>

            <div className="pt-3 border-t border-border">
              <Label htmlFor="custom-interest-input" className="text-xs font-bold text-foreground">Add Custom Interest</Label>
              <div className="flex gap-2 mt-1.5">
                <Input
                  id="custom-interest-input"
                  placeholder="Type a domain interest..."
                  value={customInterest}
                  onChange={(e) => setCustomInterest(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), addCustomInterest())}
                  className="bg-background border-border text-foreground placeholder:text-muted-foreground"
                />
                <Button onClick={addCustomInterest} type="button" variant="outline" className="rounded-xl border-border">Add</Button>
              </div>
            </div>
          </div>
        </div>
      </div>
      )}
      </div>
    </AppShell>
  );
};

export default Profile;
