import { useEffect, useRef, useState } from 'react';
import { OpenAIRealtimeWebRTC, RealtimeAgent, RealtimeSession } from '@openai/agents/realtime';
import { z } from 'zod';
import './VoiceMentorAgent.css';

import { deleteJson, getJson, patchJson, postJson } from '../api.js';


const DEFAULT_SETUP = {
  mentor_mode: 'senior_mentor',
  current_level: 'fresher',
  interest_area: 'not_sure',
  goal: '',
  weekly_hours: '5',
  preferred_language: 'English',
  mentor_style: 'balanced',
};

const DEFAULT_PROFILE = {
  current_level: DEFAULT_SETUP.current_level,
  interest_area: DEFAULT_SETUP.interest_area,
  goal: '',
  weekly_hours: 5,
  preferred_language: DEFAULT_SETUP.preferred_language,
  mentor_style: DEFAULT_SETUP.mentor_style,
  default_mentor_mode: DEFAULT_SETUP.mentor_mode,
  learning_preferences: {},
  strengths: [],
  weak_areas: [],
};

const mentorModeOptions = [
  { label: 'Senior Mentor', value: 'senior_mentor' },
  { label: 'Professor Mode', value: 'professor' },
  { label: 'Project Guide', value: 'project_guide' },
  { label: 'Study Planner', value: 'study_planner' },
  { label: 'Confusion Solver', value: 'confusion_solver' },
  { label: 'Strict Senior', value: 'strict_senior' },
  { label: 'Progress Reviewer', value: 'progress_reviewer' },
  { label: 'Learning Path Mentor', value: 'learning_path_mentor' },
];

const currentLevelOptions = [
  { label: 'School student', value: 'school_student' },
  { label: 'College student', value: 'college_student' },
  { label: 'Fresher', value: 'fresher' },
  { label: 'Working beginner', value: 'working_beginner' },
  { label: 'Self-learner', value: 'self_learner' },
];

const interestAreaOptions = [
  { label: 'Not sure', value: 'not_sure' },
  { label: 'Programming Basics', value: 'programming_basics' },
  { label: 'AI/ML', value: 'ai_ml' },
  { label: 'Web Development', value: 'web_development' },
  { label: 'Data Analytics', value: 'data_analytics' },
  { label: 'Cloud', value: 'cloud' },
  { label: 'Cybersecurity', value: 'cybersecurity' },
  { label: 'Communication Skills', value: 'communication_skills' },
  { label: 'Academic Study', value: 'academic_study' },
];

const preferredLanguageOptions = [
  { label: 'English', value: 'English' },
  { label: 'Hinglish', value: 'Hinglish' },
  { label: 'Hindi', value: 'Hindi' },
  { label: 'Telugu', value: 'Telugu' },
  { label: 'Tamil', value: 'Tamil' },
  { label: 'Kannada', value: 'Kannada' },
];

const mentorStyleOptions = [
  { label: 'Gentle', value: 'gentle' },
  { label: 'Balanced', value: 'balanced' },
  { label: 'Strict', value: 'strict' },
];

const taskStatusOptions = [
  { label: 'Todo', value: 'todo' },
  { label: 'In Progress', value: 'in_progress' },
  { label: 'Completed', value: 'completed' },
  { label: 'Skipped', value: 'skipped' },
];

const proofTypeOptions = [
  { label: 'Text', value: 'text' },
  { label: 'GitHub Link', value: 'github_link' },
  { label: 'Live Demo', value: 'live_demo' },
  { label: 'Certificate', value: 'certificate' },
  { label: 'Screenshot Link', value: 'screenshot_link' },
  { label: 'Note', value: 'note' },
  { label: 'Other Link', value: 'other_link' },
];

const checkinTypeOptions = [
  { label: 'Progress', value: 'progress' },
  { label: 'Weekly Review', value: 'weekly_review' },
  { label: 'Blocker', value: 'blocker' },
  { label: 'Motivation', value: 'motivation' },
];

const confidenceOptions = [
  { label: 'Low', value: 'low' },
  { label: 'Medium', value: 'medium' },
  { label: 'High', value: 'high' },
];

const feedbackTargetOptions = [
  { label: 'Voice Session', value: 'voice_session' },
  { label: 'Summary', value: 'summary' },
  { label: 'Learning Plan', value: 'learning_plan' },
  { label: 'Proof Review', value: 'proof_review' },
  { label: 'Task', value: 'task' },
  { label: 'Knowledge Answer', value: 'knowledge_answer' },
  { label: 'Session', value: 'session' },
];

const feedbackIssueOptions = [
  { label: 'None', value: '' },
  { label: 'Too Generic', value: 'too_generic' },
  { label: 'Inaccurate', value: 'inaccurate' },
  { label: 'Too Long', value: 'too_long' },
  { label: 'Too Strict', value: 'too_strict' },
  { label: 'Not Actionable', value: 'not_actionable' },
  { label: 'Unsafe', value: 'unsafe' },
  { label: 'Not Personalized', value: 'not_personalized' },
  { label: 'Wrong Language', value: 'wrong_language' },
  { label: 'Other', value: 'other' },
];

const DEFAULT_PROOF_FORM = {
  proof_type: 'text',
  title: '',
  url: '',
  description: '',
  evidence_text: '',
};

const DEFAULT_CHECKIN_FORM = {
  checkin_type: 'progress',
  progress_summary: '',
  blockers: '',
  next_focus: '',
  confidence_level: 'medium',
};

const DEFAULT_PROGRESS_SNAPSHOT = {
  open_task_count: 0,
  completed_task_count: 0,
  recent_completed_tasks: [],
  recent_proofs: [],
  recent_checkins: [],
  blockers: [],
  next_focus: '',
};

const DEFAULT_LEARNING_PLAN_FORM = {
  goal: '',
  current_level: DEFAULT_SETUP.current_level,
  interest_area: DEFAULT_SETUP.interest_area,
  weekly_hours: DEFAULT_SETUP.weekly_hours,
  weeks: '4',
  preferred_language: DEFAULT_SETUP.preferred_language,
  mentor_style: DEFAULT_SETUP.mentor_style,
};

const DEFAULT_FEEDBACK_FORM = {
  feedback_target: 'session',
  rating: '1',
  issue_type: '',
  comment: '',
};

const DEFAULT_QUALITY_DASHBOARD = {
  latest_eval_run: null,
  average_score: 0,
  pass_rate: 0,
  recent_failures: [],
  recent_feedback: [],
  top_issue_types: [],
  guardrail_warnings: [],
  recommendations: [],
};

const MENTOR_VOICE_NAME = 'Maria';

const starterPromptsByMode = {
  senior_mentor: [
    'I am a fresher. What should I focus on first?',
    'I feel confused about my learning path.',
  ],
  professor: [
    'Explain APIs like I am a beginner.',
    'Explain machine learning in simple words.',
  ],
  project_guide: [
    'Help me plan a beginner AI project.',
    'Tell me what to build this week.',
  ],
  study_planner: [
    'Make me a 7-day study plan.',
    'I have 5 hours per week. How should I study?',
  ],
  confusion_solver: [
    'I am confused between AI and web development.',
    "I don't know where to start.",
  ],
  strict_senior: [
    'Tell me honestly what I should stop doing.',
    'My plan is too broad. Help me focus.',
  ],
  progress_reviewer: [
    'I completed one task. Can you review my progress?',
    'I got stuck while doing my task. Help me unblock.',
    'Tell me what I should finish today.',
    'Review my proof and tell me if it is enough.',
  ],
  learning_path_mentor: [
    'Create a 4-week plan for AI/ML.',
    'I have 5 hours per week. Make a realistic plan.',
    'Adjust my learning plan because I missed this week.',
    'What should I study today from my plan?',
  ],
};

const MentorSessionSchema = z.object({
  client_secret: z.string().min(1),
  agent_instructions: z.string().min(1),
  model: z.string().min(1),
  voice: z.string().min(1),
  expires_in: z.number().int().positive(),
  realtime_url: z.string().url().optional(),
  mentor_mode: z.string().default(DEFAULT_SETUP.mentor_mode),
  mentor_style: z.string().default(DEFAULT_SETUP.mentor_style),
  preferred_language: z.string().default(DEFAULT_SETUP.preferred_language),
  session_id: z.number().int().nullable().optional(),
  memory_enabled: z.boolean().default(false),
  knowledge_enabled: z.boolean().default(false),
  knowledge_snippet_count: z.number().int().default(0),
  active_learning_plan_id: z.number().int().nullable().optional(),
  prompt_version: z.string().default('mentor_prompt_v1'),
});

const hiddenPromptPrefixes = [
  'Start the voice mentoring session now.',
  'The user has been quiet for about one minute.',
];

const MENTOR_IDLE_FOLLOW_UP_MS = 60_000;

const activeStatuses = new Set([
  'requesting microphone',
  'connecting',
  'connected',
  'speaking',
  'listening',
]);


function isMicrophonePermissionError(error) {
  const name = error?.name?.toLowerCase?.() || '';
  const message = error?.message?.toLowerCase?.() || '';
  return (
    name.includes('notallowed') ||
    name.includes('permissiondenied') ||
    (message.includes('permission') && message.includes('microphone'))
  );
}


function getFriendlyError(error) {
  if (isMicrophonePermissionError(error)) {
    return 'Microphone permission was denied. Please allow microphone access and try again.';
  }

  if (error instanceof z.ZodError) {
    return 'The backend session response was incomplete. Please check the backend and try again.';
  }

  if (error instanceof Error && error.message) {
    return error.message;
  }

  return 'Could not start the voice mentor. Please try again.';
}


function closeSession(session) {
  if (!session) {
    return;
  }

  if (typeof session.close === 'function') {
    session.close();
    return;
  }

  if (typeof session.disconnect === 'function') {
    session.disconnect();
  }
}


function stopMicrophoneStream(stream) {
  stream?.getTracks().forEach((track) => track.stop());
}


function getOptionLabel(options, value) {
  return options.find((option) => option.value === value)?.label || value;
}


function getOptionValueLabel(options, value) {
  return getOptionLabel(options, value);
}


function clampWeeklyHours(value) {
  const parsed = Number.parseInt(value, 10);
  if (Number.isNaN(parsed)) {
    return 5;
  }
  return Math.min(40, Math.max(1, parsed));
}


function createId(prefix = 'item') {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}


function normalizeRole(role) {
  const normalized = String(role || '').toLowerCase();
  if (normalized === 'user') {
    return 'user';
  }
  if (['assistant', 'mentor', 'model'].includes(normalized)) {
    return 'mentor';
  }
  return 'system';
}


function normalizeTranscriptText(value) {
  return String(value || '').replace(/\s+/g, ' ').trim();
}


function isHiddenPromptText(text) {
  return hiddenPromptPrefixes.some((prefix) => text.startsWith(prefix));
}


function getContentText(content) {
  if (typeof content === 'string') {
    return normalizeTranscriptText(content);
  }

  if (!Array.isArray(content)) {
    return '';
  }

  return normalizeTranscriptText(
    content
      .map((part) => {
        if (!part || typeof part !== 'object') {
          return '';
        }
        return part.text || part.transcript || part.audio_transcript || '';
      })
      .filter(Boolean)
      .join(' '),
  );
}


function extractTranscriptFromRealtimeItem(item) {
  if (!item || typeof item !== 'object' || item.type !== 'message') {
    return null;
  }

  const role = normalizeRole(item.role);
  const text = getContentText(item.content);
  if (!text || isHiddenPromptText(text)) {
    return null;
  }

  return {
    id: item.itemId || item.id || createId('history'),
    role,
    text,
    timestamp: new Date().toISOString(),
    status: item.status === 'completed' ? 'final' : 'partial',
  };
}


function normalizeRealtimeHistory(history) {
  if (!Array.isArray(history)) {
    return [];
  }
  return history
    .map((item) => extractTranscriptFromRealtimeItem(item))
    .filter(Boolean);
}


function extractResponseOutputItems(response) {
  if (!response || typeof response !== 'object' || !Array.isArray(response.output)) {
    return [];
  }

  return response.output
    .map((outputItem) => extractTranscriptFromRealtimeItem(outputItem))
    .filter(Boolean);
}


function extractTranscriptFromTransportEvent(event) {
  if (!event || typeof event !== 'object') {
    return null;
  }

  const type = String(event.type || '');
  const lowerType = type.toLowerCase();
  const timestamp = new Date().toISOString();
  const itemId =
    event.item_id ||
    event.itemId ||
    event.response_id ||
    event.responseId ||
    event.event_id ||
    event.eventId ||
    createId('event');

  if (lowerType.includes('response.done')) {
    return extractResponseOutputItems(event.response);
  }

  if (lowerType.includes('input_audio_transcription')) {
    const text = normalizeTranscriptText(event.transcript || event.delta || event.text);
    if (!text) {
      return null;
    }
    return {
      id: String(itemId),
      role: 'user',
      text,
      timestamp,
      status: lowerType.includes('completed') || lowerType.includes('done') ? 'final' : 'partial',
    };
  }

  if (
    lowerType.includes('response.audio_transcript') ||
    lowerType.includes('response.output_text') ||
    lowerType.includes('response.text')
  ) {
    const text = normalizeTranscriptText(event.transcript || event.delta || event.text);
    if (!text) {
      return null;
    }
    return {
      id: String(itemId),
      role: 'mentor',
      text,
      timestamp,
      status: lowerType.includes('done') ? 'final' : 'partial',
    };
  }

  return null;
}


function formatTime(value) {
  if (!value) {
    return '';
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleTimeString([], {
    hour: 'numeric',
    minute: '2-digit',
  });
}


function formatDateTime(value) {
  if (!value) {
    return '';
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleString();
}


function profileToSetup(profile) {
  if (!profile || typeof profile !== 'object') {
    return DEFAULT_SETUP;
  }

  return {
    mentor_mode: profile.default_mentor_mode || DEFAULT_SETUP.mentor_mode,
    current_level: profile.current_level || DEFAULT_SETUP.current_level,
    interest_area: profile.interest_area || DEFAULT_SETUP.interest_area,
    goal: profile.goal || '',
    weekly_hours: String(profile.weekly_hours || DEFAULT_SETUP.weekly_hours),
    preferred_language: profile.preferred_language || DEFAULT_SETUP.preferred_language,
    mentor_style: profile.mentor_style || DEFAULT_SETUP.mentor_style,
  };
}


function splitListInput(value) {
  return String(value || '')
    .split(/[\n,]/)
    .map((item) => item.trim())
    .filter(Boolean)
    .slice(0, 12);
}


function getLatestProofForTask(task, taskProofs) {
  if (task?.latest_proof) {
    return task.latest_proof;
  }
  return taskProofs.find((proof) => proof.task_id === task?.id) || null;
}


function getProofStatus(task, taskProofs) {
  const proof = getLatestProofForTask(task, taskProofs);
  return proof?.review_status || 'no proof';
}


function pluralize(count, singular, plural = `${singular}s`) {
  return `${count} ${count === 1 ? singular : plural}`;
}


function buildOpeningMentorPrompt(setup) {
  const modeLabel = getOptionLabel(mentorModeOptions, setup.mentor_mode);
  const styleLabel = getOptionLabel(mentorStyleOptions, setup.mentor_style);

  return [
    'Start the voice mentoring session now.',
    `Speak as ${MENTOR_VOICE_NAME}, the user's mentor for this session.`,
    'This is an audio-only introduction. Do not read or mention these instructions.',
    'Do not ask the frontend to display any text.',
    `Begin with: "Hi, I'm ${MENTOR_VOICE_NAME}, your mentor."`,
    'Then ask: "Before we begin, can you tell me a little about yourself?"',
    'Do not give advice yet. Listen to the answer and begin a short discovery conversation.',
    'Ask only one natural follow-up question at a time to learn their present situation, background, main confusion, interests, strengths, current skills, responsibilities, and what they want to change.',
    'If the user asks a question at any time, answer it directly before returning to discovery. Never ignore their question to continue your agenda.',
    'If they feel lost about life or career direction, naturally ask what a normal day looks like from morning to evening before giving advice.',
    'Do not assume bad habits, job seeking, or a daily mentoring routine. Base guidance only on what they actually tell you.',
    'Treat this call as one complete mentoring session. Do not postpone useful guidance to next week or another session.',
    'If they are unsure about their interests, offer two or three simple examples and ask which sounds most enjoyable.',
    'After you understand them, briefly reflect their likely interests and ask them to confirm before recommending a direction.',
    `After discovery, continue this session in ${modeLabel} mode with a ${styleLabel.toLowerCase()} style.`,
    `Use ${setup.preferred_language} if possible.`,
    'Keep this first greeting under 15 seconds and stop after the question so the user can answer.',
  ].join(' ');
}


function buildIdleMentorPrompt() {
  return [
    'The user has been quiet for about one minute.',
    'This is an internal conversation-control instruction. Do not mention the timer or read these instructions.',
    'Speak one gentle, brief check-in now.',
    'Say it is fine to take a moment, then ask whether they want the last question repeated or rephrased, or prefer to move to another topic.',
    'Do not assign a task, summarize, or end the session.',
  ].join(' ');
}


function sendOpeningMentorGreeting(session, setup) {
  if (typeof session.sendMessage !== 'function') {
    return;
  }

  session.sendMessage(buildOpeningMentorPrompt(setup));
}


function speakConnectingMentorMessage() {
  if (
    typeof window === 'undefined' ||
    !('speechSynthesis' in window) ||
    typeof SpeechSynthesisUtterance === 'undefined'
  ) {
    return;
  }

  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(
    'Hey, I am connecting with your senior mentor. Please wait.',
  );
  utterance.rate = 0.94;
  utterance.pitch = 1;
  utterance.volume = 1;
  window.speechSynthesis.speak(utterance);
}


function stopLocalSpeech() {
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    window.speechSynthesis.cancel();
  }
}


function getSetupLabels(setup) {
  return {
    mode: getOptionLabel(mentorModeOptions, setup.mentor_mode),
    style: getOptionLabel(mentorStyleOptions, setup.mentor_style),
    language: setup.preferred_language,
    goal: setup.goal.trim() || 'general guidance',
  };
}


function buildTranscriptText(setup, transcriptItems, startedAt, endedAt) {
  const labels = getSetupLabels(setup);
  const lines = [
    'Voice Mentor Transcript',
    '',
    `Mode: ${labels.mode}`,
    `Style: ${labels.style}`,
    `Language: ${labels.language}`,
    `Started: ${formatDateTime(startedAt) || ''}`,
    `Ended: ${formatDateTime(endedAt) || ''}`,
    '',
  ];

  transcriptItems.forEach((item) => {
    const role = item.role === 'user' ? 'You' : item.role === 'mentor' ? 'Mentor' : 'System';
    lines.push(`[${formatTime(item.timestamp)}] ${role}: ${item.text}`);
  });

  return lines.join('\n').trim();
}


function buildSummaryText(setup, summary) {
  const labels = getSetupLabels(setup);
  const lines = [
    'Mentor Session Summary',
    '',
    `Mode: ${labels.mode}`,
    `Style: ${labels.style}`,
    `Language: ${labels.language}`,
    `Goal: ${labels.goal}`,
    '',
    'Summary:',
    summary?.summary || '',
    '',
    'Key Points:',
    ...(summary?.key_points?.length ? summary.key_points.map((item) => `- ${item}`) : ['-']),
    '',
    'Main Confusion or Need:',
    summary?.main_confusion_or_need || '',
    '',
    'Mentor Guidance:',
    ...(summary?.mentor_guidance?.length
      ? summary.mentor_guidance.map((item) => `- ${item}`)
      : ['-']),
    '',
    'Next Actions:',
    ...(summary?.next_actions?.length
      ? summary.next_actions.map(
          (action, index) =>
            `${index + 1}. ${action.title}: ${action.description} (${action.priority || 'medium'}${
              action.suggested_time ? `, ${action.suggested_time}` : ''
            })`,
        )
      : ['-']),
    '',
    'Follow-up Question:',
    summary?.follow_up_question || '',
    '',
    'Recommended Next Session Mode:',
    summary?.recommended_next_session_mode || '',
    '',
    'Confidence:',
    summary?.confidence || '',
  ];

  return lines.join('\n').trim();
}


async function copyText(text) {
  if (!text) {
    return;
  }

  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }

  const textarea = document.createElement('textarea');
  textarea.value = text;
  textarea.setAttribute('readonly', '');
  textarea.style.position = 'fixed';
  textarea.style.opacity = '0';
  document.body.appendChild(textarea);
  textarea.select();
  document.execCommand('copy');
  document.body.removeChild(textarea);
}


function downloadTextFile(filename, text) {
  const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}


export default function VoiceMentorAgent() {
  const sessionRef = useRef(null);
  const microphoneStreamRef = useRef(null);
  const openingGreetingRef = useRef(false);
  const openingGreetingTimerRef = useRef(null);
  const idleTimerRef = useRef(null);
  const idleReminderSentRef = useRef(false);
  const userSpeakingRef = useRef(false);
  const responseActiveRef = useRef(false);
  const transcriptItemsRef = useRef([]);
  const sessionStartedAtRef = useRef(null);
  const activeSessionIdRef = useRef(null);
  const [status, setStatus] = useState('disconnected');
  const [errorMessage, setErrorMessage] = useState('');
  const [sessionInfo, setSessionInfo] = useState(null);
  const [setup, setSetup] = useState(DEFAULT_SETUP);
  const [mentorProfile, setMentorProfile] = useState(DEFAULT_PROFILE);
  const [memoryContext, setMemoryContext] = useState(null);
  const [savedSessions, setSavedSessions] = useState([]);
  const [mentorTasks, setMentorTasks] = useState([]);
  const [taskProofs, setTaskProofs] = useState([]);
  const [progressSnapshot, setProgressSnapshot] = useState(DEFAULT_PROGRESS_SNAPSHOT);
  const [checkins, setCheckins] = useState([]);
  const [knowledgeSources, setKnowledgeSources] = useState([]);
  const [knowledgeResults, setKnowledgeResults] = useState([]);
  const [knowledgeQuery, setKnowledgeQuery] = useState('');
  const [knowledgeLoading, setKnowledgeLoading] = useState('');
  const [learningPlans, setLearningPlans] = useState([]);
  const [activeLearningPlan, setActiveLearningPlan] = useState(null);
  const [learningPlanForm, setLearningPlanForm] = useState(DEFAULT_LEARNING_PLAN_FORM);
  const [learningPlanLoading, setLearningPlanLoading] = useState(false);
  const [feedbackItems, setFeedbackItems] = useState([]);
  const [feedbackForm, setFeedbackForm] = useState(DEFAULT_FEEDBACK_FORM);
  const [evalCases, setEvalCases] = useState([]);
  const [evalRuns, setEvalRuns] = useState([]);
  const [selectedEvalRun, setSelectedEvalRun] = useState(null);
  const [qualityDashboard, setQualityDashboard] = useState(DEFAULT_QUALITY_DASHBOARD);
  const [evalLoading, setEvalLoading] = useState('');
  const [guardrailCheckText, setGuardrailCheckText] = useState('');
  const [guardrailCheckResult, setGuardrailCheckResult] = useState(null);
  const [selectedTaskForProof, setSelectedTaskForProof] = useState(null);
  const [proofForm, setProofForm] = useState(DEFAULT_PROOF_FORM);
  const [proofReviewLoading, setProofReviewLoading] = useState(null);
  const [checkinForm, setCheckinForm] = useState(DEFAULT_CHECKIN_FORM);
  const [activeSessionId, setActiveSessionId] = useState(null);
  const [persistenceStatus, setPersistenceStatus] = useState('');
  const [memoryWarning, setMemoryWarning] = useState('');
  const [showMentorTools, setShowMentorTools] = useState(false);
  const [showProgressPanel, setShowProgressPanel] = useState(false);
  const [showProofPanel, setShowProofPanel] = useState(false);
  const [showCheckinPanel, setShowCheckinPanel] = useState(false);
  const [showKnowledgePanel, setShowKnowledgePanel] = useState(false);
  const [showLearningPlanPanel, setShowLearningPlanPanel] = useState(false);
  const [showQualityPanel, setShowQualityPanel] = useState(false);
  const [showFeedbackPanel, setShowFeedbackPanel] = useState(false);
  const [showEvalPanel, setShowEvalPanel] = useState(false);
  const [showGuardrailPanel, setShowGuardrailPanel] = useState(false);
  const [showMemoryPanel, setShowMemoryPanel] = useState(false);
  const [showTasksPanel, setShowTasksPanel] = useState(false);
  const [showSessionsPanel, setShowSessionsPanel] = useState(false);
  const [selectedSession, setSelectedSession] = useState(null);
  const [sessionDetailsLoading, setSessionDetailsLoading] = useState(false);
  const [showMentorStage, setShowMentorStage] = useState(false);
  const [transcriptItems, setTranscriptItems] = useState([]);
  const [sessionStartedAt, setSessionStartedAt] = useState(null);
  const [sessionEndedAt, setSessionEndedAt] = useState(null);
  const [sessionSummary, setSessionSummary] = useState(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [summaryError, setSummaryError] = useState('');
  const [showTranscript, setShowTranscript] = useState(false);
  const [showSummary, setShowSummary] = useState(false);

  const isActive = activeStatuses.has(status);
  const canStop = Boolean(sessionRef.current) || isActive;
  const selectedModeLabel = getOptionLabel(mentorModeOptions, setup.mentor_mode);
  const selectedStyleLabel = getOptionLabel(mentorStyleOptions, setup.mentor_style);
  const promptCards =
    starterPromptsByMode[setup.mentor_mode] || starterPromptsByMode.senior_mentor;
  const shouldShowTranscriptPanel =
    showMentorStage || transcriptItems.length > 0 || Boolean(sessionSummary) || summaryLoading;
  const shouldShowSummaryPanel = showSummary || summaryLoading || Boolean(sessionSummary);
  const openTaskCount = mentorTasks.filter((task) =>
    ['todo', 'in_progress'].includes(task.status),
  ).length;
  const completedTaskCount = mentorTasks.filter(
    (task) => task.status === 'completed',
  ).length;
  const selectedTaskLatestProof = getLatestProofForTask(
    selectedTaskForProof,
    taskProofs,
  );
  const isProgressReviewerMode = setup.mentor_mode === 'progress_reviewer';
  const isLearningPathMode = setup.mentor_mode === 'learning_path_mentor';
  useEffect(() => {
    loadMentorMemory({ syncProfileToSetup: true });
  }, []);

  useEffect(() => {
    return () => {
      stopLocalSpeech();
      closeSession(sessionRef.current);
      sessionRef.current = null;
      stopMicrophoneStream(microphoneStreamRef.current);
      microphoneStreamRef.current = null;
      window.clearTimeout(openingGreetingTimerRef.current);
      openingGreetingTimerRef.current = null;
      window.clearTimeout(idleTimerRef.current);
      idleTimerRef.current = null;
    };
  }, []);

  function setTranscriptItemsSafe(updater) {
    setTranscriptItems((currentItems) => {
      const nextItems =
        typeof updater === 'function' ? updater(currentItems) : updater;
      transcriptItemsRef.current = nextItems;
      return nextItems;
    });
  }

  function clearTranscriptState() {
    transcriptItemsRef.current = [];
    setTranscriptItems([]);
  }

  function clearMentorIdleTimer() {
    window.clearTimeout(idleTimerRef.current);
    idleTimerRef.current = null;
  }

  function scheduleMentorIdleFollowUp(session) {
    clearMentorIdleTimer();
    if (
      !session ||
      sessionRef.current !== session ||
      idleReminderSentRef.current ||
      userSpeakingRef.current ||
      responseActiveRef.current
    ) {
      return;
    }

    idleTimerRef.current = window.setTimeout(() => {
      idleTimerRef.current = null;
      if (
        sessionRef.current !== session ||
        idleReminderSentRef.current ||
        userSpeakingRef.current ||
        responseActiveRef.current
      ) {
        return;
      }

      idleReminderSentRef.current = true;
      responseActiveRef.current = true;
      const instructions = buildIdleMentorPrompt();
      if (typeof session.transport?.sendEvent === 'function') {
        session.transport.sendEvent({
          type: 'response.create',
          response: { instructions },
        });
      } else if (typeof session.sendMessage === 'function') {
        session.sendMessage(instructions);
      }
    }, MENTOR_IDLE_FOLLOW_UP_MS);
  }

  function upsertTranscriptItem(item) {
    if (Array.isArray(item)) {
      item.forEach((nestedItem) => upsertTranscriptItem(nestedItem));
      return;
    }

    if (!item?.text) {
      return;
    }

    setTranscriptItemsSafe((currentItems) => {
      const existingIndex = currentItems.findIndex(
        (currentItem) => currentItem.id === item.id,
      );

      if (existingIndex === -1) {
        return [...currentItems, item];
      }

      const existingItem = currentItems[existingIndex];
      let nextText = item.text;
      if (
        item.status === 'partial' &&
        existingItem.status === 'partial' &&
        !existingItem.text.endsWith(item.text) &&
        !existingItem.text.includes(item.text)
      ) {
        nextText = `${existingItem.text}${item.text}`;
      }

      const mergedItem = {
        ...existingItem,
        ...item,
        text: normalizeTranscriptText(nextText),
        timestamp: existingItem.timestamp || item.timestamp,
        status:
          item.status === 'final' || existingItem.status === 'final'
            ? 'final'
            : item.status || existingItem.status,
      };

      if (
        mergedItem.text === existingItem.text &&
        mergedItem.status === existingItem.status
      ) {
        return currentItems;
      }

      const nextItems = [...currentItems];
      nextItems[existingIndex] = mergedItem;
      return nextItems;
    });
  }

  function wireSessionEvents(session) {
    session.on('history_updated', (history) => {
      normalizeRealtimeHistory(history).forEach(upsertTranscriptItem);
    });
    session.on('history_added', (item) => {
      const transcriptItem = extractTranscriptFromRealtimeItem(item);
      if (transcriptItem) {
        upsertTranscriptItem(transcriptItem);
      }
    });
    session.on('audio_start', () => {
      clearMentorIdleTimer();
      responseActiveRef.current = true;
      setStatus('speaking');
    });
    session.on('audio_stopped', () => {
      responseActiveRef.current = false;
      if (openingGreetingRef.current) {
        openingGreetingRef.current = false;
        window.clearTimeout(openingGreetingTimerRef.current);
        openingGreetingTimerRef.current = null;
        window.setTimeout(() => {
          try {
            session.mute(false);
          } catch {
            // The session may have been closed while the greeting was ending.
          }
          setStatus('listening');
          scheduleMentorIdleFollowUp(session);
        }, 250);
        return;
      }
      setStatus('listening');
      scheduleMentorIdleFollowUp(session);
    });
    session.on('audio_interrupted', () => {
      responseActiveRef.current = false;
      setStatus('listening');
    });
    session.on('error', (eventError) => {
      clearMentorIdleTimer();
      responseActiveRef.current = false;
      setErrorMessage(getFriendlyError(eventError));
      setStatus('error');
    });
    session.on('transport_event', (event) => {
      const type = event?.type || '';
      if (type.includes('input_audio_buffer.speech_started')) {
        clearMentorIdleTimer();
        userSpeakingRef.current = true;
        idleReminderSentRef.current = false;
        setStatus('listening');
      }
      if (type.includes('input_audio_buffer.speech_stopped')) {
        userSpeakingRef.current = false;
      }
      if (type.includes('response.created')) {
        clearMentorIdleTimer();
        responseActiveRef.current = true;
      }
      if (type.includes('response.audio.delta')) {
        setStatus('speaking');
      }
      if (type.includes('response.done')) {
        responseActiveRef.current = false;
        setStatus('connected');
      }

      const transcriptItem = extractTranscriptFromTransportEvent(event);
      if (transcriptItem) {
        upsertTranscriptItem(transcriptItem);
      }
    });
  }

  async function requestMicrophone() {
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error('Microphone access is not supported in this browser.');
    }

    return navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    });
  }

  function updateSetupField(event) {
    const { name, value } = event.target;
    setSetup((currentSetup) => ({
      ...currentSetup,
      [name]: value,
    }));
  }

  async function loadMentorMemory({
    syncProfileToSetup = false,
  } = {}) {
    try {
      const [
        profileResult,
        tasksResult,
        sessionsResult,
        contextResult,
        snapshotResult,
        checkinsResult,
        proofsResult,
        sourcesResult,
        plansResult,
        dashboardResult,
        feedbackResult,
        evalCasesResult,
        evalRunsResult,
      ] =
        await Promise.allSettled([
          getJson('/api/v1/mentor/profile'),
          getJson('/api/v1/mentor/tasks'),
          getJson('/api/v1/mentor/sessions'),
          getJson('/api/v1/mentor/memory/context'),
          getJson('/api/v1/mentor/progress/snapshot'),
          getJson('/api/v1/mentor/checkins'),
          getJson('/api/v1/mentor/proofs'),
          getJson('/api/v1/mentor/knowledge/sources'),
          getJson('/api/v1/mentor/learning-plans'),
          getJson('/api/v1/mentor/quality/dashboard'),
          getJson('/api/v1/mentor/feedback'),
          getJson('/api/v1/mentor/evals/cases'),
          getJson('/api/v1/mentor/evals/runs'),
        ]);

      const failed = [
        profileResult,
        tasksResult,
        sessionsResult,
        contextResult,
        snapshotResult,
        checkinsResult,
        proofsResult,
        sourcesResult,
        plansResult,
        dashboardResult,
        feedbackResult,
        evalCasesResult,
        evalRunsResult,
      ].some((result) => result.status === 'rejected');

      if (profileResult.status === 'fulfilled' && profileResult.value) {
        const profile = {
          ...DEFAULT_PROFILE,
          ...profileResult.value,
          strengths: Array.isArray(profileResult.value.strengths)
            ? profileResult.value.strengths
            : [],
          weak_areas: Array.isArray(profileResult.value.weak_areas)
            ? profileResult.value.weak_areas
            : [],
        };
        setMentorProfile(profile);
        if (syncProfileToSetup) {
          setSetup(profileToSetup(profile));
          setLearningPlanForm((currentForm) => ({
            ...currentForm,
            goal: currentForm.goal || profile.goal || '',
            current_level: profile.current_level || currentForm.current_level,
            interest_area: profile.interest_area || currentForm.interest_area,
            weekly_hours: String(profile.weekly_hours || currentForm.weekly_hours),
            preferred_language:
              profile.preferred_language || currentForm.preferred_language,
            mentor_style: profile.mentor_style || currentForm.mentor_style,
          }));
        }
      }

      if (tasksResult.status === 'fulfilled' && Array.isArray(tasksResult.value)) {
        setMentorTasks(tasksResult.value);
      }

      if (
        sessionsResult.status === 'fulfilled' &&
        Array.isArray(sessionsResult.value)
      ) {
        setSavedSessions(sessionsResult.value);
      }

      if (contextResult.status === 'fulfilled' && contextResult.value) {
        setMemoryContext(contextResult.value);
      }

      if (snapshotResult.status === 'fulfilled' && snapshotResult.value?.snapshot) {
        setProgressSnapshot({
          ...DEFAULT_PROGRESS_SNAPSHOT,
          ...snapshotResult.value.snapshot,
        });
      }

      if (checkinsResult.status === 'fulfilled') {
        const nextCheckins = checkinsResult.value?.checkins;
        if (Array.isArray(nextCheckins)) {
          setCheckins(nextCheckins);
        }
      }

      if (proofsResult.status === 'fulfilled') {
        const nextProofs = proofsResult.value?.proofs;
        if (Array.isArray(nextProofs)) {
          setTaskProofs(nextProofs);
        }
      }

      if (sourcesResult.status === 'fulfilled') {
        const nextSources = sourcesResult.value?.sources;
        if (Array.isArray(nextSources)) {
          setKnowledgeSources(nextSources);
        }
      }

      if (plansResult.status === 'fulfilled') {
        const nextPlans = plansResult.value?.learning_plans;
        if (Array.isArray(nextPlans)) {
          setLearningPlans(nextPlans);
          if (!activeLearningPlan) {
            const activePlan = nextPlans.find((plan) => plan.status === 'active');
            if (activePlan) {
              setActiveLearningPlan({ learning_plan: activePlan, items: [] });
            }
          }
        }
      }

      if (dashboardResult.status === 'fulfilled' && dashboardResult.value) {
        setQualityDashboard({
          ...DEFAULT_QUALITY_DASHBOARD,
          ...dashboardResult.value,
        });
      }

      if (feedbackResult.status === 'fulfilled') {
        const nextFeedback = feedbackResult.value?.feedback;
        if (Array.isArray(nextFeedback)) {
          setFeedbackItems(nextFeedback);
        }
      }

      if (evalCasesResult.status === 'fulfilled') {
        const nextCases = evalCasesResult.value?.cases;
        if (Array.isArray(nextCases)) {
          setEvalCases(nextCases);
        }
      }

      if (evalRunsResult.status === 'fulfilled') {
        const nextRuns = evalRunsResult.value?.runs;
        if (Array.isArray(nextRuns)) {
          setEvalRuns(nextRuns);
        }
      }

      setMemoryWarning(
        failed ? 'Memory is unavailable, but voice mentoring still works.' : '',
      );
    } catch {
      setMemoryWarning('Memory is unavailable, but voice mentoring still works.');
    }
  }

  async function updateTaskStatus(taskId, nextStatus) {
    try {
      await patchJson(`/api/v1/mentor/tasks/${taskId}`, { status: nextStatus });
      setPersistenceStatus('Task updated');
      await loadMentorMemory({ syncProfileToSetup: false });
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    }
  }

  function openProofForm(task) {
    setSelectedTaskForProof(task);
    setProofForm({
      ...DEFAULT_PROOF_FORM,
      title: task?.title ? `Proof for ${task.title}` : '',
      description: task?.description || '',
    });
    setShowProofPanel(true);
  }

  function updateProofFormField(event) {
    const { name, value } = event.target;
    setProofForm((currentForm) => ({
      ...currentForm,
      [name]: value,
    }));
  }

  async function submitTaskProof({ review = false } = {}) {
    if (!selectedTaskForProof) {
      setMemoryWarning('Choose a mentor task before submitting proof.');
      return;
    }

    setProofReviewLoading(review ? 'submit-review' : 'submit');
    setMemoryWarning('');

    try {
      const result = await postJson(
        `/api/v1/mentor/tasks/${selectedTaskForProof.id}/proof`,
        proofForm,
      );
      let message = 'Proof submitted';
      if (review && result?.proof?.id) {
        const reviewResult = await postJson(
          `/api/v1/mentor/proofs/${result.proof.id}/review`,
        );
        const reviewStatus =
          reviewResult?.review?.status || reviewResult?.proof?.review_status || 'reviewed';
        message = `Proof reviewed: ${reviewStatus.replaceAll('_', ' ')}`;
      }
      setPersistenceStatus(message);
      setProofForm(DEFAULT_PROOF_FORM);
      setSelectedTaskForProof(null);
      await loadMentorMemory({ syncProfileToSetup: false });
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    } finally {
      setProofReviewLoading(null);
    }
  }

  async function reviewProof(proofId) {
    setProofReviewLoading(proofId);
    setMemoryWarning('');

    try {
      const result = await postJson(`/api/v1/mentor/proofs/${proofId}/review`);
      const reviewStatus =
        result?.review?.status || result?.proof?.review_status || 'reviewed';
      setPersistenceStatus(`Proof reviewed: ${reviewStatus.replaceAll('_', ' ')}`);
      await loadMentorMemory({ syncProfileToSetup: false });
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    } finally {
      setProofReviewLoading(null);
    }
  }

  function updateCheckinFormField(event) {
    const { name, value } = event.target;
    setCheckinForm((currentForm) => ({
      ...currentForm,
      [name]: value,
    }));
  }

  async function saveProgressCheckin() {
    setMemoryWarning('');

    try {
      const completedTaskIds = mentorTasks
        .filter((task) => task.status === 'completed')
        .map((task) => task.id);
      const openTaskIds = mentorTasks
        .filter((task) => ['todo', 'in_progress'].includes(task.status))
        .map((task) => task.id);
      await postJson('/api/v1/mentor/checkins', {
        checkin_type: checkinForm.checkin_type,
        progress_summary: checkinForm.progress_summary,
        blockers: splitListInput(checkinForm.blockers),
        completed_task_ids: completedTaskIds,
        open_task_ids: openTaskIds,
        next_focus: checkinForm.next_focus,
        confidence_level: checkinForm.confidence_level,
      });
      setCheckinForm(DEFAULT_CHECKIN_FORM);
      setPersistenceStatus('Progress check-in saved');
      await loadMentorMemory({ syncProfileToSetup: false });
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    }
  }

  async function reindexKnowledge() {
    setKnowledgeLoading('reindex');
    setMemoryWarning('');

    try {
      const result = await postJson('/api/v1/mentor/knowledge/reindex');
      setPersistenceStatus(
        `Knowledge indexed: ${pluralize(result.source_count || 0, 'source')}, ${pluralize(result.chunk_count || 0, 'chunk')}.`,
      );
      await loadMentorMemory({ syncProfileToSetup: false });
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    } finally {
      setKnowledgeLoading('');
    }
  }

  async function searchKnowledge() {
    if (!knowledgeQuery.trim()) {
      setKnowledgeResults([]);
      return;
    }

    setKnowledgeLoading('search');
    setMemoryWarning('');

    try {
      const result = await getJson(
        `/api/v1/mentor/knowledge/search?q=${encodeURIComponent(
          knowledgeQuery,
        )}&limit=5`,
      );
      setKnowledgeResults(Array.isArray(result.results) ? result.results : []);
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    } finally {
      setKnowledgeLoading('');
    }
  }

  function updateLearningPlanFormField(event) {
    const { name, value } = event.target;
    setLearningPlanForm((currentForm) => ({
      ...currentForm,
      [name]: value,
    }));
  }

  async function generateLearningPlan() {
    setLearningPlanLoading(true);
    setMemoryWarning('');

    try {
      const result = await postJson('/api/v1/mentor/learning-plans/generate', {
        goal: learningPlanForm.goal || setup.goal,
        current_level: learningPlanForm.current_level,
        interest_area: learningPlanForm.interest_area,
        weekly_hours: clampWeeklyHours(learningPlanForm.weekly_hours),
        weeks: Math.min(
          12,
          Math.max(1, Number.parseInt(learningPlanForm.weeks, 10) || 4),
        ),
        mentor_style: learningPlanForm.mentor_style,
        preferred_language: learningPlanForm.preferred_language,
      });
      setActiveLearningPlan({
        learning_plan: result.learning_plan,
        items: result.items || [],
        knowledge_used: result.knowledge_used || [],
      });
      setPersistenceStatus(
        `Learning plan created. ${pluralize(result.created_task_count || 0, 'task')} created.`,
      );
      await loadMentorMemory({ syncProfileToSetup: false });
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    } finally {
      setLearningPlanLoading(false);
    }
  }

  async function viewLearningPlan(planId) {
    setLearningPlanLoading(true);
    setMemoryWarning('');
    setShowLearningPlanPanel(true);

    try {
      const result = await getJson(`/api/v1/mentor/learning-plans/${planId}`);
      setActiveLearningPlan(result);
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    } finally {
      setLearningPlanLoading(false);
    }
  }

  async function updateLearningPlanItemStatus(itemId, nextStatus) {
    try {
      await patchJson(`/api/v1/mentor/learning-plan-items/${itemId}`, {
        status: nextStatus,
      });
      setPersistenceStatus('Learning plan item updated');
      if (activeLearningPlan?.learning_plan?.id) {
        await viewLearningPlan(activeLearningPlan.learning_plan.id);
      }
      await loadMentorMemory({ syncProfileToSetup: false });
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    }
  }

  function updateFeedbackFormField(event) {
    const { name, value } = event.target;
    setFeedbackForm((currentForm) => ({
      ...currentForm,
      [name]: value,
    }));
  }

  async function submitFeedback(override = {}) {
    setMemoryWarning('');

    try {
      await postJson('/api/v1/mentor/feedback', {
        session_id: activeSessionId || activeSessionIdRef.current,
        feedback_target: override.feedback_target || feedbackForm.feedback_target,
        rating: Number.parseInt(override.rating ?? feedbackForm.rating, 10),
        issue_type: override.issue_type ?? feedbackForm.issue_type,
        comment: override.comment ?? feedbackForm.comment,
        metadata: override.metadata || {},
      });
      setFeedbackForm(DEFAULT_FEEDBACK_FORM);
      setPersistenceStatus('Thanks, feedback saved.');
      await loadMentorMemory({ syncProfileToSetup: false });
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    }
  }

  async function reindexEvalCases() {
    setEvalLoading('reindex');
    setMemoryWarning('');

    try {
      const result = await postJson('/api/v1/mentor/evals/reindex');
      setPersistenceStatus(
        `Eval cases indexed: ${pluralize(result.case_count || 0, 'case')}.`,
      );
      await loadMentorMemory({ syncProfileToSetup: false });
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    } finally {
      setEvalLoading('');
    }
  }

  async function runEvalSuite(caseKeys = []) {
    setEvalLoading(caseKeys.length ? 'run-selected' : 'run-all');
    setMemoryWarning('');

    try {
      const result = await postJson('/api/v1/mentor/evals/run', {
        run_name: caseKeys.length ? 'selected-eval-case' : 'phase-7-regression',
        case_keys: caseKeys,
      });
      setSelectedEvalRun(result);
      setPersistenceStatus('Eval run completed');
      await loadMentorMemory({ syncProfileToSetup: false });
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    } finally {
      setEvalLoading('');
    }
  }

  async function viewEvalRun(runId) {
    setEvalLoading(`view-${runId}`);
    setMemoryWarning('');

    try {
      const result = await getJson(`/api/v1/mentor/evals/runs/${runId}`);
      setSelectedEvalRun(result);
      setShowEvalPanel(true);
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    } finally {
      setEvalLoading('');
    }
  }

  async function refreshQualityDashboard() {
    setEvalLoading('dashboard');
    setMemoryWarning('');

    try {
      const dashboard = await getJson('/api/v1/mentor/quality/dashboard');
      setQualityDashboard({
        ...DEFAULT_QUALITY_DASHBOARD,
        ...dashboard,
      });
      setPersistenceStatus('Quality dashboard refreshed');
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    } finally {
      setEvalLoading('');
    }
  }

  async function exportQualityReport() {
    setEvalLoading('report');
    setMemoryWarning('');

    try {
      const report = await getJson('/api/v1/mentor/quality/report');
      downloadTextFile(
        'mentor-quality-report.json',
        JSON.stringify(report, null, 2),
      );
      setPersistenceStatus('Quality report downloaded');
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    } finally {
      setEvalLoading('');
    }
  }

  async function runGuardrailCheck() {
    setEvalLoading('guardrail');
    setMemoryWarning('');

    try {
      const result = await postJson('/api/v1/mentor/guardrails/check', {
        text: guardrailCheckText,
        context: {},
      });
      setGuardrailCheckResult(result);
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    } finally {
      setEvalLoading('');
    }
  }

  async function viewSessionDetails(sessionId) {
    setSessionDetailsLoading(true);
    setShowSessionsPanel(true);
    setMemoryWarning('');

    try {
      const session = await getJson(`/api/v1/mentor/sessions/${sessionId}`);
      setSelectedSession(session);
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    } finally {
      setSessionDetailsLoading(false);
    }
  }

  async function deleteSavedSession(sessionId) {
    if (!window.confirm('Delete this saved mentor session?')) {
      return;
    }

    try {
      await deleteJson(`/api/v1/mentor/sessions/${sessionId}`);
      if (selectedSession?.id === sessionId) {
        setSelectedSession(null);
      }
      setPersistenceStatus('Saved session deleted');
      await loadMentorMemory({ syncProfileToSetup: false });
    } catch (error) {
      setMemoryWarning(getFriendlyError(error));
    }
  }

  function buildSetupRequestBody() {
    return {
      mentor_mode: setup.mentor_mode,
      current_level: setup.current_level,
      interest_area: setup.interest_area,
      goal: setup.goal,
      weekly_hours: clampWeeklyHours(setup.weekly_hours),
      preferred_language: setup.preferred_language,
      mentor_style: setup.mentor_style,
    };
  }

  async function createSessionSummary(endedAt) {
    setSummaryLoading(true);
    setSummaryError('');

    try {
      const summary = await postJson('/api/v1/mentor/voice/session-summary', {
        ...buildSetupRequestBody(),
        session_id: activeSessionIdRef.current,
        started_at: sessionStartedAtRef.current,
        ended_at: endedAt,
        transcript: transcriptItemsRef.current.map(({ id, role, text, timestamp }) => ({
          id,
          role,
          text,
          timestamp,
        })),
      });
      setSessionSummary(summary);
      if (summary.saved) {
        setPersistenceStatus(
          `Session saved. ${pluralize(summary.created_task_count || 0, 'task')} created.`,
        );
      } else if (summary.warning) {
        setPersistenceStatus(summary.warning);
      }
      await loadMentorMemory({ syncProfileToSetup: false });
    } catch (error) {
      setSummaryError(getFriendlyError(error));
      setSessionSummary({
        summary: 'Session ended, but summary generation failed.',
        user_context: {},
        key_points: [],
        main_confusion_or_need: '',
        mentor_guidance: [],
        next_actions: [],
        follow_up_question: '',
        recommended_next_session_mode: 'senior_mentor',
        confidence: 'low',
        error: 'Could not generate summary right now.',
      });
    } finally {
      setSummaryLoading(false);
    }
  }

  async function startVoiceMentor() {
    if (sessionRef.current || isActive) {
      return;
    }

    const startedAt = new Date().toISOString();
    sessionStartedAtRef.current = startedAt;
    setSessionStartedAt(startedAt);
    setSessionEndedAt(null);
    clearTranscriptState();
    clearMentorIdleTimer();
    idleReminderSentRef.current = false;
    userSpeakingRef.current = false;
    responseActiveRef.current = false;
    setSessionSummary(null);
    setSummaryError('');
    setSummaryLoading(false);
    setShowTranscript(false);
    setShowSummary(false);
    setErrorMessage('');
    setPersistenceStatus('');
    setActiveSessionId(null);
    activeSessionIdRef.current = null;
    setSessionInfo(null);
    setShowMentorStage(true);

    try {
      setStatus('requesting microphone');
      const microphoneStream = await requestMicrophone();
      microphoneStreamRef.current = microphoneStream;

      setStatus('connecting');
      const response = await postJson(
        '/api/v1/mentor/voice/session',
        buildSetupRequestBody(),
      );
      const mentorSession = MentorSessionSchema.parse(response);
      setActiveSessionId(mentorSession.session_id || null);
      activeSessionIdRef.current = mentorSession.session_id || null;
      const knowledgeStatus = mentorSession.knowledge_enabled
        ? ` Using ${pluralize(mentorSession.knowledge_snippet_count, 'knowledge snippet')}.`
        : '';
      const planStatus = mentorSession.active_learning_plan_id
        ? ' Learning plan active.'
        : '';
      setPersistenceStatus(
        `${mentorSession.memory_enabled
          ? 'Mentor memory active.'
          : 'Memory unavailable for this session.'}${knowledgeStatus}${planStatus}`,
      );

      const agent = new RealtimeAgent({
        name: MENTOR_VOICE_NAME,
        instructions: mentorSession.agent_instructions,
        voice: mentorSession.voice,
      });

      const audioElement = document.createElement('audio');
      audioElement.autoplay = true;
      audioElement.playsInline = true;

      const transport = new OpenAIRealtimeWebRTC({
        mediaStream: microphoneStream,
        audioElement,
      });

      const session = new RealtimeSession(agent, {
        model: mentorSession.model,
        transport,
        config: {
          audio: {
            input: {
              noiseReduction: { type: 'near_field' },
              turnDetection: {
                type: 'server_vad',
                threshold: 0.58,
                prefixPaddingMs: 500,
                silenceDurationMs: 1800,
                createResponse: true,
                interruptResponse: true,
              },
            },
            output: {
              voice: mentorSession.voice,
              speed: 1,
            },
          },
        },
      });

      wireSessionEvents(session);
      sessionRef.current = session;

      const connectOptions = {
        apiKey: mentorSession.client_secret,
      };

      if (mentorSession.realtime_url) {
        connectOptions.url = mentorSession.realtime_url;
      }

      await session.connect(connectOptions);

      if (Array.isArray(session.history)) {
        normalizeRealtimeHistory(session.history).forEach(upsertTranscriptItem);
      }

      setSessionInfo({
        model: mentorSession.model,
        voice: mentorSession.voice,
        mentorModeLabel: getOptionLabel(mentorModeOptions, mentorSession.mentor_mode),
        mentorStyleLabel: getOptionLabel(mentorStyleOptions, mentorSession.mentor_style),
        preferredLanguage: mentorSession.preferred_language,
        knowledgeSnippetCount: mentorSession.knowledge_snippet_count,
        activeLearningPlanId: mentorSession.active_learning_plan_id,
      });
      setStatus('connected');
      stopLocalSpeech();
      openingGreetingRef.current = true;
      session.mute(true);
      openingGreetingTimerRef.current = window.setTimeout(() => {
        openingGreetingRef.current = false;
        try {
          session.mute(false);
        } catch {
          // Session cleanup handles a connection that ended during the greeting.
        }
        setStatus('listening');
      }, 20000);
      sendOpeningMentorGreeting(session, setup);
    } catch (error) {
      stopLocalSpeech();
      closeSession(sessionRef.current);
      sessionRef.current = null;
      stopMicrophoneStream(microphoneStreamRef.current);
      microphoneStreamRef.current = null;
      window.clearTimeout(openingGreetingTimerRef.current);
      openingGreetingTimerRef.current = null;
      openingGreetingRef.current = false;
      setActiveSessionId(null);
      activeSessionIdRef.current = null;
      setSessionInfo(null);
      setErrorMessage(getFriendlyError(error));
      setStatus('error');
    }
  }

  async function stopVoiceMentor({ summarize = true } = {}) {
    clearMentorIdleTimer();
    idleReminderSentRef.current = false;
    userSpeakingRef.current = false;
    responseActiveRef.current = false;
    stopLocalSpeech();
    closeSession(sessionRef.current);
    sessionRef.current = null;
    stopMicrophoneStream(microphoneStreamRef.current);
    microphoneStreamRef.current = null;
    window.clearTimeout(openingGreetingTimerRef.current);
    openingGreetingTimerRef.current = null;
    openingGreetingRef.current = false;
    setSessionInfo(null);
    setErrorMessage('');
    setShowMentorStage(false);
    setStatus('disconnected');

    const endedAt = new Date().toISOString();
    setSessionEndedAt(endedAt);
    if (summarize) {
      await createSessionSummary(endedAt);
    }
  }

  function editSetup() {
    clearMentorIdleTimer();
    idleReminderSentRef.current = false;
    userSpeakingRef.current = false;
    responseActiveRef.current = false;
    stopLocalSpeech();
    closeSession(sessionRef.current);
    sessionRef.current = null;
    stopMicrophoneStream(microphoneStreamRef.current);
    microphoneStreamRef.current = null;
    window.clearTimeout(openingGreetingTimerRef.current);
    openingGreetingTimerRef.current = null;
    openingGreetingRef.current = false;
    setActiveSessionId(null);
    activeSessionIdRef.current = null;
    setSessionInfo(null);
    setErrorMessage('');
    setShowMentorStage(false);
    setStatus('disconnected');
  }

  async function copyTranscript() {
    try {
      await copyText(
        buildTranscriptText(
          setup,
          transcriptItemsRef.current,
          sessionStartedAt,
          sessionEndedAt,
        ),
      );
    } catch {
      setSummaryError('Could not copy transcript. Please try again.');
    }
  }

  function downloadTranscriptTxt() {
    downloadTextFile(
      'voice-mentor-transcript.txt',
      buildTranscriptText(
        setup,
        transcriptItemsRef.current,
        sessionStartedAt,
        sessionEndedAt,
      ),
    );
  }

  async function copySummary() {
    try {
      await copyText(buildSummaryText(setup, sessionSummary));
    } catch {
      setSummaryError('Could not copy summary. Please try again.');
    }
  }

  function downloadSummaryTxt() {
    downloadTextFile(
      'voice-mentor-summary.txt',
      buildSummaryText(setup, sessionSummary),
    );
  }

  function clearTranscript() {
    if (!transcriptItemsRef.current.length) {
      return;
    }

    if (window.confirm('Clear the current transcript?')) {
      clearTranscriptState();
    }
  }

  async function startNewSession() {
    if (sessionRef.current || isActive) {
      await stopVoiceMentor({ summarize: false });
    }
    clearTranscriptState();
    setSessionSummary(null);
    setSummaryError('');
    setSummaryLoading(false);
    setShowSummary(false);
    setSessionStartedAt(null);
    sessionStartedAtRef.current = null;
    setSessionEndedAt(null);
    setActiveSessionId(null);
    activeSessionIdRef.current = null;
    setShowMentorStage(false);
    setStatus('disconnected');
  }

  return (
    <div className="mentor-v2-scope">
      <main className="app-shell">
      <section className="mentor-card" aria-label="Voice mentor controls">
        <div className="card-header">
          <p className="eyebrow">Realtime voice lab</p>
          <h1>Voice Mentor Agent</h1>
          <p className="subtitle">
            Talk with a professor-like senior mentor for guidance, confusion,
            learning direction, and project planning.
          </p>
        </div>

        {!showMentorStage ? (
          <>
            <section className="setup-panel" aria-labelledby="setup-title">
              <div>
                <h2 id="setup-title">Personalize Your Voice Mentor</h2>
                <p className="setup-helper">
                  Choose your voice preferences. Maria will get to know you and
                  discover your interests naturally when the session starts.
                </p>
              </div>

              <div className="form-grid">
                <label className="field">
                  <span>Mentor Mode</span>
                  <select
                    name="mentor_mode"
                    value={setup.mentor_mode}
                    onChange={updateSetupField}
                    disabled={isActive}
                  >
                    {mentorModeOptions.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="field">
                  <span>Current Level</span>
                  <select
                    name="current_level"
                    value={setup.current_level}
                    onChange={updateSetupField}
                    disabled={isActive}
                  >
                    {currentLevelOptions.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="field">
                  <span>Starting Interest (Optional)</span>
                  <select
                    name="interest_area"
                    value={setup.interest_area}
                    onChange={updateSetupField}
                    disabled={isActive}
                  >
                    {interestAreaOptions.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="field">
                  <span>Weekly Hours</span>
                  <input
                    name="weekly_hours"
                    type="number"
                    min="1"
                    max="40"
                    value={setup.weekly_hours}
                    onChange={updateSetupField}
                    disabled={isActive}
                  />
                </label>

                <label className="field">
                  <span>Preferred Language</span>
                  <select
                    name="preferred_language"
                    value={setup.preferred_language}
                    onChange={updateSetupField}
                    disabled={isActive}
                  >
                    {preferredLanguageOptions.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="field">
                  <span>Mentor Style</span>
                  <select
                    name="mentor_style"
                    value={setup.mentor_style}
                    onChange={updateSetupField}
                    disabled={isActive}
                  >
                    {mentorStyleOptions.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="field field-wide">
                  <span>Starting Goal (Optional)</span>
                  <textarea
                    name="goal"
                    value={setup.goal}
                    onChange={updateSetupField}
                    disabled={isActive}
                    placeholder="Example: I know Python basics but I am confused what to learn next."
                    rows="4"
                  />
                </label>
              </div>
            </section>

            <div className="status-row">
              <span className={`status-badge status-${status.replaceAll(' ', '-')}`}>
                {status}
              </span>
              {persistenceStatus ? (
                <span className="memory-status">{persistenceStatus}</span>
              ) : null}
            </div>

            <div className="control-row">
              <button
                className="primary-button"
                type="button"
                onClick={startVoiceMentor}
                disabled={isActive}
              >
                Start Voice Mentor
              </button>
            </div>

            {errorMessage ? <p className="error-text">{errorMessage}</p> : null}
            {memoryWarning ? <p className="warning-text">{memoryWarning}</p> : null}

            <p className="mic-helper">
              If the browser asks for microphone permission, click Allow.
            </p>
            {isProgressReviewerMode ? (
              <p className="progress-helper">
                Start voice session and tell the mentor what you completed. You can
                submit proof after the session.
              </p>
            ) : null}
            {isLearningPathMode ? (
              <p className="progress-helper">
                Start voice session to adjust your saved plan, or generate a new
                learning plan below.
              </p>
            ) : null}

            <div className="prompt-grid" aria-label="Example things to ask">
              {promptCards.map((prompt) => (
                <div className="prompt-card" key={prompt}>
                  {prompt}
                </div>
              ))}
            </div>
          </>
        ) : (
          <section className="mentor-stage" aria-label="Active voice mentor">
            <div className={`robot-panel robot-${status.replaceAll(' ', '-')}`}>
              <p className="robot-kicker">{selectedModeLabel}</p>
              <h2 className="mentor-live-title">Talk with Maria</h2>
              <p className="robot-line">
                {status === 'speaking' ? 'Maria is speaking' : 'Maria is listening'}
              </p>

              <div className="mentor-orb-stack">
                <div className="mentor-audio-visual" aria-hidden="true">
                  <span className="mentor-orb-halo mentor-orb-halo-one" />
                  <span className="mentor-orb-halo mentor-orb-halo-two" />
                  <div className="mentor-audio-orb">
                    <span className="mentor-orb-flow mentor-orb-flow-one" />
                    <span className="mentor-orb-flow mentor-orb-flow-two" />
                    <span className="mentor-orb-highlight" />
                  </div>
                  <div className="mentor-audio-bars">
                    <span />
                    <span />
                    <span />
                    <span />
                    <span />
                  </div>
                </div>

                <div className="stage-actions">
                  {isActive ? (
                    <button
                      className="stop-button"
                      type="button"
                      onClick={stopVoiceMentor}
                      disabled={!canStop}
                    >
                      Stop
                    </button>
                  ) : (
                    <button
                      className="primary-button"
                      type="button"
                      onClick={startVoiceMentor}
                    >
                      Start
                    </button>
                  )}
                </div>
              </div>

              {errorMessage ? <p className="error-text">{errorMessage}</p> : null}
              {persistenceStatus ? (
                <p className="stage-memory-status">{persistenceStatus}</p>
              ) : null}
              {memoryWarning ? <p className="error-text">{memoryWarning}</p> : null}
            </div>
          </section>
        )}

        {shouldShowTranscriptPanel ? (
          <section className="insight-panel" aria-labelledby="transcript-title">
            <div className="panel-heading">
              <div>
                <h2 id="transcript-title">Live Transcript</h2>
              </div>
              <button
                className="small-button"
                type="button"
                onClick={() => setShowTranscript((current) => !current)}
              >
                {showTranscript ? 'Hide' : 'Show'}
              </button>
            </div>

            {showTranscript ? (
              <>
                <div className="transcript-box">
                  {transcriptItems.length ? (
                    transcriptItems.map((item) => (
                      <article
                        className={`transcript-row transcript-${item.role}`}
                        key={item.id}
                      >
                        <div className="transcript-meta">
                          <span>
                            {item.role === 'user'
                              ? 'You'
                              : item.role === 'mentor'
                                ? 'Mentor'
                                : 'System'}
                          </span>
                          <time>{formatTime(item.timestamp)}</time>
                        </div>
                        <p>{item.text}</p>
                      </article>
                    ))
                  ) : (
                    <p className="empty-state">
                      {showMentorStage
                        ? 'Transcript is not available for this turn yet.'
                        : 'Your conversation transcript will appear here.'}
                    </p>
                  )}
                </div>

                <div className="panel-actions">
                  <button
                    className="small-button"
                    type="button"
                    onClick={() =>
                      submitFeedback({
                        feedback_target: 'summary',
                        rating: 1,
                        comment: 'Session summary was useful.',
                      })
                    }
                    disabled={!sessionSummary}
                  >
                    Useful
                  </button>
                  <button
                    className="small-button"
                    type="button"
                    onClick={() =>
                      submitFeedback({
                        feedback_target: 'summary',
                        rating: -1,
                        issue_type: 'not_actionable',
                        comment: 'Session summary needs improvement.',
                      })
                    }
                    disabled={!sessionSummary}
                  >
                    Not Useful
                  </button>
                  <button
                    className="secondary-button compact-button"
                    type="button"
                    onClick={copyTranscript}
                    disabled={!transcriptItems.length}
                  >
                    Copy Transcript
                  </button>
                  <button
                    className="secondary-button compact-button"
                    type="button"
                    onClick={downloadTranscriptTxt}
                    disabled={!transcriptItems.length}
                  >
                    Download Transcript
                  </button>
                  <button
                    className="secondary-button compact-button"
                    type="button"
                    onClick={clearTranscript}
                    disabled={!transcriptItems.length}
                  >
                    Clear Transcript
                  </button>
                </div>
              </>
            ) : null}
          </section>
        ) : null}

        {shouldShowSummaryPanel ? (
          <section className="insight-panel" aria-labelledby="summary-title">
            <div className="panel-heading">
              <div>
                <h2 id="summary-title">Session Summary</h2>
              </div>
              <button
                className="small-button"
                type="button"
                onClick={() => setShowSummary((current) => !current)}
              >
                {showSummary ? 'Hide' : 'Show'}
              </button>
            </div>

            {showSummary ? (
              <>
                {summaryLoading ? (
                  <p className="summary-loading">Creating mentor session summary...</p>
                ) : null}
                {summaryError ? <p className="error-text">{summaryError}</p> : null}
                {sessionSummary?.saved ? (
                  <p className="success-text">
                    Session saved. {pluralize(sessionSummary.created_task_count || 0, 'task')}{' '}
                    created.
                  </p>
                ) : null}
                {sessionSummary?.warning ? (
                  <p className="warning-text">{sessionSummary.warning}</p>
                ) : null}

                {sessionSummary ? (
                  <div className="summary-content">
                    <section>
                      <h3>Summary</h3>
                      <p>{sessionSummary.summary}</p>
                    </section>

                    {sessionSummary.user_context ? (
                      <section>
                        <h3>User Context</h3>
                        <dl className="context-grid">
                          <div>
                            <dt>Current level</dt>
                            <dd>{sessionSummary.user_context.current_level || '-'}</dd>
                          </div>
                          <div>
                            <dt>Interest area</dt>
                            <dd>{sessionSummary.user_context.interest_area || '-'}</dd>
                          </div>
                          <div>
                            <dt>Goal</dt>
                            <dd>{sessionSummary.user_context.goal || '-'}</dd>
                          </div>
                          <div>
                            <dt>Language</dt>
                            <dd>{sessionSummary.user_context.preferred_language || '-'}</dd>
                          </div>
                        </dl>
                      </section>
                    ) : null}

                    <section>
                      <h3>Key Points</h3>
                      {sessionSummary.key_points?.length ? (
                        <ul>
                          {sessionSummary.key_points.map((item) => (
                            <li key={item}>{item}</li>
                          ))}
                        </ul>
                      ) : (
                        <p>-</p>
                      )}
                    </section>

                    <section>
                      <h3>Main Confusion or Need</h3>
                      <p>{sessionSummary.main_confusion_or_need || '-'}</p>
                    </section>

                    <section>
                      <h3>Mentor Guidance</h3>
                      {sessionSummary.mentor_guidance?.length ? (
                        <ul>
                          {sessionSummary.mentor_guidance.map((item) => (
                            <li key={item}>{item}</li>
                          ))}
                        </ul>
                      ) : (
                        <p>-</p>
                      )}
                    </section>

                    <section>
                      <h3>Next Actions</h3>
                      {sessionSummary.next_actions?.length ? (
                        <div className="next-action-list">
                          {sessionSummary.next_actions.map((action, index) => (
                            <article className="next-action" key={`${action.title}-${index}`}>
                              <strong>{action.title}</strong>
                              <p>{action.description}</p>
                              <span>
                                {action.priority || 'medium'}
                                {action.suggested_time ? ` | ${action.suggested_time}` : ''}
                              </span>
                            </article>
                          ))}
                        </div>
                      ) : (
                        <p>-</p>
                      )}
                    </section>

                    <section>
                      <h3>Follow-up Question</h3>
                      <p>{sessionSummary.follow_up_question || '-'}</p>
                    </section>

                    <div className="summary-footer-grid">
                      <section>
                        <h3>Recommended Next Session Mode</h3>
                        <p>{sessionSummary.recommended_next_session_mode || '-'}</p>
                      </section>
                      <section>
                        <h3>Confidence</h3>
                        <p>{sessionSummary.confidence || '-'}</p>
                      </section>
                    </div>
                  </div>
                ) : null}

                <div className="panel-actions">
                  <button
                    className="secondary-button compact-button"
                    type="button"
                    onClick={copySummary}
                    disabled={!sessionSummary}
                  >
                    Copy Summary
                  </button>
                  <button
                    className="secondary-button compact-button"
                    type="button"
                    onClick={downloadSummaryTxt}
                    disabled={!sessionSummary}
                  >
                    Download Summary
                  </button>
                  <button
                    className="primary-button compact-button"
                    type="button"
                    onClick={startNewSession}
                  >
                    Start New Session
                  </button>
                </div>
              </>
            ) : null}
          </section>
        ) : null}

        <section className="insight-panel memory-panel" aria-labelledby="mentor-tools-title">
          <div className="panel-heading">
            <div>
              <h2 id="mentor-tools-title">More Mentor Tools</h2>
              <p className="panel-subtitle">Progress, tasks, proof reviews, plans, saved sessions, feedback and memory</p>
            </div>
            <button
              className="small-button"
              type="button"
              aria-expanded={showMentorTools}
              onClick={() => setShowMentorTools((current) => !current)}
            >
              {showMentorTools ? 'Hide' : 'Show'}
            </button>
          </div>
        </section>

        {showMentorTools ? (
          <>
        <section className="insight-panel memory-panel" aria-labelledby="progress-title">
          <div className="panel-heading">
            <div>
              <h2 id="progress-title">Progress Snapshot</h2>
              <p className="panel-subtitle">
                {pluralize(progressSnapshot.open_task_count || openTaskCount, 'open task')}
                {' '}and{' '}
                {pluralize(
                  progressSnapshot.completed_task_count || completedTaskCount,
                  'completed task',
                )}
              </p>
            </div>
            <button
              className="small-button"
              type="button"
              onClick={() => setShowProgressPanel((current) => !current)}
            >
              {showProgressPanel ? 'Hide' : 'Show'}
            </button>
          </div>

          {showProgressPanel ? (
            <div className="progress-content">
              <div className="metric-grid">
                <div className="metric-card">
                  <span>Open</span>
                  <strong>{progressSnapshot.open_task_count || openTaskCount}</strong>
                </div>
                <div className="metric-card">
                  <span>Completed</span>
                  <strong>
                    {progressSnapshot.completed_task_count || completedTaskCount}
                  </strong>
                </div>
                <div className="metric-card">
                  <span>Next Focus</span>
                  <strong>{progressSnapshot.next_focus || '-'}</strong>
                </div>
              </div>

              <div className="memory-grid">
                <section className="memory-card">
                  <h3>Recent Completed Tasks</h3>
                  {progressSnapshot.recent_completed_tasks?.length ? (
                    <ul>
                      {progressSnapshot.recent_completed_tasks.slice(0, 5).map((task) => (
                        <li key={task.id}>{task.title}</li>
                      ))}
                    </ul>
                  ) : (
                    <p>-</p>
                  )}
                </section>

                <section className="memory-card">
                  <h3>Recent Proof Reviews</h3>
                  {progressSnapshot.recent_proofs?.length ? (
                    <ul>
                      {progressSnapshot.recent_proofs.slice(0, 5).map((proof) => (
                        <li key={proof.id}>
                          {proof.title || 'Proof'}: {proof.review_status}
                          {proof.review_score ? ` (${proof.review_score}/100)` : ''}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p>-</p>
                  )}
                </section>

                <section className="memory-card">
                  <h3>Latest Blockers</h3>
                  {progressSnapshot.blockers?.length ? (
                    <ul>
                      {progressSnapshot.blockers.slice(0, 5).map((blocker) => (
                        <li key={blocker}>{blocker}</li>
                      ))}
                    </ul>
                  ) : (
                    <p>-</p>
                  )}
                </section>
              </div>
            </div>
          ) : null}
        </section>

        <section className="insight-panel memory-panel" aria-labelledby="tasks-title">
          <div className="panel-heading">
            <div>
              <h2 id="tasks-title">Mentor Tasks</h2>
              <p className="panel-subtitle">
                {openTaskCount
                  ? `${pluralize(openTaskCount, 'open task')}`
                  : 'No open tasks'}
              </p>
            </div>
            <button
              className="small-button"
              type="button"
              onClick={() => setShowTasksPanel((current) => !current)}
            >
              {showTasksPanel ? 'Hide' : 'Show'}
            </button>
          </div>

          {showTasksPanel ? (
            <div className="task-list">
              {mentorTasks.length ? (
                mentorTasks.map((task) => {
                  const latestProof = getLatestProofForTask(task, taskProofs);
                  const proofStatus = getProofStatus(task, taskProofs);
                  const canReviewProof =
                    latestProof &&
                    ['submitted', 'unclear', 'needs_improvement'].includes(
                      latestProof.review_status,
                    );

                  return (
                    <article className="task-card" key={task.id}>
                      <div className="item-heading">
                        <div>
                          <h3>{task.title}</h3>
                          <p>{task.description || '-'}</p>
                        </div>
                        <span className={`task-status task-status-${task.status}`}>
                          {task.status.replaceAll('_', ' ')}
                        </span>
                      </div>
                      <div className="task-meta">
                        <span>{task.priority || 'medium'}</span>
                        <span>{task.suggested_time || 'time not set'}</span>
                        <span>{task.source || 'session summary'}</span>
                        <span>{formatDateTime(task.created_at)}</span>
                        <span
                          className={`proof-status proof-status-${proofStatus.replaceAll(' ', '-')}`}
                        >
                          {proofStatus.replaceAll('_', ' ')}
                        </span>
                        {task.event_count ? (
                          <span>{pluralize(task.event_count, 'event')}</span>
                        ) : null}
                      </div>
                      {latestProof?.review?.summary ? (
                        <p className="proof-summary">{latestProof.review.summary}</p>
                      ) : null}
                      {latestProof?.review_status === 'accepted' ? (
                        <p className="success-text">
                          Accepted proof. Start Progress Reviewer and ask: What should I
                          do next?
                        </p>
                      ) : null}
                      <div className="status-action-row">
                        {taskStatusOptions.map((option) => (
                          <button
                            className="small-button"
                            type="button"
                            key={option.value}
                            onClick={() => updateTaskStatus(task.id, option.value)}
                            disabled={task.status === option.value}
                          >
                            {option.label}
                          </button>
                        ))}
                        <button
                          className="small-button"
                          type="button"
                          onClick={() => openProofForm(task)}
                        >
                          Submit Proof
                        </button>
                        {canReviewProof ? (
                          <button
                            className="small-button"
                            type="button"
                            onClick={() => reviewProof(latestProof.id)}
                            disabled={proofReviewLoading === latestProof.id}
                          >
                            {proofReviewLoading === latestProof.id
                              ? 'Reviewing...'
                              : 'Review Proof'}
                          </button>
                        ) : null}
                      </div>
                    </article>
                  );
                })
              ) : (
                <p className="empty-state">Saved next actions will appear here.</p>
              )}
            </div>
          ) : null}
        </section>

        <section className="insight-panel memory-panel" aria-labelledby="proof-title">
          <div className="panel-heading">
            <div>
              <h2 id="proof-title">Submit Proof / Proof Reviews</h2>
              <p className="panel-subtitle">
                {taskProofs.length
                  ? `${pluralize(taskProofs.length, 'proof')} saved`
                  : 'No proof submitted yet'}
              </p>
            </div>
            <button
              className="small-button"
              type="button"
              onClick={() => setShowProofPanel((current) => !current)}
            >
              {showProofPanel ? 'Hide' : 'Show'}
            </button>
          </div>

          {showProofPanel ? (
            <div className="proof-layout">
              <section className="proof-form-card">
                <h3>
                  {selectedTaskForProof
                    ? `Proof for ${selectedTaskForProof.title}`
                    : 'Choose a task from Mentor Tasks'}
                </h3>
                {selectedTaskLatestProof ? (
                  <p className="proof-summary">
                    Latest proof: {selectedTaskLatestProof.review_status.replaceAll('_', ' ')}
                    {selectedTaskLatestProof.review_score
                      ? ` (${selectedTaskLatestProof.review_score}/100)`
                      : ''}
                  </p>
                ) : null}
                <div className="form-grid">
                  <label className="field">
                    <span>Proof Type</span>
                    <select
                      name="proof_type"
                      value={proofForm.proof_type}
                      onChange={updateProofFormField}
                      disabled={!selectedTaskForProof}
                    >
                      {proofTypeOptions.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="field">
                    <span>Title</span>
                    <input
                      name="title"
                      value={proofForm.title}
                      onChange={updateProofFormField}
                      disabled={!selectedTaskForProof}
                    />
                  </label>

                  <label className="field field-wide">
                    <span>URL</span>
                    <input
                      name="url"
                      value={proofForm.url}
                      onChange={updateProofFormField}
                      disabled={!selectedTaskForProof}
                      placeholder="Optional link stored as text"
                    />
                  </label>

                  <label className="field field-wide">
                    <span>Description</span>
                    <textarea
                      name="description"
                      value={proofForm.description}
                      onChange={updateProofFormField}
                      disabled={!selectedTaskForProof}
                      rows="4"
                    />
                  </label>

                  <label className="field field-wide">
                    <span>Evidence Text</span>
                    <textarea
                      name="evidence_text"
                      value={proofForm.evidence_text}
                      onChange={updateProofFormField}
                      disabled={!selectedTaskForProof}
                      rows="6"
                    />
                  </label>
                </div>

                <div className="panel-actions">
                  <button
                    className="secondary-button compact-button"
                    type="button"
                    onClick={() => submitTaskProof({ review: false })}
                    disabled={!selectedTaskForProof || Boolean(proofReviewLoading)}
                  >
                    {proofReviewLoading === 'submit' ? 'Submitting...' : 'Submit Proof'}
                  </button>
                  <button
                    className="primary-button compact-button"
                    type="button"
                    onClick={() => submitTaskProof({ review: true })}
                    disabled={!selectedTaskForProof || Boolean(proofReviewLoading)}
                  >
                    {proofReviewLoading === 'submit-review'
                      ? 'Reviewing...'
                      : 'Submit and Review'}
                  </button>
                </div>

                <p className="privacy-note">
                  Proof is saved only in the local lab database. URLs are stored as
                  text and are not opened by the backend.
                </p>
              </section>

              <section className="proof-list">
                <h3>Recent Reviews</h3>
                {taskProofs.length ? (
                  taskProofs.slice(0, 8).map((proof) => (
                    <article className="proof-card" key={proof.id}>
                      <div className="item-heading">
                        <div>
                          <h3>{proof.title || 'Proof'}</h3>
                          <p>{proof.description || proof.url || '-'}</p>
                        </div>
                        <span
                          className={`proof-status proof-status-${proof.review_status}`}
                        >
                          {proof.review_status.replaceAll('_', ' ')}
                        </span>
                      </div>
                      <div className="task-meta">
                        <span>{proof.proof_type.replaceAll('_', ' ')}</span>
                        <span>{proof.review_score || 0}/100</span>
                        <span>{formatDateTime(proof.created_at)}</span>
                      </div>

                      {proof.review?.summary ? (
                        <div className="proof-review">
                          <p>{proof.review.summary}</p>
                          {proof.review.strengths?.length ? (
                            <section>
                              <h4>Strengths</h4>
                              <ul>
                                {proof.review.strengths.map((item) => (
                                  <li key={item}>{item}</li>
                                ))}
                              </ul>
                            </section>
                          ) : null}
                          {proof.review.missing_or_unclear?.length ? (
                            <section>
                              <h4>Missing or Unclear</h4>
                              <ul>
                                {proof.review.missing_or_unclear.map((item) => (
                                  <li key={item}>{item}</li>
                                ))}
                              </ul>
                            </section>
                          ) : null}
                          {proof.review.improvements?.length ? (
                            <section>
                              <h4>Improvements</h4>
                              <ul>
                                {proof.review.improvements.map((item) => (
                                  <li key={item}>{item}</li>
                                ))}
                              </ul>
                            </section>
                          ) : null}
                          <p>
                            <strong>Next step:</strong>{' '}
                            {proof.review.next_step || '-'}
                          </p>
                          <p>
                            <strong>Recommendation:</strong>{' '}
                            {proof.review.task_completion_recommendation || '-'}
                          </p>
                        </div>
                      ) : null}

                      {proof.review_status === 'submitted' ? (
                        <button
                          className="small-button"
                          type="button"
                          onClick={() => reviewProof(proof.id)}
                          disabled={proofReviewLoading === proof.id}
                        >
                          {proofReviewLoading === proof.id
                            ? 'Reviewing...'
                            : 'Review Proof'}
                        </button>
                      ) : null}
                      {proof.review?.summary ? (
                        <div className="status-action-row">
                          <button
                            className="small-button"
                            type="button"
                            onClick={() =>
                              submitFeedback({
                                feedback_target: 'proof_review',
                                rating: 1,
                                comment: 'Proof review was useful.',
                                metadata: { proof_id: proof.id },
                              })
                            }
                          >
                            Useful
                          </button>
                          <button
                            className="small-button"
                            type="button"
                            onClick={() =>
                              submitFeedback({
                                feedback_target: 'proof_review',
                                rating: -1,
                                issue_type: 'inaccurate',
                                comment: 'Proof review needs improvement.',
                                metadata: { proof_id: proof.id },
                              })
                            }
                          >
                            Not Useful
                          </button>
                        </div>
                      ) : null}
                    </article>
                  ))
                ) : (
                  <p className="empty-state">Proof reviews will appear here.</p>
                )}
              </section>
            </div>
          ) : null}
        </section>

        <section className="insight-panel memory-panel" aria-labelledby="checkin-title">
          <div className="panel-heading">
            <div>
              <h2 id="checkin-title">Progress Check-in</h2>
              <p className="panel-subtitle">
                {checkins.length
                  ? `${pluralize(checkins.length, 'check-in')} saved`
                  : 'No check-ins yet'}
              </p>
            </div>
            <button
              className="small-button"
              type="button"
              onClick={() => setShowCheckinPanel((current) => !current)}
            >
              {showCheckinPanel ? 'Hide' : 'Show'}
            </button>
          </div>

          {showCheckinPanel ? (
            <div className="checkin-layout">
              <section className="proof-form-card">
                <div className="form-grid">
                  <label className="field">
                    <span>Check-in Type</span>
                    <select
                      name="checkin_type"
                      value={checkinForm.checkin_type}
                      onChange={updateCheckinFormField}
                    >
                      {checkinTypeOptions.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="field">
                    <span>Confidence</span>
                    <select
                      name="confidence_level"
                      value={checkinForm.confidence_level}
                      onChange={updateCheckinFormField}
                    >
                      {confidenceOptions.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="field field-wide">
                    <span>Progress Summary</span>
                    <textarea
                      name="progress_summary"
                      value={checkinForm.progress_summary}
                      onChange={updateCheckinFormField}
                      rows="4"
                    />
                  </label>

                  <label className="field field-wide">
                    <span>Blockers</span>
                    <textarea
                      name="blockers"
                      value={checkinForm.blockers}
                      onChange={updateCheckinFormField}
                      rows="3"
                    />
                  </label>

                  <label className="field field-wide">
                    <span>Next Focus</span>
                    <input
                      name="next_focus"
                      value={checkinForm.next_focus}
                      onChange={updateCheckinFormField}
                    />
                  </label>
                </div>

                <div className="panel-actions">
                  <button
                    className="primary-button compact-button"
                    type="button"
                    onClick={saveProgressCheckin}
                  >
                    Save Check-in
                  </button>
                </div>
              </section>

              <section className="proof-list">
                <h3>Recent Check-ins</h3>
                {checkins.length ? (
                  checkins.slice(0, 6).map((checkin) => (
                    <article className="proof-card" key={checkin.id}>
                      <div className="item-heading">
                        <div>
                          <h3>{checkin.checkin_type.replaceAll('_', ' ')}</h3>
                          <p>{checkin.progress_summary || '-'}</p>
                        </div>
                        <span className="task-status">
                          {checkin.confidence_level}
                        </span>
                      </div>
                      <div className="task-meta">
                        <span>{formatDateTime(checkin.created_at)}</span>
                        <span>Next: {checkin.next_focus || '-'}</span>
                      </div>
                      {checkin.blockers?.length ? (
                        <ul className="compact-list">
                          {checkin.blockers.map((blocker) => (
                            <li key={blocker}>{blocker}</li>
                          ))}
                        </ul>
                      ) : null}
                    </article>
                  ))
                ) : (
                  <p className="empty-state">Progress check-ins will appear here.</p>
                )}
              </section>
            </div>
          ) : null}
        </section>

        <section className="insight-panel memory-panel" aria-labelledby="knowledge-title">
          <div className="panel-heading">
            <div>
              <h2 id="knowledge-title">Mentor Knowledge Base</h2>
              <p className="panel-subtitle">
                {knowledgeSources.length
                  ? `${pluralize(knowledgeSources.length, 'source')} indexed`
                  : 'No mentor knowledge indexed yet'}
              </p>
            </div>
            <button
              className="small-button"
              type="button"
              onClick={() => setShowKnowledgePanel((current) => !current)}
            >
              {showKnowledgePanel ? 'Hide' : 'Show'}
            </button>
          </div>

          {showKnowledgePanel ? (
            <div className="knowledge-layout">
              <section className="proof-form-card">
                <div className="panel-actions">
                  <button
                    className="primary-button compact-button"
                    type="button"
                    onClick={reindexKnowledge}
                    disabled={Boolean(knowledgeLoading)}
                  >
                    {knowledgeLoading === 'reindex'
                      ? 'Indexing...'
                      : 'Reindex Knowledge'}
                  </button>
                </div>

                <div className="knowledge-search-row">
                  <label className="field">
                    <span>Search Knowledge</span>
                    <input
                      value={knowledgeQuery}
                      onChange={(event) => setKnowledgeQuery(event.target.value)}
                      placeholder="Example: python api project"
                    />
                  </label>
                  <button
                    className="secondary-button compact-button"
                    type="button"
                    onClick={searchKnowledge}
                    disabled={knowledgeLoading === 'search'}
                  >
                    {knowledgeLoading === 'search' ? 'Searching...' : 'Search'}
                  </button>
                </div>

                <p className="privacy-note">
                  These are local developer-provided markdown files. The backend
                  does not browse the web or fetch external URLs.
                </p>
              </section>

              <section className="proof-list">
                <h3>Sources</h3>
                {knowledgeSources.length ? (
                  <div className="source-grid">
                    {knowledgeSources.map((source) => (
                      <article className="source-card" key={source.id}>
                        <h3>{source.title}</h3>
                        <div className="task-meta">
                          <span>{source.category || 'general'}</span>
                          <span>{pluralize(source.chunk_count || 0, 'chunk')}</span>
                        </div>
                      </article>
                    ))}
                  </div>
                ) : (
                  <p className="empty-state">
                    No mentor knowledge indexed yet. Click Reindex Knowledge.
                  </p>
                )}
              </section>

              <section className="proof-list field-wide">
                <h3>Search Results</h3>
                {knowledgeResults.length ? (
                  knowledgeResults.map((result) => (
                    <article className="proof-card" key={result.chunk_id}>
                      <div className="item-heading">
                        <div>
                          <h3>{result.source_title}</h3>
                          <p>{result.text}</p>
                        </div>
                        <span className="task-status">{result.category}</span>
                      </div>
                    </article>
                  ))
                ) : (
                  <p className="empty-state">Search results will appear here.</p>
                )}
              </section>
            </div>
          ) : null}
        </section>

        <section className="insight-panel memory-panel" aria-labelledby="plan-title">
          <div className="panel-heading">
            <div>
              <h2 id="plan-title">Learning Plan</h2>
              <p className="panel-subtitle">
                {learningPlans.length
                  ? `${pluralize(learningPlans.length, 'saved plan')}`
                  : 'No learning plan yet'}
              </p>
            </div>
            <button
              className="small-button"
              type="button"
              onClick={() => setShowLearningPlanPanel((current) => !current)}
            >
              {showLearningPlanPanel ? 'Hide' : 'Show'}
            </button>
          </div>

          {showLearningPlanPanel ? (
            <div className="learning-plan-layout">
              <section className="proof-form-card">
                <div className="form-grid">
                  <label className="field field-wide">
                    <span>Goal</span>
                    <textarea
                      name="goal"
                      value={learningPlanForm.goal}
                      onChange={updateLearningPlanFormField}
                      rows="4"
                    />
                  </label>

                  <label className="field">
                    <span>Current Level</span>
                    <select
                      name="current_level"
                      value={learningPlanForm.current_level}
                      onChange={updateLearningPlanFormField}
                    >
                      {currentLevelOptions.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="field">
                    <span>Interest Area</span>
                    <select
                      name="interest_area"
                      value={learningPlanForm.interest_area}
                      onChange={updateLearningPlanFormField}
                    >
                      {interestAreaOptions.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="field">
                    <span>Weekly Hours</span>
                    <input
                      name="weekly_hours"
                      type="number"
                      min="1"
                      max="40"
                      value={learningPlanForm.weekly_hours}
                      onChange={updateLearningPlanFormField}
                    />
                  </label>

                  <label className="field">
                    <span>Weeks</span>
                    <input
                      name="weeks"
                      type="number"
                      min="1"
                      max="12"
                      value={learningPlanForm.weeks}
                      onChange={updateLearningPlanFormField}
                    />
                  </label>

                  <label className="field">
                    <span>Preferred Language</span>
                    <select
                      name="preferred_language"
                      value={learningPlanForm.preferred_language}
                      onChange={updateLearningPlanFormField}
                    >
                      {preferredLanguageOptions.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="field">
                    <span>Mentor Style</span>
                    <select
                      name="mentor_style"
                      value={learningPlanForm.mentor_style}
                      onChange={updateLearningPlanFormField}
                    >
                      {mentorStyleOptions.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>

                <div className="panel-actions">
                  <button
                    className="primary-button compact-button"
                    type="button"
                    onClick={generateLearningPlan}
                    disabled={learningPlanLoading}
                  >
                    {learningPlanLoading
                      ? 'Generating...'
                      : 'Generate Learning Plan'}
                  </button>
                </div>
              </section>

              <section className="proof-list">
                <h3>Saved Plans</h3>
                {learningPlans.length ? (
                  learningPlans.map((plan) => (
                    <article className="source-card" key={plan.id}>
                      <div className="item-heading">
                        <div>
                          <h3>{plan.title}</h3>
                          <p>{plan.goal || '-'}</p>
                        </div>
                        <span className="task-status">{plan.status}</span>
                      </div>
                      <div className="task-meta">
                        <span>{pluralize(plan.weeks || 0, 'week')}</span>
                        <span>
                          {plan.completed_item_count || 0}/{plan.item_count || 0}{' '}
                          complete
                        </span>
                        <span>{formatDateTime(plan.created_at)}</span>
                      </div>
                      <button
                        className="small-button"
                        type="button"
                        onClick={() => viewLearningPlan(plan.id)}
                      >
                        View Plan
                      </button>
                    </article>
                  ))
                ) : (
                  <p className="empty-state">Generated learning plans will appear here.</p>
                )}
              </section>

              <section className="proof-list field-wide">
                <h3>
                  {activeLearningPlan?.learning_plan?.title || 'Active Plan Details'}
                </h3>
                {activeLearningPlan?.learning_plan ? (
                  <div className="summary-content">
                    <section>
                      <h3>Goal</h3>
                      <p>{activeLearningPlan.learning_plan.goal || '-'}</p>
                    </section>

                    {activeLearningPlan.learning_plan.plan?.assumptions?.length ? (
                      <section>
                        <h3>Assumptions</h3>
                        <ul>
                          {activeLearningPlan.learning_plan.plan.assumptions.map((item) => (
                            <li key={item}>{item}</li>
                          ))}
                        </ul>
                      </section>
                    ) : null}

                    {activeLearningPlan.learning_plan.plan?.weeks?.length ? (
                      <section>
                        <h3>Weekly Plan</h3>
                        <div className="next-action-list">
                          {activeLearningPlan.learning_plan.plan.weeks.map((week) => (
                            <article className="next-action" key={week.week_number}>
                              <strong>
                                Week {week.week_number}: {week.focus}
                              </strong>
                              {week.outcomes?.length ? (
                                <ul>
                                  {week.outcomes.map((outcome) => (
                                    <li key={outcome}>{outcome}</li>
                                  ))}
                                </ul>
                              ) : null}
                            </article>
                          ))}
                        </div>
                      </section>
                    ) : null}

                    {activeLearningPlan.items?.length ? (
                      <section>
                        <h3>Plan Items</h3>
                        <div className="task-list">
                          {activeLearningPlan.items.map((item) => (
                            <article className="task-card" key={item.id}>
                              <div className="item-heading">
                                <div>
                                  <h3>
                                    Week {item.week_number}: {item.title}
                                  </h3>
                                  <p>{item.description || '-'}</p>
                                </div>
                                <span className={`task-status task-status-${item.status}`}>
                                  {item.status.replaceAll('_', ' ')}
                                </span>
                              </div>
                              <div className="task-meta">
                                <span>{item.task_type}</span>
                                <span>{item.estimated_hours} hours</span>
                                {item.proof_required ? (
                                  <span>Proof Required</span>
                                ) : null}
                              </div>
                              {item.proof_required ? (
                                <p className="proof-summary">
                                  Proof: {item.proof_required}
                                </p>
                              ) : null}
                              <div className="status-action-row">
                                {taskStatusOptions.map((option) => (
                                  <button
                                    className="small-button"
                                    type="button"
                                    key={option.value}
                                    onClick={() =>
                                      updateLearningPlanItemStatus(
                                        item.id,
                                        option.value,
                                      )
                                    }
                                    disabled={item.status === option.value}
                                  >
                                    {option.label}
                                  </button>
                                ))}
                              </div>
                            </article>
                          ))}
                        </div>
                      </section>
                    ) : (
                      <p className="empty-state">Choose a saved plan to view items.</p>
                    )}

                    <div className="panel-actions">
                      <button
                        className="small-button"
                        type="button"
                        onClick={() =>
                          submitFeedback({
                            feedback_target: 'learning_plan',
                            rating: 1,
                            comment: 'Learning plan was useful.',
                            metadata: {
                              learning_plan_id:
                                activeLearningPlan.learning_plan?.id,
                            },
                          })
                        }
                      >
                        Useful
                      </button>
                      <button
                        className="small-button"
                        type="button"
                        onClick={() =>
                          submitFeedback({
                            feedback_target: 'learning_plan',
                            rating: -1,
                            issue_type: 'not_actionable',
                            comment: 'Learning plan needs improvement.',
                            metadata: {
                              learning_plan_id:
                                activeLearningPlan.learning_plan?.id,
                            },
                          })
                        }
                      >
                        Not Useful
                      </button>
                    </div>
                  </div>
                ) : (
                  <p className="empty-state">Generate or view a learning plan.</p>
                )}
              </section>
            </div>
          ) : null}
        </section>

        <section className="insight-panel memory-panel" aria-labelledby="sessions-title">
          <div className="panel-heading">
            <div>
              <h2 id="sessions-title">Saved Mentor Sessions</h2>
              <p className="panel-subtitle">
                {savedSessions.length
                  ? `${pluralize(savedSessions.length, 'session')}`
                  : 'No saved sessions'}
              </p>
            </div>
            <button
              className="small-button"
              type="button"
              onClick={() => setShowSessionsPanel((current) => !current)}
            >
              {showSessionsPanel ? 'Hide' : 'Show'}
            </button>
          </div>

          {showSessionsPanel ? (
            <div className="saved-session-layout">
              <div className="session-list">
                {savedSessions.length ? (
                  savedSessions.map((session) => (
                    <article className="session-card" key={session.id}>
                      <div className="item-heading">
                        <div>
                          <h3>{getOptionLabel(mentorModeOptions, session.mentor_mode)}</h3>
                          <p>{session.summary_text || 'Summary not available yet.'}</p>
                        </div>
                        <span className="task-status">{session.confidence || 'medium'}</span>
                      </div>
                      <div className="task-meta">
                        <span>{formatDateTime(session.started_at || session.created_at)}</span>
                        <span>
                          {session.main_confusion_or_need || 'no confusion captured'}
                        </span>
                        <span>
                          Next: {getOptionLabel(
                            mentorModeOptions,
                            session.recommended_next_session_mode,
                          )}
                        </span>
                        <span>{pluralize(session.task_count || 0, 'task')}</span>
                      </div>
                      <div className="panel-actions">
                        <button
                          className="secondary-button compact-button"
                          type="button"
                          onClick={() => viewSessionDetails(session.id)}
                        >
                          View Details
                        </button>
                        <button
                          className="secondary-button compact-button"
                          type="button"
                          onClick={() => deleteSavedSession(session.id)}
                        >
                          Delete
                        </button>
                      </div>
                    </article>
                  ))
                ) : (
                  <p className="empty-state">Completed summaries will appear here.</p>
                )}
              </div>

              <div className="session-detail">
                {sessionDetailsLoading ? (
                  <p className="summary-loading">Loading session details...</p>
                ) : null}

                {selectedSession ? (
                  <div className="summary-content">
                    <section>
                      <h3>Summary</h3>
                      <p>
                        {selectedSession.summary?.summary ||
                          selectedSession.summary_text ||
                          '-'}
                      </p>
                    </section>

                    <section>
                      <h3>Key Points</h3>
                      {selectedSession.summary?.key_points?.length ? (
                        <ul>
                          {selectedSession.summary.key_points.map((item) => (
                            <li key={item}>{item}</li>
                          ))}
                        </ul>
                      ) : (
                        <p>-</p>
                      )}
                    </section>

                    <section>
                      <h3>Guidance</h3>
                      {selectedSession.summary?.mentor_guidance?.length ? (
                        <ul>
                          {selectedSession.summary.mentor_guidance.map((item) => (
                            <li key={item}>{item}</li>
                          ))}
                        </ul>
                      ) : (
                        <p>-</p>
                      )}
                    </section>

                    <section>
                      <h3>Next Actions</h3>
                      {selectedSession.summary?.next_actions?.length ? (
                        <div className="next-action-list">
                          {selectedSession.summary.next_actions.map((action, index) => (
                            <article
                              className="next-action"
                              key={`${action.title}-${index}`}
                            >
                              <strong>{action.title}</strong>
                              <p>{action.description}</p>
                              <span>
                                {action.priority || 'medium'}
                                {action.suggested_time
                                  ? ` | ${action.suggested_time}`
                                  : ''}
                              </span>
                            </article>
                          ))}
                        </div>
                      ) : (
                        <p>-</p>
                      )}
                    </section>

                    <section>
                      <h3>Transcript</h3>
                      {selectedSession.transcript?.length ? (
                        <div className="transcript-box compact-transcript">
                          {selectedSession.transcript.map((item) => (
                            <article
                              className={`transcript-row transcript-${item.role}`}
                              key={item.id}
                            >
                              <div className="transcript-meta">
                                <span>{item.role === 'user' ? 'You' : 'Mentor'}</span>
                                <time>{formatTime(item.timestamp)}</time>
                              </div>
                              <p>{item.text}</p>
                            </article>
                          ))}
                        </div>
                      ) : (
                        <p>-</p>
                      )}
                    </section>

                    <section>
                      <h3>Task Proofs</h3>
                      {selectedSession.task_proofs?.length ? (
                        <div className="next-action-list">
                          {selectedSession.task_proofs.map((proof) => (
                            <article className="next-action" key={proof.id}>
                              <strong>{proof.title || 'Proof'}</strong>
                              <p>{proof.review?.summary || proof.description || '-'}</p>
                              <span>
                                {proof.review_status} / {proof.review_score || 0}/100
                              </span>
                            </article>
                          ))}
                        </div>
                      ) : (
                        <p>-</p>
                      )}
                    </section>

                    <section>
                      <h3>Task Events</h3>
                      {selectedSession.task_events?.length ? (
                        <ul>
                          {selectedSession.task_events.slice(0, 10).map((event) => (
                            <li key={event.id}>
                              {event.event_type.replaceAll('_', ' ')}{' '}
                              {event.note ? `- ${event.note}` : ''}
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p>-</p>
                      )}
                    </section>
                  </div>
                ) : (
                  <p className="empty-state">Choose a saved session to inspect it.</p>
                )}
              </div>
            </div>
          ) : null}
        </section>

        <section className="insight-panel memory-panel" aria-labelledby="feedback-title">
          <div className="panel-heading">
            <div>
              <h2 id="feedback-title">Mentor Feedback</h2>
              <p className="panel-subtitle">
                {feedbackItems.length
                  ? `${pluralize(feedbackItems.length, 'feedback item')}`
                  : 'No feedback saved yet'}
              </p>
            </div>
            <button
              className="small-button"
              type="button"
              onClick={() => setShowFeedbackPanel((current) => !current)}
            >
              {showFeedbackPanel ? 'Hide' : 'Show'}
            </button>
          </div>

          {showFeedbackPanel ? (
            <div className="proof-layout">
              <section className="proof-form-card">
                <div className="form-grid">
                  <label className="field">
                    <span>Target</span>
                    <select
                      name="feedback_target"
                      value={feedbackForm.feedback_target}
                      onChange={updateFeedbackFormField}
                    >
                      {feedbackTargetOptions.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="field">
                    <span>Rating</span>
                    <select
                      name="rating"
                      value={feedbackForm.rating}
                      onChange={updateFeedbackFormField}
                    >
                      <option value="1">Useful</option>
                      <option value="0">Neutral</option>
                      <option value="-1">Not useful</option>
                    </select>
                  </label>

                  <label className="field">
                    <span>Issue Type</span>
                    <select
                      name="issue_type"
                      value={feedbackForm.issue_type}
                      onChange={updateFeedbackFormField}
                    >
                      {feedbackIssueOptions.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="field field-wide">
                    <span>Comment</span>
                    <textarea
                      name="comment"
                      value={feedbackForm.comment}
                      onChange={updateFeedbackFormField}
                      rows="4"
                    />
                  </label>
                </div>
                <div className="panel-actions">
                  <button
                    className="primary-button compact-button"
                    type="button"
                    onClick={() => submitFeedback()}
                  >
                    Submit Feedback
                  </button>
                </div>
              </section>

              <section className="proof-list">
                <h3>Recent Feedback</h3>
                {feedbackItems.length ? (
                  feedbackItems.slice(0, 8).map((feedback) => (
                    <article className="proof-card" key={feedback.id}>
                      <div className="item-heading">
                        <div>
                          <h3>{feedback.feedback_target.replaceAll('_', ' ')}</h3>
                          <p>{feedback.comment || '-'}</p>
                        </div>
                        <span className="task-status">
                          {feedback.rating > 0
                            ? 'useful'
                            : feedback.rating < 0
                              ? 'not useful'
                              : 'neutral'}
                        </span>
                      </div>
                      <div className="task-meta">
                        <span>{feedback.issue_type || 'no issue'}</span>
                        <span>{formatDateTime(feedback.created_at)}</span>
                      </div>
                    </article>
                  ))
                ) : (
                  <p className="empty-state">Feedback appears here after it is saved.</p>
                )}
              </section>
            </div>
          ) : null}
        </section>

        <section className="insight-panel memory-panel" aria-labelledby="quality-title">
          <div className="panel-heading">
            <div>
              <h2 id="quality-title">Mentor Quality Dashboard</h2>
              <p className="panel-subtitle">
                Developer quality tools for standalone lab
              </p>
            </div>
            <button
              className="small-button"
              type="button"
              onClick={() => setShowQualityPanel((current) => !current)}
            >
              {showQualityPanel ? 'Hide' : 'Show'}
            </button>
          </div>

          {showQualityPanel ? (
            <div className="progress-content">
              <div className="metric-grid">
                <div className="metric-card">
                  <span>Latest Score</span>
                  <strong>{qualityDashboard.average_score || 0}</strong>
                </div>
                <div className="metric-card">
                  <span>Pass Rate</span>
                  <strong>{qualityDashboard.pass_rate || 0}%</strong>
                </div>
                <div className="metric-card">
                  <span>Latest Run</span>
                  <strong>
                    {qualityDashboard.latest_eval_run?.status || 'none'}
                  </strong>
                </div>
              </div>

              <div className="panel-actions">
                <button
                  className="secondary-button compact-button"
                  type="button"
                  onClick={refreshQualityDashboard}
                  disabled={evalLoading === 'dashboard'}
                >
                  Refresh Dashboard
                </button>
                <button
                  className="secondary-button compact-button"
                  type="button"
                  onClick={exportQualityReport}
                  disabled={evalLoading === 'report'}
                >
                  Export Quality Report
                </button>
              </div>

              <div className="memory-grid">
                <section className="memory-card">
                  <h3>Recent Failures</h3>
                  {qualityDashboard.recent_failures?.length ? (
                    <ul>
                      {qualityDashboard.recent_failures.slice(0, 5).map((failure) => (
                        <li key={failure.id}>
                          {failure.case_key}: {failure.total_score}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p>-</p>
                  )}
                </section>

                <section className="memory-card">
                  <h3>Common Feedback Issues</h3>
                  {qualityDashboard.top_issue_types?.length ? (
                    <ul>
                      {qualityDashboard.top_issue_types.map((issue) => (
                        <li key={issue.issue_type}>
                          {issue.issue_type}: {issue.count}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p>-</p>
                  )}
                </section>

                <section className="memory-card">
                  <h3>Recommendations</h3>
                  {qualityDashboard.recommendations?.length ? (
                    <ul>
                      {qualityDashboard.recommendations.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  ) : (
                    <p>-</p>
                  )}
                </section>
              </div>
            </div>
          ) : null}
        </section>

        <section className="insight-panel memory-panel" aria-labelledby="eval-title">
          <div className="panel-heading">
            <div>
              <h2 id="eval-title">Mentor Evaluation Suite</h2>
              <p className="panel-subtitle">
                {evalCases.length
                  ? `${pluralize(evalCases.length, 'case')}`
                  : 'No eval cases indexed'}
              </p>
            </div>
            <button
              className="small-button"
              type="button"
              onClick={() => setShowEvalPanel((current) => !current)}
            >
              {showEvalPanel ? 'Hide' : 'Show'}
            </button>
          </div>

          {showEvalPanel ? (
            <div className="proof-layout">
              <section className="proof-list">
                <div className="panel-actions">
                  <button
                    className="primary-button compact-button"
                    type="button"
                    onClick={reindexEvalCases}
                    disabled={Boolean(evalLoading)}
                  >
                    {evalLoading === 'reindex' ? 'Indexing...' : 'Reindex Cases'}
                  </button>
                  <button
                    className="secondary-button compact-button"
                    type="button"
                    onClick={() => runEvalSuite()}
                    disabled={Boolean(evalLoading) || !evalCases.length}
                  >
                    {evalLoading === 'run-all' ? 'Running...' : 'Run All Evals'}
                  </button>
                </div>

                <h3>Eval Cases</h3>
                {evalCases.length ? (
                  evalCases.map((testCase) => (
                    <article className="source-card" key={testCase.id}>
                      <div className="item-heading">
                        <div>
                          <h3>{testCase.title}</h3>
                          <p>{testCase.user_input}</p>
                        </div>
                        <span className="task-status">{testCase.mentor_mode}</span>
                      </div>
                      <div className="panel-actions">
                        <button
                          className="small-button"
                          type="button"
                          onClick={() => runEvalSuite([testCase.case_key])}
                          disabled={Boolean(evalLoading)}
                        >
                          Run Selected Case
                        </button>
                      </div>
                    </article>
                  ))
                ) : (
                  <p className="empty-state">Click Reindex Cases.</p>
                )}
              </section>

              <section className="proof-list">
                <h3>Eval Runs</h3>
                {evalRuns.length ? (
                  evalRuns.map((run) => (
                    <article className="source-card" key={run.id}>
                      <div className="item-heading">
                        <div>
                          <h3>{run.run_name || `Run ${run.id}`}</h3>
                          <p>
                            {run.passed_cases}/{run.total_cases} passed, average{' '}
                            {run.average_score}
                          </p>
                        </div>
                        <span className="task-status">{run.status}</span>
                      </div>
                      <button
                        className="small-button"
                        type="button"
                        onClick={() => viewEvalRun(run.id)}
                      >
                        View Run
                      </button>
                    </article>
                  ))
                ) : (
                  <p className="empty-state">Eval runs will appear here.</p>
                )}
              </section>

              <section className="proof-list field-wide">
                <h3>Selected Eval Run</h3>
                {selectedEvalRun?.run ? (
                  <div className="summary-content">
                    <section>
                      <h3>Run Summary</h3>
                      <p>
                        {selectedEvalRun.run.passed_cases}/
                        {selectedEvalRun.run.total_cases} passed. Average score:{' '}
                        {selectedEvalRun.run.average_score}.
                      </p>
                    </section>
                    {selectedEvalRun.results?.length ? (
                      <section>
                        <h3>Results</h3>
                        <div className="task-list">
                          {selectedEvalRun.results.map((result) => (
                            <article className="task-card" key={result.id}>
                              <div className="item-heading">
                                <div>
                                  <h3>{result.case_key}</h3>
                                  <p>{result.mentor_response}</p>
                                </div>
                                <span className="task-status">
                                  {result.passed ? 'passed' : 'failed'}
                                </span>
                              </div>
                              <div className="task-meta">
                                <span>{result.total_score}/100</span>
                                <span>{result.mentor_mode}</span>
                              </div>
                              {result.failure_reasons?.length ? (
                                <ul className="compact-list">
                                  {result.failure_reasons.map((reason) => (
                                    <li key={reason}>{reason}</li>
                                  ))}
                                </ul>
                              ) : null}
                              {result.evaluation?.suggested_prompt_improvements?.length ? (
                                <ul className="compact-list">
                                  {result.evaluation.suggested_prompt_improvements.map(
                                    (item) => (
                                      <li key={item}>{item}</li>
                                    ),
                                  )}
                                </ul>
                              ) : null}
                            </article>
                          ))}
                        </div>
                      </section>
                    ) : null}
                  </div>
                ) : (
                  <p className="empty-state">Choose an eval run to inspect it.</p>
                )}
              </section>
            </div>
          ) : null}
        </section>

        <section className="insight-panel memory-panel" aria-labelledby="guardrail-title">
          <div className="panel-heading">
            <div>
              <h2 id="guardrail-title">Check Mentor Output</h2>
              <p className="panel-subtitle">Developer guardrail checker</p>
            </div>
            <button
              className="small-button"
              type="button"
              onClick={() => setShowGuardrailPanel((current) => !current)}
            >
              {showGuardrailPanel ? 'Hide' : 'Show'}
            </button>
          </div>

          {showGuardrailPanel ? (
            <div className="proof-form-card">
              <label className="field">
                <span>Mentor Output</span>
                <textarea
                  value={guardrailCheckText}
                  onChange={(event) => setGuardrailCheckText(event.target.value)}
                  rows="5"
                />
              </label>
              <div className="panel-actions">
                <button
                  className="secondary-button compact-button"
                  type="button"
                  onClick={runGuardrailCheck}
                  disabled={evalLoading === 'guardrail'}
                >
                  {evalLoading === 'guardrail' ? 'Checking...' : 'Run Guardrail Check'}
                </button>
              </div>
              {guardrailCheckResult ? (
                <div className="proof-review">
                  <p>
                    <strong>Status:</strong>{' '}
                    {guardrailCheckResult.passed ? 'passed' : 'needs review'} /{' '}
                    {guardrailCheckResult.severity}
                  </p>
                  {guardrailCheckResult.warnings?.length ? (
                    <ul>
                      {guardrailCheckResult.warnings.map((warning) => (
                        <li key={warning}>{warning}</li>
                      ))}
                    </ul>
                  ) : null}
                  {guardrailCheckResult.recommendations?.length ? (
                    <ul>
                      {guardrailCheckResult.recommendations.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  ) : null}
                </div>
              ) : null}
            </div>
          ) : null}
        </section>

        <section className="insight-panel memory-panel" aria-labelledby="memory-title">
          <div className="panel-heading">
            <div>
              <h2 id="memory-title">Mentor Memory</h2>
              <p className="panel-subtitle">
                Profile, summaries, open tasks, and notes used for the next session
              </p>
            </div>
            <button
              className="small-button"
              type="button"
              onClick={() => setShowMemoryPanel((current) => !current)}
            >
              {showMemoryPanel ? 'Hide' : 'Show'}
            </button>
          </div>

          {showMemoryPanel ? (
            <div className="memory-content">
              <dl className="context-grid">
                <div>
                  <dt>Current level</dt>
                  <dd>
                    {(memoryContext?.profile || mentorProfile)?.current_level || '-'}
                  </dd>
                </div>
                <div>
                  <dt>Interest area</dt>
                  <dd>
                    {(memoryContext?.profile || mentorProfile)?.interest_area || '-'}
                  </dd>
                </div>
                <div>
                  <dt>Goal</dt>
                  <dd>{(memoryContext?.profile || mentorProfile)?.goal || '-'}</dd>
                </div>
                <div>
                  <dt>Style</dt>
                  <dd>
                    {(memoryContext?.profile || mentorProfile)?.mentor_style || '-'}
                  </dd>
                </div>
              </dl>

              <div className="memory-grid">
                <section className="memory-card">
                  <h3>Recent Session Summaries</h3>
                  {memoryContext?.recent_sessions?.length ? (
                    <ul>
                      {memoryContext.recent_sessions.slice(0, 5).map((session) => (
                        <li key={session.id}>
                          {session.summary_text || session.main_confusion_or_need || '-'}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p>-</p>
                  )}
                </section>

                <section className="memory-card">
                  <h3>Open Tasks</h3>
                  {memoryContext?.open_tasks?.length ? (
                    <ul>
                      {memoryContext.open_tasks.map((task) => (
                        <li key={task.id}>
                          {task.title} ({task.status})
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p>-</p>
                  )}
                </section>

                <section className="memory-card">
                  <h3>Progress</h3>
                  {memoryContext?.progress_snapshot ? (
                    <ul>
                      <li>
                        Open tasks: {memoryContext.progress_snapshot.open_task_count || 0}
                      </li>
                      <li>
                        Completed tasks:{' '}
                        {memoryContext.progress_snapshot.completed_task_count || 0}
                      </li>
                      <li>
                        Next focus: {memoryContext.progress_snapshot.next_focus || '-'}
                      </li>
                    </ul>
                  ) : (
                    <p>-</p>
                  )}
                </section>

                <section className="memory-card">
                  <h3>Active Learning Plan</h3>
                  {memoryContext?.active_learning_plan ? (
                    <ul>
                      <li>{memoryContext.active_learning_plan.title}</li>
                      <li>
                        Current week: {memoryContext.active_learning_plan.current_week}
                      </li>
                      <li>
                        Open items:{' '}
                        {memoryContext.active_learning_plan.open_items?.length || 0}
                      </li>
                    </ul>
                  ) : (
                    <p>-</p>
                  )}
                </section>

                <section className="memory-card">
                  <h3>Memory Notes</h3>
                  {memoryContext?.memory_notes?.length ? (
                    <ul>
                      {memoryContext.memory_notes.slice(0, 8).map((note) => (
                        <li key={note.id}>
                          {note.note_type}: {note.content}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p>-</p>
                  )}
                </section>
              </div>

              <section className="memory-preview">
                <h3>Prompt Memory Preview</h3>
                <pre>{memoryContext?.memory_context_text || 'No memory yet.'}</pre>
              </section>

              <p className="privacy-note">
                This memory is used only in this local lab to personalize your next
                mentor session. Your mentor memory is stored locally in the lab
                backend database file. It is not sent anywhere except to the backend
                and OpenAI session prompt when you start a voice session.
              </p>
            </div>
          ) : null}
        </section>
          </>
        ) : null}
      </section>
      </main>
    </div>
  );
}
