import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import AICareerChatbotCard from '../components/AICareerChatbotCard';
import AIJobAgentSection from '../components/AIJobAgentSection';
import SolutionConsultantChat from '../components/SolutionConsultantChat';
import ResumeBuilderSection from '../components/ResumeBuilderSection';
import RoadmapLibrarySection from '../components/RoadmapLibrarySection';
import VoiceMentorAgent from '../components/VoiceMentorAgent';
import PaymentsPanel from '../components/PaymentsPanel';
import ReferralsPanel from '../components/ReferralsPanel';
import RedesignedHomePanel from '../components/RedesignedHomePanel';
import { AIProductsIcon, ChatbotIcon, CloseIcon, HomeIcon, LogoMark, MailIcon, MenuIcon, MentorIcon, PaymentIcon, PhoneIcon, ProjectsIcon, ResumeIcon, RoadmapIcon, SettingsIcon, SparklesIcon, StepJobIcon } from '../components/Icons';
import { useAuth } from '../context/AuthContext';

const protectedViews = new Set(['roadmaps', 'resume', 'chatbot', 'products', 'job-agent', 'mentor-agent', 'payments', 'referrals', 'settings']);
const paidViewProducts = {
  roadmaps: 'roadmaps',
  resume: 'resume-builder',
  'job-agent': 'ai-job-agent',
};

const navigationItems = [
  { id: 'home', label: 'Home', icon: HomeIcon, protected: false },
  { id: 'roadmaps', label: 'Roadmaps', icon: RoadmapIcon, protected: true },
  { id: 'resume', label: 'Resume Builder', icon: ResumeIcon, protected: true },
  { id: 'chatbot', label: 'AI Chatbot', icon: ChatbotIcon, protected: true },
  { id: 'products', label: 'AI Products', icon: AIProductsIcon, protected: true },
  { id: 'job-agent', label: 'AI Job Agent', icon: StepJobIcon, protected: true },
  { id: 'mentor-agent', label: 'Mentor Agent', icon: MentorIcon, protected: true },
  { id: 'referrals', label: 'Referrals', icon: StepJobIcon, protected: true },
  { id: 'payments', label: 'Payments', icon: PaymentIcon, protected: true },
  { id: 'contact', label: 'Contact', icon: MailIcon, protected: false },
  { id: 'settings', label: 'Settings', icon: SettingsIcon, protected: true },
];

const hashToView = {
  '#home': 'home',
  '#roadmaps': 'roadmaps',
  '#resume-builder': 'resume',
  '#ai-chatbot': 'chatbot',
  '#projects': 'products',
  '#job-agent': 'job-agent',
  '#mentor-agent': 'mentor-agent',
  '#payments': 'payments',
  '#referrals': 'referrals',
  '#contact': 'contact',
  '#settings': 'settings',
};

const viewToHash = {
  home: '#home',
  roadmaps: '#roadmaps',
  resume: '#resume-builder',
  chatbot: '#ai-chatbot',
  products: '#projects',
  'job-agent': '#job-agent',
  'mentor-agent': '#mentor-agent',
  payments: '#payments',
  referrals: '#referrals',
  contact: '#contact',
  settings: '#settings',
};

const panelMeta = {
  home: {
    eyebrow: 'Workspace Overview',
    title: 'Welcome to AI TECH HUB',
    description: '',
  },
  roadmaps: {
    eyebrow: 'Structured Learning',
    title: 'Roadmaps Workspace',
    description: '',
  },
  resume: {
    eyebrow: 'ATS Resume Tools',
    title: 'Resume Builder',
    description: '',
  },
  chatbot: {
    eyebrow: 'Guided Support',
    title: 'AI Career Chatbot',
    description: '',
  },
  products: {
    eyebrow: 'AI Products',
    title: 'AI Products & Solutions',
    description: 'Showcase productized solutions, delivery-ready ideas, and packaged AI offerings in one clean area.',
  },
  'job-agent': {
    eyebrow: 'AI Products',
    title: 'AI Job Agent',
    description: 'Get job-focused AI workflows and guided support from a dedicated workspace.',
  },
  'mentor-agent': {
    eyebrow: 'AI Products',
    title: 'Mentor Agent',
    description: 'Access mentorship-focused AI guidance from a dedicated workspace.',
  },
  payments: {
    eyebrow: 'Flexible Access',
    title: 'Payments',
    description: 'Choose the AI Tech Hub tools you need and pay one secure final price through Razorpay.',
  },
  referrals: {
    eyebrow: 'People open doors',
    title: 'Referrals',
    description: 'Find opportunities shared by approved employees and connect directly after payment.',
  },
  contact: {
    eyebrow: 'Stay Connected',
    title: 'Contact Workspace',
    description: 'Keep support, partnership, and guidance contact points easy to access from inside the dashboard.',
  },
  settings: {
    eyebrow: 'Account Preferences',
    title: 'Settings',
    description: 'Manage your AI Tech Hub account, security options, and active session.',
  },
};

const homeChatScenarios = [
  {
    intro: 'Based on your target role, focus on Python, SQL, APIs, and 2 practical projects first.',
    question: 'Can you create a beginner roadmap for Python and backend development?',
    answer: 'Start with Python basics, then OOP, FastAPI, SQL, Git, and one deployed backend project. Reach out to us if any topic feels unclear while learning.',
  },
  {
    intro: 'Your resume looks strong, but adding measurable impact will improve recruiter response.',
    question: 'How can I make my resume better for AI engineer roles?',
    answer: 'Add cloud tools, LLM projects, deployment work, and metrics like accuracy, latency, or productivity gains so hiring teams can see clear impact.',
  },
  {
    intro: 'For faster growth, combine roadmap learning with one guided project every month.',
    question: 'What should I learn after SQL and Python?',
    answer: 'Move into FastAPI, Git, databases, and one full-stack or AI workflow project. Then start deployment basics with Azure or AWS.',
  },
];

function AnimatedHomeChatPreview() {
  const [scenarioIndex, setScenarioIndex] = useState(0);
  const [questionText, setQuestionText] = useState('');
  const [answerText, setAnswerText] = useState('');
  const [showThinking, setShowThinking] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const scenario = homeChatScenarios[scenarioIndex];

    const typeText = (text, setter, speed) =>
      new Promise((resolve) => {
        let index = 0;
        setter('');
        const run = () => {
          if (cancelled) {
            resolve();
            return;
          }
          index += 1;
          setter(text.slice(0, index));
          if (index >= text.length) {
            resolve();
            return;
          }
          window.setTimeout(run, speed);
        };
        window.setTimeout(run, speed);
      });

    const sequence = async () => {
      setQuestionText('');
      setAnswerText('');
      setShowThinking(false);

      await new Promise((resolve) => window.setTimeout(resolve, 500));
      await typeText(scenario.question, setQuestionText, 18);
      if (cancelled) return;

      setShowThinking(true);
      await new Promise((resolve) => window.setTimeout(resolve, 1300));
      if (cancelled) return;

      setShowThinking(false);
      await typeText(scenario.answer, setAnswerText, 14);
      if (cancelled) return;

      await new Promise((resolve) => window.setTimeout(resolve, 1900));
      if (cancelled) return;

      setScenarioIndex((current) => (current + 1) % homeChatScenarios.length);
    };

    sequence();

    return () => {
      cancelled = true;
    };
  }, [scenarioIndex]);

  const scenario = homeChatScenarios[scenarioIndex];

  return (
    <div className="overflow-hidden rounded-[32px] border border-sky-400/20 bg-[radial-gradient(circle_at_top_right,rgba(99,102,241,0.22),transparent_26%),linear-gradient(180deg,rgba(9,14,30,0.94)_0%,rgba(8,18,36,0.92)_100%)] shadow-[0_30px_90px_rgba(2,6,23,0.55)] hero-demo-shell">
      <div className="border-b border-slate-700/70 bg-slate-950/35 px-5 py-4">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <span className="h-2.5 w-2.5 rounded-full bg-rose-400" />
            <span className="h-2.5 w-2.5 rounded-full bg-amber-400" />
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" />
          </div>
          <span className="rounded-full border border-slate-700 bg-slate-900/70 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.2em] text-slate-300 shadow-sm">
            AI Career Chatbot
          </span>
        </div>
      </div>

      <div className="space-y-4 bg-[linear-gradient(180deg,rgba(8,18,36,0.32)_0%,rgba(7,16,30,0.12)_100%)] px-5 py-6 hero-demo-chat-stream">
        <div className="flex justify-start gap-3">
          <div className="mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-400 via-blue-500 to-indigo-600 text-xs font-bold text-white shadow-lg shadow-blue-200/80 hero-demo-pulse">
            AI
          </div>
          <div className="max-w-[85%] rounded-[22px] rounded-tl-md border border-slate-700/70 bg-slate-900/75 px-4 py-3 text-sm leading-6 text-slate-100 shadow-sm backdrop-blur">
            {scenario.intro}
          </div>
        </div>

        <div className="flex justify-end gap-3">
          <div className="max-w-[82%] rounded-[22px] rounded-tr-md bg-gradient-to-r from-blue-600 via-sky-500 to-indigo-600 px-4 py-3 text-sm leading-6 text-white shadow-lg shadow-blue-200/70 hero-demo-chat-bubble">
            {questionText}
            <span className="ml-1 inline-block h-5 w-[2px] translate-y-1 bg-white/80 hero-demo-caret" />
          </div>
          <div className="mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-2xl bg-slate-900 text-xs font-bold text-white shadow-lg shadow-slate-300/80">
            You
          </div>
        </div>

        <div className="flex justify-start gap-3">
          <div className="mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-cyan-400 via-blue-500 to-indigo-600 text-xs font-bold text-white shadow-lg shadow-blue-200/80 hero-demo-pulse">
            AI
          </div>
          <div className="max-w-[85%] rounded-[22px] rounded-tl-md border border-slate-700/70 bg-slate-900/75 px-4 py-3 text-sm leading-6 text-slate-100 shadow-sm backdrop-blur">
            {showThinking ? (
              <div className="flex items-center gap-2 py-1">
                <span className="h-2.5 w-2.5 rounded-full bg-cyan-500 hero-demo-dot" />
                <span className="h-2.5 w-2.5 rounded-full bg-blue-500 hero-demo-dot hero-demo-delay-2" />
                <span className="h-2.5 w-2.5 rounded-full bg-indigo-500 hero-demo-dot hero-demo-delay-3" />
              </div>
            ) : (
              answerText
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function WorkspaceCard({ title, description, badge, actionLabel, onClick, accent = 'blue' }) {
  const accentClasses = {
    blue: 'border-sky-400/25 bg-[radial-gradient(circle_at_top_left,rgba(34,211,238,0.18),transparent_30%),linear-gradient(180deg,rgba(15,23,42,0.92)_0%,rgba(10,18,34,0.96)_100%)]',
    emerald: 'border-emerald-400/20 bg-[radial-gradient(circle_at_top_left,rgba(16,185,129,0.16),transparent_28%),linear-gradient(180deg,rgba(15,23,42,0.92)_0%,rgba(10,18,34,0.96)_100%)]',
    violet: 'border-violet-400/25 bg-[radial-gradient(circle_at_top_left,rgba(139,92,246,0.18),transparent_28%),linear-gradient(180deg,rgba(15,23,42,0.92)_0%,rgba(10,18,34,0.96)_100%)]',
  };

  return (
    <button
      type="button"
      onClick={onClick}
      className={`rounded-[28px] border p-6 text-left shadow-[0_24px_70px_rgba(2,6,23,0.45)] transition hover:-translate-y-1 hover:shadow-[0_30px_90px_rgba(34,211,238,0.14)] ${accentClasses[accent]}`}
    >
      <p className="text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">{badge}</p>
      <h3 className="mt-4 text-xl font-bold tracking-tight text-white">{title}</h3>
      <p className="mt-3 text-sm leading-7 text-slate-300">{description}</p>
      <span className="mt-6 inline-flex items-center rounded-full border border-slate-600 bg-slate-900/80 px-4 py-2 text-sm font-semibold text-slate-100 shadow-sm">
        {actionLabel}
      </span>
    </button>
  );
}

function DashboardHomePanel({ onSelect, isAuthenticated, openAuthModal }) {
  return (
    <div className="space-y-6">
      <div className="grid gap-6 xl:grid-cols-[1.05fr_0.95fr]">
        <div className="overflow-hidden rounded-[32px] border border-sky-400/20 bg-[radial-gradient(circle_at_top_left,rgba(34,211,238,0.18),transparent_30%),radial-gradient(circle_at_top_right,rgba(99,102,241,0.22),transparent_26%),linear-gradient(180deg,rgba(9,14,30,0.94)_0%,rgba(8,18,36,0.92)_50%,rgba(7,16,30,0.96)_100%)] p-7 shadow-[0_30px_90px_rgba(2,6,23,0.55)] sm:p-9">
          <div className="max-w-3xl">
            <div className="inline-flex items-center gap-2 rounded-full border border-sky-400/25 bg-slate-950/45 px-4 py-2 text-[11px] font-semibold uppercase tracking-[0.22em] text-sky-200 shadow-sm backdrop-blur">
              <span className="h-2 w-2 rounded-full bg-emerald-500" />
              AI TECH HUB
            </div>
            <h2 className="mt-6 text-3xl font-semibold tracking-tight text-white sm:text-4xl">
              Build AI solutions and grow your career from one place
            </h2>
            <p className="mt-5 max-w-2xl text-base leading-8 text-slate-300 sm:text-lg">
              Learn AI, solve real-world problems, build impactful solutions, and accelerate your career with practical tools and guidance.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <button
                type="button"
                onClick={() => onSelect('chatbot')}
                className="inline-flex items-center justify-center rounded-full bg-gradient-to-r from-blue-600 via-sky-500 to-violet-600 px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-blue-200/70 transition hover:-translate-y-0.5"
              >
                Open AI Chatbot
              </button>
              <button
                type="button"
                onClick={() => onSelect('roadmaps')}
                className="inline-flex items-center justify-center rounded-full border border-slate-600 bg-slate-950/55 px-6 py-3 text-sm font-semibold text-slate-100 shadow-sm transition hover:border-sky-400/35 hover:text-sky-200"
              >
                Explore Roadmaps
              </button>
              {!isAuthenticated ? (
                <button
                  type="button"
                  onClick={() => openAuthModal('signup')}
                  className="inline-flex items-center justify-center rounded-full border border-emerald-400/30 bg-emerald-500/10 px-6 py-3 text-sm font-semibold text-emerald-200 shadow-sm transition hover:border-emerald-300/40 hover:bg-emerald-500/15"
                >
                  Login / Signup
                </button>
              ) : null}
            </div>
          </div>
        </div>

        <AnimatedHomeChatPreview />
      </div>

      <div className="grid gap-5 xl:grid-cols-3">
        <WorkspaceCard
          title="Roadmaps Agent"
          description="Find your Path. Preview and download expert roadmaps for amy career role."
          badge="Structured Learning"
          actionLabel="Open Roadmaps"
          onClick={() => onSelect('roadmaps')}
          accent="blue"
        />
        <WorkspaceCard
          title="Resume Builder"
          description="Import old resumes, fill the missing details, add custom sections, and generate ATS-ready documents."
          badge="Career Documents"
          actionLabel="Build Resume"
          onClick={() => onSelect('resume')}
          accent="emerald"
        />
        <WorkspaceCard
          title="AI Products"
          description="Present packaged solutions, real-world problem statements, and product-ready AI offerings for users and clients."
          badge="Products & Solutions"
          actionLabel="View Products"
          onClick={() => onSelect('products')}
          accent="violet"
        />
      </div>

      <div className="rounded-[32px] border border-slate-700/70 bg-[linear-gradient(180deg,rgba(15,23,42,0.92)_0%,rgba(10,18,34,0.96)_100%)] p-7 shadow-[0_26px_80px_rgba(2,6,23,0.5)] sm:p-9">
        <div className="grid gap-8 xl:grid-cols-[0.9fr_1.1fr]">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.24em] text-slate-400">About Us</p>
            <h3 className="mt-4 text-3xl font-bold tracking-tight text-white">AI TECH HUB is built for learning, building, and shipping</h3>
          </div>
          <div className="space-y-4 text-base leading-8 text-slate-300">
            <p>
              We focus on turning real-world problems into AI-powered solutions while helping learners build strong careers in technology.
            </p>
            <p>
              The platform brings together structured learning roadmaps, resume tools, AI chatbot guidance, and product-focused workflows so users can learn, build, and grow from one professional dashboard.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

function ProductsPanel() {
  const { authorizedFetch, requireLogin } = useAuth();
  const productsApiBaseUrl = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
  const welcomeMessage = "Hey! Welcome! I'm your AI Solution Assistant.\nTell me what you're trying to solve.";
  const [activeDemo, setActiveDemo] = useState(null);
  const [showProductsTable, setShowProductsTable] = useState(true);
  const [chatInput, setChatInput] = useState('');
  const [isAssistantTyping, setIsAssistantTyping] = useState(false);
  const [chatError, setChatError] = useState('');
  const [conversationState, setConversationState] = useState({
    stage: 'problem',
    problem: null,
    industry: null,
    users: null,
    solution: null,
  });
  const [solutionChatMessages, setSolutionChatMessages] = useState([
    {
      role: 'assistant',
      content: welcomeMessage,
    },
  ]);
  const [solutionChatHistory, setSolutionChatHistory] = useState([
    {
      role: 'assistant',
      content: welcomeMessage,
    },
  ]);
  const solutionChatEndRef = useRef(null);
  const affirmativePattern = /^(yes|yeah|yep|ok|okay|sure|proceed|go ahead|lets do it|let's do it|sounds good)$/i;
  const negativePattern = /^(no|not interested|no thanks|maybe later|later)$/i;
  const greetingPattern = /^(hi|hii|hello|hey|good morning|good afternoon|good evening)$/i;
  const sampleProducts = [
    {
      name: 'Resume Copilot Pro',
      overview: 'An AI resume assistant that helps users build ATS-ready resumes, optimize content, and generate polished career documents faster.',
      features: 'Resume parsing, ATS optimization, skill suggestions, guided editing, DOCX/PDF export',
      pricing: 'Free + Pro Plan',
      demoVideoLabel: 'Watch Demo',
      demoVideoUrl: 'https://drive.google.com/file/d/1x0dTRteln238ys2LW9HKb3pWSdA9uoB5/preview',
      agentSupport: 'Yes, guided resume agent',
      getStarted: 'Open Resume Builder',
    },
  ];

  const wait = (ms) => new Promise((resolve) => window.setTimeout(resolve, ms));

  useEffect(() => {
    solutionChatEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [solutionChatMessages, isAssistantTyping]);

  const appendAssistantMessage = (content, options = {}) => {
    const { addToHistory = true } = options;
    setSolutionChatMessages((current) => {
      const last = current[current.length - 1];
      if (last?.role === 'assistant' && last.content === content) {
        return current;
      }
      return [...current, { role: 'assistant', content }];
    });
    if (addToHistory) {
      setSolutionChatHistory((current) => {
        const last = current[current.length - 1];
        if (last?.role === 'assistant' && last.content === content) {
          return current;
        }
        return [...current, { role: 'assistant', content }];
      });
    }
  };

  const normalizeConsultantAnswer = (field, value) => {
    const trimmed = value.trim();
    const lowered = trimmed.toLowerCase();

    if (field === 'industry') {
      if (lowered === 'it') return 'IT and software services';
      if (lowered === 'hr') return 'Human Resources';
      if (lowered === 'edu') return 'Education';
    }

    if (field === 'users') {
      if (lowered === 'hr') return 'HR teams and recruiters';
      if (lowered === 'students') return 'Students and job seekers';
      if (lowered === 'employees') return 'Employees and internal teams';
    }

    return trimmed;
  };

  const buildConsultantPayload = (state) => {
    return {
      role: 'user',
      content:
        `Generate an AI solution with features for this requirement.\n\n` +
        `Problem: ${state.problem || 'Not provided'}\n` +
        `Industry: ${state.industry || 'Not provided'}\n` +
        `Users: ${state.users || 'Not provided'}\n\n` +
        `Return only:\n` +
        `[Solution Name]\n` +
        `- Feature 1\n` +
        `- Feature 2\n` +
        `- Feature 3\n\n` +
        `This will help you [business impact].`,
    };
  };

  const fetchConsultantResponse = async (history, state) => {
    const response = await authorizedFetch(`${productsApiBaseUrl}/api/v1/solution-consultant/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        messages: [...history, buildConsultantPayload(state)],
      }),
    });

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      if (response.status === 401) {
        requireLogin('Please login to continue with AI Products.');
        throw new Error('Please login to continue.');
      }
      throw new Error(data.detail || 'AI Solution Assistant is unavailable right now. Please try again.');
    }

    return data.answer || 'Custom AI Solution\n- Smart workflow automation\n- AI-powered assistance\n- Business-ready dashboards\n\nThis will help you solve the problem efficiently.';
  };

  const handleSolutionChatSubmit = async (event) => {
    event.preventDefault();
    const trimmed = chatInput.trim();
    if (!trimmed || isAssistantTyping) return;

    setChatError('');
    setSolutionChatMessages((current) => [...current, { role: 'user', content: trimmed }]);
    setSolutionChatHistory((current) => [...current, { role: 'user', content: trimmed }]);
    setChatInput('');
    setIsAssistantTyping(true);

    try {
      if (conversationState.stage === 'problem') {
        if (greetingPattern.test(trimmed)) {
          await wait(700);
          appendAssistantMessage(welcomeMessage);
          return;
        }

        const nextState = {
          ...conversationState,
          problem: trimmed,
          stage: 'industry',
        };
        setConversationState(nextState);
        await wait(700);
        appendAssistantMessage('Which industry is this for?');
        return;
      }

      if (conversationState.stage === 'industry') {
        const nextState = {
          ...conversationState,
          industry: normalizeConsultantAnswer('industry', trimmed),
          stage: 'users',
        };
        setConversationState(nextState);
        await wait(700);
        appendAssistantMessage('Who will use this solution?');
        return;
      }

      if (conversationState.stage === 'users') {
        const nextState = {
          ...conversationState,
          users: normalizeConsultantAnswer('users', trimmed),
          stage: 'solution',
        };
        setConversationState(nextState);
        const nextHistory = [...solutionChatHistory, { role: 'user', content: trimmed }];
        const answer = await fetchConsultantResponse(nextHistory, nextState);
        await wait(1100);
        appendAssistantMessage(answer);
        setConversationState((current) => ({
          ...current,
          solution: answer,
          stage: 'confirm',
        }));
        await wait(350);
        appendAssistantMessage('Would you like us to proceed with this solution?');
        return;
      }

      if (conversationState.stage === 'confirm') {
        if (affirmativePattern.test(trimmed)) {
          setConversationState((current) => ({ ...current, stage: 'pricing' }));
          await wait(700);
          appendAssistantMessage("Great! I'll calculate the best pricing for your requirement...");
          await wait(1400);
          appendAssistantMessage('💰 Pricing Options:\n• Basic: ₹10,000\n• Standard: ₹25,000\n• Advanced: ₹50,000');
          setConversationState((current) => ({ ...current, stage: 'done' }));
          return;
        }

        if (negativePattern.test(trimmed)) {
          await wait(700);
          appendAssistantMessage("No problem. Tell me what you'd like instead.");
          setConversationState({
            stage: 'problem',
            problem: null,
            industry: null,
            users: null,
            solution: null,
          });
          return;
        }

        await wait(700);
        appendAssistantMessage('Would you like us to proceed with this solution?');
        return;
      }

      if (conversationState.stage === 'done') {
        if (affirmativePattern.test(trimmed)) {
          await wait(700);
          appendAssistantMessage("Great! We'll start the process. Our team will contact you shortly.");
          return;
        }
        if (negativePattern.test(trimmed)) {
          await wait(700);
          appendAssistantMessage("No problem. Tell me what you'd like instead.");
          setConversationState({
            stage: 'problem',
            problem: null,
            industry: null,
            users: null,
            solution: null,
          });
          return;
        }
        await wait(700);
        appendAssistantMessage('If you want, describe another idea and I can help shape a new AI solution for it.');
        return;
      }
    } catch (requestError) {
      setChatError(requestError.message || 'Something went wrong while talking to the AI Solution Assistant.');
    } finally {
      setIsAssistantTyping(false);
    }
  };

  return (
    <div className="rounded-[32px] border border-violet-400/20 bg-[radial-gradient(circle_at_top_left,rgba(124,58,237,0.18),transparent_26%),linear-gradient(180deg,rgba(15,23,42,0.92)_0%,rgba(14,11,34,0.96)_100%)] p-8 shadow-[0_26px_80px_rgba(2,6,23,0.5)] sm:p-10">
      <div className="max-w-4xl">
        <p className="text-xs font-semibold uppercase tracking-[0.24em] text-violet-700">AI Products</p>
        <h3 className="mt-4 text-3xl font-bold tracking-tight text-white">AI Products</h3>
        <p className="mt-4 text-base leading-8 text-slate-300">
          Explore sample productized AI solutions in a table format. You can expand this section later with real demos, pricing, and live product links.
        </p>
        <button
          type="button"
          onClick={() => setShowProductsTable((current) => !current)}
          className="mt-6 inline-flex items-center justify-center rounded-full bg-gradient-to-r from-blue-600 to-violet-600 px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-blue-900/30 transition hover:-translate-y-0.5 hover:shadow-xl"
        >
          {showProductsTable ? 'Hide AI Products' : 'Show AI Products'}
        </button>
      </div>

      <div className="mt-8 rounded-[28px] border border-violet-400/20 bg-[radial-gradient(circle_at_top_left,rgba(99,102,241,0.14),transparent_32%),linear-gradient(180deg,rgba(15,23,42,0.78)_0%,rgba(17,24,39,0.9)_100%)] p-6 shadow-[0_24px_70px_rgba(2,6,23,0.4)] backdrop-blur sm:p-7">
        <div className="max-w-3xl">
          <h4 className="text-2xl font-bold tracking-tight text-white">Have a Problem? We'll Build the AI Solution</h4>
          <p className="mt-3 text-sm leading-7 text-slate-300">
            Share your problem statement and the AI Solution Assistant will understand the requirement, ask smart follow-ups, suggest the best solution, and generate pricing.
          </p>
        </div>

        <div className="mt-6 rounded-[26px] border border-slate-700/70 bg-slate-950/55 p-4 shadow-[0_20px_60px_rgba(2,6,23,0.4)] sm:p-5">
          {chatError ? (
            <div className="mb-4 rounded-2xl border border-rose-400/25 bg-rose-500/10 px-4 py-3 text-sm leading-6 text-rose-200">
              {chatError}
            </div>
          ) : null}

          <div className="max-h-[420px] space-y-3 overflow-y-auto pr-1">
            {solutionChatMessages.map((message, index) => (
              <div
                key={`${message.role}-${index}-${message.content.slice(0, 18)}`}
                className={`flex ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`max-w-[92%] rounded-[22px] px-4 py-3 text-sm leading-7 whitespace-pre-line shadow-sm ${
                    message.role === 'user'
                      ? 'rounded-tr-md bg-gradient-to-r from-blue-600 to-violet-600 text-white'
                      : 'rounded-tl-md border border-slate-700 bg-slate-900/85 text-slate-100'
                  }`}
                >
                  {message.content}
                </div>
              </div>
            ))}

            {isAssistantTyping ? (
              <div className="flex justify-start">
                <div className="rounded-tl-md rounded-[22px] border border-slate-700 bg-slate-900/85 px-4 py-4 text-slate-100 shadow-sm">
                  <div className="flex items-center gap-2">
                    <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-slate-100 [animation-delay:0ms]" />
                    <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-slate-100/80 [animation-delay:150ms]" />
                    <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-slate-100/60 [animation-delay:300ms]" />
                  </div>
                </div>
              </div>
            ) : null}

            <div ref={solutionChatEndRef} />
          </div>

          <form onSubmit={handleSolutionChatSubmit} className="mt-5 flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="min-w-0 flex-1">
              <input
                type="text"
                value={chatInput}
                onChange={(event) => setChatInput(event.target.value)}
                placeholder="Describe your problem, answer the assistant, or ask for a custom AI solution"
                disabled={isAssistantTyping}
                className="w-full rounded-[22px] border border-slate-700 bg-slate-950/50 px-4 py-4 text-base text-slate-100 outline-none transition focus:border-sky-400/35 focus:ring-4 focus:ring-sky-500/10 disabled:cursor-not-allowed disabled:opacity-60"
              />
            </div>
            <button
              type="submit"
              disabled={!chatInput.trim() || isAssistantTyping}
              className="inline-flex items-center justify-center rounded-full bg-gradient-to-r from-blue-600 to-violet-600 px-6 py-3.5 text-sm font-semibold text-white shadow-lg shadow-blue-900/30 transition hover:-translate-y-0.5 hover:shadow-xl disabled:cursor-not-allowed disabled:opacity-60"
            >
              Send
            </button>
          </form>
        </div>
      </div>

      {showProductsTable ? (
        <div className="mt-8 overflow-hidden rounded-[28px] border border-slate-700/70 bg-slate-950/40">
          <div className="overflow-x-auto">
            <table className="min-w-[1100px] w-full border-collapse text-left">
              <thead className="bg-slate-900/80">
                <tr className="border-b border-slate-700/70">
                  <th className="border-r border-slate-700/70 px-5 py-4 text-base font-semibold text-white">AI Product Name</th>
                  <th className="border-r border-slate-700/70 px-5 py-4 text-base font-semibold text-white">Overview</th>
                  <th className="border-r border-slate-700/70 px-5 py-4 text-base font-semibold text-white">Key Features</th>
                  <th className="border-r border-slate-700/70 px-5 py-4 text-base font-semibold text-white">Pricing</th>
                  <th className="border-r border-slate-700/70 px-5 py-4 text-base font-semibold text-white">Demo Video</th>
                  <th className="border-r border-slate-700/70 px-5 py-4 text-base font-semibold text-white">AI Agent Support</th>
                  <th className="px-5 py-4 text-base font-semibold text-white">Get Started</th>
                </tr>
              </thead>
              <tbody>
                {sampleProducts.map((product) => (
                  <tr key={product.name} className="border-b border-slate-800/80 align-top last:border-b-0">
                    <td className="border-r border-slate-800/80 px-5 py-5 text-sm font-semibold text-violet-200">{product.name}</td>
                    <td className="border-r border-slate-800/80 px-5 py-5 text-sm leading-7 text-slate-300">{product.overview}</td>
                    <td className="border-r border-slate-800/80 px-5 py-5 text-sm leading-7 text-slate-300">{product.features}</td>
                    <td className="border-r border-slate-800/80 px-5 py-5 text-sm text-slate-200">{product.pricing}</td>
                    <td className="border-r border-slate-800/80 px-5 py-5 text-sm">
                      <button
                        type="button"
                        onClick={() => setActiveDemo({ title: product.name, url: product.demoVideoUrl })}
                        className="font-semibold text-sky-200 transition hover:text-sky-100"
                      >
                        {product.demoVideoLabel}
                      </button>
                    </td>
                    <td className="border-r border-slate-800/80 px-5 py-5 text-sm text-emerald-200">{product.agentSupport}</td>
                    <td className="px-5 py-5">
                      <button
                        type="button"
                        className="inline-flex items-center justify-center rounded-full border border-violet-400/30 bg-violet-500/10 px-4 py-2 text-sm font-semibold text-violet-200 transition hover:border-violet-300/40 hover:bg-violet-500/15"
                      >
                        {product.getStarted}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : null}

      {activeDemo ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/95 p-4 sm:p-8">
          <div className="flex h-full w-full max-w-7xl flex-col overflow-hidden rounded-[28px] border border-slate-700/70 bg-slate-950 shadow-[0_30px_90px_rgba(2,6,23,0.7)]">
            <div className="flex items-center justify-between border-b border-slate-700/70 px-5 py-4">
              <h4 className="text-lg font-semibold text-white">{activeDemo.title} Demo</h4>
              <button
                type="button"
                onClick={() => setActiveDemo(null)}
                className="inline-flex items-center justify-center rounded-full border border-slate-700 bg-slate-900/80 px-4 py-2 text-sm font-semibold text-slate-200 transition hover:border-sky-400/35 hover:text-sky-100"
              >
                Close
              </button>
            </div>
            <div className="min-h-0 flex-1 bg-black">
              <iframe
                src={activeDemo.url}
                title={`${activeDemo.title} demo video`}
                className="h-full w-full"
                allow="autoplay; fullscreen"
                allowFullScreen
              />
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function ComingSoonPanel({ label, message }) {
  return (
    <div className="rounded-[32px] border border-violet-400/20 bg-[radial-gradient(circle_at_top_left,rgba(124,58,237,0.18),transparent_26%),linear-gradient(180deg,rgba(15,23,42,0.92)_0%,rgba(14,11,34,0.96)_100%)] p-8 shadow-[0_26px_80px_rgba(2,6,23,0.5)] sm:p-10">
      <div className="max-w-3xl">
        <p className="text-xs font-semibold uppercase tracking-[0.24em] text-violet-700">{label}</p>
        <h3 className="mt-4 text-3xl font-bold tracking-tight text-white">Coming Soon</h3>
        <p className="mt-4 text-base leading-8 text-slate-300">{message}</p>
      </div>
    </div>
  );
}

function MentorAgentPanel() {
  return <VoiceMentorAgent />;
}

function LegacyMentorAgentPanel() {
  const [activeStep, setActiveStep] = useState(null); // null = overview, 1 = linkedin, 2 = naukri

  const linkedinPoints = [
    { text: 'Optimize headline and About section for target roles' },
    { text: 'Improve recruiter-search keywords and profile clarity' },
    { text: 'Refine experience and project descriptions for stronger impact' },
    { text: 'Add featured posts, media, and project links' },
    { text: 'Coming next: guided optimization flow for this platform', coming: true },
  ];

  const naukriPoints = [
    { text: 'Align profile title and key skills with job search goals' },
    { text: 'Improve visibility using role-specific keyword placement' },
    { text: 'Guide resume/profile consistency for better recruiter matching' },
    { text: 'Set preferred roles, locations, and availability status' },
    { text: 'Coming next: Naukri-specific guided optimization flow', coming: true },
  ];

  const introPoints = [
    { text: 'Improve your LinkedIn and Naukri profiles step by step' },
    { text: 'Get platform-specific keyword and headline tips' },
    { text: 'Align resume content with your online presence' },
    { text: 'Follow guided flows for each platform in sequence' },
    { text: 'Coming next: AI-driven profile audit and auto-suggestions', coming: true },
  ];

  const CheckDot = ({ accent }) => (
    <span className={`mt-1 flex h-4 w-4 shrink-0 items-center justify-center rounded-full ${accent}`}>
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
    </span>
  );

  const PointList = ({ points, dotAccent }) => (
    <ul className="space-y-2.5">
      {points.map((pt, i) => (
        <li key={i} className={`flex items-start gap-2.5 rounded-xl border px-3 py-2.5 text-sm leading-5 ${
          pt.coming
            ? 'border-dashed border-slate-600/60 bg-slate-950/25 text-slate-400 italic'
            : 'border-slate-700/50 bg-slate-950/35 text-slate-200'
        }`}>
          {!pt.coming && <CheckDot accent={dotAccent} />}
          {pt.text}
        </li>
      ))}
    </ul>
  );

  const ArrowBtn = ({ onClick, accent, border }) => (
    <button
      type="button"
      onClick={onClick}
      className={`group ml-auto flex items-center gap-2 rounded-full border ${border} px-4 py-2 text-sm font-semibold ${accent} transition hover:scale-105 hover:shadow-lg`}
    >
      <span>Open</span>
      <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4 transition-transform group-hover:translate-x-0.5">
        <path d="M4 10h12M10 4l6 6-6 6" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </button>
  );

  const BackBtn = ({ onClick }) => (
    <button
      type="button"
      onClick={onClick}
      className="flex items-center gap-2 rounded-full border border-slate-700 bg-slate-900 px-4 py-2 text-sm font-semibold text-slate-300 transition hover:border-slate-500 hover:text-white"
    >
      <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
        <path d="M16 10H4M10 4L4 10l6 6" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      Back to Overview
    </button>
  );

  // ── Expanded LinkedIn view ────────────────────────────────────────────
  if (activeStep === 1) {
    return (
      <div className="space-y-5">
        <div className="flex items-center justify-between">
          <BackBtn onClick={() => setActiveStep(null)} />
          <button type="button" onClick={() => setActiveStep(2)} className="group flex items-center gap-2 rounded-full border border-emerald-500/40 bg-emerald-500/10 px-4 py-2 text-sm font-semibold text-emerald-300 transition hover:bg-emerald-500/20">
            Naukri Optimization
            <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4 transition-transform group-hover:translate-x-0.5"><path d="M4 10h12M10 4l6 6-6 6" strokeLinecap="round" strokeLinejoin="round" /></svg>
          </button>
        </div>
        <div className="rounded-[28px] border border-sky-500/30 bg-[radial-gradient(circle_at_top_left,rgba(14,165,233,0.18),transparent_40%),linear-gradient(180deg,rgba(15,23,42,0.95),rgba(10,18,34,0.98))] p-7 shadow-xl">
          <div className="flex items-start gap-4">
            <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-sky-500/20 text-sky-300">
              <svg viewBox="0 0 24 24" fill="currentColor" className="h-6 w-6">
                <path d="M16 8a6 6 0 0 1 6 6v7h-4v-7a2 2 0 0 0-2-2 2 2 0 0 0-2 2v7h-4v-7a6 6 0 0 1 6-6z" />
                <rect x="2" y="9" width="4" height="12" />
                <circle cx="4" cy="4" r="2" />
              </svg>
            </div>
            <div>
              <p className="text-xs font-semibold uppercase tracking-widest text-sky-400">Step 2 · LinkedIn Optimization</p>
              <h2 className="mt-1 text-2xl font-bold text-white">LinkedIn Profile Optimization</h2>
              <p className="mt-2 max-w-2xl text-sm leading-7 text-slate-300">
                Improve headlines, about sections, featured projects, experience summaries, keywords, and recruiter visibility for LinkedIn. A well-optimized LinkedIn profile can 3x your recruiter reach.
              </p>
            </div>
          </div>
          <div className="mt-7 grid gap-4 sm:grid-cols-2">
            {linkedinPoints.map((pt, i) => (
              <div key={i} className={`flex items-start gap-3 rounded-2xl border px-4 py-3.5 text-sm leading-6 ${
                pt.coming
                  ? 'border-dashed border-slate-600/60 bg-slate-950/25 text-slate-400 italic sm:col-span-2'
                  : 'border-sky-500/20 bg-sky-500/5 text-slate-200'
              }`}>
                {!pt.coming && (
                  <span className="mt-1 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-sky-500/30 text-sky-300">
                    <span className="h-1.5 w-1.5 rounded-full bg-sky-300" />
                  </span>
                )}
                {pt.text}
              </div>
            ))}
          </div>
        </div>
      </div>
    );
  }

  // ── Expanded Naukri view ──────────────────────────────────────────────
  if (activeStep === 2) {
    return (
      <div className="space-y-5">
        <div className="flex items-center justify-between">
          <BackBtn onClick={() => setActiveStep(null)} />
          <button type="button" onClick={() => setActiveStep(1)} className="group flex items-center gap-2 rounded-full border border-sky-500/40 bg-sky-500/10 px-4 py-2 text-sm font-semibold text-sky-300 transition hover:bg-sky-500/20">
            <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4 transition-transform group-hover:-translate-x-0.5"><path d="M16 10H4M10 4L4 10l6 6" strokeLinecap="round" strokeLinejoin="round" /></svg>
            LinkedIn Optimization
          </button>
        </div>
        <div className="rounded-[28px] border border-emerald-500/30 bg-[radial-gradient(circle_at_top_left,rgba(16,185,129,0.15),transparent_40%),linear-gradient(180deg,rgba(15,23,42,0.95),rgba(10,18,34,0.98))] p-7 shadow-xl">
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-start gap-4">
              <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-emerald-500/20 text-emerald-300">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-6 w-6">
                  <rect x="2" y="3" width="20" height="14" rx="2" />
                  <path d="M8 21h8M12 17v4" />
                </svg>
              </div>
              <div>
                <p className="text-xs font-semibold uppercase tracking-widest text-emerald-400">Step 3 · Naukri Optimization</p>
                <h2 className="mt-1 text-2xl font-bold text-white">Naukri Profile Optimization</h2>
                <p className="mt-2 max-w-2xl text-sm leading-7 text-slate-300">
                  Make the Naukri profile cleaner, keyword-rich, and better aligned to recruiter searches, role preferences, and resume uploads. Naukri-specific tactics to increase profile views.
                </p>
              </div>
            </div>
            <span className="shrink-0 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wide text-emerald-300">New</span>
          </div>
          <div className="mt-7 grid gap-4 sm:grid-cols-2">
            {naukriPoints.map((pt, i) => (
              <div key={i} className={`flex items-start gap-3 rounded-2xl border px-4 py-3.5 text-sm leading-6 ${
                pt.coming
                  ? 'border-dashed border-slate-600/60 bg-slate-950/25 text-slate-400 italic sm:col-span-2'
                  : 'border-emerald-500/20 bg-emerald-500/5 text-slate-200'
              }`}>
                {!pt.coming && (
                  <span className="mt-1 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-emerald-500/30">
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-300" />
                  </span>
                )}
                {pt.text}
              </div>
            ))}
          </div>
        </div>
      </div>
    );
  }

  // ── Overview: 3 equal-height panels ──────────────────────────────────
  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="rounded-[28px] border border-violet-400/20 bg-[radial-gradient(circle_at_top_left,rgba(124,58,237,0.18),transparent_30%),linear-gradient(180deg,rgba(15,23,42,0.92),rgba(14,11,34,0.96))] px-7 py-6 shadow-xl">
        <div className="inline-flex items-center gap-2 rounded-full border border-violet-400/25 bg-slate-950/50 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.22em] text-violet-300">
          <span className="h-2 w-2 rounded-full bg-violet-400" />
          Mentor Agent
        </div>
        <h2 className="mt-3 text-2xl font-bold tracking-tight text-white">Profile Optimization Workspace</h2>
        <p className="mt-2 max-w-2xl text-sm leading-7 text-slate-300">
          Use Mentor Agent to improve your professional presence across job platforms, not just your resume. This workspace guides you through platform-specific optimization step by step.
        </p>
      </div>

      {/* 3 equal-height panels */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">

        {/* Panel 1 */}
        <div className="flex flex-col rounded-[28px] border border-violet-500/25 bg-[linear-gradient(160deg,rgba(109,40,217,0.18),rgba(15,23,42,0.96))] p-6 shadow-lg">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-violet-500/20 text-violet-300">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-6 w-6">
              <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
              <circle cx="9" cy="7" r="4" />
              <path d="M23 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />
            </svg>
          </div>
          <p className="mt-4 text-xs font-semibold uppercase tracking-widest text-violet-400">Step 1</p>
          <h3 className="mt-1 text-xl font-bold text-white">Mentor Agent</h3>
          <div className="mt-4 flex-1 rounded-2xl border border-violet-500/20 bg-slate-950/40 p-4">
            <h4 className="text-sm font-semibold text-white">Profile Optimization Workspace</h4>
            <p className="mt-2 text-sm leading-6 text-slate-300">
              Use Mentor Agent to improve your professional presence across job platforms, not just your resume. This workspace can guide users through platform-specific optimization next.
            </p>
          </div>
          <PointList points={introPoints} dotAccent="bg-violet-500/30 text-violet-300" />
          <div className="mt-5 flex justify-end">
            <ArrowBtn onClick={() => setActiveStep(1)} accent="text-violet-300" border="border-violet-500/30 bg-violet-500/10 hover:bg-violet-500/20" />
          </div>
        </div>

        {/* Panel 2 */}
        <div className="flex flex-col rounded-[28px] border border-sky-500/25 bg-[linear-gradient(160deg,rgba(14,165,233,0.12),rgba(15,23,42,0.96))] p-6 shadow-lg">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-sky-500/20 text-sky-300">
            <svg viewBox="0 0 24 24" fill="currentColor" className="h-5 w-5">
              <path d="M16 8a6 6 0 0 1 6 6v7h-4v-7a2 2 0 0 0-2-2 2 2 0 0 0-2 2v7h-4v-7a6 6 0 0 1 6-6z" />
              <rect x="2" y="9" width="4" height="12" />
              <circle cx="4" cy="4" r="2" />
            </svg>
          </div>
          <p className="mt-4 text-xs font-semibold uppercase tracking-widest text-sky-400">Step 2</p>
          <h3 className="mt-1 text-xl font-bold text-white">LinkedIn Optimization</h3>
          <p className="mt-3 text-sm leading-6 text-slate-300">
            Improve headlines, about sections, featured projects, experience summaries, keywords, and recruiter visibility for LinkedIn.
          </p>
          <div className="mt-4 flex-1">
            <PointList points={linkedinPoints} dotAccent="bg-sky-500/30 text-sky-300" />
          </div>
          <div className="mt-5 flex justify-end">
            <ArrowBtn onClick={() => setActiveStep(1)} accent="text-sky-300" border="border-sky-500/30 bg-sky-500/10 hover:bg-sky-500/20" />
          </div>
        </div>

        {/* Panel 3 */}
        <div className="flex flex-col rounded-[28px] border border-emerald-500/25 bg-[linear-gradient(160deg,rgba(16,185,129,0.10),rgba(15,23,42,0.96))] p-6 shadow-lg">
          <div className="flex items-center justify-between">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-500/20 text-emerald-300">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-6 w-6">
                <rect x="2" y="3" width="20" height="14" rx="2" />
                <path d="M8 21h8M12 17v4" />
              </svg>
            </div>
            <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-emerald-300">New Section</span>
          </div>
          <p className="mt-4 text-xs font-semibold uppercase tracking-widest text-emerald-400">Step 3</p>
          <h3 className="mt-1 text-xl font-bold text-white">Naukri Optimization</h3>
          <p className="mt-3 text-sm leading-6 text-slate-300">
            Make the Naukri profile cleaner, keyword-rich, and better aligned to recruiter searches, role preferences, and resume uploads.
          </p>
          <div className="mt-4 flex-1">
            <PointList points={naukriPoints} dotAccent="bg-emerald-500/30 text-emerald-300" />
          </div>
          <div className="mt-5 flex justify-end">
            <ArrowBtn onClick={() => setActiveStep(2)} accent="text-emerald-300" border="border-emerald-500/30 bg-emerald-500/10 hover:bg-emerald-500/20" />
          </div>
        </div>

      </div>
    </div>
  );
}

function HelpCenterWidget({ onSelect, isAuthenticated, openAuthModal, requireLogin }) {
  const [isOpen, setIsOpen] = useState(false);
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      content: 'Help Center is here for quick guidance. Ask about resume building, roadmaps, chatbot help, products, or contact support.',
    },
  ]);
  const [quickActions, setQuickActions] = useState([
    { label: 'Resume Help', action: 'resume-help' },
    { label: 'Roadmaps', action: 'roadmap-help' },
    { label: 'Contact', action: 'contact-help' },
  ]);

  const runHelpAction = (action) => {
    if (action === 'open-resume') {
      if (!isAuthenticated) {
        requireLogin('Please login to continue with Resume Builder.');
        return;
      }
      onSelect('resume');
      setIsOpen(false);
      return;
    }
    if (action === 'open-roadmaps') {
      if (!isAuthenticated) {
        requireLogin('Please login to continue with Roadmaps.');
        return;
      }
      onSelect('roadmaps');
      setIsOpen(false);
      return;
    }
    if (action === 'open-chatbot') {
      if (!isAuthenticated) {
        requireLogin('Please login to continue with AI Chatbot.');
        return;
      }
      onSelect('chatbot');
      setIsOpen(false);
      return;
    }
    if (action === 'open-contact') {
      onSelect('contact');
      setIsOpen(false);
      return;
    }
    if (action === 'login') {
      openAuthModal('login');
    }
  };

  const getHelpResponse = (question) => {
    const normalized = question.toLowerCase();

    if (normalized.includes('resume') || normalized.includes('cv')) {
      return {
        content:
          'To make a resume quickly, open Resume Builder and start the guided flow. You can upload an old resume or skip and let the agent collect details step by step.',
        actions: [{ label: 'Open Resume Builder', action: 'open-resume' }],
      };
    }

    if (normalized.includes('roadmap') || normalized.includes('learn') || normalized.includes('path')) {
      return {
        content:
          'For structured learning guidance, open the Roadmaps workspace. It helps users search role-based roadmaps and find a clear learning path.',
        actions: [{ label: 'Open Roadmaps', action: 'open-roadmaps' }],
      };
    }

    if (normalized.includes('chatbot') || normalized.includes('question') || normalized.includes('guide')) {
      return {
        content:
          'The AI Chatbot is best for quick IT and career guidance. Open it when you want fast answers, coding help, or beginner-friendly explanations.',
        actions: [{ label: 'Open AI Chatbot', action: 'open-chatbot' }],
      };
    }

    if (normalized.includes('linkedin')) {
      return {
        content:
          'LinkedIn Optimization is available inside Mentor Agent. It is meant to help with headline, About section, recruiter keywords, and profile impact.',
        actions: isAuthenticated ? [{ label: 'Open Mentor Agent', action: 'open-mentor' }] : [{ label: 'Login', action: 'login' }],
      };
    }

    if (normalized.includes('naukri')) {
      return {
        content:
          'Naukri Optimization is available inside Mentor Agent. It focuses on profile title, keywords, skill matching, and recruiter visibility.',
        actions: isAuthenticated ? [{ label: 'Open Mentor Agent', action: 'open-mentor' }] : [{ label: 'Login', action: 'login' }],
      };
    }

    if (normalized.includes('contact') || normalized.includes('support') || normalized.includes('help center')) {
      return {
        content:
          'For direct support, open the Contact workspace. You will find email, mobile, and LinkedIn contact options there.',
        actions: [{ label: 'Open Contact', action: 'open-contact' }],
      };
    }

    if (normalized.includes('product')) {
      return {
        content:
          'AI Products is the place for packaged solutions and productized AI offerings. You can also explore Mentor Agent and Job Agent from the dashboard.',
        actions: [],
      };
    }

    return {
      content:
        'I can quickly guide you to Resume Builder, Roadmaps, AI Chatbot, Mentor Agent, or Contact support. Try asking: how to make a resume, where are roadmaps, or how to contact support.',
      actions: [
        { label: 'Resume Help', action: 'resume-help' },
        { label: 'Roadmaps', action: 'roadmap-help' },
        { label: 'Contact', action: 'contact-help' },
      ],
    };
  };

  const handleQuickIntent = (intent) => {
    if (intent === 'resume-help') {
      const response = getHelpResponse('resume');
      setMessages((current) => [
        ...current,
        { role: 'user', content: 'How do I make a resume?' },
        { role: 'assistant', content: response.content },
      ]);
      setQuickActions(response.actions);
      return;
    }
    if (intent === 'roadmap-help') {
      const response = getHelpResponse('roadmap');
      setMessages((current) => [
        ...current,
        { role: 'user', content: 'Where can I find roadmaps?' },
        { role: 'assistant', content: response.content },
      ]);
      setQuickActions(response.actions);
      return;
    }
    if (intent === 'contact-help') {
      const response = getHelpResponse('contact support');
      setMessages((current) => [
        ...current,
        { role: 'user', content: 'How can I contact support?' },
        { role: 'assistant', content: response.content },
      ]);
      setQuickActions(response.actions);
      return;
    }
    if (intent === 'open-mentor') {
      if (!isAuthenticated) {
        requireLogin('Please login to continue with Mentor Agent.');
        return;
      }
      onSelect('mentor-agent');
      setIsOpen(false);
      return;
    }
    runHelpAction(intent);
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    const trimmed = input.trim();
    if (!trimmed) return;
    const response = getHelpResponse(trimmed);
    setMessages((current) => [
      ...current,
      { role: 'user', content: trimmed },
      { role: 'assistant', content: response.content },
    ]);
    setQuickActions(response.actions);
    setInput('');
  };

  return (
    <div className="hub-v6-help-widget">
      {isOpen ? (
        <div className="hub-v6-help-panel mb-3 overflow-hidden rounded-[28px] border border-slate-700/70 bg-[linear-gradient(180deg,rgba(10,15,30,0.98)_0%,rgba(8,18,36,0.98)_100%)] shadow-[0_28px_90px_rgba(2,6,23,0.65)] backdrop-blur-xl">
          <div className="flex items-center justify-between border-b border-slate-700/70 px-4 py-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-[0.2em] text-sky-300">Help Center</p>
              <p className="text-xs text-slate-400">Quick guidance</p>
            </div>
            <button
              type="button"
              onClick={() => setIsOpen(false)}
              className="rounded-full border border-slate-700 bg-slate-900/70 p-2 text-slate-300 transition hover:border-sky-400/35 hover:text-sky-200"
              aria-label="Close help center"
            >
              <CloseIcon className="h-4 w-4" />
            </button>
          </div>

          <div className="max-h-[320px] space-y-3 overflow-y-auto px-4 py-4">
            {messages.slice(-6).map((entry, index) => (
              <div key={`${entry.role}-${index}-${entry.content.slice(0, 16)}`} className={`flex ${entry.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div
                  className={`max-w-[90%] break-words rounded-[20px] px-3.5 py-2.5 text-sm leading-7 ${
                    entry.role === 'user'
                      ? 'rounded-tr-md bg-gradient-to-r from-blue-600 via-sky-500 to-violet-600 text-white'
                      : 'rounded-tl-md border border-slate-700 bg-slate-900/85 text-slate-100'
                  }`}
                >
                  {entry.content}
                </div>
              </div>
            ))}
          </div>

          {quickActions.length ? (
            <div className="flex flex-wrap gap-2 px-4 pb-3">
              {quickActions.map((item) => (
                <button
                  key={`${item.label}-${item.action}`}
                  type="button"
                  onClick={() => handleQuickIntent(item.action)}
                  className="inline-flex max-w-full items-center justify-center rounded-full border border-sky-400/25 bg-sky-500/10 px-3 py-2 text-xs font-semibold text-sky-100 transition hover:border-sky-300/40 hover:bg-sky-500/15"
                >
                  <span className="break-words text-center leading-5">{item.label}</span>
                </button>
              ))}
            </div>
          ) : null}

          <form onSubmit={handleSubmit} className="border-t border-slate-700/70 px-4 py-3">
            <div className="flex items-center gap-2">
              <input
                value={input}
                onChange={(event) => setInput(event.target.value)}
                placeholder="Ask for quick help..."
                className="min-w-0 flex-1 rounded-full border border-slate-700 bg-slate-900/85 px-4 py-2.5 text-sm text-slate-100 outline-none transition placeholder:text-slate-500 focus:border-sky-400/35 focus:ring-4 focus:ring-sky-500/10"
              />
              <button
                type="submit"
                className="inline-flex h-10 w-10 items-center justify-center rounded-full bg-white text-slate-900 shadow-lg transition hover:scale-[1.02]"
                aria-label="Send help message"
              >
                <ChatbotIcon className="h-4 w-4" />
              </button>
            </div>
          </form>
        </div>
      ) : null}

      <button
        type="button"
        onClick={() => setIsOpen((current) => !current)}
        className="hub-v6-help-trigger group"
        aria-label={isOpen ? 'Close help center' : 'Open help center'}
        aria-expanded={isOpen}
      >
        <span className="hub-v6-help-trigger-icon">
          <ChatbotIcon className="h-5 w-5" />
          <i aria-hidden="true" />
        </span>
        <span className="hub-v6-help-trigger-copy">
          <strong>Help Center</strong>
          <small>Ask our AI assistant</small>
        </span>
      </button>
    </div>
  );
}

function ContactSupportChatbot() {
  const [input, setInput] = useState('');
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      content:
        'Welcome to AI TECH HUB customer care. Ask about resume help, roadmaps, partnerships, contact details, or support updates.',
    },
  ]);
  const [quickActions, setQuickActions] = useState([
    { label: 'Resume Support', action: 'resume' },
    { label: 'Roadmap Help', action: 'roadmap' },
    { label: 'Contact Details', action: 'contact' },
    { label: 'Partnerships', action: 'partnership' },
  ]);

  const getSupportResponse = (question) => {
    const normalized = question.toLowerCase();

    if (normalized.includes('resume') || normalized.includes('cv')) {
      return {
        content:
          'For resume support, use the Resume Builder workspace and share any missing details step by step. If you still need help, email admin@aitechhub.in for support.',
        actions: [{ label: 'Email Resume Support', href: 'mailto:admin@aitechhub.in' }],
      };
    }

    if (normalized.includes('roadmap') || normalized.includes('learn') || normalized.includes('career path')) {
      return {
        content:
          'For roadmap help, tell us your target role and current skill level. You can also contact us directly if you want guided learning suggestions.',
        actions: [{ label: 'Call Support', href: 'tel:8431655068' }],
      };
    }

    if (normalized.includes('partner') || normalized.includes('business') || normalized.includes('collaboration')) {
      return {
        content:
          'For partnerships or collaboration discussions, please contact AI TECH HUB by email or LinkedIn so the team can respond with the right details.',
        actions: [
          { label: 'Email Partnerships', href: 'mailto:admin@aitechhub.in' },
          { label: 'Open LinkedIn', href: 'https://www.linkedin.com/company/aitechub1/?viewAsMember=true' },
        ],
      };
    }

    if (normalized.includes('contact') || normalized.includes('email') || normalized.includes('phone') || normalized.includes('call')) {
      return {
        content:
          'You can contact AI TECH HUB by email at admin@aitechhub.in or by phone at 8431655068. LinkedIn is also available for updates.',
        actions: [
          { label: 'Send Email', href: 'mailto:admin@aitechhub.in' },
          { label: 'Call Now', href: 'tel:8431655068' },
        ],
      };
    }

    if (normalized.includes('update') || normalized.includes('status') || normalized.includes('response')) {
      return {
        content:
          'For updates on support requests, please contact the team directly by email or phone so they can check the latest status for you.',
        actions: [{ label: 'Send Email', href: 'mailto:admin@aitechhub.in' }],
      };
    }

    return {
      content:
        'I can help with resume support, roadmap guidance, partnerships, and contact details. Try asking about resume support, roadmap help, or how to contact AI TECH HUB.',
      actions: [
        { label: 'Resume Support', action: 'resume' },
        { label: 'Roadmap Help', action: 'roadmap' },
        { label: 'Contact Details', action: 'contact' },
      ],
    };
  };

  const handleQuickAction = (action) => {
    if (action === 'resume' || action === 'roadmap' || action === 'contact' || action === 'partnership') {
      const prompts = {
        resume: 'I need resume support.',
        roadmap: 'I need roadmap help.',
        contact: 'How can I contact AI TECH HUB?',
        partnership: 'I want partnership details.',
      };
      const response = getSupportResponse(prompts[action]);
      setMessages((current) => [
        ...current,
        { role: 'user', content: prompts[action] },
        { role: 'assistant', content: response.content },
      ]);
      setQuickActions(response.actions || []);
      return;
    }

    window.open(action, '_blank', 'noopener,noreferrer');
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    const trimmed = input.trim();
    if (!trimmed) return;

    const response = getSupportResponse(trimmed);
    setMessages((current) => [
      ...current,
      { role: 'user', content: trimmed },
      { role: 'assistant', content: response.content },
    ]);
    setQuickActions(response.actions || []);
    setInput('');
  };

  return (
    <div className="mt-8 overflow-hidden rounded-[28px] border border-slate-700/70 bg-[linear-gradient(180deg,rgba(15,23,42,0.72)_0%,rgba(10,18,34,0.92)_100%)] shadow-[0_24px_70px_rgba(2,6,23,0.45)]">
      <div className="flex items-center justify-between border-b border-slate-700/70 bg-slate-950/35 px-4 py-3">
        <div className="flex items-center gap-3">
          <div className="rounded-2xl bg-sky-500/10 p-2.5 text-sky-300">
            <ChatbotIcon className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-semibold text-white">Customer Care Chatbot</p>
            <p className="text-xs text-slate-400">Fast support guidance inside contact workspace</p>
          </div>
        </div>
        <span className="rounded-full border border-emerald-400/25 bg-emerald-500/10 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-emerald-200">
          Online
        </span>
      </div>

      <div className="max-h-[320px] space-y-3 overflow-y-auto px-4 py-4">
        {messages.slice(-6).map((entry, index) => (
          <div key={`${entry.role}-${index}-${entry.content.slice(0, 18)}`} className={`flex ${entry.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div
              className={`max-w-[88%] break-words rounded-[20px] px-4 py-3 text-sm leading-7 ${
                entry.role === 'user'
                  ? 'rounded-tr-md bg-gradient-to-r from-blue-600 via-sky-500 to-violet-600 text-white'
                  : 'rounded-tl-md border border-slate-700 bg-slate-900/85 text-slate-100'
              }`}
            >
              {entry.content}
            </div>
          </div>
        ))}
      </div>

      {quickActions.length ? (
        <div className="flex flex-wrap gap-2 px-4 pb-3">
          {quickActions.map((item) =>
            item.href ? (
              <a
                key={`${item.label}-${item.href}`}
                href={item.href}
                target={item.href.startsWith('http') ? '_blank' : undefined}
                rel={item.href.startsWith('http') ? 'noreferrer' : undefined}
                className="inline-flex max-w-full items-center justify-center rounded-full border border-sky-400/25 bg-sky-500/10 px-3 py-2 text-xs font-semibold text-sky-100 transition hover:border-sky-300/40 hover:bg-sky-500/15"
              >
                <span className="break-words text-center leading-5">{item.label}</span>
              </a>
            ) : (
              <button
                key={`${item.label}-${item.action}`}
                type="button"
                onClick={() => handleQuickAction(item.action)}
                className="inline-flex max-w-full items-center justify-center rounded-full border border-sky-400/25 bg-sky-500/10 px-3 py-2 text-xs font-semibold text-sky-100 transition hover:border-sky-300/40 hover:bg-sky-500/15"
              >
                <span className="break-words text-center leading-5">{item.label}</span>
              </button>
            ),
          )}
        </div>
      ) : null}

      <form onSubmit={handleSubmit} className="border-t border-slate-700/70 px-4 py-4">
        <div className="flex items-center gap-2">
          <input
            value={input}
            onChange={(event) => setInput(event.target.value)}
            placeholder="Ask customer care..."
            className="min-w-0 flex-1 rounded-full border border-slate-700 bg-slate-900/85 px-4 py-2.5 text-sm text-slate-100 outline-none transition placeholder:text-slate-500 focus:border-sky-400/35 focus:ring-4 focus:ring-sky-500/10"
          />
          <button
            type="submit"
            className="inline-flex h-11 w-11 items-center justify-center rounded-full bg-white text-slate-900 shadow-lg transition hover:scale-[1.02]"
            aria-label="Send customer care message"
          >
            <ChatbotIcon className="h-4 w-4" />
          </button>
        </div>
      </form>
    </div>
  );
}

function ContactPanel() {
  return (
    <div className="grid gap-5 xl:grid-cols-[1.15fr_0.85fr]">
      <div className="rounded-[32px] border border-slate-700/70 bg-[linear-gradient(180deg,rgba(15,23,42,0.92)_0%,rgba(10,18,34,0.96)_100%)] p-7 shadow-[0_26px_80px_rgba(2,6,23,0.5)]">
        <p className="text-xs font-semibold uppercase tracking-[0.24em] text-sky-700">Contact & Support</p>
        <h3 className="mt-4 text-3xl font-bold tracking-tight text-white">Reach out to AI TECH HUB directly</h3>
        <p className="mt-4 text-base leading-8 text-slate-300">
          Contact us for roadmap help, resume support, partnerships, updates, or any guidance related to your AI career journey.
        </p>
        <ContactSupportChatbot />
      </div>

      <div className="space-y-5">
        <div className="rounded-[28px] border border-slate-700/70 bg-[linear-gradient(180deg,rgba(15,23,42,0.92)_0%,rgba(10,18,34,0.96)_100%)] p-6 shadow-[0_24px_70px_rgba(2,6,23,0.45)]">
          <div className="flex items-center gap-3">
            <div className="rounded-2xl bg-sky-500/10 p-3 text-sky-300">
              <MailIcon className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-semibold text-white">Email</p>
              <a
                href="mailto:admin@aitechhub.in"
                className="text-sm text-slate-300 transition hover:text-sky-200"
              >
                admin@aitechhub.in
              </a>
            </div>
          </div>
        </div>
        <div className="rounded-[28px] border border-slate-700/70 bg-[linear-gradient(180deg,rgba(15,23,42,0.92)_0%,rgba(10,18,34,0.96)_100%)] p-6 shadow-[0_24px_70px_rgba(2,6,23,0.45)]">
          <div className="flex items-center gap-3">
            <div className="rounded-2xl bg-emerald-500/10 p-3 text-emerald-300">
              <PhoneIcon className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-semibold text-white">Mobile</p>
              <a
                href="tel:8431655068"
                className="text-sm text-slate-300 transition hover:text-emerald-200"
              >
                8431655068
              </a>
            </div>
          </div>
        </div>
        <div className="rounded-[28px] border border-slate-700/70 bg-[linear-gradient(180deg,rgba(15,23,42,0.92)_0%,rgba(10,18,34,0.96)_100%)] p-6 shadow-[0_24px_70px_rgba(2,6,23,0.45)]">
          <div className="flex items-center gap-3">
            <div className="rounded-2xl bg-blue-500/10 p-3 text-blue-300">
              <SparklesIcon className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-semibold text-white">LinkedIn</p>
              <a
                href="https://www.linkedin.com/company/aitechub1/?viewAsMember=true"
                target="_blank"
                rel="noreferrer"
                className="text-sm text-slate-300 transition hover:text-blue-200"
              >
                AI Tech Hub Company Page
              </a>
            </div>
          </div>
        </div>
      </div>

    </div>
  );
}

function SettingsPanel({ user, openAuthModal, openTermsModal, logout, theme, setTheme }) {
  const initials = (user?.name || user?.email || 'AI')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join('');

  return (
    <div className="grid gap-5 xl:grid-cols-[1.1fr_0.9fr]">
      <section className="hub-v6-settings-card rounded-[28px] border border-slate-700/70 bg-[linear-gradient(180deg,rgba(15,23,42,0.92)_0%,rgba(10,18,34,0.96)_100%)] p-7 shadow-[0_26px_80px_rgba(2,6,23,0.5)]">
        <div className="flex flex-wrap items-center gap-5">
          <div className="grid h-16 w-16 place-items-center rounded-2xl bg-gradient-to-br from-violet-500 via-fuchsia-500 to-cyan-400 text-lg font-bold text-white shadow-lg shadow-violet-950/40">
            {initials || 'AI'}
          </div>
          <div className="min-w-0">
            <p className="text-xs font-semibold uppercase tracking-[0.22em] text-violet-300">Account</p>
            <h3 className="mt-2 truncate text-2xl font-bold text-white">{user?.name || 'AI Tech Hub User'}</h3>
            <p className="mt-1 break-all text-sm text-slate-300">{user?.email}</p>
          </div>
        </div>

        <div className="mt-7 grid gap-4 sm:grid-cols-2">
          <div className="hub-v6-settings-subcard rounded-2xl border border-slate-700/70 bg-slate-950/45 p-4">
            <p className="text-xs uppercase tracking-[0.18em] text-slate-400">Session</p>
            <p className="mt-2 flex items-center gap-2 text-sm font-semibold text-emerald-200"><span className="h-2 w-2 rounded-full bg-emerald-400" />Active</p>
          </div>
          <div className="hub-v6-settings-subcard rounded-2xl border border-slate-700/70 bg-slate-950/45 p-4">
            <p className="text-xs uppercase tracking-[0.18em] text-slate-400">Access</p>
            <p className="mt-2 text-sm font-semibold text-slate-100">All AI workspaces</p>
          </div>
        </div>

        <div className="hub-v6-settings-subcard mt-4 rounded-2xl border border-slate-700/70 bg-slate-950/45 p-4">
          <p className="text-xs uppercase tracking-[0.18em] text-slate-400">Appearance</p>
          <div className="mt-3 grid grid-cols-2 gap-3" role="group" aria-label="Theme selection">
            {['dark', 'light'].map((option) => (
              <button
                key={option}
                type="button"
                onClick={() => setTheme(option)}
                aria-pressed={theme === option}
                className={`rounded-xl border px-4 py-3 text-sm font-semibold capitalize transition ${theme === option ? 'border-violet-400 bg-violet-500/20 text-white' : 'border-slate-700 bg-slate-900/60 text-slate-300 hover:border-slate-500'}`}
              >
                {option} theme
              </button>
            ))}
          </div>
        </div>
      </section>

      <section className="hub-v6-settings-card rounded-[28px] border border-slate-700/70 bg-[linear-gradient(180deg,rgba(15,23,42,0.92)_0%,rgba(10,18,34,0.96)_100%)] p-7 shadow-[0_26px_80px_rgba(2,6,23,0.5)]">
        <div className="flex items-center gap-3">
          <span className="grid h-11 w-11 place-items-center rounded-xl border border-violet-400/20 bg-violet-500/10 text-violet-200"><SettingsIcon className="h-5 w-5" /></span>
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-violet-300">Security</p>
            <h3 className="mt-1 text-xl font-bold text-white">Account controls</h3>
          </div>
        </div>
        <p className="mt-5 text-sm leading-7 text-slate-300">Reset your password securely or sign out of the current AI Tech Hub session.</p>
        <div className="mt-6 grid gap-3">
          <button type="button" onClick={() => openAuthModal('forgot')} className="inline-flex items-center justify-center rounded-xl bg-gradient-to-r from-violet-500 to-fuchsia-500 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-violet-950/30 transition hover:-translate-y-0.5">
            Reset password
          </button>
          <button type="button" onClick={logout} className="hub-v6-settings-logout inline-flex items-center justify-center rounded-xl border border-rose-400/25 bg-rose-500/10 px-5 py-3 text-sm font-semibold text-rose-100 transition hover:border-rose-300/40 hover:bg-rose-500/15">
            Log out
          </button>
          <a href="/admin" className="inline-flex items-center justify-center rounded-xl border border-slate-700 px-5 py-3 text-sm font-semibold text-slate-300">Administrator sign in ↗</a>
        </div>
      </section>

      <section className="hub-v6-settings-card rounded-[28px] border border-slate-700/70 bg-[linear-gradient(180deg,rgba(15,23,42,0.92)_0%,rgba(10,18,34,0.96)_100%)] p-7 shadow-[0_26px_80px_rgba(2,6,23,0.5)] xl:col-span-2">
        <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-violet-300">Legal</p>
            <h3 className="mt-2 text-xl font-bold text-white">Terms and Conditions</h3>
            <p className="mt-2 max-w-2xl text-sm leading-7 text-slate-300">Review the current AI Tech Hub terms on screen or open the complete PDF document.</p>
          </div>
          <div className="flex flex-wrap gap-3">
            <button type="button" onClick={openTermsModal} className="rounded-xl bg-gradient-to-r from-violet-500 to-fuchsia-500 px-5 py-3 text-sm font-semibold text-white">
              View terms
            </button>
            <a href={`${(import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')}/api/v1/legal/terms.pdf`} target="_blank" rel="noreferrer" className="inline-flex items-center rounded-xl border border-violet-400/40 px-5 py-3 text-sm font-semibold text-violet-200 transition hover:bg-violet-500/10">
              Open PDF
            </a>
          </div>
        </div>
      </section>
    </div>
  );
}

function LockedPanel({ label, onLogin }) {
  return (
    <div className="rounded-[32px] border border-sky-400/20 bg-[radial-gradient(circle_at_top_left,rgba(59,130,246,0.16),transparent_28%),linear-gradient(180deg,rgba(15,23,42,0.92)_0%,rgba(10,18,34,0.96)_100%)] p-8 shadow-[0_26px_80px_rgba(2,6,23,0.5)]">
      <div className="max-w-2xl">
        <p className="text-xs font-semibold uppercase tracking-[0.22em] text-blue-700">Protected Workspace</p>
        <h3 className="mt-4 text-3xl font-bold tracking-tight text-white">{label} requires login</h3>
        <p className="mt-4 text-base leading-8 text-slate-300">
          Sign in to access the full dashboard tools, including roadmap retrieval, ATS resume generation, AI chatbot workflows, and product workspaces.
        </p>
        <button
          type="button"
          onClick={onLogin}
          className="mt-8 inline-flex items-center justify-center rounded-full bg-gradient-to-r from-blue-600 via-sky-500 to-violet-600 px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-blue-200/70 transition hover:-translate-y-0.5"
        >
          Login to Continue
        </button>
      </div>
    </div>
  );
}

function Home() {
  const { isAuthenticated, isAuthLoading, user, openAuthModal, openTermsModal, requireLogin, logout, authorizedFetch } = useAuth();
  const [theme, setTheme] = useState(() => {
    if (typeof window === 'undefined') return 'dark';
    return window.localStorage.getItem('ai-tech-hub-theme') === 'light' ? 'light' : 'dark';
  });
  const [activeView, setActiveView] = useState(() => {
    if (typeof window === 'undefined') {
      return 'home';
    }
    return hashToView[window.location.hash] || 'home';
  });
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);
  const [roadmapQuery, setRoadmapQuery] = useState('');
  const [paymentAccess, setPaymentAccess] = useState(null);
  const [paywallProduct, setPaywallProduct] = useState(null);

  const refreshPaymentAccess = useCallback(async () => {
    if (!isAuthenticated) {
      setPaymentAccess(null);
      return {};
    }
    try {
      const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
      const response = await authorizedFetch(`${apiBaseUrl}/api/v1/payments/access`);
      if (!response.ok) throw new Error('Could not load payment access.');
      const data = await response.json();
      setPaymentAccess(data.access || {});
      return data.access || {};
    } catch {
      setPaymentAccess({});
      return {};
    }
  }, [authorizedFetch, isAuthenticated]);

  useEffect(() => {
    refreshPaymentAccess();
  }, [refreshPaymentAccess]);

  const handleSelectView = useCallback((nextView) => {
    const item = navigationItems.find((entry) => entry.id === nextView);
    if (item?.protected && !isAuthenticated) {
      requireLogin(`Please login to continue with ${item.label}.`);
      return;
    }

    const paidProductId = paidViewProducts[nextView];
    if (paidProductId && !paymentAccess?.[paidProductId]) {
      setPaywallProduct(paidProductId);
      setActiveView('payments');
      window.history.replaceState(null, '', viewToHash.payments);
      setMobileSidebarOpen(false);
      return;
    }

    setPaywallProduct(null);
    if (nextView === 'roadmaps') {
      setRoadmapQuery('');
    }
    setActiveView(nextView);
    window.history.replaceState(null, '', viewToHash[nextView] || '#home');
    setMobileSidebarOpen(false);
  }, [isAuthenticated, paymentAccess, requireLogin]);

  useEffect(() => {
    const productId = paidViewProducts[activeView];
    if (paymentAccess && productId && !paymentAccess[productId]) {
      handleSelectView(activeView);
    }
  }, [activeView, handleSelectView, paymentAccess]);

  useEffect(() => {
    window.localStorage.setItem('ai-tech-hub-theme', theme);
  }, [theme]);

  useEffect(() => {
    const openRoadmaps = (event) => {
      setRoadmapQuery(event?.detail?.query || '');
      handleSelectView('roadmaps');
    };
    const openChatbot = () => handleSelectView('chatbot');
    const openResume = () => handleSelectView('resume');
    const openProducts = () => handleSelectView('products');
    const openJobAgent = () => handleSelectView('job-agent');
    const openMentorAgent = () => handleSelectView('mentor-agent');

    window.addEventListener('open-roadmaps-library', openRoadmaps);
    window.addEventListener('open-ai-chatbot', openChatbot);
    window.addEventListener('open-resume-builder', openResume);
    window.addEventListener('focus-ai-products-card', openProducts);
    window.addEventListener('open-ai-job-agent', openJobAgent);
    window.addEventListener('open-mentor-agent', openMentorAgent);

    return () => {
      window.removeEventListener('open-roadmaps-library', openRoadmaps);
      window.removeEventListener('open-ai-chatbot', openChatbot);
      window.removeEventListener('open-resume-builder', openResume);
      window.removeEventListener('focus-ai-products-card', openProducts);
      window.removeEventListener('open-ai-job-agent', openJobAgent);
      window.removeEventListener('open-mentor-agent', openMentorAgent);
    };
  }, [handleSelectView]);

  useEffect(() => {
    const syncViewWithHash = () => {
      const nextView = hashToView[window.location.hash] || 'home';
      handleSelectView(nextView);
    };

    window.addEventListener('hashchange', syncViewWithHash);
    return () => window.removeEventListener('hashchange', syncViewWithHash);
  }, [handleSelectView]);

  const currentMeta = useMemo(() => panelMeta[activeView] || panelMeta.home, [activeView]);

  const renderToolView = (view, panel) => (
    <div className={`hub-v6-tool-view hub-v6-tool-${view}`}>
      {panel}
    </div>
  );

  const renderPanel = () => {
    if (!isAuthenticated && protectedViews.has(activeView)) {
      return <LockedPanel label={currentMeta.title} onLogin={() => openAuthModal('login')} />;
    }

    switch (activeView) {
      case 'referrals':
        return renderToolView('referrals', <ReferralsPanel />);
      case 'roadmaps':
        return renderToolView('roadmaps', <RoadmapLibrarySection embedded initialQuery={roadmapQuery} />);
      case 'resume':
        return renderToolView('resume', <ResumeBuilderSection embedded />);
      case 'chatbot':
        return renderToolView('chatbot', <AICareerChatbotCard />);
      case 'products':
        return renderToolView('products', <SolutionConsultantChat />);
      case 'job-agent':
        return renderToolView('job-agent', <AIJobAgentSection />);
      case 'mentor-agent':
        return renderToolView('mentor-agent', <MentorAgentPanel />);
      case 'payments':
        return renderToolView('payments', (
          <PaymentsPanel
            onSelect={handleSelectView}
            initialProductId={paywallProduct}
            onPaymentVerified={refreshPaymentAccess}
          />
        ));
      case 'contact':
        return renderToolView('contact', <ContactPanel />);
      case 'settings':
        return renderToolView('settings', <SettingsPanel user={user} openAuthModal={openAuthModal} openTermsModal={openTermsModal} logout={logout} theme={theme} setTheme={setTheme} />);
      default:
        return (
          <RedesignedHomePanel
            onSelect={handleSelectView}
            isAuthenticated={isAuthenticated}
            openAuthModal={openAuthModal}
          />
        );
    }
  };

  return (
    <div className={`hub-v6-shell hub-v6-theme-${theme}`}>
      <header className="hub-v6-header">
        <div className="hub-v6-wrap">
          <div className="hub-v6-navrow hub-v6-glass">
            <button type="button" className="hub-v6-brand" onClick={() => handleSelectView('home')}>
              <span className="hub-v6-brand-mark"><LogoMark /></span>
              <span>AI Tech Hub</span>
            </button>

            <nav className="hub-v6-nav" aria-label="Primary navigation">
              {navigationItems.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={activeView === item.id ? 'is-active' : ''}
                  aria-current={activeView === item.id ? 'page' : undefined}
                  onClick={() => handleSelectView(item.id)}
                >
                  {item.label}
                </button>
              ))}
            </nav>

            <div className="hub-v6-account">
              {!isAuthLoading && isAuthenticated ? (
                <span className="hub-v6-user-pill">{user?.name ? `Hi, ${user.name.split(' ')[0]}` : 'Logged in'}</span>
              ) : !isAuthLoading ? (
                <button type="button" onClick={() => openAuthModal('login')}>Log in</button>
              ) : null}
              <button
                type="button"
                className="hub-v6-menu-button"
                aria-label={mobileSidebarOpen ? 'Close navigation' : 'Open navigation'}
                aria-expanded={mobileSidebarOpen}
                onClick={() => setMobileSidebarOpen((current) => !current)}
              >
                {mobileSidebarOpen ? <CloseIcon className="h-5 w-5" /> : <MenuIcon className="h-5 w-5" />}
              </button>
            </div>
          </div>

          <nav className={`hub-v6-mobile-nav hub-v6-glass ${mobileSidebarOpen ? 'is-open' : ''}`} aria-label="Mobile navigation">
            {navigationItems.map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  type="button"
                  className={activeView === item.id ? 'is-active' : ''}
                  aria-current={activeView === item.id ? 'page' : undefined}
                  onClick={() => handleSelectView(item.id)}
                >
                  <Icon />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      <main className="hub-v6-wrap hub-v6-page">
        {activeView !== 'home' ? (
          <div className="hub-v6-workspace-heading hub-v6-glass">
            <div>
              <span>{currentMeta.eyebrow}</span>
              <h1>{currentMeta.title}</h1>
            </div>
            {currentMeta.description ? <p>{currentMeta.description}</p> : null}
          </div>
        ) : null}
        {renderPanel()}
      </main>

      {activeView !== 'chatbot' ? (
        <HelpCenterWidget
          onSelect={handleSelectView}
          isAuthenticated={isAuthenticated}
          openAuthModal={openAuthModal}
          requireLogin={requireLogin}
        />
      ) : null}
    </div>
  );
}

export default Home;
