import { useEffect, useMemo, useRef, useState } from 'react';
import { PrimaryButton } from './Buttons';
import SectionHeader from './SectionHeader';
import { useAuth } from '../context/AuthContext';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');

const emptyExperience = {
  company: '',
  role: '',
  location: '',
  dates: '',
  description: '',
};

const emptyProject = {
  name: '',
  technologies: '',
  dates: '',
  description: '',
};

const emptyEducation = {
  degree: '',
  university: '',
  location: '',
  dates: '',
};

const emptyCertification = {
  name: '',
  issuer: '',
  dates: '',
};

const createEmptySkillGroup = (category = '', skills = ['']) => ({
  id: `skill-group-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
  category,
  skills: skills.length ? skills : [''],
});

const createEmptyCustomSection = () => ({
  id: `custom-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
  title: '',
  content: '',
});

const standardSectionOrder = ['experience', 'projects', 'education', 'certifications'];

const sectionLabels = {
  experience: 'Experience',
  projects: 'Projects',
  education: 'Education',
  certifications: 'Certifications',
};

const sampleResume = {
  name: 'Misala Manjunath Reddy',
  email: 'manjunathreddymisala7@gmail.com',
  phone: '+91 8501941915',
  location: 'Bengaluru, India',
  linkedin: 'linkedin.com/in/manjunath-reddy-misala',
  github: 'github.com/Manjunath',
  title: 'Generative AI Engineer',
  summary:
    'Results-driven Generative AI Engineer with hands-on experience designing, developing, and deploying scalable AI solutions using LLMs, RAG pipelines, LangChain, and Azure-native services.',
  skills: [
    'Python',
    'SQL',
    'JavaScript',
    'React',
    'Azure OpenAI',
    'RAG',
    'LangChain',
    'Prompt Engineering',
    'AI Agents',
    'FastAPI',
    'Tailwind CSS',
    'Azure',
    'AWS (EC2)',
    'Git/GitHub',
    'Docker',
    'Communication',
    'Problem Solving',
  ],
  skill_groups: [
    createEmptySkillGroup('Programming Languages', ['Python', 'SQL', 'JavaScript']),
    createEmptySkillGroup('Generative AI', ['Azure OpenAI', 'RAG', 'LangChain', 'Prompt Engineering', 'AI Agents']),
    createEmptySkillGroup('Frontend', ['React', 'Tailwind CSS']),
    createEmptySkillGroup('Cloud & Databases', ['Azure', 'AWS (EC2)']),
    createEmptySkillGroup('Tools & Platforms', ['Git/GitHub', 'Docker']),
    createEmptySkillGroup('Soft Skills', ['Communication', 'Problem Solving']),
  ],
  experience: [
    {
      company: 'Capco (A Wipro Company)',
      role: 'Associate Generative AI Engineer',
      location: 'Bengaluru, India',
      dates: 'May 2025 - Present',
      description:
        'Designed, developed, and deployed production-grade Generative AI chatbots on Azure using Azure AI Search, Azure Blob Storage, Retrieval-Augmented Generation (RAG), and GPT-based LLMs. Built a DPDPA compliance chatbot providing conversational regulatory guidance. Implemented semantic search and vector retrieval pipelines to improve response accuracy and contextual grounding. Collaborated with stakeholders to deliver secure, cloud-native AI solutions for enterprise use cases.',
    },
    {
      company: 'Capco (A Wipro Company)',
      role: 'Generative AI Intern',
      location: 'Bengaluru, India',
      dates: 'Aug 2024 - May 2025',
      description:
        'Developed an ESG-focused Generative AI chatbot using RAG and LangChain to deliver real-time insights from sustainability reports. Built an AI-powered resume screening solution leveraging LLMs and NLP. Designed synthetic data generation workflows to support greenwashing detection and sustainability analytics.',
    },
  ],
  projects: [
    {
      name: 'LLM-Powered AI Career Guidance Chatbot',
      technologies: 'LLMs, AI Agents, Python, React, REST APIs',
      dates: 'Jan 2025 - Present',
      description:
        'Developing an LLM-powered chatbot using multi-agent architectures to provide personalized career guidance, learning roadmaps, and skill recommendations. Building an interactive React frontend for real-time chat and roadmap visualization. Implementing a Python backend for prompt engineering, agent logic, and API integrations.',
    },
    {
      name: 'Resume Screening Genie',
      technologies: 'LLaMA, NLP, PyPDF, Streamlit',
      dates: 'Dec 2024 - Mar 2025',
      description:
        'Developed an AI-powered resume screening application using LLMs and NLP to automate candidate shortlisting. Implemented resume parsing and semantic analysis to generate structured candidate insights. Built a Streamlit interface for efficient recruiter workflows.',
    },
  ],
  education: [
    {
      degree: 'Bachelor of Technology - Artificial Intelligence & Machine Learning',
      university: 'Dayananda Sagar University',
      location: 'Bengaluru, India',
      dates: '2021 - 2025',
    },
  ],
  certifications: [
    {
      name: 'Azure AI Engineer Associate',
      issuer: 'Microsoft',
      dates: 'Valid until 2027',
    },
    {
      name: 'Databricks Certified Generative AI Engineer - Associate',
      issuer: 'Databricks',
      dates: 'Valid until 2027',
    },
  ],
  custom_sections: [],
  section_order: [...standardSectionOrder],
};

const workflowSteps = [
  'Enter your resume details in the form.',
  'Azure OpenAI rewrites the content for ATS optimization.',
  'The backend generates DOCX, PDF, and PPTX files instantly.',
  'Download the files directly from short-lived secure URLs.',
];

const fallbackResumeTemplates = [
  {
    id: 'classic-ats',
    name: 'Classic ATS',
    engine: 'latex',
    ats_level: 'high',
    best_for: ['freshers', 'general software roles', 'backend', 'frontend'],
    output_formats: ['pdf', 'tex'],
    default_section_order: ['summary', 'skills', 'experience', 'projects', 'education', 'certifications', 'custom_sections'],
    is_ready: true,
    status: 'ready',
    reason: '',
  },
  {
    id: 'modern-ats-latex',
    name: 'Modern ATS LaTeX',
    engine: 'latex',
    ats_level: 'high',
    best_for: ['software engineers', 'AI engineers', 'data roles'],
    output_formats: ['pdf', 'tex'],
    default_section_order: ['summary', 'skills', 'projects', 'experience', 'education', 'certifications', 'custom_sections'],
    is_ready: false,
    status: 'not_ready',
    reason: 'Template code pending.',
  },
  {
    id: 'fresher-project-first',
    name: 'Fresher Project First',
    engine: 'latex',
    ats_level: 'high',
    best_for: ['students', 'freshers', 'internships'],
    output_formats: ['pdf', 'tex'],
    default_section_order: ['summary', 'skills', 'projects', 'education', 'certifications', 'experience', 'custom_sections'],
    is_ready: true,
    status: 'ready',
    reason: '',
  },
  {
    id: 'experienced-impact',
    name: 'Experienced Impact',
    engine: 'docx',
    ats_level: 'high',
    best_for: ['experienced developers', 'senior engineers'],
    output_formats: ['docx', 'pdf'],
    default_section_order: ['summary', 'skills', 'experience', 'projects', 'education', 'certifications', 'custom_sections'],
    is_ready: true,
    status: 'fallback',
    reason: '',
  },
  {
    id: 'academic-cv',
    name: 'Academic CV',
    engine: 'latex',
    ats_level: 'medium',
    best_for: ['research', 'MS', 'PhD', 'academic'],
    output_formats: ['pdf', 'tex'],
    default_section_order: ['summary', 'education', 'projects', 'publications', 'experience', 'skills', 'certifications', 'custom_sections'],
    is_ready: true,
    status: 'ready',
    reason: '',
  },
  {
    id: 'fresher-ats-latex',
    name: 'Fresher ATS LaTeX',
    engine: 'latex',
    ats_level: 'high',
    best_for: ['freshers', 'students', 'internships'],
    output_formats: ['pdf', 'tex'],
    default_section_order: ['summary', 'skills', 'projects', 'education', 'certifications', 'experience', 'custom_sections'],
    is_ready: true,
    status: 'ready',
    reason: '',
  },
  {
    id: 'experienced-impact-latex',
    name: 'Experienced Impact LaTeX',
    engine: 'latex',
    ats_level: 'high',
    best_for: ['experienced developers', 'senior engineers', 'product companies'],
    output_formats: ['pdf', 'tex'],
    default_section_order: ['summary', 'skills', 'experience', 'projects', 'education', 'certifications', 'custom_sections'],
    is_ready: true,
    status: 'ready',
    reason: '',
  },
];

function SectionCard({ title, description, children, action }) {
  return (
    <div className="rounded-[28px] border border-slate-700/70 bg-[linear-gradient(180deg,rgba(15,23,42,0.92)_0%,rgba(10,18,34,0.96)_100%)] p-6 shadow-[0_24px_70px_rgba(2,6,23,0.45)]">
      <div className="flex flex-col gap-3 border-b border-slate-700/70 pb-5 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h3 className="text-lg font-bold tracking-tight text-white">{title}</h3>
          {description ? <p className="mt-1 text-sm leading-6 text-slate-300">{description}</p> : null}
        </div>
        {action}
      </div>
      <div className="mt-5 space-y-4">{children}</div>
    </div>
  );
}

function Field({ label, children, hint }) {
  return (
    <label className="block">
      <span className="text-sm font-semibold text-slate-200">{label}</span>
      {hint ? <span className="mt-1 block text-xs leading-5 text-slate-400">{hint}</span> : null}
      <div className="mt-2">{children}</div>
    </label>
  );
}

function TextInput({ value, onChange, placeholder = '', type = 'text' }) {
  return (
    <input
      type={type}
      value={value}
      onChange={onChange}
      placeholder={placeholder}
      className="w-full rounded-2xl border border-slate-700/80 bg-slate-950/60 px-4 py-3 text-sm text-slate-100 shadow-sm outline-none transition placeholder:text-slate-500 focus:border-sky-400 focus:bg-slate-950/80 focus:ring-4 focus:ring-sky-500/10"
    />
  );
}

function TextArea({ value, onChange, placeholder = '', rows = 4 }) {
  return (
    <textarea
      rows={rows}
      value={value}
      onChange={onChange}
      placeholder={placeholder}
      className="w-full rounded-2xl border border-slate-700/80 bg-slate-950/60 px-4 py-3 text-sm leading-6 text-slate-100 shadow-sm outline-none transition placeholder:text-slate-500 focus:border-sky-400 focus:bg-slate-950/80 focus:ring-4 focus:ring-sky-500/10"
    />
  );
}

function MiniButton({ children, onClick, danger = false }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`inline-flex items-center justify-center rounded-full px-4 py-2 text-xs font-semibold transition ${danger ? 'border border-rose-500/30 bg-rose-500/10 text-rose-200 hover:bg-rose-500/20' : 'border border-slate-700 bg-slate-900/80 text-slate-200 hover:border-sky-400/35 hover:bg-slate-900 hover:text-sky-200'}`}
    >
      {children}
    </button>
  );
}

function DownloadLink({ href, label }) {
  return (
    <a
      href={href}
      className="inline-flex items-center justify-center rounded-full border border-slate-700 bg-slate-900/80 px-5 py-3 text-sm font-semibold text-slate-100 shadow-sm transition hover:-translate-y-0.5 hover:border-sky-400/35 hover:text-sky-200 hover:shadow-md"
      target="_blank"
      rel="noreferrer"
    >
      {label}
    </a>
  );
}

function AtsCheck({ label, value }) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-2xl border border-slate-700/70 bg-slate-950/55 px-4 py-3">
      <span className="text-sm text-slate-300">{label}</span>
      <span className={`text-xs font-bold uppercase tracking-[0.16em] ${value ? 'text-emerald-300' : 'text-amber-300'}`}>
        {value ? 'Detected' : 'Review'}
      </span>
    </div>
  );
}

function normalizeArray(items, type) {
  if (type === 'experience') {
    return items
      .filter((item) => item.company.trim() || item.role.trim() || item.description.trim())
      .map((item) => ({
        company: item.company.trim(),
        role: item.role.trim(),
        location: item.location.trim(),
        dates: item.dates.trim(),
        description: item.description.trim(),
      }));
  }

  if (type === 'projects') {
    return items
      .filter((item) => item.name.trim() || item.description.trim())
      .map((item) => ({
        name: item.name.trim(),
        technologies: item.technologies
          .split(',')
          .map((value) => value.trim())
          .filter(Boolean),
        dates: item.dates.trim(),
        description: item.description.trim(),
      }));
  }

  if (type === 'education') {
    return items
      .filter((item) => item.degree.trim() || item.university.trim())
      .map((item) => ({
        degree: item.degree.trim(),
        university: item.university.trim(),
        location: item.location.trim(),
        dates: item.dates.trim(),
      }));
  }

  return items
    .filter((item) => item.name.trim())
    .map((item) => ({
      name: item.name.trim(),
      issuer: item.issuer.trim(),
      dates: item.dates.trim(),
    }));
}

function resolveUrl(path) {
  if (!path) return '#';
  if (path.startsWith('http://') || path.startsWith('https://')) return path;
  return `${API_BASE_URL}${path.startsWith('/') ? path : `/${path}`}`;
}

function inferSkillCategory(skill) {
  const value = skill.toLowerCase();
  if (['python', 'sql', 'javascript', 'java', 'typescript', 'go', 'c++', 'c#'].some((keyword) => value.includes(keyword))) {
    return 'Programming Languages';
  }
  if (['llm', 'rag', 'langchain', 'prompt', 'openai', 'agent', 'embedding', 'vector'].some((keyword) => value.includes(keyword))) {
    return 'Generative AI';
  }
  if (['tensorflow', 'pytorch', 'keras', 'scikit', 'hugging face', 'transformer', 'opencv'].some((keyword) => value.includes(keyword))) {
    return 'AI/ML Frameworks & Libraries';
  }
  if (['nlp', 'computer vision', 'deep learning', 'machine learning', 'time series'].some((keyword) => value.includes(keyword))) {
    return 'Machine Learning Areas';
  }
  if (['azure', 'aws', 'gcp', 'ec2', 'mysql', 'postgres', 'mongodb', 'sqlite', 'database'].some((keyword) => value.includes(keyword))) {
    return 'Cloud & Databases';
  }
  if (['react', 'html', 'css', 'tailwind', 'frontend', 'next.js', 'vue'].some((keyword) => value.includes(keyword))) {
    return 'Frontend';
  }
  if (['git', 'github', 'docker', 'streamlit', 'jupyter', 'colab', 'vscode', 'bitbucket', 'power bi'].some((keyword) => value.includes(keyword))) {
    return 'Tools & Platforms';
  }
  if (['windows', 'linux', 'macos', 'ubuntu'].some((keyword) => value.includes(keyword))) {
    return 'Operating Systems';
  }
  if (['communication', 'problem solving', 'stakeholder', 'time management', 'leadership', 'collaboration'].some((keyword) => value.includes(keyword))) {
    return 'Soft Skills';
  }
  return 'Technical Skills';
}

function flattenSkillGroups(skillGroups = []) {
  const seen = new Set();
  const flattened = [];
  skillGroups.forEach((group) => {
    (group.skills || []).forEach((skill) => {
      const item = String(skill || '').trim();
      if (!item) return;
      const key = item.toLowerCase();
      if (seen.has(key)) return;
      seen.add(key);
      flattened.push(item);
    });
  });
  return flattened;
}

function normalizeSkillGroups(skillGroups = []) {
  const normalized = skillGroups
    .map((group) => ({
      id: group.id || `skill-upload-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      category: group.category || '',
      skills: (Array.isArray(group.items) ? group.items : Array.isArray(group.skills) ? group.skills : [])
        .map((skill) => String(skill || '').trim())
        .filter(Boolean),
    }))
    .filter((group) => group.category.trim() || group.skills.length);

  if (!normalized.length) {
    return [createEmptySkillGroup('Programming Languages')];
  }

  return normalized.map((group) => ({
    ...group,
    skills: group.skills.length ? group.skills : [''],
  }));
}

function inferSkillGroupsFromSkills(skills = []) {
  const orderedGroups = [];
  const groupMap = new Map();

  skills.filter(Boolean).forEach((skill) => {
    const category = inferSkillCategory(skill);
    if (!groupMap.has(category)) {
      const group = createEmptySkillGroup(category, []);
      groupMap.set(category, group);
      orderedGroups.push(group);
    }
    groupMap.get(category).skills.push(skill);
  });

  return normalizeSkillGroups(orderedGroups);
}

const emptyForm = {
  name: '', email: '', phone: '', location: '', linkedin: '', github: '',
  title: '', summary: '', skills: [], skill_groups: [createEmptySkillGroup('Programming Languages')],
  experience: [{ ...emptyExperience }],
  projects: [{ ...emptyProject }],
  education: [{ ...emptyEducation }],
  certifications: [{ ...emptyCertification }],
  custom_sections: [],
  section_order: [...standardSectionOrder],
};

function ensureExperience(items = []) {
  if (!items.length) return [{ ...emptyExperience }];
  return items.map((item) => ({
    company: item.company || '',
    role: item.role || '',
    location: item.location || '',
    dates: item.dates || '',
    description: item.description || '',
  }));
}

function ensureProjects(items = []) {
  if (!items.length) return [{ ...emptyProject }];
  return items.map((item) => ({
    name: item.name || '',
    technologies: Array.isArray(item.technologies) ? item.technologies.join(', ') : item.technologies || '',
    dates: item.dates || '',
    description: item.description || '',
  }));
}

function ensureEducation(items = []) {
  if (!items.length) return [{ ...emptyEducation }];
  return items.map((item) => ({
    degree: item.degree || '',
    university: item.university || '',
    location: item.location || '',
    dates: item.dates || '',
  }));
}

function ensureCertifications(items = []) {
  if (!items.length) return [{ ...emptyCertification }];
  return items.map((item) => ({
    name: item.name || '',
    issuer: item.issuer || '',
    dates: item.dates || '',
  }));
}

function normalizeCustomSections(sections = []) {
  return sections.map((section, index) => ({
    id: section.id || `custom-upload-${Date.now()}-${index}`,
    title: section.title || '',
    content: section.content || '',
  }));
}

function buildFormFromResumeData(data = {}) {
  const customSections = normalizeCustomSections(data.custom_sections || []);
  const customIds = customSections.map((section) => section.id);
  const incomingOrder = Array.isArray(data.section_order) ? data.section_order : [];
  const section_order = [...incomingOrder.filter((sectionId) => standardSectionOrder.includes(sectionId) || customIds.includes(sectionId))];

  standardSectionOrder.forEach((sectionId) => {
    if (!section_order.includes(sectionId)) {
      section_order.push(sectionId);
    }
  });
  customIds.forEach((sectionId) => {
    if (!section_order.includes(sectionId)) {
      section_order.push(sectionId);
    }
  });

  return {
    name: data.name || '',
    email: data.email || '',
    phone: data.phone || '',
    location: data.location || '',
    linkedin: data.linkedin || '',
    github: data.github || '',
    title: data.title || '',
    summary: data.summary || '',
    skills: Array.isArray(data.skills) ? data.skills.filter(Boolean) : [],
    skill_groups: Array.isArray(data.skill_groups) && data.skill_groups.length
      ? normalizeSkillGroups(data.skill_groups)
      : inferSkillGroupsFromSkills(Array.isArray(data.skills) ? data.skills.filter(Boolean) : []),
    experience: ensureExperience(data.experience || []),
    projects: ensureProjects(data.projects || []),
    education: ensureEducation(data.education || []),
    certifications: ensureCertifications(data.certifications || []),
    custom_sections: customSections,
    section_order,
  };
}

const sectionToTab = {
  name: 0,
  email: 0,
  phone: 0,
  location: 0,
  linkedin: 0,
  github: 0,
  title: 0,
  summary: 0,
  skills: 0,
  experience: 1,
  projects: 2,
  education: 3,
  certifications: 4,
  custom_sections: 5,
};

function prettifyBackendMessage(rawMessage, label) {
  if (!rawMessage) return `${label} is invalid.`;
  if (rawMessage.includes('String should have at least')) {
    const count = rawMessage.match(/at least\s+(\d+)/)?.[1];
    return `${label} must be at least ${count || 'required'} characters.`;
  }
  if (rawMessage.includes('String should have at most')) {
    const count = rawMessage.match(/at most\s+(\d+)/)?.[1];
    return `${label} must be at most ${count || 'allowed'} characters.`;
  }
  if (rawMessage.toLowerCase().includes('field required')) {
    return `${label} is required.`;
  }
  return `${label}: ${rawMessage}`;
}

function parseValidationDetail(detail) {
  if (!Array.isArray(detail)) return null;

  const friendlyMessages = [];
  const inlineErrors = {};
  let firstTab = null;

  for (const issue of detail) {
    const loc = Array.isArray(issue?.loc) ? issue.loc : [];
    const path = loc.filter((part) => part !== 'body');
    const section = path[0];
    const field = typeof path[path.length - 1] === 'string' ? path[path.length - 1] : section;

    if (!section || typeof section !== 'string') continue;

    const label = field
      ? field.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
      : 'Field';

    const message = prettifyBackendMessage(issue?.msg || '', label);
    friendlyMessages.push(message);

    // Show inline errors for top-level personal fields and skills.
    if (['name', 'email', 'phone', 'title', 'summary', 'skills', 'skill_groups'].includes(section)) {
      inlineErrors[section] = message;
    }

    if (firstTab === null && sectionToTab[section] !== undefined) {
      firstTab = sectionToTab[section];
    }
  }

  return {
    message: friendlyMessages.length
      ? friendlyMessages.join(' ')
      : 'Please check the highlighted fields and try again.',
    inlineErrors,
    firstTab,
  };
}

function ResumeBuilderSection({ embedded = false }) {
  const { isAuthenticated, requireLogin, authorizedFetch } = useAuth();
  const [formData, setFormData] = useState(emptyForm);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isParsingResume, setIsParsingResume] = useState(false);
  const [error, setError] = useState('');
  const [parseStatus, setParseStatus] = useState('');
  const [fieldErrors, setFieldErrors] = useState({});
  const [showGeneratedPanel, setShowGeneratedPanel] = useState(false);
  const [hideFormAfterGenerate, setHideFormAfterGenerate] = useState(false);
  const [downloads, setDownloads] = useState(null);
  const [templates, setTemplates] = useState(fallbackResumeTemplates);
  const [selectedTemplateId, setSelectedTemplateId] = useState('classic-ats');
  const [outputFormat, setOutputFormat] = useState('docx_pdf');
  const [atsReport, setAtsReport] = useState(null);
  const [templateWarnings, setTemplateWarnings] = useState([]);
  const [activeTab, setActiveTab] = useState(0);
  const [agentSessionId, setAgentSessionId] = useState('');
  const [agentStage, setAgentStage] = useState('');
  const [agentFocusField, setAgentFocusField] = useState('');
  const [agentReviewUnlocked, setAgentReviewUnlocked] = useState(false);
  const [showAgentPanel, setShowAgentPanel] = useState(true);
  const [agentInput, setAgentInput] = useState('');
  const [agentMessages, setAgentMessages] = useState([]);
  const [agentQuickActions, setAgentQuickActions] = useState([]);
  const [agentSuggestedSkills, setAgentSuggestedSkills] = useState([]);
  const [isAgentLoading, setIsAgentLoading] = useState(false);
  const [editingAgentMessage, setEditingAgentMessage] = useState(null);
  const [agentEditValue, setAgentEditValue] = useState('');
  const [isSavingAgentEdit, setIsSavingAgentEdit] = useState(false);
  const [showResumeReview, setShowResumeReview] = useState(true);
  const uploadInputRef = useRef(null);
  const agentInputRef = useRef(null);

  const tabs = ['Personal Info', 'Experience', 'Projects', 'Education', 'Certifications', 'Custom Sections'];
  const selectedTemplate = useMemo(
    () => templates.find((template) => template.id === selectedTemplateId) || templates[0] || fallbackResumeTemplates[0],
    [templates, selectedTemplateId],
  );
  const selectedTemplateCodePending = useMemo(
    () =>
      !selectedTemplate?.is_ready ||
      selectedTemplate?.status === 'not_ready' ||
      String(selectedTemplate?.reason || '').toLowerCase().includes('template code pending'),
    [selectedTemplate],
  );
  const selectedTemplateWarning = useMemo(
    () => selectedTemplate?.reason || 'Selected template is not ready yet.',
    [selectedTemplate],
  );

  const payload = useMemo(
    () => ({
      ...formData,
      name: formData.name.trim(),
      email: formData.email.trim(),
      phone: formData.phone.trim(),
      location: formData.location.trim(),
      linkedin: formData.linkedin.trim(),
      github: formData.github.trim(),
      title: formData.title.trim(),
      summary: formData.summary.trim(),
      skill_groups: formData.skill_groups
        .map((group) => ({
          category: group.category.trim(),
          items: group.skills.map((skill) => skill.trim()).filter(Boolean),
        }))
        .filter((group) => group.category && group.items.length),
      skills: flattenSkillGroups(formData.skill_groups),
      experience: normalizeArray(formData.experience, 'experience'),
      projects: normalizeArray(formData.projects, 'projects'),
      education: normalizeArray(formData.education, 'education'),
      certifications: normalizeArray(formData.certifications, 'certifications'),
      custom_sections: formData.custom_sections
        .filter((section) => section.title.trim() || section.content.trim())
        .map((section) => ({
          id: section.id,
          title: section.title.trim(),
          content: section.content.trim(),
        })),
      template_id: selectedTemplateId,
      output_format: outputFormat,
      section_order: selectedTemplate?.default_section_order?.length
        ? selectedTemplate.default_section_order
        : formData.section_order.filter(
          (sectionId) =>
            standardSectionOrder.includes(sectionId) ||
            formData.custom_sections.some((section) => section.id === sectionId),
        ),
      verify_ats: true,
    }),
    [formData, selectedTemplate, selectedTemplateId, outputFormat],
  );

  const updateField = (field, value) => {
    setFormData((current) => ({ ...current, [field]: value }));
  };

  const updateSkillGroup = (groupId, field, value) => {
    setFormData((current) => ({
      ...current,
      skill_groups: current.skill_groups.map((group) =>
        group.id === groupId ? { ...group, [field]: value } : group,
      ),
    }));
  };

  const updateSkillItem = (groupId, skillIndex, value) => {
    setFormData((current) => ({
      ...current,
      skill_groups: current.skill_groups.map((group) =>
        group.id === groupId
          ? {
              ...group,
              skills: group.skills.map((skill, index) => (index === skillIndex ? value : skill)),
            }
          : group,
      ),
    }));
  };

  const addSkillGroup = () => {
    setFormData((current) => ({
      ...current,
      skill_groups: [...current.skill_groups, createEmptySkillGroup()],
    }));
  };

  const removeSkillGroup = (groupId) => {
    setFormData((current) => ({
      ...current,
      skill_groups:
        current.skill_groups.length > 1
          ? current.skill_groups.filter((group) => group.id !== groupId)
          : [createEmptySkillGroup('Programming Languages')],
    }));
  };

  const addSkillToGroup = (groupId) => {
    setFormData((current) => ({
      ...current,
      skill_groups: current.skill_groups.map((group) =>
        group.id === groupId ? { ...group, skills: [...group.skills, ''] } : group,
      ),
    }));
  };

  const removeSkillFromGroup = (groupId, skillIndex) => {
    setFormData((current) => ({
      ...current,
      skill_groups: current.skill_groups.map((group) =>
        group.id === groupId
          ? {
              ...group,
              skills: group.skills.length > 1
                ? group.skills.filter((_, index) => index !== skillIndex)
                : [''],
            }
          : group,
      ),
    }));
  };

  const updateNestedField = (section, index, field, value) => {
    setFormData((current) => ({
      ...current,
      [section]: current[section].map((item, itemIndex) =>
        itemIndex === index ? { ...item, [field]: value } : item,
      ),
    }));
  };

  const addItem = (section, template) => {
    setFormData((current) => ({
      ...current,
      [section]: [...current[section], { ...template }],
    }));
  };

  const removeItem = (section, index) => {
    setFormData((current) => ({
      ...current,
      [section]: current[section].filter((_, itemIndex) => itemIndex !== index),
    }));
  };

  const addCustomSection = () => {
    const newSection = createEmptyCustomSection();
    setFormData((current) => ({
      ...current,
      custom_sections: [...current.custom_sections, newSection],
      section_order: [...current.section_order, newSection.id],
    }));
    setActiveTab(5);
  };

  const updateCustomSection = (id, field, value) => {
    setFormData((current) => ({
      ...current,
      custom_sections: current.custom_sections.map((section) =>
        section.id === id ? { ...section, [field]: value } : section,
      ),
    }));
  };

  const removeCustomSection = (id) => {
    setFormData((current) => ({
      ...current,
      custom_sections: current.custom_sections.filter((section) => section.id !== id),
      section_order: current.section_order.filter((sectionId) => sectionId !== id),
    }));
  };

  const moveCustomSection = (id, direction) => {
    setFormData((current) => {
      const currentIndex = current.section_order.indexOf(id);
      if (currentIndex === -1) return current;
      const targetIndex = direction === 'up' ? currentIndex - 1 : currentIndex + 1;
      if (targetIndex < 0 || targetIndex >= current.section_order.length) return current;

      const nextOrder = [...current.section_order];
      [nextOrder[currentIndex], nextOrder[targetIndex]] = [nextOrder[targetIndex], nextOrder[currentIndex]];
      return { ...current, section_order: nextOrder };
    });
  };

  const getSectionDisplayName = (sectionId) => {
    if (sectionLabels[sectionId]) return sectionLabels[sectionId];
    const customSection = formData.custom_sections.find((section) => section.id === sectionId);
    return customSection?.title?.trim() || 'Untitled Custom Section';
  };

  const resetForm = () => {
    setFormData(emptyForm);
    setDownloads(null);
    setAtsReport(null);
    setTemplateWarnings([]);
    setError('');
    setParseStatus('');
    setFieldErrors({});
    setActiveTab(0);
    setShowGeneratedPanel(false);
    setHideFormAfterGenerate(false);
    setAgentFocusField('');
    setAgentReviewUnlocked(false);
    setShowAgentPanel(true);
    setShowResumeReview(true);
    setEditingAgentMessage(null);
    setAgentEditValue('');
  };

  const syncAgentResponse = (response, { appendAssistant = true } = {}) => {
    setAgentStage(response.stage || '');
    setAgentFocusField(response.focus_field || '');
    setAgentQuickActions(response.quick_actions || []);
    setAgentSuggestedSkills(response.suggested_skills || []);
    setFormData(buildFormFromResumeData(response.draft_resume || {}));
    if (appendAssistant && response.assistant_message) {
      setAgentMessages((current) => [...current, { role: 'assistant', content: response.assistant_message }]);
    }
    if (typeof response.focus_field === 'string' && sectionToTab[response.focus_field] !== undefined) {
      setActiveTab(sectionToTab[response.focus_field]);
    }
    if (!response.completed) {
      setAgentReviewUnlocked(false);
    }
    if (Array.isArray(response.warnings) && response.warnings.length) {
      setParseStatus(response.warnings.join(' '));
    }
  };

  const startAgentSession = async ({ forceNew = false } = {}) => {
    if (!isAuthenticated || isAgentLoading) return agentSessionId || '';
    if (agentSessionId && !forceNew) return agentSessionId;

    setIsAgentLoading(true);
    setError('');
    try {
      const response = await authorizedFetch(`${API_BASE_URL}/api/v1/resume-agent/start`, {
        method: 'POST',
      });

      if (!response.ok) {
        let message = 'Could not start the guided resume builder.';
        try {
          const errorPayload = await response.json();
          if (typeof errorPayload.detail === 'string') {
            message = errorPayload.detail;
          }
        } catch {
          // ignore JSON parse failures
        }
        throw new Error(message);
      }

      const data = await response.json();
      setAgentSessionId(data.session_id);
      setAgentReviewUnlocked(false);
      setShowAgentPanel(true);
      setAgentMessages([{ role: 'assistant', content: data.assistant_message }]);
      syncAgentResponse(data, { appendAssistant: false });
      return data.session_id;
    } catch (requestError) {
      setError(requestError.message || 'Something went wrong while starting the resume agent.');
      return '';
    } finally {
      setIsAgentLoading(false);
    }
  };

  const handleResetResumeBuilder = async () => {
    if (!isAuthenticated || isAgentLoading || isParsingResume || isSubmitting) return;

    resetForm();
    setAgentSessionId('');
    setAgentStage('');
    setAgentFocusField('');
    setAgentReviewUnlocked(false);
    setShowAgentPanel(true);
    setAgentInput('');
    setAgentMessages([]);
    setAgentQuickActions([]);
    setAgentSuggestedSkills([]);

    await startAgentSession({ forceNew: true });
  };

  useEffect(() => {
    if (isAuthenticated && !agentSessionId) {
      startAgentSession();
    }
  }, [isAuthenticated, agentSessionId]);

  useEffect(() => {
    if (!isAuthenticated) {
      setAgentSessionId('');
      setAgentStage('');
      setAgentFocusField('');
      setAgentReviewUnlocked(false);
      setShowAgentPanel(true);
      setAgentMessages([]);
      setAgentQuickActions([]);
      setAgentSuggestedSkills([]);
    }
  }, [isAuthenticated]);

  useEffect(() => {
    let ignore = false;
    const loadTemplates = async () => {
      try {
        const response = await authorizedFetch(`${API_BASE_URL}/api/v1/resumes/templates`);
        if (!response.ok) throw new Error('Template registry unavailable');
        const data = await response.json();
        if (ignore) return;
        const nextTemplates = data.templates?.length ? data.templates : fallbackResumeTemplates;
        const nextRecommendedId = data.recommended_template_id || 'classic-ats';
        const currentTemplate = nextTemplates.find((template) => template.id === selectedTemplateId);
        const recommendedTemplate = nextTemplates.find((template) => template.id === nextRecommendedId);
        const firstReadyTemplate = nextTemplates.find((template) => template.is_ready);
        setTemplates(nextTemplates);
        if (!currentTemplate?.is_ready) {
          setSelectedTemplateId(
            recommendedTemplate?.is_ready
              ? nextRecommendedId
              : firstReadyTemplate?.id || nextRecommendedId,
          );
        }
      } catch {
        if (!ignore) {
          setTemplates(fallbackResumeTemplates);
        }
      }
    };

    loadTemplates();
    return () => {
      ignore = true;
    };
  }, [authorizedFetch, selectedTemplateId]);

  useEffect(() => {
    if (!selectedTemplate) return;
    if (selectedTemplate.engine === 'latex') {
      setOutputFormat((current) => (current === 'both' ? current : 'latex_pdf'));
    } else if (outputFormat === 'latex_pdf') {
      setOutputFormat('docx_pdf');
    }

    if (selectedTemplateCodePending) {
      setTemplateWarnings([selectedTemplateWarning]);
      return;
    }
    setTemplateWarnings([]);
  }, [selectedTemplate, selectedTemplateCodePending, selectedTemplateWarning, outputFormat]);

  const sendAgentMessage = async (message) => {
    const trimmed = message.trim();
    if (!trimmed || !agentSessionId) return;

    setAgentMessages((current) => [...current, {
      role: 'user',
      content: trimmed,
      focusField: agentFocusField,
    }]);
    setAgentInput('');
    setIsAgentLoading(true);
    setError('');

    try {
      const response = await authorizedFetch(`${API_BASE_URL}/api/v1/resume-agent/message`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          session_id: agentSessionId,
          message: trimmed,
        }),
      });

      if (!response.ok) {
        let messageText = 'Resume agent could not process your reply.';
        try {
          const errorPayload = await response.json();
          if (typeof errorPayload.detail === 'string') {
            messageText = errorPayload.detail;
          }
        } catch {
          // ignore JSON parse failures
        }
        throw new Error(messageText);
      }

      const data = await response.json();
      syncAgentResponse(data);
    } catch (requestError) {
      setError(requestError.message || 'Something went wrong while talking to the resume agent.');
    } finally {
      setIsAgentLoading(false);
    }
  };

  const handleAgentSubmit = async (event) => {
    event.preventDefault();
    if (!isAuthenticated) {
      requireLogin('Please login to continue with Resume Builder.');
      return;
    }
    await sendAgentMessage(agentInput);
  };

  const handleAgentQuickAction = async (action) => {
    if (!isAuthenticated) {
      requireLogin('Please login to continue with Resume Builder.');
      return;
    }
    if (action === 'Upload Old Resume') {
      uploadInputRef.current?.click();
      return;
    }
    if (action === 'Review Form') {
      setAgentReviewUnlocked(true);
      setActiveTab(0);
      return;
    }
    if (action === 'Edit') {
      const currentValue = formData?.[agentFocusField];
      const editableValue = Array.isArray(currentValue)
        ? currentValue.every((item) => typeof item === 'string')
          ? currentValue.join(', ')
          : (() => {
            const latestPrompt = [...agentMessages]
              .reverse()
              .find((entry) => entry.role === 'assistant')?.content || '';
            return latestPrompt.match(/:\s*([\s\S]*?)\.\s*Is this correct\?/i)?.[1]?.trim() || '';
          })()
        : typeof currentValue === 'string'
          ? currentValue
          : '';
      setAgentInput(editableValue);
      window.requestAnimationFrame(() => {
        agentInputRef.current?.focus();
        agentInputRef.current?.select();
      });
      return;
    }
    await sendAgentMessage(action);
  };

  const saveAgentMessageEdit = async () => {
    const nextValue = agentEditValue.trim();
    if (!editingAgentMessage?.focusField || !nextValue || isSavingAgentEdit) return;
    setIsSavingAgentEdit(true);
    setError('');
    try {
      const response = await authorizedFetch(`${API_BASE_URL}/api/v1/resume-agent/answer`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: agentSessionId,
          field_name: editingAgentMessage.focusField,
          value: nextValue,
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || 'Could not update this answer.');
      setFormData(buildFormFromResumeData(data.draft_resume || {}));
      setAgentSuggestedSkills(data.suggested_skills || []);
      setAgentMessages((current) => current.map((entry) => (
        entry === editingAgentMessage ? { ...entry, content: nextValue } : entry
      )));
      setEditingAgentMessage(null);
      setAgentEditValue('');
    } catch (requestError) {
      setError(requestError.message || 'Could not update this answer.');
    } finally {
      setIsSavingAgentEdit(false);
    }
  };

  const applyParsedResume = (parsedResume, warnings = []) => {
    setFormData(buildFormFromResumeData(parsedResume));
    setFieldErrors({});
    setDownloads(null);
    setAtsReport(null);
    setError('');
    setActiveTab(0);
    setShowGeneratedPanel(false);
    setHideFormAfterGenerate(false);
    setParseStatus(
      warnings.length
        ? `Old resume parsed. Please review the filled fields. ${warnings.join(' ')}`
        : 'Old resume parsed successfully. Please review the fields and adjust anything that needs correction.',
    );
  };

  const handleResumeUpload = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    if (!isAuthenticated) {
      setError('Please log in to upload and parse an older resume.');
      requireLogin('Please login to continue with Resume Builder.');
      if (event.target) {
        event.target.value = '';
      }
      return;
    }

    setIsParsingResume(true);
    setError('');
    setParseStatus('Resume Builder Agent is parsing your old resume. Please wait...');
    setFieldErrors({});
    setAgentQuickActions([]);

    try {
      const currentSessionId = agentSessionId || await startAgentSession();
      if (!currentSessionId) {
        throw new Error('Could not start the resume agent for this upload.');
      }

      setAgentMessages((current) => [
        ...current,
        { role: 'user', content: `Uploaded resume: ${file.name}` },
        { role: 'assistant', content: 'Resume Builder Agent is parsing your old resume. Please wait...' },
      ]);

      const formPayload = new FormData();
      formPayload.append('session_id', currentSessionId);
      formPayload.append('file', file);

      const response = await authorizedFetch(`${API_BASE_URL}/api/v1/resume-agent/upload`, {
        method: 'POST',
        body: formPayload,
      });

      if (!response.ok) {
        let message = 'Resume parsing failed. Please try another file.';
        try {
          const errorPayload = await response.json();
          if (typeof errorPayload.detail === 'string') {
            message = errorPayload.detail;
          }
        } catch {
          // Ignore JSON parse failures
        }
        throw new Error(message);
      }

      const data = await response.json();
      syncAgentResponse(data);
      setDownloads(null);
      setAtsReport(null);
      setError('');
      setShowGeneratedPanel(false);
      setHideFormAfterGenerate(false);
    } catch (requestError) {
      setError(requestError.message || 'Something went wrong while parsing the uploaded resume.');
    } finally {
      setIsParsingResume(false);
      if (event.target) {
        event.target.value = '';
      }
    }
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!isAuthenticated) {
      setError('Please log in to generate your ATS resume.');
      requireLogin('Please login to continue with Resume Builder.');
      return;
    }
    if (selectedTemplateCodePending) {
      setError(selectedTemplateWarning);
      setTemplateWarnings([selectedTemplateWarning]);
      return;
    }
    setShowGeneratedPanel(true);
    setError('');
    setDownloads(null);
    setAtsReport(null);

    // Frontend validation
    const errs = {};
    if (!formData.name.trim()) errs.name = 'Full name is required.';
    if (!formData.email.trim()) errs.email = 'Email address is required.';
    if (!formData.phone.trim()) errs.phone = 'Phone number is required.';
    if (!formData.title.trim()) errs.title = 'Professional title is required.';
    if (!formData.summary.trim()) errs.summary = 'Professional summary is required.';
    if (!flattenSkillGroups(formData.skill_groups).length) errs.skills = 'Add at least one skill.';
    if (Object.keys(errs).length > 0) {
      setFieldErrors(errs);
      setActiveTab(0);
      return;
    }
    setFieldErrors({});
    setHideFormAfterGenerate(true);
    setIsSubmitting(true);

    try {
      const response = await authorizedFetch(`${API_BASE_URL}/api/v1/resumes/generate`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        let message = 'Resume generation failed. Please verify the backend configuration.';
        try {
          const errorPayload = await response.json();
          if (response.status === 401) {
            requireLogin('Please login to continue with Resume Builder.');
            message = 'Please log in to continue using the resume builder.';
          } else 
          if (typeof errorPayload.detail === 'string') {
            message = errorPayload.detail;
          } else if (Array.isArray(errorPayload.detail)) {
            const parsed = parseValidationDetail(errorPayload.detail);
            if (parsed) {
              message = parsed.message;
              if (Object.keys(parsed.inlineErrors).length > 0) {
                setFieldErrors((prev) => ({ ...prev, ...parsed.inlineErrors }));
              }
              if (typeof parsed.firstTab === 'number') {
                setActiveTab(parsed.firstTab);
              }
            }
          }
        } catch {
          // ignore JSON parse failures
        }
        throw new Error(message);
      }

      const data = await response.json();
      setDownloads({
        docx: data.docx_url ? resolveUrl(data.docx_url) : '',
        pdf: data.pdf_url ? resolveUrl(data.pdf_url) : '',
        pptx: data.pptx_url ? resolveUrl(data.pptx_url) : '',
        tex: data.tex_url ? resolveUrl(data.tex_url) : '',
        selectedTemplateName: data.selected_template_name || selectedTemplate?.name || '',
        templateStatus: data.template_status || selectedTemplate?.status || '',
      });
      setAtsReport(data.ats_report || null);
      setTemplateWarnings(data.warnings || []);
      setAgentMessages([]);
      setAgentQuickActions([]);
      setAgentSuggestedSkills([]);
      setAgentInput('');
      setShowAgentPanel(false);
    } catch (requestError) {
      setError(requestError.message || 'Something went wrong while generating the resume.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <section id="resume-builder" className={embedded ? '' : 'scroll-mt-28 py-24 sm:py-28'}>
      <div className={embedded ? '' : 'mx-auto max-w-7xl px-4 sm:px-6 lg:px-8'}>
        {!embedded ? (
          <SectionHeader
            badge="Live Resume Builder"
            title="Generate an ATS-Optimized Resume Instantly"
            description="Fill in your details across the tabs below, then hit Generate to receive your DOCX and PDF files."
            center
          />
        ) : null}

        <div className={`${embedded ? '' : 'mt-14 '}space-y-8`}>
          {showAgentPanel ? (
          <div className="mx-auto max-w-5xl">
            <div className="relative overflow-hidden rounded-[32px] border border-slate-700/70 bg-[radial-gradient(circle_at_top,rgba(99,102,241,0.16),transparent_28%),linear-gradient(180deg,rgba(15,23,42,0.96)_0%,rgba(10,18,34,0.96)_100%)] px-6 py-8 shadow-[0_30px_90px_rgba(2,6,23,0.55)] sm:px-8">
              <div className="flex flex-col gap-4 border-b border-slate-700/70 pb-5 sm:flex-row sm:items-start sm:justify-between">
                <div>
                  <h2 className="text-3xl font-semibold tracking-tight text-white sm:text-4xl">Resume Builder Agent</h2>
                  <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-300">
                    The agent will collect or verify your details step by step, while the form below updates live.
                  </p>
                </div>
                {isAuthenticated ? (
                  <button
                    type="button"
                    onClick={handleResetResumeBuilder}
                    disabled={isAgentLoading || isParsingResume || isSubmitting}
                    className="inline-flex items-center justify-center rounded-full border border-slate-600/80 bg-slate-900/80 px-4 py-2 text-sm font-semibold text-slate-100 transition hover:border-rose-400/45 hover:text-rose-100 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    Reset
                  </button>
                ) : (
                  <PrimaryButton onClick={() => requireLogin('Please login to continue with Resume Builder.')}>
                    Login to Start
                  </PrimaryButton>
                )}
              </div>

              <div className="mt-6 rounded-[28px] border border-slate-700/70 bg-slate-950/45 p-5 shadow-[0_24px_70px_rgba(2,6,23,0.45)]">
                <input
                  ref={uploadInputRef}
                  type="file"
                  accept=".pdf,.docx,.txt,.png,.jpg,.jpeg"
                  onChange={handleResumeUpload}
                  className="hidden"
                />
                <div className="mb-5 max-h-[320px] space-y-3 overflow-y-auto pr-1">
                  {!isAuthenticated ? (
                    <div className="rounded-[22px] border border-sky-400/25 bg-sky-500/10 px-4 py-4 text-sm leading-6 text-sky-100">
                      Log in to start the guided resume flow, upload your old resume, and generate ATS-ready files.
                    </div>
                  ) : agentMessages.length ? (
                    agentMessages.slice(-8).map((entry, index) => (
                      <div
                        key={`${entry.role}-${index}-${entry.content.slice(0, 20)}`}
                        className={`flex ${entry.role === 'user' ? 'justify-end' : 'justify-start'}`}
                      >
                        <div
                          className={`max-w-[92%] rounded-[22px] px-4 py-3 text-sm leading-7 shadow-sm ${
                            entry.role === 'user'
                              ? 'rounded-tr-md bg-gradient-to-r from-blue-600 to-violet-600 text-white'
                              : 'rounded-tl-md border border-slate-700 bg-slate-900/85 text-slate-100'
                          }`}
                        >
                          {editingAgentMessage === entry ? (
                            <div className="flex min-w-[260px] flex-col gap-2">
                              <input
                                value={agentEditValue}
                                onChange={(event) => setAgentEditValue(event.target.value)}
                                onKeyDown={(event) => {
                                  if (event.key === 'Enter') {
                                    event.preventDefault();
                                    saveAgentMessageEdit();
                                  }
                                }}
                                autoFocus
                                className="w-full rounded-xl border border-white/30 bg-slate-950/35 px-3 py-2 text-sm text-white outline-none focus:border-white/60"
                              />
                              <div className="flex justify-end gap-2 text-xs">
                                <button
                                  type="button"
                                  onClick={() => { setEditingAgentMessage(null); setAgentEditValue(''); }}
                                  disabled={isSavingAgentEdit}
                                  className="rounded-full border border-white/25 px-3 py-1 font-semibold text-white/90"
                                >
                                  Cancel
                                </button>
                                <button
                                  type="button"
                                  onClick={saveAgentMessageEdit}
                                  disabled={isSavingAgentEdit || !agentEditValue.trim()}
                                  className="rounded-full bg-white px-3 py-1 font-semibold text-blue-700 disabled:opacity-60"
                                >
                                  {isSavingAgentEdit ? 'Saving…' : 'Save'}
                                </button>
                              </div>
                            </div>
                          ) : (
                            <div>
                              <p>{entry.content}</p>
                              {entry.role === 'user'
                                && entry.focusField
                                && ['name', 'email', 'phone', 'location', 'linkedin', 'github', 'title', 'summary', 'skills'].includes(entry.focusField)
                                && !['skip', 'looks good', "that's correct", 'thats correct'].includes(entry.content.trim().toLowerCase()) ? (
                                  <button
                                    type="button"
                                    onClick={() => { setEditingAgentMessage(entry); setAgentEditValue(entry.content); }}
                                    className="mt-1 text-[11px] font-semibold text-white/75 underline decoration-white/40 underline-offset-2 hover:text-white"
                                  >
                                    Edit
                                  </button>
                                ) : null}
                            </div>
                          )}
                        </div>
                      </div>
                    ))
                  ) : (
                    <div className="rounded-[22px] border border-slate-700 bg-slate-900/60 px-4 py-4 text-sm leading-6 text-slate-300">
                      {isAgentLoading ? 'Starting your guided resume session...' : 'Preparing the guided resume builder...'}
                    </div>
                  )}
                </div>

                {agentFocusField === 'skills' && agentSuggestedSkills.length ? (
                  <div className="mb-4 rounded-[22px] border border-amber-400/20 bg-amber-500/10 px-4 py-3 text-sm leading-6 text-amber-100">
                    Suggested skills for this profile: {agentSuggestedSkills.join(', ')}
                  </div>
                ) : null}

                {agentQuickActions.length ? (
                  <div className="mb-4 flex flex-wrap items-center gap-3">
                    {agentQuickActions.map((action) => (
                      <button
                        key={action}
                        type="button"
                        onClick={() => handleAgentQuickAction(action)}
                        disabled={isAgentLoading}
                        className={`inline-flex items-center justify-center rounded-full border px-4 py-2 text-sm font-semibold transition disabled:cursor-not-allowed disabled:opacity-60 ${
                          action === 'Write with AI'
                            ? 'border-violet-300/45 bg-violet-500/15 text-violet-100 shadow-[0_8px_24px_rgba(139,92,246,0.18)] hover:border-violet-200/70 hover:bg-violet-500/25'
                            : action === 'Approve & Continue'
                              ? 'border-emerald-300/40 bg-emerald-500/15 text-emerald-100 hover:border-emerald-200/60 hover:bg-emerald-500/25'
                              : 'border-sky-400/25 bg-sky-500/10 text-sky-100 hover:border-sky-300/40 hover:bg-sky-500/15'
                        }`}
                      >
                        {action === 'Write with AI' ? `✦ ${action}` : action}
                      </button>
                    ))}
                    {['awaiting_choice', 'awaiting_upload'].includes(agentStage) ? (
                      <label className="relative">
                        <span className="sr-only">Choose resume type</span>
                        <select
                          value={selectedTemplateId}
                          onChange={(event) => setSelectedTemplateId(event.target.value)}
                          disabled={isAgentLoading}
                          title="The selected template will be used when you generate the resume."
                          className="min-w-[210px] cursor-pointer appearance-none rounded-full border border-violet-400/35 bg-violet-500/10 py-2 pl-4 pr-10 text-sm font-semibold text-violet-100 outline-none transition hover:border-violet-300/55 focus:border-violet-300 focus:ring-4 focus:ring-violet-500/10 disabled:cursor-not-allowed disabled:opacity-60"
                        >
                          {templates.filter((template) => template.is_ready).map((template) => (
                            <option key={`agent-template-${template.id}`} value={template.id} className="bg-slate-950 text-slate-100">
                              {template.name}
                            </option>
                          ))}
                        </select>
                        <span aria-hidden="true" className="pointer-events-none absolute right-4 top-1/2 -translate-y-1/2 text-xs text-violet-200">▼</span>
                      </label>
                    ) : null}
                  </div>
                ) : null}

                <form onSubmit={handleAgentSubmit} className="flex items-center gap-3">
                  <div className="min-w-0 flex-1">
                    <input
                      ref={agentInputRef}
                      value={agentInput}
                      onChange={(event) => setAgentInput(event.target.value)}
                      placeholder={
                        isAuthenticated
                          ? 'Reply here and the agent will keep filling the resume.'
                          : 'Login to start the guided resume builder.'
                      }
                      disabled={!isAuthenticated || isAgentLoading || !agentSessionId}
                      className="w-full rounded-full border border-slate-700 bg-slate-900/85 px-5 py-4 text-base text-slate-100 outline-none transition placeholder:text-slate-500 focus:border-sky-400/35 focus:ring-4 focus:ring-sky-500/10 disabled:cursor-not-allowed disabled:opacity-60"
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={!isAuthenticated || isAgentLoading || !agentSessionId}
                    className="inline-flex h-14 w-14 items-center justify-center rounded-full bg-white text-slate-900 shadow-lg transition hover:scale-[1.02] disabled:cursor-not-allowed disabled:opacity-60"
                    aria-label="Send message"
                  >
                    <span className="h-5 w-5 rounded-full bg-[linear-gradient(135deg,#22d3ee_0%,#6366f1_55%,#ec4899_100%)]" />
                  </button>
                </form>

                {agentStage ? (
                  <p className="mt-3 text-xs uppercase tracking-[0.16em] text-slate-500">Current step: {agentStage}</p>
                ) : null}
              </div>
            </div>
          </div>
          ) : null}

        <div className={`grid gap-8 ${showGeneratedPanel && !hideFormAfterGenerate && agentReviewUnlocked ? 'xl:grid-cols-[1.1fr_0.9fr]' : ''}`}>
          {/* ── Tabbed form ── */}
          {!hideFormAfterGenerate && agentReviewUnlocked ? (
            <div className={`relative rounded-[32px] border border-slate-700/70 bg-[radial-gradient(circle_at_top_left,rgba(34,211,238,0.12),transparent_28%),radial-gradient(circle_at_top_right,rgba(99,102,241,0.16),transparent_28%),linear-gradient(180deg,rgba(9,14,30,0.94)_0%,rgba(8,18,36,0.92)_52%,rgba(7,16,30,0.96)_100%)] shadow-[0_30px_90px_rgba(2,6,23,0.55)] ${showResumeReview ? 'md:flex md:h-[680px] md:flex-col md:overflow-hidden' : 'overflow-hidden'}`}>
            <div className="absolute -left-8 top-6 h-24 w-24 rounded-full bg-cyan-500/20 blur-3xl" />
            <div className="absolute right-0 top-0 h-28 w-28 rounded-full bg-indigo-500/20 blur-3xl" />
            <div className="relative border-b border-slate-700/70 bg-slate-950/35 px-4 py-4 sm:px-6">
              <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-sm font-semibold uppercase tracking-[0.18em] text-blue-700">Resume Review</p>
                <p className="mt-1 text-sm leading-6 text-slate-300">
                  Review the draft collected by the agent, make any edits you want, and then generate your resume.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowResumeReview((current) => !current)}
                className="shrink-0 rounded-full border border-slate-600 bg-slate-900/80 px-4 py-2 text-xs font-semibold text-slate-200 transition hover:border-sky-400/40 hover:text-sky-200"
              >
                {showResumeReview ? 'Hide form' : 'Show form'}
              </button>
              </div>
              {!isAuthenticated ? (
                <div className="mt-4 rounded-[22px] border border-sky-400/25 bg-sky-500/10 px-4 py-4 text-sm leading-6 text-sky-100">
                  Log in to upload an old resume, parse it into the form, and generate ATS-ready files.
                  <button
                    type="button"
                    onClick={() => requireLogin('Please login to continue with Resume Builder.')}
                    className="mt-3 inline-flex items-center justify-center rounded-full border border-sky-400/25 bg-slate-900/70 px-4 py-2 text-sm font-semibold text-sky-200 transition hover:border-sky-300/40 hover:bg-slate-900"
                  >
                    Login to Continue
                  </button>
                </div>
              ) : null}
              {parseStatus ? (
                <div className="mt-4 rounded-[22px] border border-emerald-400/25 bg-emerald-500/10 px-4 py-3 text-sm leading-6 text-emerald-100">
                  {parseStatus}
                </div>
              ) : null}
            </div>
            {/* Tab bar */}
            {showResumeReview ? <div className="flex overflow-x-auto border-b border-slate-700/70 bg-slate-950/25">
              {tabs.map((tab, index) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => setActiveTab(index)}
                  className={`shrink-0 px-5 py-4 text-sm font-semibold transition whitespace-nowrap border-b-2 -mb-px ${
                    activeTab === index
                      ? 'border-sky-400 text-sky-200 bg-slate-900/55'
                      : 'border-transparent text-slate-400 hover:bg-slate-900/35 hover:text-slate-200'
                  }`}
                >
                  {tab}
                </button>
              ))}
            </div> : null}

            {/* Tab content */}
            <form onSubmit={handleSubmit} className={`relative ${showResumeReview ? 'md:flex md:flex-1 md:min-h-0 md:flex-col' : ''}`}>
              <div className={showResumeReview ? 'flex flex-col gap-5 bg-[linear-gradient(180deg,rgba(8,18,36,0.24)_0%,rgba(7,16,30,0.08)_100%)] px-4 pt-4 pb-32 backdrop-blur-[3px] sm:px-6 sm:pt-6 sm:pb-36 md:flex-1 md:min-h-0 md:overflow-y-auto' : 'hidden'}>
                {/* Personal Info */}
                {showResumeReview ? <>
                {activeTab === 0 && (
                  <>
                    <div className="rounded-[26px] border border-slate-700/70 bg-slate-900/45 px-5 py-5 shadow-[0_18px_50px_rgba(2,6,23,0.35)] backdrop-blur">
                      <div className="flex items-start justify-between gap-3 border-b border-slate-200/70 pb-4">
                      <div>
                        <h3 className="text-lg font-bold tracking-tight text-white">Personal Information</h3>
                        <p className="mt-1 text-sm leading-6 text-slate-300">Add the essentials that should appear at the top of the resume.</p>
                      </div>
                      </div>
                    <div className="mt-5 grid gap-4 md:grid-cols-2">
                      <Field label="Full name">
                        <TextInput value={formData.name} onChange={(e) => { updateField('name', e.target.value); setFieldErrors((p) => ({ ...p, name: '' })); }} placeholder="John Doe" />
                        {fieldErrors.name && <p className="mt-1 text-xs text-rose-600">{fieldErrors.name}</p>}
                      </Field>
                      <Field label="Professional title">
                        <TextInput value={formData.title} onChange={(e) => { updateField('title', e.target.value); setFieldErrors((p) => ({ ...p, title: '' })); }} placeholder="AI Engineer" />
                        {fieldErrors.title && <p className="mt-1 text-xs text-rose-600">{fieldErrors.title}</p>}
                      </Field>
                      <Field label="Email address">
                        <TextInput value={formData.email} onChange={(e) => { updateField('email', e.target.value); setFieldErrors((p) => ({ ...p, email: '' })); }} placeholder="john@gmail.com" type="email" />
                        {fieldErrors.email && <p className="mt-1 text-xs text-rose-600">{fieldErrors.email}</p>}
                      </Field>
                      <Field label="Phone number">
                        <TextInput value={formData.phone} onChange={(e) => { updateField('phone', e.target.value); setFieldErrors((p) => ({ ...p, phone: '' })); }} placeholder="1234567890" />
                        {fieldErrors.phone && <p className="mt-1 text-xs text-rose-600">{fieldErrors.phone}</p>}
                      </Field>
                      <Field label="Location">
                        <TextInput value={formData.location} onChange={(e) => updateField('location', e.target.value)} placeholder="Bengaluru, India" />
                      </Field>
                      <Field label="LinkedIn">
                        <TextInput value={formData.linkedin} onChange={(e) => updateField('linkedin', e.target.value)} placeholder="linkedin.com/in/your-profile" />
                      </Field>
                    </div>
                    <Field label="GitHub or portfolio">
                      <TextInput value={formData.github} onChange={(e) => updateField('github', e.target.value)} placeholder="github.com/yourhandle" />
                    </Field>
                    <Field label="Professional summary" hint="This is the raw content that the backend will polish for ATS readability.">
                      <TextArea value={formData.summary} onChange={(e) => { updateField('summary', e.target.value); setFieldErrors((p) => ({ ...p, summary: '' })); }} rows={4} placeholder="AI Engineer with experience in LLM applications" />
                      {fieldErrors.summary && <p className="mt-1 text-xs text-rose-600">{fieldErrors.summary}</p>}
                    </Field>
                    <div className="rounded-[24px] border border-slate-700/70 bg-slate-950/35 p-4 shadow-sm">
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <p className="text-sm font-semibold text-slate-100">Technical Skills</p>
                          <p className="mt-1 text-xs leading-5 text-slate-400">
                            Group skills by category so the generated resume looks like a structured technical-skills section.
                          </p>
                        </div>
                        <MiniButton onClick={addSkillGroup}>Add category</MiniButton>
                      </div>

                      <div className="mt-4 space-y-4">
                        {formData.skill_groups.map((group, groupIndex) => (
                          <div key={group.id} className="rounded-[22px] border border-slate-700/70 bg-slate-900/45 p-4">
                            <div className="mb-3 flex items-center justify-between gap-3">
                              <div className="min-w-0 flex-1">
                                <TextInput
                                  value={group.category}
                                  onChange={(e) => {
                                    updateSkillGroup(group.id, 'category', e.target.value);
                                    setFieldErrors((p) => ({ ...p, skills: '' }));
                                  }}
                                  placeholder={groupIndex === 0 ? 'Programming Languages' : 'Generative AI / Cloud & Databases / Tools'}
                                />
                              </div>
                              {formData.skill_groups.length > 1 ? (
                                <MiniButton danger onClick={() => removeSkillGroup(group.id)}>Remove</MiniButton>
                              ) : null}
                            </div>

                            <div className="space-y-3">
                              {group.skills.map((skill, skillIndex) => (
                                <div key={`${group.id}-${skillIndex}`} className="flex items-center gap-3">
                                  <div className="min-w-0 flex-1">
                                    <TextInput
                                      value={skill}
                                      onChange={(e) => {
                                        updateSkillItem(group.id, skillIndex, e.target.value);
                                        setFieldErrors((p) => ({ ...p, skills: '' }));
                                      }}
                                      placeholder={skillIndex === 0 ? 'Python' : 'Add another skill'}
                                    />
                                  </div>
                                  <MiniButton onClick={() => addSkillToGroup(group.id)}>Add skill</MiniButton>
                                  {group.skills.length > 1 || skill.trim() ? (
                                    <MiniButton danger onClick={() => removeSkillFromGroup(group.id, skillIndex)}>Remove</MiniButton>
                                  ) : null}
                                </div>
                              ))}
                            </div>
                          </div>
                        ))}
                      </div>

                      <div className="mt-4 rounded-2xl border border-sky-400/20 bg-sky-500/10 px-4 py-3 text-xs leading-6 text-sky-100">
                        Example categories: Programming Languages, Generative AI, AI/ML Frameworks & Libraries, Cloud & Databases, Frontend, Tools & Platforms, Operating Systems, Soft Skills.
                      </div>
                      {fieldErrors.skills && <p className="mt-3 text-xs text-rose-600">{fieldErrors.skills}</p>}
                    </div>
                    </div>
                  </>
                )}

                {/* Experience */}
                {activeTab === 1 && (
                  <>
                    <div className="flex items-start justify-between gap-3 border-b border-slate-700/70 pb-4">
                      <div>
                        <h3 className="text-lg font-bold tracking-tight text-white">Experience</h3>
                        <p className="mt-1 text-sm leading-6 text-slate-300">Use one work experience card per company or role.</p>
                      </div>
                      <MiniButton onClick={() => addItem('experience', emptyExperience)}>Add experience</MiniButton>
                    </div>
                    <div className="space-y-4">
                      {formData.experience.map((item, index) => (
                        <div key={`exp-${index}`} className="rounded-[24px] border border-slate-700/70 bg-slate-900/45 p-5 shadow-sm backdrop-blur">
                          <div className="mb-4 flex items-center justify-between gap-3">
                            <p className="text-sm font-semibold text-slate-200">Experience {index + 1}</p>
                            {formData.experience.length > 1 ? <MiniButton danger onClick={() => removeItem('experience', index)}>Remove</MiniButton> : null}
                          </div>
                          <div className="grid gap-4 md:grid-cols-2">
                            <Field label="Company">
                              <TextInput value={item.company} onChange={(e) => updateNestedField('experience', index, 'company', e.target.value)} placeholder="Capco" />
                            </Field>
                            <Field label="Role">
                              <TextInput value={item.role} onChange={(e) => updateNestedField('experience', index, 'role', e.target.value)} placeholder="AI Engineer" />
                            </Field>
                            <Field label="Location">
                              <TextInput value={item.location} onChange={(e) => updateNestedField('experience', index, 'location', e.target.value)} placeholder="Bengaluru, India" />
                            </Field>
                            <Field label="Dates">
                              <TextInput value={item.dates} onChange={(e) => updateNestedField('experience', index, 'dates', e.target.value)} placeholder="May 2025 - Present" />
                            </Field>
                          </div>
                          <Field label="What did you do?" hint="Write raw sentences. Azure OpenAI will rewrite them into strong ATS bullets.">
                            <TextArea value={item.description} onChange={(e) => updateNestedField('experience', index, 'description', e.target.value)} rows={5} placeholder="Built enterprise AI chatbot" />
                          </Field>
                        </div>
                      ))}
                    </div>
                  </>
                )}

                {/* Projects */}
                {activeTab === 2 && (
                  <>
                    <div className="flex items-start justify-between gap-3 border-b border-slate-700/70 pb-4">
                      <div>
                        <h3 className="text-lg font-bold tracking-tight text-white">Projects</h3>
                        <p className="mt-1 text-sm leading-6 text-slate-300">Add portfolio projects that strengthen the resume output.</p>
                      </div>
                      <MiniButton onClick={() => addItem('projects', emptyProject)}>Add project</MiniButton>
                    </div>
                    <div className="space-y-4">
                      {formData.projects.map((item, index) => (
                        <div key={`proj-${index}`} className="rounded-[24px] border border-slate-700/70 bg-slate-900/45 p-5 shadow-sm backdrop-blur">
                          <div className="mb-4 flex items-center justify-between gap-3">
                            <p className="text-sm font-semibold text-slate-200">Project {index + 1}</p>
                            {formData.projects.length > 1 ? <MiniButton danger onClick={() => removeItem('projects', index)}>Remove</MiniButton> : null}
                          </div>
                          <div className="grid gap-4 md:grid-cols-2">
                            <Field label="Project name">
                              <TextInput value={item.name} onChange={(e) => updateNestedField('projects', index, 'name', e.target.value)} placeholder="Resume Analyzer" />
                            </Field>
                            <Field label="Dates">
                              <TextInput value={item.dates} onChange={(e) => updateNestedField('projects', index, 'dates', e.target.value)} placeholder="Jan 2025 - Present" />
                            </Field>
                          </div>
                          <Field label="Technologies" hint="Separate technologies with commas.">
                            <TextInput value={item.technologies} onChange={(e) => updateNestedField('projects', index, 'technologies', e.target.value)} placeholder="LLMs, Python, React, Streamlit" />
                          </Field>
                          <Field label="Project description">
                            <TextArea value={item.description} onChange={(e) => updateNestedField('projects', index, 'description', e.target.value)} rows={5} placeholder="LLM based resume evaluation system" />
                          </Field>
                        </div>
                      ))}
                    </div>
                  </>
                )}

                {/* Education */}
                {activeTab === 3 && (
                  <>
                    <div className="flex items-start justify-between gap-3 border-b border-slate-700/70 pb-4">
                      <div>
                        <h3 className="text-lg font-bold tracking-tight text-white">Education</h3>
                        <p className="mt-1 text-sm leading-6 text-slate-300">Add degree-level education that should appear on the resume.</p>
                      </div>
                      <MiniButton onClick={() => addItem('education', emptyEducation)}>Add education</MiniButton>
                    </div>
                    <div className="space-y-4">
                      {formData.education.map((item, index) => (
                        <div key={`edu-${index}`} className="rounded-[24px] border border-slate-700/70 bg-slate-900/45 p-5 shadow-sm backdrop-blur">
                          <div className="mb-4 flex items-center justify-between gap-3">
                            <p className="text-sm font-semibold text-slate-200">Education {index + 1}</p>
                            {formData.education.length > 1 ? <MiniButton danger onClick={() => removeItem('education', index)}>Remove</MiniButton> : null}
                          </div>
                          <div className="grid gap-4 md:grid-cols-2">
                            <Field label="Degree">
                              <TextInput value={item.degree} onChange={(e) => updateNestedField('education', index, 'degree', e.target.value)} placeholder="B.Tech AI" />
                            </Field>
                            <Field label="University">
                              <TextInput value={item.university} onChange={(e) => updateNestedField('education', index, 'university', e.target.value)} placeholder="XYZ University" />
                            </Field>
                            <Field label="Location">
                              <TextInput value={item.location} onChange={(e) => updateNestedField('education', index, 'location', e.target.value)} placeholder="Bengaluru, India" />
                            </Field>
                            <Field label="Dates">
                              <TextInput value={item.dates} onChange={(e) => updateNestedField('education', index, 'dates', e.target.value)} placeholder="2021 - 2025" />
                            </Field>
                          </div>
                        </div>
                      ))}
                    </div>
                  </>
                )}

                {/* Certifications */}
                {activeTab === 4 && (
                  <>
                    <div className="flex items-start justify-between gap-3 border-b border-slate-700/70 pb-4">
                      <div>
                        <h3 className="text-lg font-bold tracking-tight text-white">Certifications</h3>
                        <p className="mt-1 text-sm leading-6 text-slate-300">Optional credentials that should be included in the output files.</p>
                      </div>
                      <MiniButton onClick={() => addItem('certifications', emptyCertification)}>Add certification</MiniButton>
                    </div>
                    <div className="space-y-4">
                      {formData.certifications.map((item, index) => (
                        <div key={`cert-${index}`} className="rounded-[24px] border border-slate-700/70 bg-slate-900/45 p-5 shadow-sm backdrop-blur">
                          <div className="mb-4 flex items-center justify-between gap-3">
                            <p className="text-sm font-semibold text-slate-200">Certification {index + 1}</p>
                            {formData.certifications.length > 1 ? <MiniButton danger onClick={() => removeItem('certifications', index)}>Remove</MiniButton> : null}
                          </div>
                          <div className="grid gap-4 md:grid-cols-3">
                            <Field label="Name">
                              <TextInput value={item.name} onChange={(e) => updateNestedField('certifications', index, 'name', e.target.value)} placeholder="Azure AI Engineer Associate" />
                            </Field>
                            <Field label="Issuer">
                              <TextInput value={item.issuer} onChange={(e) => updateNestedField('certifications', index, 'issuer', e.target.value)} placeholder="Microsoft" />
                            </Field>
                            <Field label="Dates or validity">
                              <TextInput value={item.dates} onChange={(e) => updateNestedField('certifications', index, 'dates', e.target.value)} placeholder="Valid until 2027" />
                            </Field>
                          </div>
                        </div>
                      ))}
                    </div>
                  </>
                )}

                {activeTab === 5 && (
                  <>
                    <div className="flex items-start justify-between gap-3 border-b border-slate-700/70 pb-4">
                      <div>
                        <h3 className="text-lg font-bold tracking-tight text-white">Custom Sections</h3>
                        <p className="mt-1 text-sm leading-6 text-slate-300">Add any extra section you missed and move it up or down in the resume order.</p>
                      </div>
                      <MiniButton onClick={addCustomSection}>Add section</MiniButton>
                    </div>

                    <div className="rounded-[24px] border border-slate-700/70 bg-slate-900/45 p-5 shadow-sm backdrop-blur">
                      <div className="flex items-center justify-between gap-3">
                        <div>
                          <h4 className="text-sm font-semibold text-slate-100">Resume section order</h4>
                          <p className="mt-1 text-xs leading-5 text-slate-400">Custom sections can be moved between the main resume sections.</p>
                        </div>
                      </div>
                      <div className="mt-4 space-y-3">
                        {formData.section_order.map((sectionId, index) => {
                          const isCustom = !standardSectionOrder.includes(sectionId);
                          return (
                            <div key={sectionId} className="flex items-center justify-between gap-3 rounded-2xl border border-slate-700/70 bg-slate-950/55 px-4 py-3 shadow-sm">
                              <div>
                                <p className="text-sm font-semibold text-slate-200">{index + 1}. {getSectionDisplayName(sectionId)}</p>
                                <p className="text-xs text-slate-400">{isCustom ? 'Custom section' : 'Standard section'}</p>
                              </div>
                              {isCustom ? (
                                <div className="flex items-center gap-2">
                                  <MiniButton onClick={() => moveCustomSection(sectionId, 'up')}>Move up</MiniButton>
                                  <MiniButton onClick={() => moveCustomSection(sectionId, 'down')}>Move down</MiniButton>
                                </div>
                              ) : (
                                <span className="text-xs font-medium text-slate-400">Fixed section</span>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </div>

                    <div className="space-y-4">
                      {formData.custom_sections.length ? formData.custom_sections.map((section, index) => (
                        <div key={section.id} className="rounded-[24px] border border-slate-700/70 bg-slate-900/45 p-5 shadow-sm backdrop-blur">
                          <div className="mb-4 flex items-center justify-between gap-3">
                            <div>
                              <p className="text-sm font-semibold text-slate-200">Custom Section {index + 1}</p>
                              <p className="text-xs text-slate-400">Add any extra heading and content you want in the final resume.</p>
                            </div>
                            <div className="flex items-center gap-2">
                              <MiniButton onClick={() => moveCustomSection(section.id, 'up')}>Move up</MiniButton>
                              <MiniButton onClick={() => moveCustomSection(section.id, 'down')}>Move down</MiniButton>
                              <MiniButton danger onClick={() => removeCustomSection(section.id)}>Remove</MiniButton>
                            </div>
                          </div>
                          <Field label="Section title">
                            <TextInput
                              value={section.title}
                              onChange={(e) => updateCustomSection(section.id, 'title', e.target.value)}
                              placeholder="Achievements, Publications, Volunteering, Awards..."
                            />
                          </Field>
                          <Field label="Section content" hint="Use sentences or line-by-line bullets. Each line will be rendered in the resume.">
                            <TextArea
                              value={section.content}
                              onChange={(e) => updateCustomSection(section.id, 'content', e.target.value)}
                              rows={6}
                              placeholder={'Won hackathon finalist award\nPublished paper on AI resume screening\nVolunteered as coding mentor'}
                            />
                          </Field>
                        </div>
                      )) : (
                        <div className="rounded-[24px] border border-dashed border-slate-700/70 bg-slate-900/35 px-5 py-6 text-sm leading-6 text-slate-400">
                          No extra sections added yet. Use <span className="font-semibold text-slate-200">Add section</span> if the user missed something like achievements, volunteering, publications, awards, or languages.
                        </div>
                      )}
                    </div>
                  </>
                )}
                </> : null}
              </div>

              {/* Tab navigation footer */}
              <div className="flex flex-col gap-3 border-t border-slate-700/70 bg-slate-950/25 px-4 py-4 sm:px-6 sm:flex-row sm:items-center sm:justify-between">
                {showResumeReview ? <div className="flex flex-wrap gap-2">
                  {activeTab > 0 && (
                    <button
                      type="button"
                      onClick={() => setActiveTab((t) => t - 1)}
                      className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-5 py-2.5 text-sm font-semibold text-slate-600 transition hover:border-sky-200 hover:bg-sky-50/70 hover:text-sky-700"
                    >
                      Back
                    </button>
                  )}
                  {activeTab < tabs.length - 1 && (
                    <button
                      type="button"
                      onClick={() => setActiveTab((t) => t + 1)}
                      className="inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-5 py-2.5 text-sm font-semibold text-slate-600 transition hover:border-sky-200 hover:bg-sky-50/70 hover:text-sky-700"
                    >
                      Next
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={addCustomSection}
                    className="inline-flex items-center gap-2 rounded-full border border-dashed border-sky-200 bg-sky-50 px-5 py-2.5 text-sm font-semibold text-sky-700 transition hover:border-sky-300 hover:bg-sky-100"
                  >
                    Add Section
                  </button>
                </div> : <div />}

                <div className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row sm:items-center sm:justify-end">
                  <button
                    type="button"
                    onClick={handleResetResumeBuilder}
                    disabled={isAgentLoading || isParsingResume || isSubmitting}
                    className="inline-flex w-full items-center justify-center rounded-full border border-slate-700 bg-slate-900/80 px-5 py-2.5 text-sm font-semibold text-slate-100 transition hover:border-slate-600 hover:text-white sm:w-auto"
                  >
                    Reset
                  </button>
                  <button
                    type="submit"
                    disabled={!isAuthenticated || isSubmitting || selectedTemplateCodePending}
                    className="inline-flex w-full items-center justify-center gap-2 whitespace-nowrap rounded-full bg-gradient-to-r from-blue-600 via-cyan-500 to-violet-600 px-6 py-2.5 text-sm font-semibold text-white shadow-md transition hover:opacity-90 disabled:opacity-60 sm:w-auto"
                  >
                    {isSubmitting ? 'Generating...' : 'Generate ATS Resume'}
                  </button>
                </div>
              </div>

              {error ? (
                <div className="mx-4 mb-5 rounded-[24px] border border-rose-500/30 bg-rose-500/10 px-5 py-4 text-sm font-medium text-rose-200 sm:mx-6">
                  {error}
                </div>
              ) : null}
            </form>
            </div>
          ) : null}

          {/* ── Right panel: Generated files ── */}
          {showGeneratedPanel ? (
            <div className="space-y-6 xl:sticky xl:top-28 xl:self-start">
              <div className="flex flex-wrap items-center justify-end gap-3">
                <button
                  type="button"
                  onClick={() => {
                    setAgentReviewUnlocked(true);
                    setHideFormAfterGenerate(false);
                    setShowResumeReview(true);
                    setActiveTab(0);
                  }}
                  className="rounded-full border border-sky-400/35 bg-sky-500/10 px-5 py-2.5 text-sm font-semibold text-sky-100 transition hover:border-sky-300/55 hover:bg-sky-500/15"
                >
                  Back to form
                </button>
                <button
                  type="button"
                  onClick={handleResetResumeBuilder}
                  disabled={isAgentLoading || isParsingResume || isSubmitting}
                  className="rounded-full border border-slate-600 bg-slate-900/80 px-5 py-2.5 text-sm font-semibold text-slate-100 transition hover:border-rose-400/45 hover:text-rose-100 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  Reset
                </button>
              </div>
              <SectionCard title="Generated files" description="These links become active after the backend returns the download URLs.">
                {downloads ? (
                  <div className="space-y-4">
                    {downloads.selectedTemplateName ? (
                      <div className="rounded-[22px] border border-slate-700/70 bg-slate-950/55 px-4 py-3">
                        <p className="text-sm font-semibold text-white">{downloads.selectedTemplateName}</p>
                        <p className="mt-1 text-xs uppercase tracking-[0.16em] text-slate-500">Template status: {downloads.templateStatus || 'ready'}</p>
                      </div>
                    ) : null}
                    {templateWarnings.length ? (
                      <div className="rounded-[22px] border border-amber-400/25 bg-amber-500/10 px-4 py-3 text-sm leading-6 text-amber-100">
                        {templateWarnings.map((warning) => <p key={warning}>{warning}</p>)}
                      </div>
                    ) : null}
                    <div className="flex flex-wrap gap-3">
                      {downloads.docx ? <DownloadLink href={downloads.docx} label="Download DOCX" /> : null}
                      {downloads.pdf ? <DownloadLink href={downloads.pdf} label="Download PDF" /> : null}
                      {downloads.pptx ? <DownloadLink href={downloads.pptx} label="Download PPTX" /> : null}
                      {downloads.tex ? <DownloadLink href={downloads.tex} label="Download TEX" /> : null}
                    </div>
                    {atsReport ? (
                      <div className="rounded-[24px] border border-slate-700/70 bg-slate-900/45 p-5">
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div>
                            <h3 className="text-base font-bold text-white">ATS Verification</h3>
                            <p className="mt-1 text-sm text-slate-400">{atsReport.summary || 'Needs review'}</p>
                          </div>
                          <span className={`rounded-full border px-3 py-1 text-xs font-bold uppercase tracking-[0.16em] ${
                            atsReport.status === 'verified' && atsReport.score >= 80
                              ? 'border-emerald-400/25 bg-emerald-500/10 text-emerald-200'
                              : 'border-amber-400/25 bg-amber-500/10 text-amber-100'
                          }`}>
                            {atsReport.status === 'verified' && atsReport.score >= 80 ? 'ATS Verified' : 'Needs Review'}
                          </span>
                        </div>
                        <div className="mt-4 grid gap-3 sm:grid-cols-2">
                          <div className="rounded-2xl border border-slate-700/70 bg-slate-950/55 px-4 py-3">
                            <p className="text-xs uppercase tracking-[0.16em] text-slate-500">Score</p>
                            <p className="mt-1 text-2xl font-bold text-white">{atsReport.score}/100</p>
                          </div>
                          <div className="rounded-2xl border border-slate-700/70 bg-slate-950/55 px-4 py-3">
                            <p className="text-xs uppercase tracking-[0.16em] text-slate-500">Extraction quality</p>
                            <p className="mt-1 text-2xl font-bold text-white">{atsReport.extraction_quality_percent}%</p>
                          </div>
                        </div>
                        <div className="mt-4 grid gap-3">
                          <AtsCheck label="Email" value={atsReport.checks?.email_detected} />
                          <AtsCheck label="Phone" value={atsReport.checks?.phone_detected} />
                          <AtsCheck label="Skills section" value={atsReport.checks?.skills_section_detected} />
                          <AtsCheck label="Experience section" value={atsReport.checks?.experience_section_detected} />
                          <AtsCheck label="Projects section" value={atsReport.checks?.projects_section_detected} />
                          <AtsCheck label="Education section" value={atsReport.checks?.education_section_detected} />
                        </div>
                        {atsReport.warnings?.length ? (
                          <div className="mt-4 rounded-[22px] border border-amber-400/25 bg-amber-500/10 px-4 py-3 text-sm leading-6 text-amber-100">
                            {atsReport.warnings.map((warning) => <p key={warning}>{warning}</p>)}
                          </div>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                ) : isSubmitting ? (
                  <div className="rounded-[24px] border border-sky-400/25 bg-sky-500/10 px-5 py-6 text-sm leading-6 text-sky-100">
                    Resume is processing. Please wait a few seconds while we generate your DOCX and PDF files.
                  </div>
                ) : error ? (
                  <div className="rounded-[24px] border border-rose-500/30 bg-rose-500/10 px-5 py-6 text-sm leading-6 text-rose-200">
                    {error}
                  </div>
                ) : (
                  <div className="rounded-[24px] border border-dashed border-slate-700/70 bg-slate-900/35 px-5 py-6 text-sm leading-6 text-slate-400">
                    Submit the form to receive DOCX and PDF download links from your FastAPI backend.
                  </div>
                )}
              </SectionCard>
            </div>
          ) : null}
        </div>
        </div>
      </div>
    </section>
  );
}

export default ResumeBuilderSection;
