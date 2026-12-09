import { useEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import { createPortal } from 'react-dom';
import { useAuth } from '../context/AuthContext';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');

const minimumProcessingDelayMs = 1200;
const minimumAssistantDelayMs = 900;
const minimumLocalAssistantDelayMs = 2500;
const ROADMAP_SYNC_STORAGE_KEY = 'ai-tech-hub-roadmap-sync-pending';
const ROADMAP_UNAVAILABLE_MESSAGE = 'This roadmap is not available in our library yet. We have noted your request and will update it when the roadmap becomes available. Please check back later.';

function isNotebookFile(fileName = '') {
  return /\.ipynb$/i.test(fileName.trim());
}

function isUnverifiedDriveFolder(file) {
  return /drive\.google\.com\/drive\/folders\//i.test(file?.url || '')
    && !file?.id
    && !file?.preview_url
    && !file?.download_url;
}

function normalizeRoadmapQuery(value = '') {
  return value
    .replace(/\b(forntend|fronted|front\s+end)\b/gi, 'frontend')
    .replace(/\b(back\s+end)\b/gi, 'backend')
    .replace(/\b(full\s+stack)\b/gi, 'full stack')
    .replace(/\b(phyton|pyhton|pythn)\b/gi, 'python')
    .replace(/\b(javasript|javscript)\b/gi, 'javascript')
    .replace(/\b(devloper|developper)\b/gi, 'developer')
    .replace(/\b(data\s+scince|datascience)\b/gi, 'data science')
    .replace(/\s+/g, ' ')
    .trim();
}

const roadmapKeywords = [
  'roadmap',
  // languages & platforms
  'python', 'sql', 'java', 'golang', 'go lang', 'rust', 'php', 'ruby', 'c#', '.net',
  'javascript', 'typescript', 'react', 'node', 'nodejs', 'html', 'css',
  'kotlin', 'swift', 'flutter', 'dart', 'scala', 'r language',
  // roles
  'data scientist', 'data science', 'data analyst', 'data analytics', 'data engineering',
  'data engineer', 'business analyst', 'business intelligence',
  'full stack', 'fullstack', 'frontend', 'backend', 'web development',
  'mobile developer', 'android developer', 'ios developer',
  'software engineer', 'software developer',
  // AI / ML
  'ai', 'genai', 'llm', 'rag', 'ml', 'machine learning', 'deep learning',
  'artificial intelligence', 'prompt engineer', 'nlp',
  'ai engineer', 'ai architect', 'ai solutions',
  'generative ai', 'gen ai',
  // cloud / devops
  'devops', 'cloud', 'aws', 'azure', 'gcp', 'kubernetes', 'docker',
  'infrastructure', 'platform engineer', 'site reliability',
  // security
  'cybersecurity', 'security engineer', 'ethical hacking', 'penetration testing',
  // other
  'sap', 'blockchain', 'web3',
];

const GREETING_MESSAGE = {
  role: 'assistant',
  content:
    "Hi! I'm your Career Roadmap Guide. I can help you find the right learning path, generate roadmaps, and answer questions along the way. Type 'hi' to get started, or tell me directly which roadmap you need!",
};

const initialChatMessages = [GREETING_MESSAGE];

// ─── Conversation phase constants ────────────────────────────────────────────
const PHASE = {
  IDLE: 'idle',
  WELCOMED: 'welcomed',
  OFFERING_GUIDANCE: 'offering_guidance',
  ASKING_BACKGROUND: 'asking_background',
  ASKING_EXPERIENCE: 'asking_experience',
  ASKING_INTERESTS: 'asking_interests',
  SUGGESTING: 'suggesting',
  GENERATING: 'generating',
  DONE: 'done',
};

const greetingPattern = /^(hi|hii|hello|hey|good morning|good afternoon|good evening)\b/i;
const broadRoadmapPattern = /\b(i need|need|want|looking for|show|give|suggest).*\b(roadmap|roadmaps)\b|\broadmap(s)?\b/i;
const confusedPattern = /\b(don'?t know|dont know|do not know|dono|donno|anything|confused|not sure|no idea|clueless|lost|help me|where (do i|to) start|what (should|course|do)|help|guide me)\b/i;
const affirmativePattern = /^(okay|ok|sure|yes|yeah|yep|alright|go ahead|proceed|sounds good|let'?s go|next)\b/i;
const proceedPattern = /\b(proceed|yes|yeah|ok|okay|sure|go ahead|let'?s go|sounds good|let'?s do it|start|continue)\b/i;
// Detects "generate X", "can you generate X", "create X roadmap", "show X roadmap", etc.
const generateIntentPattern = /\b(generate|create|build|make|show|give me|get me|i want|i need)\b/i;

function looksLikeRoadmapRequest(text) {
  const lower = text.toLowerCase();
  return roadmapKeywords.some((keyword) => lower.includes(keyword));
}

/**
 * Strips intent verbs from a message to extract the actual topic.
 * e.g. "Can you generate Data Scientist" → "Data Scientist"
 */
function extractTopicFromGenerateIntent(text) {
  return text
    .replace(/^(can you|could you|please|hey|hi)?\s*/i, '')
    .replace(/\b(generate|create|build|make|show me|give me|get me|i want|i need|a |an |the |for me)\b/gi, ' ')
    .replace(/\s{2,}/g, ' ')
    .trim();
}

function inferRoadmapFromInterests(background, experience, interests) {
  const combined = `${interests} ${background}`.toLowerCase();
  // Check specific roles BEFORE generic keywords to avoid false matches
  if (/data scientist|data science/.test(combined)) return 'Data Science roadmap';
  if (/data engineer(ing)?/.test(combined)) return 'Data Engineering roadmap';
  if (/data anal(yst|ytic)/.test(combined)) return 'Data Analytics roadmap';
  if (/business analyst|business intelligence/.test(combined)) return 'Data Analytics roadmap';
  if (/ai|genai|gen ai|llm|rag|machine learning|deep learning|artificial intelligence/.test(combined)) return 'Generative AI Engineer roadmap';
  if (/cloud|aws|azure|gcp|devops|kubernetes|docker/.test(combined)) return 'Cloud & DevOps roadmap';
  if (/cyber|security|ethical hacking|penetration/.test(combined)) return 'Cybersecurity roadmap';
  if (/mobile|android|ios|flutter/.test(combined)) return 'Mobile App Development roadmap';
  if (/backend|api|server|node|python|java|django|fastapi/.test(combined)) return 'Backend Engineering roadmap';
  if (/web|frontend|react|javascript|html|css|full.?stack/.test(combined)) return 'Full Stack Web Development roadmap';
  if (/sql|database|db/.test(combined)) return 'SQL & Database roadmap';
  if (/sap/.test(combined)) return 'SAP roadmap';
  const expLevel = experience.toLowerCase();
  if (/beginner|new|no experience|zero|starter/.test(expLevel)) return 'Python roadmap';
  return 'Full Stack Web Development roadmap';
}

function RoadmapLibrarySection({ embedded = false, initialQuery = '' }) {
  const { isAuthenticated, requireLogin, authorizedFetch } = useAuth();
  const [query, setQuery] = useState(initialQuery);
  const [isLoading, setIsLoading] = useState(false);
  const [isSyncing, setIsSyncing] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const [message, setMessage] = useState('');
  const [guidance, setGuidance] = useState('');
  const [status, setStatus] = useState(null);
  const [toast, setToast] = useState('');
  const [processingLabel, setProcessingLabel] = useState('AI agents are generating your roadmap...');
  const [chatMessages, setChatMessages] = useState(initialChatMessages);
  const [activePreview, setActivePreview] = useState(null);

  // Guided conversation state
  const [convPhase, setConvPhase] = useState(PHASE.IDLE);
  const [userBackground, setUserBackground] = useState('');
  const [userExperience, setUserExperience] = useState('');
  const [userInterests, setUserInterests] = useState('');
  const [suggestedRoadmap, setSuggestedRoadmap] = useState('');
  const [clarificationOptions, setClarificationOptions] = useState([]);
  const [previewQuery, setPreviewQuery] = useState('');
  const [previewMessages, setPreviewMessages] = useState([]);
  const [previewError, setPreviewError] = useState('');
  const [previewAiMode, setPreviewAiMode] = useState('unknown');
  const [isPreviewHelperMinimized, setIsPreviewHelperMinimized] = useState(false);
  const [pdfText, setPdfText] = useState('');
  const [pdfTextLoading, setPdfTextLoading] = useState(false);
  const [pdfTextError, setPdfTextError] = useState('');
  const [isListening, setIsListening] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const recognitionRef = useRef(null);
  const syncPollTimeoutRef = useRef(null);

  useEffect(() => {
    setQuery(initialQuery || '');
  }, [initialQuery]);

  useEffect(() => {
    const openRoadmapsLibrary = (event) => {
      const nextQuery = event?.detail?.query || '';
      setQuery(nextQuery);

      if (!embedded) {
        window.setTimeout(() => {
          document.querySelector('#roadmaps-panel')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }, 80);
      }
    };

    window.addEventListener('open-roadmaps-library', openRoadmapsLibrary);
    return () => window.removeEventListener('open-roadmaps-library', openRoadmapsLibrary);
  }, [embedded]);

  useEffect(() => {
    if (!toast) return undefined;
    const timeout = window.setTimeout(() => setToast(''), 2600);
    return () => window.clearTimeout(timeout);
  }, [toast]);

  useEffect(() => () => {
    if (syncPollTimeoutRef.current) {
      window.clearTimeout(syncPollTimeoutRef.current);
      syncPollTimeoutRef.current = null;
    }
  }, []);

  useEffect(() => {
    if (!activePreview) return undefined;

    const originalOverflow = document.body.style.overflow;
    const handleEscape = (event) => {
      if (event.key === 'Escape') {
        setActivePreview(null);
      }
    };

    document.body.style.overflow = 'hidden';
    window.addEventListener('keydown', handleEscape);

    return () => {
      document.body.style.overflow = originalOverflow;
      window.removeEventListener('keydown', handleEscape);
    };
  }, [activePreview]);

  useEffect(() => {
    if (!activePreview?.fileId) {
      setPdfText('');
      setPdfTextLoading(false);
      setPdfTextError('');
      return undefined;
    }

    if (isNotebookFile(activePreview.name)) {
      setPdfText('');
      setPdfTextLoading(false);
      setPdfTextError('Notebook preview is not supported in the browser. Download the .ipynb file to open it in Jupyter Notebook or Google Colab.');
      return undefined;
    }

    if (activePreview.textContent) {
      setPdfText(activePreview.textContent);
      setPdfTextLoading(false);
      setPdfTextError('');
      return undefined;
    }

    let cancelled = false;
    setPdfText('');
    setPdfTextError('');
    setPdfTextLoading(true);

    authorizedFetchRef.current(`${API_BASE_URL}/api/v1/roadmaps/extract-text/${activePreview.fileId}`)
      .then(async (response) => {
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.detail || 'Document text could not be loaded.');
        return data;
      })
      .then((data) => {
        if (cancelled) return;
        if (data.text) {
          setPdfText(data.text);
          setPdfTextError('');
        } else {
          setPdfTextError('Document text could not be extracted. The AI can still answer using general knowledge.');
        }
      })
      .catch(() => {
        if (!cancelled) setPdfTextError('Could not load document text. The AI can still answer using general knowledge.');
      })
      .finally(() => {
        if (!cancelled) setPdfTextLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [activePreview?.fileId, activePreview?.textContent]);

  const authorizedFetchRef = useRef(authorizedFetch);
  useEffect(() => {
    authorizedFetchRef.current = authorizedFetch;
  });

  useEffect(() => {
    if (!isAuthenticated) {
      clearSyncPolling();
      setStatus(null);
      setResult(null);
      setMessage('');
      setGuidance('');
      setChatMessages([GREETING_MESSAGE]);
      setConvPhase(PHASE.IDLE);
      setClarificationOptions([]);
      return;
    }

    const loadStatus = async () => {
      try {
        const response = await authorizedFetchRef.current(`${API_BASE_URL}/api/v1/roadmaps/status`);
        const data = await response.json().catch(() => ({}));
        if (response.ok) {
          setStatus(data);
        }
      } catch {
        // Keep status failure quiet.
      }
    };

    loadStatus();
  }, [isAuthenticated]);

  useEffect(() => {
    if (!isAuthenticated) {
      return;
    }

    if (!status) {
      return;
    }

    if (!status.sync_running && !hasPendingSync()) {
      return;
    }

    if (isSyncing) {
      return;
    }

    setIsSyncing(true);
    setError('');
    setProcessingLabel('AI agents are refreshing roadmap generation data...');
    pushSyncProcessingMessage();
    startSyncPolling();
  }, [isAuthenticated, isSyncing, status]);

  const resetRoadmapPanel = () => {
    setQuery('');
    setResult(null);
    setError('');
    setMessage('');
    setGuidance('');
    setChatMessages([GREETING_MESSAGE]);
    setConvPhase(PHASE.IDLE);
    setUserBackground('');
    setUserExperience('');
    setUserInterests('');
    setSuggestedRoadmap('');
    setClarificationOptions([]);
  };

  const clearSyncPolling = () => {
    if (syncPollTimeoutRef.current) {
      window.clearTimeout(syncPollTimeoutRef.current);
      syncPollTimeoutRef.current = null;
    }
  };

  const hasPendingSync = () => {
    try {
      return window.sessionStorage.getItem(ROADMAP_SYNC_STORAGE_KEY) === '1';
    } catch {
      return false;
    }
  };

  const markPendingSync = () => {
    try {
      window.sessionStorage.setItem(ROADMAP_SYNC_STORAGE_KEY, '1');
    } catch {
      // Ignore storage access issues.
    }
  };

  const clearPendingSync = () => {
    try {
      window.sessionStorage.removeItem(ROADMAP_SYNC_STORAGE_KEY);
    } catch {
      // Ignore storage access issues.
    }
  };

  const pushSyncProcessingMessage = () => {
    setChatMessages((current) => (
      current.some((entry) => entry.role === 'processing')
        ? current
        : [...current, { role: 'processing', content: 'Processing' }]
    ));
  };

  const startSyncPolling = () => {
    clearSyncPolling();

    const maxWaitMs = 5 * 60 * 1000;
    const intervalMs = 3000;
    const startedAt = Date.now();

    const poll = async () => {
      if (Date.now() - startedAt > maxWaitMs) {
        clearPendingSync();
        setChatMessages((current) => [
          ...current.filter((entry) => entry.role !== 'processing'),
          { role: 'assistant', content: 'Sync is taking longer than expected. It is still running in the background, so please wait a moment and try searching again.' },
        ]);
        setIsSyncing(false);
        clearSyncPolling();
        return;
      }

      try {
        const statusRes = await authorizedFetchRef.current(`${API_BASE_URL}/api/v1/roadmaps/status`);
        const statusData = await statusRes.json().catch(() => ({}));

        if (statusRes.status === 401) {
          clearPendingSync();
          clearSyncPolling();
          setChatMessages((current) => [
            ...current.filter((entry) => entry.role !== 'processing'),
            {
              role: 'assistant',
              content: 'Your session expired while the roadmap library was syncing. Please log in again to check the final sync status.',
            },
          ]);
          setError('Session expired. Please login again.');
          setIsSyncing(false);
          requireLogin('Your session expired while syncing the roadmap library. Please log in again.');
          return;
        }

        if (statusRes.ok && statusData.sync_running === false) {
          clearPendingSync();
          const fileCount = statusData.indexed_files || 0;
          setStatus((current) => ({
            ...(current || {}),
            configured: true,
            ready: fileCount > 0,
            source: 'drive_index',
            synced_at: statusData.synced_at || '',
          }));
          setChatMessages((current) => [
            ...current.filter((entry) => entry.role !== 'processing'),
            {
              role: 'assistant',
              content:
                fileCount > 0
                  ? `Roadmap library synced! ${fileCount} files are now indexed and ready. Tell me which roadmap you want to learn!`
                  : 'Sync complete. No files were found yet, so make sure your Google Drive folder has roadmap documents.',
            },
          ]);
          setToast('Drive synced successfully.');
          setIsSyncing(false);
          clearSyncPolling();
          return;
        }
      } catch {
        // Keep polling quietly on transient errors.
      }

      syncPollTimeoutRef.current = window.setTimeout(poll, intervalMs);
    };

    syncPollTimeoutRef.current = window.setTimeout(poll, intervalMs);
  };

  const speakText = (text) => {
    if (!window.speechSynthesis) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = 'en-US';
    utterance.rate = 1;
    utterance.onend = () => setIsSpeaking(false);
    utterance.onerror = () => setIsSpeaking(false);
    setIsSpeaking(true);
    window.speechSynthesis.speak(utterance);
  };

  const stopVoice = () => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        // ignore if already stopped
      }
      recognitionRef.current = null;
    }
    if (window.speechSynthesis) {
      window.speechSynthesis.cancel();
    }
    setIsListening(false);
    setIsSpeaking(false);
  };

  const runPreviewAssistantChat = async (userMessage, useVoice = false) => {
    const trimmed = userMessage.trim();
    if (!trimmed) return;

    if (!isAuthenticated) {
      requireLogin('Please login to continue with Structured Learning Roadmaps.');
      return;
    }

    setPreviewError('');
    setPreviewMessages((current) => [
      ...current,
      { role: 'user', content: trimmed },
      { role: 'processing', content: 'Thinking...' },
    ]);

    const startedAt = Date.now();

    try {
      const response = await authorizedFetch(`${API_BASE_URL}/api/v1/preview-chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          document_name: activePreview?.name || 'roadmap PDF',
          document_text: pdfText || '',
          question: trimmed,
        }),
      });

      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        if (response.status === 401) {
          requireLogin('Please login to continue with Structured Learning Roadmaps.');
          throw new Error('Please login to continue.');
        }
        const detail = data.detail;
        const errorMsg = typeof detail === 'string'
          ? detail
          : Array.isArray(detail)
            ? detail.map((d) => d?.msg || JSON.stringify(d)).join(', ')
            : 'Roadmap preview assistant failed. Please try again.';
        throw new Error(errorMsg);
      }

      const elapsed = Date.now() - startedAt;
      if (elapsed < minimumAssistantDelayMs) {
        await new Promise((resolve) => window.setTimeout(resolve, minimumAssistantDelayMs - elapsed));
      }

      const reply = data.answer || 'I am here to help with this roadmap preview.';
      setPreviewAiMode(data.used_ai ? 'ai' : 'fallback');
      setPreviewMessages((current) => [
        ...current.filter((entry) => entry.role !== 'processing'),
        { role: 'assistant', content: reply },
      ]);

      if (useVoice) {
        speakText(reply);
      }
    } catch (requestError) {
      setPreviewMessages((current) => current.filter((entry) => entry.role !== 'processing'));
      setPreviewError(requestError.message || 'Something went wrong while talking to the preview assistant.');
    } finally {
      setIsListening(false);
    }
  };

  const startPreviewVoiceRecognition = async () => {
    stopVoice();

    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Recognition) {
      setPreviewError('Voice recognition is not available in this browser.');
      return;
    }

    if (navigator.mediaDevices?.getUserMedia) {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        stream.getTracks().forEach((track) => track.stop());
      } catch (streamError) {
        setPreviewError('Microphone access is required for voice ask. Please allow access and try again.');
        return;
      }
    }

    const recognition = new Recognition();
    recognitionRef.current = recognition;
    recognition.lang = 'en-US';
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    recognition.onstart = () => {
      setPreviewError('');
      setIsListening(true);
    };
    recognition.onresult = (event) => {
      const transcript = event.results[0]?.[0]?.transcript?.trim();
      if (transcript) {
        setPreviewQuery(transcript);
        runPreviewAssistantChat(transcript, true);
      } else {
        setPreviewError('No speech was detected. Please speak clearly and try again.');
      }
    };
    recognition.onnomatch = () => {
      setPreviewError('I could not understand that. Please try again.');
    };
    recognition.onerror = (event) => {
      const errorMessage = event?.error;
      if (errorMessage === 'not-allowed' || errorMessage === 'service-not-allowed') {
        setPreviewError('Microphone permission denied. Please allow microphone access and try again.');
      } else if (errorMessage === 'no-speech') {
        setPreviewError('No speech detected. Please speak more clearly or try again.');
      } else if (errorMessage === 'audio-capture') {
        setPreviewError('Microphone not found or unavailable. Check your microphone and try again.');
      } else {
        setPreviewError(`Voice recognition failed: ${errorMessage || 'unknown error'}. Please try again.`);
      }
      setIsListening(false);
      recognitionRef.current = null;
    };
    recognition.onend = () => {
      setIsListening(false);
      recognitionRef.current = null;
    };
    recognition.start();
  };

  const handlePreviewSubmit = async (event) => {
    event.preventDefault();
    const trimmed = previewQuery.trim();
    if (!trimmed) return;
    setPreviewQuery('');
    await runPreviewAssistantChat(trimmed);
  };

  useEffect(() => {
    if (!activePreview) return undefined;

    const notebookMessage = isNotebookFile(activePreview.name)
      ? `Hi! This is a Jupyter notebook named "${activePreview.name}". Browser preview and automatic text extraction are not available for .ipynb files here. Download it to view the code cells in Jupyter Notebook or Google Colab. I can still help explain the general Python topic.`
      : `Hi! I am your AI Teacher for "${activePreview.name}". ${activePreview.textContent ? 'I have the full document text loaded and can explain its concepts clearly.' : 'I will load the document text now. Once it is ready, I can answer from its content; otherwise, I can still help with the general topic.'} Go ahead and ask about anything you see!`;
    setPreviewQuery('');
    setPreviewMessages([
      {
        role: 'assistant',
        content: notebookMessage,
      },
    ]);
    setPreviewError('');
    setPreviewAiMode('unknown');
    setIsPreviewHelperMinimized(false);
    setPdfTextError('');
    return undefined;
  }, [activePreview]);

  const runSearch = async (searchQuery) => {
    const trimmed = searchQuery.trim();
    if (!trimmed) return;

    if (!isAuthenticated) {
      requireLogin('Please login to continue with Structured Learning Roadmaps.');
      return;
    }

    setIsLoading(true);
    setError('');
    setMessage('');
    setGuidance('');
    setResult(null);
    setProcessingLabel('AI agents are generating your roadmap...');

    const startedAt = Date.now();

    try {
      const response = await authorizedFetch(`${API_BASE_URL}/api/v1/roadmaps/search`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ query: trimmed }),
      });

      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        if (response.status === 401) {
          requireLogin('Please login to continue with Structured Learning Roadmaps.');
          throw new Error('Please login to continue.');
        }
        throw new Error(data.detail || 'Roadmap search failed. Please try again.');
      }

      const elapsed = Date.now() - startedAt;
      if (elapsed < minimumProcessingDelayMs) {
        await new Promise((resolve) => window.setTimeout(resolve, minimumProcessingDelayMs - elapsed));
      }

      const verifiedFiles = (data.result?.files || []).filter(
        (file) => !isUnverifiedDriveFolder(file)
      );
      const verifiedResult = data.result && verifiedFiles.length
        ? { ...data.result, files: verifiedFiles }
        : null;

      setResult(verifiedResult);
      setMessage(data.status_note || data.message || '');
      setGuidance(verifiedResult ? data.guidance || '' : '');
      setQuery('');

      const hasFiles = Boolean(verifiedResult?.files?.length);
      const hasPreviewableFile = verifiedResult?.files?.some(
        (file) => !isNotebookFile(file.name) && Boolean(file.preview_url || file.id)
      );
      const generationReply = !hasFiles
        ? ROADMAP_UNAVAILABLE_MESSAGE
        : hasPreviewableFile
          ? `Your roadmap is ready! Click "Preview" on a supported document below to use its AI helper for explanations and questions. Happy learning!`
          : 'Your roadmap folder is ready below. Click "Open Folder" to view its learning materials in Google Drive.';

      setChatMessages((current) => [
        ...current.filter((entry) => entry.role !== 'processing'),
        {
          role: 'assistant',
          content: generationReply,
          anchorsRoadmap: hasFiles,
        },
      ]);
      if (hasFiles) setConvPhase(PHASE.DONE);
      setStatus((current) => ({
        ...(current || {}),
        ready: (data.indexed_files || 0) > 0,
        synced_at: data.synced_at || current?.synced_at || '',
        source: data.source || current?.source || 'drive_index',
      }));
    } catch (requestError) {
      setChatMessages((current) => current.filter((entry) => entry.role !== 'processing'));
      setError(requestError.message || 'Something went wrong while loading the roadmap.');
    } finally {
      setIsLoading(false);
    }
  };

  const runAssistantChat = async (userMessage) => {
    const trimmed = userMessage.trim();
    if (!trimmed) return;

    if (!isAuthenticated) {
      requireLogin('Please login to continue with Structured Learning Roadmaps.');
      return;
    }

    setError('');
    setMessage('');
    setGuidance('');
    setChatMessages((current) => [
      ...current,
      { role: 'user', content: trimmed },
      { role: 'processing', content: 'Processing' },
    ]);

    try {
      const response = await authorizedFetch(`${API_BASE_URL}/api/v1/roadmaps/interpret`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: trimmed }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(data.detail || 'I could not interpret that roadmap request.');
      }

      if (data.status === 'clear' && data.normalized_query) {
        setClarificationOptions([]);
        await runSearch(data.normalized_query);
        return;
      }

      await new Promise((resolve) => window.setTimeout(resolve, minimumAssistantDelayMs));
      const options = (data.options || [])
        .map((option, index) => `${index + 1}. ${option}`)
        .join('\n');
      setClarificationOptions(data.options || []);
      const reply = [
        data.question || 'I am not fully sure which roadmap you mean. Please add the role or skill you want to learn.',
        options,
      ].filter(Boolean).join('\n\n');

      setChatMessages((current) => [
        ...current.filter((entry) => entry.role !== 'processing'),
        { role: 'assistant', content: reply },
      ]);
      setQuery('');
    } catch (requestError) {
      setChatMessages((current) => current.filter((entry) => entry.role !== 'processing'));
      setError(requestError.message || 'Something went wrong while interpreting the roadmap request.');
    }
  };

  const handleSync = async () => {
    if (!isAuthenticated) {
      requireLogin('Please login to continue with Structured Learning Roadmaps.');
      return;
    }

    setIsSyncing(true);
    setError('');
    clearSyncPolling();
    markPendingSync();
    setProcessingLabel('AI agents are refreshing roadmap generation data...');
    pushSyncProcessingMessage();

    try {
      // Fire-and-forget: backend returns instantly, sync runs in a background thread.
      const response = await authorizedFetchRef.current(`${API_BASE_URL}/api/v1/roadmaps/sync`, {
        method: 'POST',
      });

      if (response.status === 401) {
        requireLogin('Your session has expired. Please log in again.');
        throw new Error('Session expired. Please login again.');
      }

      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(data.message || 'Failed to start sync.');
      }

      startSyncPolling();
    } catch (syncError) {
      clearPendingSync();
      setChatMessages((current) => [
        ...current.filter((entry) => entry.role !== 'processing'),
        {
          role: 'assistant',
          content: `Sync failed: ${syncError.message || 'Could not connect to the roadmap drive. Please check your connection and try again.'}`,
        },
      ]);
      setError(syncError.message || 'Drive sync failed.');
      clearSyncPolling();
      setIsSyncing(false);
    }
  };

  const pushLocalReply = async (reply) => {
    await new Promise((resolve) => window.setTimeout(resolve, minimumLocalAssistantDelayMs));
    setChatMessages((current) => [
      ...current.filter((entry) => entry.role !== 'processing'),
      { role: 'assistant', content: reply },
    ]);
  };

  const addUserMessageWithProcessing = (text) => {
    setError('');
    setMessage('');
    setGuidance('');
    setChatMessages((current) => [
      ...current,
      { role: 'user', content: text },
      { role: 'processing', content: 'Processing' },
    ]);
  };

  const handleRoadmapMessage = async (trimmed) => {
    if (!trimmed) return;

    if (clarificationOptions.length) {
      const numberedChoice = /^\s*([1-9])\s*$/.exec(trimmed);
      const selectedOption = numberedChoice
        ? clarificationOptions[Number(numberedChoice[1]) - 1]
        : clarificationOptions.find(
          (option) => option.toLowerCase() === trimmed.toLowerCase()
        );
      if (selectedOption && selectedOption !== 'Something else') {
        setClarificationOptions([]);
        await runAssistantChat(selectedOption);
        return;
      }
      if (selectedOption === 'Something else') {
        addUserMessageWithProcessing(trimmed);
        setClarificationOptions([]);
        await pushLocalReply('No problem. Tell me the exact role or skill you have in mind, and I will interpret it before searching.');
        return;
      }
    }
    const recognizedQuery = normalizeRoadmapQuery(trimmed);

    // ── Phase: Greeting ───────────────────────────────────────────────────────
    if (greetingPattern.test(trimmed)) {
      addUserMessageWithProcessing(trimmed);
      setConvPhase(PHASE.WELCOMED);
      await pushLocalReply(
        "Hi there! I'm your Career Roadmap Guide. I'm here to help you find the perfect learning path. " +
        "Are you unsure about which course or skill to focus on? Or do you already have something in mind?"
      );
      return;
    }

    // ── Phase: User is confused / doesn't know what to do ────────────────────
    if (
      convPhase === PHASE.IDLE ||
      convPhase === PHASE.WELCOMED ||
      convPhase === PHASE.OFFERING_GUIDANCE
    ) {
      if (confusedPattern.test(trimmed) || /i (don'?t|dont) (know|have)/i.test(trimmed)) {
        addUserMessageWithProcessing(trimmed);
        setConvPhase(PHASE.OFFERING_GUIDANCE);
        await pushLocalReply(
          "Hey, don't worry at all — I'm right here with you! \uD83D\uDE0A " +
          "Everyone starts somewhere, and I'll guide you step by step to find the roadmap that fits you perfectly. " +
          "Just say \"okay\" and we'll get started together!"
        );
        return;
      }
    }

    // ── Phase: User said okay — start collecting info ────────────────────────
    if (
      (convPhase === PHASE.OFFERING_GUIDANCE || convPhase === PHASE.WELCOMED) &&
      affirmativePattern.test(trimmed)
    ) {
      addUserMessageWithProcessing(trimmed);
      setConvPhase(PHASE.ASKING_BACKGROUND);
      await pushLocalReply(
        "Great! Let me ask you a few quick questions so I can suggest the best roadmap for you. \uD83D\uDCCB\n\n" +
        "First — what's your educational background? " +
        "(For example: high school student, college student, recent graduate, or working professional)"
      );
      return;
    }

    // ── Phase: Collecting background ─────────────────────────────────────────
    if (convPhase === PHASE.ASKING_BACKGROUND) {
      setUserBackground(trimmed);
      addUserMessageWithProcessing(trimmed);
      setConvPhase(PHASE.ASKING_EXPERIENCE);
      await pushLocalReply(
        "Got it! Now, what's your current experience level with technology or programming? " +
        "(For example: complete beginner, some coding basics, or intermediate developer)"
      );
      return;
    }

    // ── Phase: Collecting experience ─────────────────────────────────────────
    if (convPhase === PHASE.ASKING_EXPERIENCE) {
      setUserExperience(trimmed);
      addUserMessageWithProcessing(trimmed);
      setConvPhase(PHASE.ASKING_INTERESTS);
      await pushLocalReply(
        "Perfect! And lastly — which areas interest you the most? " +
        "(For example: web development, data science, AI/ML, mobile apps, cloud computing, or cybersecurity)"
      );
      return;
    }

    // ── Phase: Collecting interests — then suggest ───────────────────────────
    if (convPhase === PHASE.ASKING_INTERESTS) {
      const interests = trimmed;
      setUserInterests(interests);
      addUserMessageWithProcessing(trimmed);
      const recommended = inferRoadmapFromInterests(userBackground, userExperience, interests);
      setSuggestedRoadmap(recommended);
      setConvPhase(PHASE.SUGGESTING);
      await pushLocalReply(
        `Based on what you've shared, I think the \u201C${recommended}\u201D would be an excellent fit for you! \uD83C\uDF1F\n\n` +
        "It aligns well with your background and interests, and will give you a solid, structured learning path. " +
        "Would you like to proceed with this roadmap? Or if you have something else in mind, feel free to tell me!"
      );
      return;
    }

    // ── Phase: User decided to proceed or named their own roadmap ────────────
    if (convPhase === PHASE.SUGGESTING) {
      const isProceeding = proceedPattern.test(trimmed);
      const topicToSearch = isProceeding ? suggestedRoadmap : trimmed;
      addUserMessageWithProcessing(trimmed);
      setConvPhase(PHASE.GENERATING);
      await runSearch(topicToSearch);
      return;
    }

    // ── Direct roadmap request (user skips guided flow) ───────────────────────
    if (looksLikeRoadmapRequest(recognizedQuery)) {
      await runAssistantChat(trimmed);
      return;
    }

    // ── "Generate / create / show X" intent even without keyword match ─────────
    if (generateIntentPattern.test(trimmed)) {
      const topic = normalizeRoadmapQuery(extractTopicFromGenerateIntent(trimmed));
      if (topic.length >= 3) {
        await runAssistantChat(trimmed);
        return;
      }
    }

    // ── Broad request (no specific roadmap named) ─────────────────────────────
    if (broadRoadmapPattern.test(trimmed)) {
      addUserMessageWithProcessing(trimmed);
      setConvPhase(PHASE.WELCOMED);
      await pushLocalReply(
        'I can definitely help with that! Tell me which roadmap you want — for example: Python roadmap, SQL roadmap, AI Engineer roadmap, or Generative AI roadmap.'
      );
      return;
    }

    // ── Fallback: send to AI chatbot assistant ────────────────────────────────
    await runAssistantChat(trimmed);
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    const trimmed = query.trim();
    if (!trimmed) return;
    setQuery('');
    await handleRoadmapMessage(trimmed);
  };

  const isWorking = isLoading || isSyncing;
  const roadmapUnavailable = !isWorking && Boolean(result || message) && !result?.files?.length;
  const notebookPreview = isNotebookFile(activePreview?.name);
  const visibleChatMessages = chatMessages.slice(-5);
  let roadmapAnchorIndex = -1;
  visibleChatMessages.forEach((entry, index) => {
    if (entry.anchorsRoadmap) roadmapAnchorIndex = index;
  });

  const renderChatMessage = (entry, index) => (
    <div
      key={`${entry.role}-${index}-${(entry.content || '').slice(0, 20)}`}
      className={`flex ${entry.role === 'user' ? 'justify-end' : 'justify-start'}`}
    >
      <div
        className={`max-w-[88%] rounded-[22px] px-4 py-3 text-sm leading-7 shadow-sm ${
          entry.role === 'user'
            ? 'rounded-tr-md bg-gradient-to-r from-amber-800 to-orange-700 text-white'
            : 'rounded-tl-md border border-slate-700 bg-slate-950/65 text-slate-100'
        }`}
      >
        {entry.role === 'processing' ? (
          <div className="flex items-center gap-2 py-1">
            <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-slate-100 [animation-delay:0ms]" />
            <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-slate-100/85 [animation-delay:150ms]" />
            <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-slate-100/70 [animation-delay:300ms]" />
          </div>
        ) : entry.content}
      </div>
    </div>
  );

  return (
    <section id="roadmaps" className={embedded ? '' : 'scroll-mt-28 py-24 sm:py-28'}>
      <div id="roadmaps-panel" className={embedded ? '' : 'mx-auto max-w-7xl px-4 sm:px-6 lg:px-8'}>
        <div className="relative overflow-hidden rounded-[34px] border border-amber-600/20 bg-[radial-gradient(circle_at_top_left,rgba(194,123,70,0.16),transparent_30%),radial-gradient(circle_at_top_right,rgba(120,72,45,0.18),transparent_26%),linear-gradient(180deg,rgba(31,18,12,0.94)_0%,rgba(21,12,8,0.92)_100%)] shadow-[0_30px_90px_rgba(12,7,4,0.55)]">
          {toast ? (
            <div className="pointer-events-none absolute right-5 top-5 z-20 rounded-2xl border border-emerald-400/30 bg-emerald-500/10 px-4 py-3 text-sm font-semibold text-emerald-200 shadow-[0_18px_50px_rgba(16,185,129,0.18)]">
              {toast}
            </div>
          ) : null}

          <div className="border-b border-slate-700/70 bg-slate-950/30 px-5 py-5 sm:px-8">
            <div className="flex flex-col gap-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <h2 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">
                    Roadmaps Agent
                  </h2>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={resetRoadmapPanel}
                    disabled={isWorking}
                    className="inline-flex items-center justify-center rounded-full border border-slate-700 bg-slate-900/80 px-4 py-2.5 text-sm font-semibold text-slate-100 shadow-sm transition hover:border-amber-600/35 hover:text-amber-200 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    Reset
                  </button>
                  <button
                    type="button"
                    onClick={handleSync}
                    disabled={!isAuthenticated || isSyncing}
                    className="inline-flex items-center justify-center rounded-full border border-slate-700 bg-slate-900/80 px-4 py-2.5 text-sm font-semibold text-slate-100 shadow-sm transition hover:border-amber-600/35 hover:text-amber-200 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {isSyncing ? 'Syncing...' : 'Sync Drive'}
                  </button>
                  <button
                    type="button"
                    onClick={() => window.dispatchEvent(new CustomEvent('open-ai-chatbot'))}
                    className="inline-flex items-center justify-center rounded-full border border-slate-700 bg-slate-900/80 px-4 py-2.5 text-sm font-semibold text-slate-300 shadow-sm transition hover:border-amber-600/35 hover:text-amber-200"
                  >
                    Back
                  </button>
                </div>
              </div>

            </div>
          </div>

          <div className="px-5 py-5 sm:px-8 sm:py-7">
            {error ? (
              <div className="mb-5 rounded-2xl border border-rose-400/30 bg-rose-500/10 px-4 py-4 text-sm leading-6 text-rose-200">
                {error}
              </div>
            ) : null}

            <div className="mt-6 rounded-[30px] border border-slate-700/70 bg-[linear-gradient(180deg,rgba(38,23,15,0.92)_0%,rgba(25,15,10,0.96)_100%)] p-4 shadow-[0_24px_70px_rgba(12,7,4,0.45)] sm:p-5">
              <div className="mb-4 space-y-3">
                {visibleChatMessages
                  .slice(0, roadmapAnchorIndex >= 0 ? roadmapAnchorIndex + 1 : 0)
                  .map(renderChatMessage)}
              </div>

              {!isWorking && result?.files?.length ? (
                <div className="mb-5 space-y-5">
                  {guidance ? (
                    <div className="rounded-[24px] border border-amber-600/20 bg-amber-700/10 px-5 py-4 text-sm leading-7 text-slate-200">
                      {guidance}
                    </div>
                  ) : null}

                  <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                    {result.files.map((file) => (
                      <article
                        key={`${file.name}-${file.path || file.url}`}
                        className="min-w-0 rounded-[26px] border border-slate-700/70 bg-[linear-gradient(180deg,rgba(38,23,15,0.92)_0%,rgba(25,15,10,0.96)_100%)] p-5 shadow-[0_24px_70px_rgba(12,7,4,0.45)]"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-xs font-semibold uppercase tracking-[0.24em] text-amber-300">
                            {file.label || result.role || 'Roadmap File'}
                          </p>
                          <p className="mt-4 text-sm leading-7 text-slate-200 break-words">
                            {file.name}
                          </p>
                        </div>

                        <div className="mt-6 flex flex-wrap gap-3">
                          {isNotebookFile(file.name) ? (
                            <div
                              role="status"
                              className="w-full rounded-2xl border border-amber-500/25 bg-amber-500/10 px-4 py-3 text-xs leading-5 text-amber-100"
                            >
                              Browser preview is unavailable for notebooks. Download and open this file in Jupyter Notebook or Google Colab.
                            </div>
                          ) : file.preview_url || file.id ? (
                            <button
                              type="button"
                              onClick={() => setActivePreview({
                                name: file.name,
                                url: file.preview_url || file.url,
                                fileId: file.id,
                                textContent: file.text_content || '',
                                downloadUrl: file.download_url || file.url,
                              })}
                              className="inline-flex items-center justify-center rounded-full border border-amber-600/25 bg-amber-700/10 px-5 py-3 text-sm font-semibold text-amber-200 transition hover:border-amber-500/35 hover:bg-amber-700/15"
                            >
                              Preview
                            </button>
                          ) : (
                            <a
                              href={file.url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center justify-center rounded-full border border-amber-600/25 bg-amber-700/10 px-5 py-3 text-sm font-semibold text-amber-200 transition hover:border-amber-500/35 hover:bg-amber-700/15"
                            >
                              Open Folder
                            </a>
                          )}
                          {file.download_url ? (
                            <a
                              href={file.download_url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center justify-center rounded-full border border-slate-700 bg-slate-900/80 px-5 py-3 text-sm font-semibold text-slate-100 transition hover:border-amber-600/35 hover:text-amber-200"
                            >
                              Download
                            </a>
                          ) : null}
                        </div>
                      </article>
                    ))}
                  </div>
                </div>
              ) : null}

              {roadmapAnchorIndex >= 0 ? (
                <div className="mb-4 space-y-3">
                  {visibleChatMessages.slice(roadmapAnchorIndex + 1).map(
                    (entry, index) => renderChatMessage(entry, roadmapAnchorIndex + 1 + index)
                  )}
                </div>
              ) : (
                <div className="mb-4 space-y-3">
                  {visibleChatMessages.map(renderChatMessage)}
                </div>
              )}

              {roadmapUnavailable ? (
                <div className="mb-5 rounded-[24px] border border-amber-500/30 bg-amber-500/10 px-5 py-5 shadow-sm" role="status">
                  <p className="text-xs font-semibold uppercase tracking-[0.2em] text-amber-300">Roadmap status</p>
                  <h3 className="mt-3 text-lg font-semibold text-slate-100">Roadmap not available yet</h3>
                  <p className="mt-2 max-w-3xl text-sm leading-7 text-slate-300">
                    {ROADMAP_UNAVAILABLE_MESSAGE}
                  </p>
                </div>
              ) : null}

              <form onSubmit={handleSubmit} className="flex flex-col gap-4 xl:flex-row xl:items-end">
                <div className="min-w-0 flex-1">
                  <input
                    id="roadmap-query"
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    placeholder="I'm here to help! What would you like assistance with, and which roadmap do you need?"
                    className="mt-3 w-full rounded-[22px] border border-slate-700 bg-slate-950/50 px-4 py-4 text-base text-slate-100 outline-none transition focus:border-amber-600/35 focus:ring-4 focus:ring-amber-700/10"
                  />
                </div>

                <div className="flex flex-wrap gap-3">
                  <button
                    type="submit"
                    disabled={!isAuthenticated || isLoading || !query.trim()}
                    className="inline-flex items-center justify-center rounded-full bg-gradient-to-r from-amber-800 to-orange-700 px-6 py-3.5 text-sm font-semibold text-white shadow-lg shadow-amber-950/70 transition hover:-translate-y-0.5 hover:shadow-xl disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    Enter
                  </button>
                  <button
                    type="button"
                    onClick={resetRoadmapPanel}
                    className="inline-flex items-center justify-center rounded-full border border-slate-700 bg-slate-900/80 px-6 py-3.5 text-sm font-semibold text-slate-200 shadow-sm transition hover:border-amber-600/35 hover:text-amber-200"
                  >
                    Reset
                  </button>
                </div>
              </form>

            </div>

            <div className="mt-6 rounded-[30px] border border-slate-700/70 bg-[linear-gradient(180deg,rgba(38,23,15,0.92)_0%,rgba(25,15,10,0.96)_100%)] p-4 shadow-[0_24px_70px_rgba(12,7,4,0.45)] sm:p-5">
              {isWorking ? (
                <div className="rounded-[26px] border border-slate-700/70 bg-slate-950/45 px-5 py-10 text-center shadow-sm">
                  <div className="mx-auto flex w-fit items-center gap-2 rounded-full border border-amber-600/20 bg-slate-900/80 px-4 py-2 text-xs font-semibold uppercase tracking-[0.22em] text-amber-200 shadow-sm">
                    <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-amber-600 [animation-delay:0ms]" />
                    <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-orange-700 [animation-delay:150ms]" />
                    <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-yellow-700 [animation-delay:300ms]" />
                    Processing
                  </div>
                  <h3 className="mt-5 text-2xl font-bold tracking-tight text-white">
                    {isSyncing ? 'Syncing the roadmap library' : 'Generating roadmap results'}
                  </h3>
                  <p className="mx-auto mt-3 max-w-2xl text-sm leading-7 text-slate-300">
                    {isSyncing
                      ? 'Please wait while we refresh the roadmap source and prepare the latest results for you.'
                      : processingLabel}
                  </p>
                </div>
              ) : null}
            </div>
          </div>
        </div>

        {activePreview ? createPortal((
          <div className="roadmap-preview-overlay fixed inset-0 z-[120] flex flex-col bg-slate-950">
            <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 bg-slate-950/95 px-4 py-4 backdrop-blur sm:px-6">
              <div className="min-w-0">
                <p className="text-xs font-semibold uppercase tracking-[0.22em] text-amber-300">
                  Roadmap Preview
                </p>
                <p className="mt-1 truncate text-sm text-slate-200 sm:text-base">
                  {activePreview.name}
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setActivePreview(null)}
                  className="shrink-0 rounded-full border border-slate-700 bg-slate-900 px-4 py-2 text-sm font-semibold text-slate-100 transition hover:border-amber-600/35 hover:text-amber-200"
                >
                  Close
                </button>
              </div>
            </div>

            <div className={`roadmap-preview-body relative grid flex-1 min-h-0 gap-4 overflow-hidden p-4 ${isPreviewHelperMinimized ? 'is-helper-minimized grid-cols-1' : 'xl:grid-cols-[2fr_minmax(360px,1fr)]'}`}>
              <div className="roadmap-preview-document overflow-hidden rounded-[30px] border border-slate-800 bg-slate-950/90 shadow-[0_30px_80px_rgba(0,0,0,0.35)]">
                {notebookPreview ? (
                  <div className="grid h-full min-h-[520px] place-items-center px-6 text-center">
                    <div className="max-w-lg rounded-[24px] border border-slate-700 bg-slate-900/80 px-7 py-8 shadow-xl">
                      <p className="text-xs font-semibold uppercase tracking-[0.2em] text-amber-300">Jupyter notebook</p>
                      <h3 className="mt-4 text-2xl font-bold text-slate-100">Browser preview is not available</h3>
                      <p className="mt-3 text-sm leading-7 text-slate-300">
                        Download this .ipynb file and open it with Jupyter Notebook or Google Colab to view and run its code cells.
                      </p>
                      <a
                        href={activePreview.downloadUrl || activePreview.url}
                        target="_blank"
                        rel="noreferrer"
                        className="mt-6 inline-flex items-center justify-center rounded-full bg-gradient-to-r from-amber-700 to-orange-700 px-5 py-3 text-sm font-semibold text-white"
                      >
                        Download notebook
                      </a>
                    </div>
                  </div>
                ) : (
                  <iframe
                    src={activePreview.url}
                    title={activePreview.name}
                    className="h-full min-h-[520px] w-full border-0"
                    allow="autoplay"
                  />
                )}
              </div>

              {isPreviewHelperMinimized ? (
                <button
                  type="button"
                  onClick={() => setIsPreviewHelperMinimized(false)}
                  className="absolute right-7 top-7 z-10 rounded-full border border-amber-500/35 bg-slate-950/95 px-5 py-3 text-sm font-semibold text-amber-200 shadow-xl transition hover:bg-slate-900"
                >
                  Open AI Helper
                </button>
              ) : (
              <div className="roadmap-preview-ai-helper flex min-h-[520px] flex-col overflow-hidden rounded-[30px] border border-slate-700/70 bg-slate-950/95 shadow-[0_30px_80px_rgba(0,0,0,0.35)]">
                <div className="border-b border-slate-800 px-4 py-4">
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-xs font-semibold uppercase tracking-[0.22em] text-amber-300">
                      Preview AI Helper
                    </p>
                    <button
                      type="button"
                      onClick={() => setIsPreviewHelperMinimized(true)}
                      className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-200 transition hover:border-amber-500/35 hover:text-amber-200"
                      aria-label="Minimize Preview AI Helper"
                    >
                      Minimize
                    </button>
                  </div>
                  <p className="mt-1 text-sm text-slate-200 flex items-center gap-2">
                    {pdfTextLoading ? (
                      <>
                        <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-sky-400" />
                        Reading document content — AI will be ready shortly...
                      </>
                    ) : pdfText ? (
                      <>
                        <span className="inline-block h-2 w-2 rounded-full bg-emerald-400" />
                        Document loaded. Ask about anything you see in the PDF.
                      </>
                    ) : pdfTextError ? (
                      <>
                        <span className="inline-block h-2 w-2 rounded-full bg-amber-400" />
                        {pdfTextError}
                      </>
                    ) : (
                      'Ask about the roadmap and the AI will explain it with text and speech.'
                    )}
                  </p>
                  {previewAiMode !== 'unknown' ? (
                    <p className={`mt-2 text-xs font-semibold ${previewAiMode === 'ai' ? 'text-emerald-300' : 'text-amber-300'}`}>
                      {previewAiMode === 'ai'
                        ? 'Answer generated by the configured LLM.'
                        : 'Basic document answer — LLM was temporarily unavailable.'}
                    </p>
                  ) : null}
                </div>

                <div className="flex-1 overflow-y-auto px-4 py-4 space-y-3">
                  {previewMessages.map((entry, index) => (
                    <div
                      key={`${entry.role}-${index}-${entry.content.slice(0, 24)}`}
                      className={`flex ${entry.role === 'user' ? 'justify-end' : 'justify-start'}`}
                    >
                      <div
                        className={`min-w-0 max-w-[90%] break-words [overflow-wrap:anywhere] rounded-[22px] px-4 py-3 text-sm leading-7 shadow-sm ${
                          entry.role === 'user'
                            ? 'rounded-tr-md bg-gradient-to-r from-amber-800 to-orange-700 text-white'
                            : entry.role === 'processing'
                              ? 'rounded-tl-md border border-slate-700 bg-slate-950/65 text-slate-100'
                              : 'rounded-tl-md border border-slate-700 bg-slate-950/65 text-slate-100'
                        }`}
                      >
                        {entry.role === 'processing' ? (
                          <div className="flex items-center gap-2 py-1">
                            <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-slate-100 [animation-delay:0ms]" />
                            <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-slate-100/85 [animation-delay:150ms]" />
                            <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-slate-100/70 [animation-delay:300ms]" />
                          </div>
                        ) : entry.role === 'user' ? (
                          entry.content
                        ) : (
                          <div className="prose prose-invert prose-sm max-w-none leading-7 [&>ul]:mt-1 [&>ol]:mt-1 [&>p]:mb-2 [&>p:last-child]:mb-0 [&>pre]:rounded-xl [&>pre]:bg-slate-900 [&>pre]:p-3 [&>code]:rounded [&>code]:bg-slate-800 [&>code]:px-1">
                            <ReactMarkdown>{entry.content}</ReactMarkdown>
                          </div>
                        )}
                      </div>
                    </div>
                  ))}
                </div>

                <div className="border-t border-slate-800 px-4 py-4">
                  {previewError ? (
                    <div className="mb-3 rounded-2xl border border-rose-400/30 bg-rose-500/10 px-4 py-3 text-sm leading-6 text-rose-200">
                      {previewError}
                    </div>
                  ) : null}

                  <form onSubmit={handlePreviewSubmit} className="flex flex-col gap-3">
                    <input
                      value={previewQuery}
                      onChange={(event) => setPreviewQuery(event.target.value)}
                      placeholder="Ask a question about this roadmap preview"
                      className="w-full rounded-[20px] border border-slate-700 bg-slate-950/70 px-4 py-3 text-sm text-slate-100 outline-none transition focus:border-amber-600/35 focus:ring-4 focus:ring-amber-700/10"
                    />

                    <div className="flex flex-wrap items-center gap-3">
                      <button
                        type="submit"
                        disabled={!previewQuery.trim()}
                        className="inline-flex items-center justify-center rounded-full bg-gradient-to-r from-amber-800 to-orange-700 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-amber-950/30 transition hover:-translate-y-0.5 hover:shadow-xl disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        Ask
                      </button>
                      <button
                        type="button"
                        onClick={startPreviewVoiceRecognition}
                        disabled={isListening}
                        className="inline-flex items-center justify-center rounded-full border border-slate-700 bg-slate-900/80 px-5 py-3 text-sm font-semibold text-slate-100 transition hover:border-amber-600/35 hover:text-amber-200 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        {isListening ? 'Listening…' : 'Voice Ask'}
                      </button>
                      <button
                        type="button"
                        onClick={stopVoice}
                        disabled={!isListening && !isSpeaking}
                        className="inline-flex items-center justify-center rounded-full border border-rose-500 bg-rose-500/10 px-5 py-3 text-sm font-semibold text-rose-200 transition hover:border-rose-400/35 hover:text-rose-100 disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        Stop Voice
                      </button>
                      {isSpeaking ? (
                        <span className="text-sm text-slate-300">Speaking...</span>
                      ) : null}
                    </div>
                  </form>
                </div>
              </div>
              )}
            </div>
          </div>
        ), document.body) : null}
      </div>
    </section>
  );
}

export default RoadmapLibrarySection;

