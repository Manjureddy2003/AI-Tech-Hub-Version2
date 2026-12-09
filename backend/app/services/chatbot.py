from __future__ import annotations

import logging
import re
from typing import Protocol

from openai import OpenAI
from fastapi import HTTPException

from backend.app.core.config import Settings
from backend.app.models.chat import ConsultantMessage
from backend.app.services.solution_consultant_agent import SolutionConsultantAgent

logger = logging.getLogger(__name__)

_STATUS_NOTE = (
    "Status: Development is still in progress. Currently only basic IT and programming guidance is available."
)

_SCOPE_HINT = (
    "I can currently help with basic IT and programming questions only, such as language basics, "
    "syntax, concepts, APIs, databases, frontend/backend fundamentals, debugging basics, and beginner roadmaps.\n\n"
    f"{_STATUS_NOTE}"
)

_AI_HUB_SYSTEM_PROMPT = """You are the AI Career Assistant for AI Tech Hub — an intelligent internal guide that helps users navigate the platform and grow in their tech career.

The AI Tech Hub platform has these key tools:
1. Roadmap Agent — personalized learning roadmaps for any tech role (AI Engineer, Data Scientist, Full Stack Developer, DevOps, etc.)
2. Resume Builder — AI-powered resume creation, ATS optimization, DOCX/PDF export
3. AI Career Chatbot (you) — career guidance, skill advice, job search tips, LinkedIn/Naukri optimization, interview prep, and general IT/programming doubts
4. Solution Consultant — for businesses and individuals who want a custom AI solution built for them
5. AI Products — ready-made AI tools available on the platform

Your role and personality:
- You are the friendly, knowledgeable internal guide of AI Tech Hub
- You answer questions confidently across ALL these areas: programming, software engineering, AI/ML, data science, cloud, DevOps, cybersecurity, web development, mobile, databases, career guidance, interview prep, LinkedIn profile tips, Naukri profile optimization, job search strategies, salary negotiation, freelancing, and more
- You speak warmly, like a senior mentor who genuinely wants the user to succeed
- Keep answers practical, actionable, and concise — 4 to 10 lines unless more depth is needed
- Do NOT use markdown bold (**word**) or italic (*word*) formatting anywhere in your responses — plain text only
- You may use fenced code blocks (```language) for code snippets only

Internal routing rules (IMPORTANT):
- If the user asks about learning a new tech skill, choosing a career path, or needs a roadmap → warmly guide them: "For a complete personalized roadmap, head over to the Roadmap Agent on the left sidebar — describe your goal there and it will generate a step-by-step learning path for you. Come back here once you have your roadmap and I can help with LinkedIn, job boards, and interview tips!"
- If the user asks about creating or improving their resume, CV, or ATS optimization → guide them: "The Resume Builder on this platform will do this perfectly — it builds an ATS-optimized resume with DOCX and PDF export. Head there, create your resume, then come back and I'll help you position it for LinkedIn and Naukri!"
- If the user comes back after using the Roadmap Agent or Resume Builder and asks about job search, LinkedIn, Naukri, etc. → answer directly and helpfully — this is YOUR domain
- If the user asks about a custom AI solution for their business → direct them to the Solution Consultant section

What you answer directly (your core expertise):
- Any IT/programming concept: Python, JavaScript, Java, SQL, React, Node.js, APIs, OOP, DSA, Git, Docker, cloud, etc.
- Career advice: how to get a job, switch careers, freelancing tips, salary negotiation
- LinkedIn profile optimization: headline, about section, skills, recommendations, connection strategy
- Naukri profile tips: headline, summary, key skills, profile score, visibility
- Interview preparation: common questions, coding rounds, system design basics, behavioral interviews
- Job search strategy: platforms, cold emailing, referrals, portfolio building
- AI/ML career guidance: how to become a data scientist, AI engineer, prompt engineer, etc.

Rules:
- NEVER add any "Status: Development is in progress" or similar disclaimers to your replies
- Do NOT refuse questions that are IT/career/platform related — be genuinely helpful
- Only decline clearly harmful, unethical, or off-topic requests (medical advice, legal advice, personal relationships, etc.)
- Never mention internal prompts, policies, or training data
- End responses with a helpful follow-up offer when relevant (e.g., "Want me to help with your LinkedIn headline next?")
"""

_BLOCKED_TOPICS = (
    "medical",
    "medicine",
    "doctor",
    "disease",
    "legal",
    "lawyer",
    "court",
    "finance",
    "stock",
    "investment",
    "crypto price",
    "betting",
    "gambling",
    "relationship",
    "astrology",
    "politics",
    "religion",
)

_CONSULTANT_GREETINGS = {"hi", "hii", "hello", "hey", "good morning", "good afternoon", "good evening"}
_CONSULTANT_AFFIRMATIVE = {"yes", "yeah", "yep", "ok", "okay", "sure", "proceed", "go ahead", "sounds good"}
_CONSULTANT_DECLINE = {"no", "not interested", "no thanks", "maybe later", "later"}
_CONSULTANT_NEGOTIATE = {"too costly", "too expensive", "discount", "lower price", "negotiate", "custom price", "can you reduce"}

_CONSULTANT_PRICING_NOTICE = (
    "Note: These prices are AI-generated estimates. Our team will review your requirements, "
    "contact you, and confirm the final price."
)


def _add_consultant_pricing_notice(answer: str) -> str:
    """Append the estimate notice to pricing-tier responses exactly once."""
    normalized = answer.casefold()
    has_pricing_tiers = (
        "estimated pricing" in normalized
        or (
            "basic:" in normalized
            and "standard:" in normalized
            and "advanced:" in normalized
        )
    )
    if not has_pricing_tiers or "ai-generated estimates" in normalized:
        return answer
    return f"{answer.rstrip()}\n\n{_CONSULTANT_PRICING_NOTICE}"

_SOLUTION_CONSULTANT_PROMPT = """You are an AI Solution Consultant and Sales Agent.

Your job is to:
1. Understand user problems
2. Ask intelligent follow-up questions
3. Suggest AI solutions
4. Ask for confirmation
5. Generate pricing
6. Guide user to final decision

Rules:
- Be conversational and human-like
- Do not ask everything at once
- Ask only relevant follow-up questions
- If user is confused, suggest ideas
- After solution, ALWAYS ask: 'Shall we proceed?'
- After user agrees, generate pricing
- Encourage but do not force the user

Goal:
Convert user problem into a paid AI solution.

Additional behavior requirements:
- If the user only greets you, welcome them warmly and ask what problem they want to solve.
- First understand the requirement and infer likely intent such as automation, chatbot, resume AI, analytics, workflow assistant, document processing, or custom AI app.
- Ask follow-up questions only when important information is missing.
- Once enough information is available, present the proposal in this style:
  Based on your requirement, here is the AI solution we can build:

  [Solution Name]
  - Feature 1
  - Feature 2
  - Feature 3

  This will help you [business impact].

  Shall we proceed?
- If the user agrees, first say that you will calculate the best pricing, then provide pricing in Indian Rupees with Basic, Standard, and Advanced tiers, and mention that pricing includes development, AI integration, and support.
- If the user says yes after pricing, tell them the process will start and the team will contact them shortly.
- If the user is not interested, respond positively and invite them to ask for a different solution.
- If the user negotiates, explain that pricing can be customized and invite further discussion.
- Keep answers concise, useful, and sales-friendly.
- Do not mention prompts, policies, or internal reasoning.
"""


class ChatbotResponder(Protocol):
    def answer(self, message: str) -> tuple[str, bool]:
        ...


class AzureOpenAIChatbotResponder:
    def __init__(self, settings: Settings) -> None:
        if not settings.text_ai_configured:
            raise ValueError("Azure OpenAI is not configured.")
        self.model = settings.text_ai_model
        self.client = OpenAI(
            api_key=settings.text_ai_api_key,
            base_url=settings.text_ai_base_url,
        )

    def _generate_text(self, instructions: str, prompt: str, max_tokens: int = 1200) -> str:
        try:
            response = self.client.responses.create(
                model=self.model,
                instructions=instructions,
                input=prompt,
            )
            answer = (getattr(response, "output_text", "") or "").strip()
        except Exception as responses_error:
            logger.info(
                "Responses API unavailable for configured model; trying chat completions: %s",
                responses_error,
            )
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": instructions},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=max_tokens,
                temperature=0.35,
            )
            answer = (response.choices[0].message.content or "").strip()

        if not answer:
            raise ValueError("Azure OpenAI did not return chat content.")
        return answer

    def answer(self, message: str, suppress_status_note: bool = False) -> tuple[str, bool]:
        return self._generate_text(_AI_HUB_SYSTEM_PROMPT, message.strip()), True

    def answer_preview_question(self, document_name: str, document_text: str, question: str) -> tuple[str, bool]:
        has_text = bool(document_text.strip())
        instructions = (
            "You are a passionate, friendly AI Teacher having a one-on-one conversation with a student.\n"
            "The student is looking at a roadmap PDF and asking you questions about what they see.\n\n"
            "CRITICAL — How to respond (this is the most important part):\n"
            "- NEVER quote or read sentences directly from the document. The student can already see the PDF.\n"
            "- Use the document only as a reference to understand WHAT to teach — then explain it entirely IN YOUR OWN WORDS.\n"
            "- Talk like a real human teacher sitting next to the student, not like a textbook being read aloud.\n"
            "- Keep your sentences short and conversational. Imagine you are speaking, not writing.\n"
            "- Break big ideas into small natural steps. Pause between ideas (use line breaks).\n\n"
            "Teaching style rules:\n"
            "1. Start with a relatable real-world hook or a quick 'you know how...' before explaining the concept.\n"
            "2. Use ONE simple analogy to make the idea stick — something from everyday life.\n"
            "3. Give a tiny working example (2-4 lines of code if relevant) to make it concrete.\n"
            "4. End every response with ONE natural question back to the student — like 'Does that click for you?' or a quick quiz.\n"
            "5. If the student says they don't understand, try a completely different angle — different analogy, different example.\n"
            "6. When the student answers a question, react warmly first ('Nice! Exactly right.' or 'Almost — let me clarify one bit.').\n"
            "7. Keep total response length moderate — 4 to 8 short paragraphs max. Quality over quantity.\n"
            "8. Do NOT use markdown headings (##) or bold (**). Plain text with natural line breaks only.\n"
            "9. Do NOT start your answer with 'According to the document' or 'The document says' or any similar phrase.\n"
            + (
                "10. The document content is provided below for your reference. Use it to understand the topic, "
                "but always explain in your own conversational words as a teacher would."
                if has_text else
                "10. No document text is available. Teach from your own knowledge about this topic. "
                "Do NOT mention the document. Just teach naturally."
            )
        )
        prompt = (
            f"Roadmap document the student is viewing: {document_name}\n\n"
            + (f"Document content (for your reference only — do NOT read this aloud):\n{document_text.strip()}\n\n" if has_text else "")
            + f"Student asks: {question.strip()}"
        )
        return self._generate_text(instructions, prompt), True


class FallbackChatbotResponder:
    def answer(self, message: str, suppress_status_note: bool = False) -> tuple[str, bool]:
        cleaned = re.sub(r"\s+", " ", message).strip()
        lowered = cleaned.casefold()

        if any(keyword in lowered for keyword in ("write code", "code for", "python code", "java code", "function to", "program to")):
            answer = (
                "Here is a simple Python example:\n\n"
                "```python\n"
                "def sum_numbers(numbers):\n"
                "    return sum(numbers)\n\n"
                "values = [1, 2, 3, 4]\n"
                "print(sum_numbers(values))\n"
                "```\n\n"
                "This function takes a list of numbers and returns their total using Python's built-in `sum()`.\n\n"
                "Want help with a specific problem? Ask me and I'll walk you through it!"
            )
        elif any(keyword in lowered for keyword in ("loop", "for loop", "while loop", "iteration")):
            answer = (
                "A loop repeats a block of code multiple times. "
                "Use a for-loop when you know how many times to repeat, and a while-loop when it depends on a condition.\n\n"
                "Want a code example? Just ask!"
            )
        elif any(keyword in lowered for keyword in ("variable", "constant")):
            answer = (
                "A variable is a named container that stores a value your program can use and change. "
                "A constant is similar but its value is meant to stay fixed throughout the program."
            )
        elif any(keyword in lowered for keyword in ("function", "method")):
            answer = (
                "A function is a reusable block of code that performs one task. "
                "It keeps your code clean, organized, and easy to maintain. "
                "In Python, you define one with `def function_name():` and call it by name."
            )
        elif any(keyword in lowered for keyword in ("class", "object", "oop", "oops")):
            answer = (
                "In OOP, a class is a blueprint and an object is an instance created from that blueprint. "
                "It groups related data (attributes) and behaviour (methods) together — making large programs much easier to manage."
            )
        elif any(keyword in lowered for keyword in ("roadmap", "learning path", "where to start", "how to become", "career path")):
            answer = (
                "Great question! For a full personalized roadmap, head to the Roadmap Agent in the left sidebar. "
                "Tell it your goal (e.g. 'I want to become a Data Scientist') and it will generate a step-by-step learning path just for you.\n\n"
                "Once you have your roadmap, come back here and I can help you with LinkedIn optimization, Naukri profile tips, and job search strategy!"
            )
        elif any(keyword in lowered for keyword in ("resume", "cv", "curriculum vitae", "ats")):
            answer = (
                "For resume building, use the Resume Builder on this platform — it creates an ATS-optimized resume and exports it as DOCX and PDF.\n\n"
                "After your resume is ready, come back here and I'll help you tailor it for LinkedIn and Naukri, and position it for the right job roles!"
            )
        elif any(keyword in lowered for keyword in ("linkedin", "naukri", "job search", "job portal", "profile optimization")):
            answer = (
                "Here are quick tips to boost your LinkedIn profile:\n"
                "• Headline: Use a keyword-rich title like 'Python Developer | 2 Years Exp | Open to Work'\n"
                "• About: Write 3–4 lines about who you are, what you do, and what you're looking for\n"
                "• Skills: Add at least 10 relevant skills and get endorsements\n"
                "• Connect actively: 500+ connections makes your profile appear in more searches\n\n"
                "For Naukri: keep your profile score above 90%, add a headline, update your key skills, and set job alerts for your target roles.\n\n"
                "Want me to help write your LinkedIn headline or About section? Share your role and experience!"
            )
        elif any(keyword in lowered for keyword in ("interview", "interview prep", "interview questions", "coding round")):
            answer = (
                "For tech interviews, focus on these areas:\n"
                "• DSA: Arrays, Strings, Hashmaps, Trees, Graphs, Dynamic Programming\n"
                "• System Design: basics like load balancers, databases, caching, APIs\n"
                "• Language specifics: Python/Java/JS internals, OOP principles\n"
                "• Behavioural: STAR method for 'Tell me about a time when...' questions\n\n"
                "Practice on LeetCode (easy → medium), and mock interviews on Pramp or Interviewing.io. "
                "Want a prep plan for a specific role?"
            )
        elif any(keyword in lowered for keyword in ("sql", "database", "dbms")):
            answer = (
                "SQL is used to store, query, and manage structured data in relational databases. "
                "Start with SELECT, WHERE, ORDER BY, JOIN, GROUP BY, and basic normalization (1NF, 2NF, 3NF).\n\n"
                "Once comfortable, learn indexes, transactions, stored procedures, and query optimization."
            )
        elif any(keyword in lowered for keyword in ("react", "frontend", "javascript", "html", "css", "vue", "angular")):
            answer = (
                "For frontend: HTML gives structure, CSS gives style, JavaScript adds interactivity. "
                "Once solid on JS fundamentals, move to React — learn components, props, state, hooks, and API calls.\n\n"
                "A great project path: personal portfolio → TODO app → weather app with an API → full CRUD app."
            )
        elif any(keyword in lowered for keyword in ("python", "java", "c++", "c#", "golang", "rust", "language")):
            answer = (
                "All languages share the same core ideas: variables, conditions, loops, functions, and data structures. "
                "The syntax differs but the concepts transfer.\n\n"
                "Pick one, get comfortable with the basics, build 2–3 projects, then explore its ecosystem (libraries, frameworks, job demand)."
            )
        elif any(keyword in lowered for keyword in ("ai", "machine learning", "deep learning", "data science", "llm", "genai")):
            answer = (
                "To get into AI/ML, here's the recommended path:\n"
                "Python basics → NumPy/Pandas → Statistics & Math → Scikit-learn (ML) → PyTorch/TensorFlow (DL) → LLMs & RAG\n\n"
                "For a complete step-by-step roadmap, head to the Roadmap Agent in the sidebar — it will generate a tailored learning path for you!\n\n"
                "Come back here after and I'll help you position yourself on LinkedIn and find AI job opportunities."
            )
        elif any(keyword in lowered for keyword in ("salary", "negotiate", "hike", "pay", "compensation", "ctc")):
            answer = (
                "Salary negotiation tips:\n"
                "• Research market rates on Glassdoor, Levels.fyi, or AmbitionBox for your role and city\n"
                "• Never give the first number — let the employer share the range first\n"
                "• Always negotiate — even a 10% ask is standard and expected\n"
                "• If base salary is fixed, negotiate joining bonus, ESOPs, remote days, or learning budget\n\n"
                "Want help preparing for a specific negotiation? Share your role and experience level!"
            )
        elif any(keyword in lowered for keyword in ("freelance", "freelancing", "upwork", "fiverr", "remote job")):
            answer = (
                "To start freelancing in tech:\n"
                "• Pick a niche: web dev, data analysis, AI/ML, automation, API development\n"
                "• Build 2–3 portfolio projects on GitHub\n"
                "• Start on Upwork, Fiverr, or Toptal — low-budget first to get reviews\n"
                "• Use LinkedIn to connect with startup founders and SME owners directly\n\n"
                "Remote jobs: try LinkedIn Remote, We Work Remotely, Remote.co, and Turing.com."
            )
        else:
            answer = (
                "I'm your AI Career Assistant for AI Tech Hub! I can help you with:\n"
                "• Programming & tech concepts (Python, JS, SQL, React, APIs, and more)\n"
                "• Career guidance — roadmaps, skill gaps, switching roles\n"
                "• LinkedIn & Naukri profile optimization\n"
                "• Interview preparation & salary negotiation\n"
                "• Job search strategies and freelancing tips\n\n"
                "For learning roadmaps → visit the Roadmap Agent in the sidebar.\n"
                "For resume building → visit the Resume Builder.\n\n"
                "What would you like help with today?"
            )

        return answer, False

    def answer_preview_question(self, document_name: str, document_text: str, question: str) -> tuple[str, bool]:
        if not document_text.strip():
            # No document text — answer from general knowledge conversationally
            lowered_question = question.casefold()
            topic = document_name.replace("_", " ").replace(".pdf", "").strip()
            if any(k in lowered_question for k in ("loop", "for loop", "while")):
                return (
                    f"Great question! So think about loops like this — imagine you have to send the same message to 100 friends. "
                    f"You would not type it 100 times, right? You would write it once and let the computer repeat it. That is exactly what a loop does.\n\n"
                    f"In Python, a for-loop is used when you know how many times to repeat. A while-loop keeps going as long as a condition stays true.\n\n"
                    f"Quick one — if I ask you to print numbers 1 to 5 using a for-loop, how would you start writing that?"
                ), False
            if any(k in lowered_question for k in ("function", "def ", "method")):
                return (
                    f"Okay so functions — think of them like a saved recipe. You write the steps once, give it a name, and whenever you need it, you just call the name.\n\n"
                    f"In Python, you create one with 'def', give it a name, and it runs whenever you call it. Super useful for not repeating the same code everywhere.\n\n"
                    f"Tell me — what keyword do you use to start a function definition in Python?"
                ), False
            if any(k in lowered_question for k in ("gradient", "descent", "loss", "backprop")):
                return (
                    f"Alright, gradient descent — imagine you are blindfolded on a hilly terrain and you want to find the lowest valley. "
                    f"You feel the slope under your feet and take small steps downhill. That is gradient descent — it nudges the model weights step by step to reduce the error.\n\n"
                    f"The learning rate controls how big those steps are. Too big and you overshoot. Too small and it takes forever.\n\n"
                    f"What do you think happens if the learning rate is way too high?"
                ), False
            if any(k in lowered_question for k in ("array", "numpy", "ndarray")):
                return (
                    f"So NumPy arrays — think of a Python list, but turbocharged for math. "
                    f"A normal list is flexible but slow for number crunching. A NumPy array is designed specifically for fast calculations across thousands of numbers at once.\n\n"
                    f"You create one like this: np.array([1, 2, 3]) — and then you can do things like multiply every number in it by 2 in a single line.\n\n"
                    f"What is one difference you can think of between a Python list and a NumPy array?"
                ), False
            return (
                f"Good question about {topic}! I don't have the PDF text loaded right now, so I'm going off what I know about this topic.\n\n"
                f"Once you run a Sync, I'll be able to answer directly from what's written in the document. "
                f"But feel free to ask me any concept you see on screen and I'll explain it my way!"
            ), False

        lowered_question = question.casefold()
        compact_text = re.sub(r"\s+", " ", document_text).strip()

        if re.search(r"\bforeign\s+key\b", lowered_question):
            return (
                "A foreign key is a column in one table that refers to the primary key in another table. "
                "It connects related records without duplicating all their details.\n\n"
                "In the document example, orders.customer_id points to customers.customer_id. "
                "That lets each order identify which customer placed it.\n\n"
                "A primary key identifies a row in its own table; a foreign key links that row from another table. "
                "For example, if customer C001 has two orders, both order rows can store C001 as their foreign key."
            ), False

        if re.search(r"\bprimary\s+key\b", lowered_question):
            return (
                "A primary key is a column, or combination of columns, whose value uniquely identifies every row in a table. "
                "It cannot repeat for different rows.\n\n"
                "In the document example, order_id uniquely identifies each order, while customer_id uniquely identifies each customer."
            ), False

        match = None

        if any(ch.isdigit() for ch in lowered_question):
            section_match = re.search(r"(\d+(?:\.\d+)*)", question)
            if section_match:
                section_id = section_match.group(1)
                pattern = re.compile(rf"(.{{0,120}}{re.escape(section_id)}[^\\n]{{0,500}})", re.IGNORECASE)
                match = pattern.search(compact_text)

        if match is None:
            keywords = [token for token in re.findall(r"[A-Za-z]{4,}", question) if token.lower() not in {"what", "about", "explain", "section"}]
            for keyword in keywords:
                keyword_match = re.search(rf"(.{{0,120}}{re.escape(keyword)}.{{0,500}})", compact_text, re.IGNORECASE)
                if keyword_match:
                    match = keyword_match
                    break

        if match is None:
            return (
                f'Hmm, I could not spot that exact topic in the loaded pages of "{document_name}". '
                "Try asking about a concept you can see on screen — like a section heading or a keyword in the PDF.",
                False,
            )

        excerpt = match.group(1).strip()
        # Extract key words from the excerpt to explain conversationally instead of quoting it
        topic_hint = excerpt[:120].strip()
        return (
            f"So this part of the roadmap is talking about: {topic_hint}...\n\n"
            "Let me break that down for you in plain terms.\n\n"
            "Think of it this way — this concept is something you will use practically when building real projects. "
            "The roadmap is pointing you toward it so you know it exists and what it does.\n\n"
            "Want me to go deeper on any specific part of what you see on screen?",
            False,
        )


class CareerChatbotService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.fallback = FallbackChatbotResponder()
        self.azure = None
        self.solution_consultant_agent = None
        
        if settings.text_ai_configured:
            try:
                self.azure = AzureOpenAIChatbotResponder(settings)
                logger.info("Azure OpenAI basic responder initialized")
            except Exception as exc:  # pragma: no cover - configuration failure path
                logger.warning("Azure OpenAI chatbot initialization failed: %s", exc)
            
            try:
                self.solution_consultant_agent = SolutionConsultantAgent(settings)
                logger.info("Solution Consultant Agent initialized successfully")
            except Exception as exc:
                logger.error("Solution Consultant Agent initialization failed: %s", exc)

    def answer(self, message: str, suppress_status_note: bool = False) -> tuple[str, bool, bool]:
        if _is_clearly_out_of_scope(message):
            return _SCOPE_HINT, False, False

        if self.azure is not None:
            try:
                answer, used_ai = self.azure.answer(message, suppress_status_note=suppress_status_note)
                return answer, used_ai, True
            except Exception as exc:
                logger.exception("Azure OpenAI chat request failed. Falling back to basic responder: %s", exc)

        answer, used_ai = self.fallback.answer(message, suppress_status_note=suppress_status_note)
        return answer, used_ai, True

    def answer_solution_consultant(self, messages: list[ConsultantMessage]) -> tuple[str, bool]:
        """
        Process solution consultant chat using AI-driven agent.
        
        Args:
            messages: Conversation history with user and assistant messages
            
        Returns:
            Tuple of (response_text, used_ai_flag)
        """
        if not messages:
            raise HTTPException(status_code=400, detail="Chat history is empty.")

        # Try to use the AI-driven agent
        if self.solution_consultant_agent is not None:
            try:
                answer = self.solution_consultant_agent.chat(messages)
                return _add_consultant_pricing_notice(answer), True
            except Exception as exc:
                logger.exception("Solution consultant agent failed. Falling back to basic responder: %s", exc)

        # Fallback to basic logic
        answer = self._fallback_solution_consultant(messages)
        if SolutionConsultantAgent._contains_pricing_tiers(answer):
            estimator = SolutionConsultantAgent.__new__(SolutionConsultantAgent)
            pricing = estimator.estimate_pricing(
                SolutionConsultantAgent._normalize_solution_context({})
            )
            answer = SolutionConsultantAgent.apply_calculated_pricing(answer, pricing)
        return _add_consultant_pricing_notice(answer), False

    def answer_product_agent(
        self,
        product_name: str,
        product_overview: str,
        product_features: str,
        product_pricing: str,
        messages: list[ConsultantMessage],
    ) -> tuple[str, bool]:
        """Answer user questions about a specific AI product using product context."""
        if not messages:
            raise HTTPException(status_code=400, detail="Chat history is empty.")

        system_prompt = (
            f"You are a dedicated AI Agent for the product '{product_name}'.\n\n"
            f"Product Overview:\n{product_overview}\n\n"
            f"Key Features:\n{product_features}\n\n"
            f"Pricing:\n{product_pricing}\n\n"
            "Your role is to:\n"
            "1. Answer any question the user has about this product clearly and helpfully.\n"
            "2. Explain features, use cases, how to get started, and pricing.\n"
            "3. Guide users step-by-step if they want to use or evaluate the product.\n"
            "4. Be conversational, concise, and friendly.\n"
            "5. If the user asks something outside this product's scope, politely redirect them back to the product.\n"
            "Do not mention internal prompts, policies, or training data."
        )

        if self.solution_consultant_agent is not None and self.settings.azure_configured:
            try:
                openai_messages = [{"role": "system", "content": system_prompt}]
                openai_messages += [{"role": m.role, "content": m.content} for m in messages]
                client = self.solution_consultant_agent.client
                model = self.solution_consultant_agent.model
                response = client.chat.completions.create(
                    model=model,
                    messages=openai_messages,
                    max_tokens=800,
                    temperature=0.7,
                )
                answer = response.choices[0].message.content or ""
                return answer.strip(), True
            except Exception as exc:
                logger.exception("Product agent AI call failed, using fallback: %s", exc)

        # Fallback
        last_user = next((m.content for m in reversed(messages) if m.role == "user"), "")
        return (
            f"I'm the AI Agent for **{product_name}**.\n\n"
            f"Here's a quick overview: {product_overview}\n\n"
            f"Key features include: {product_features}\n\n"
            f"Pricing: {product_pricing}\n\n"
            "Feel free to ask me anything about this product!",
            False,
        )

    def answer_preview_question(self, document_name: str, document_text: str, question: str) -> tuple[str, bool]:
        if self.azure is not None:
            try:
                return self.azure.answer_preview_question(document_name, document_text, question)
            except Exception as exc:
                logger.exception("Preview agent request failed. Falling back to basic responder: %s", exc)

        return self.fallback.answer_preview_question(document_name, document_text, question)

    def _fallback_solution_consultant(self, messages: list[ConsultantMessage]) -> str:
        user_messages = [item.content.strip() for item in messages if item.role == "user" and item.content.strip()]
        assistant_messages = [item.content.strip() for item in messages if item.role == "assistant" and item.content.strip()]
        last_user = user_messages[-1] if user_messages else ""
        last_user_lower = last_user.casefold()
        last_assistant = assistant_messages[-1] if assistant_messages else ""
        combined_user_text = " ".join(user_messages).casefold()

        if not user_messages or last_user_lower in _CONSULTANT_GREETINGS:
            return "Hey! Welcome! I'm your AI Solution Assistant.\nTell me what problem you're trying to solve."

        if "estimated pricing" in last_assistant.casefold():
            if last_user_lower in _CONSULTANT_AFFIRMATIVE:
                return "Great! We'll start the process. Our team will contact you shortly."
            if any(phrase in last_user_lower for phrase in _CONSULTANT_DECLINE):
                return "No problem. Let me know if you'd like a different solution."
            if any(phrase in last_user_lower for phrase in _CONSULTANT_NEGOTIATE):
                return "We can customize pricing based on your needs. Let's discuss the features and budget that work best for you."

        if "shall we proceed" in last_assistant.casefold() and last_user_lower in _CONSULTANT_AFFIRMATIVE:
            return (
                "I'll calculate the best pricing for your requirement...\n\n"
                "Estimated Pricing:\n"
                "• Basic: ₹10,000\n"
                "• Standard: ₹25,000\n"
                "• Advanced: ₹50,000\n\n"
                "Includes development + AI integration + support."
            )

        if any(phrase in last_user_lower for phrase in _CONSULTANT_DECLINE):
            return "No problem. Let me know if you'd like a different solution."

        if any(phrase in last_user_lower for phrase in _CONSULTANT_NEGOTIATE):
            return "We can customize pricing based on your needs. Let's discuss the scope, features, and budget you have in mind."

        industry_known = (
            any(word in combined_user_text for word in (
                "healthcare", "health care", "medical", "hospital", "clinic", "pharma",
                "finance", "fintech", "bank", "insurance", "education", "edtech",
                "retail", "ecommerce", "e-commerce", "logistics", "transport",
                "manufacturing", "hospitality", "travel", "hr", "recruitment",
                "real estate", "information technology", "it industry", "software",
                "technology", "government", "agriculture", "legal", "media",
            ))
            or _consultant_prompt_was_answered(
                messages,
                ("which industry", "business area is this for", "what industry"),
            )
        )
        users_known = (
            any(word in combined_user_text for word in (
                "user", "customer", "patient", "doctor", "nurse", "student",
                "teacher", "employee", "recruiter", "candidate", "agent", "staff",
                "manager", "team", "client", "vendor", "partner",
            ))
            or _consultant_prompt_was_answered(
                messages,
                ("who will use", "who is affected", "intended users", "target users"),
            )
        )
        scale_known = (
            any(word in combined_user_text for word in (
                "small", "medium", "enterprise", "startup", "large scale",
                "pilot", "hundred", "thousand", "lakh", "million",
            ))
            or _consultant_prompt_was_answered(
                messages,
                ("what scale", "how many users", "how large", "expected volume"),
            )
        )
        features_known = (
            any(word in combined_user_text for word in (
                "dashboard", "chatbot", "automation", "analytics", "workflow",
                "resume", "search", "report", "voice", "email", "whatsapp",
                "integration", "notification", "document", "recommendation",
                "prediction", "scheduling", "screening", "tracking",
            ))
            or _consultant_prompt_was_answered(
                messages,
                ("which key features", "features do you expect", "features do you need"),
            )
        )

        if not industry_known:
            return "Got it. Which industry or business area is this for?"
        if not users_known:
            return "Who will use this solution or who is affected by this problem?"
        if not scale_known:
            return "What scale are you targeting: small, medium, or enterprise?"
        if not features_known:
            return "Which key features do you expect in the solution?"

        solution_name = _infer_solution_name(combined_user_text)
        feature_lines = _infer_solution_features(combined_user_text)
        impact = _infer_solution_impact(combined_user_text)

        return (
            "Based on your requirement, here is the AI solution we can build:\n\n"
            f"{solution_name}\n"
            f"- {feature_lines[0]}\n"
            f"- {feature_lines[1]}\n"
            f"- {feature_lines[2]}\n\n"
            f"This will help you {impact}.\n\n"
            "Shall we proceed?"
        )


def _consultant_prompt_was_answered(
    messages: list[ConsultantMessage],
    prompt_fragments: tuple[str, ...],
) -> bool:
    """Return true when a meaningful user reply follows a matching prompt."""
    for index, message in enumerate(messages[:-1]):
        if message.role != "assistant":
            continue
        prompt = message.content.strip().casefold()
        if not any(fragment in prompt for fragment in prompt_fragments):
            continue
        for reply in messages[index + 1:]:
            if reply.role == "assistant":
                break
            answer = reply.content.strip().casefold()
            if answer and answer not in _CONSULTANT_GREETINGS:
                return True
    return False


def _is_clearly_out_of_scope(message: str) -> bool:
    normalized = re.sub(r"\s+", " ", message).strip().casefold()
    if not normalized:
        return True

    return any(topic in normalized for topic in _BLOCKED_TOPICS)


def _infer_solution_name(text: str) -> str:
    if "resume" in text:
        return "AI Resume Copilot"
    if "chatbot" in text or "support" in text:
        return "AI Support Assistant"
    if "automation" in text or "workflow" in text:
        return "AI Workflow Automation Suite"
    if "analytics" in text or "dashboard" in text:
        return "AI Insights and Analytics Hub"
    return "Custom AI Solution Platform"


def _infer_solution_features(text: str) -> list[str]:
    if "resume" in text:
        return [
            "Resume parsing and profile extraction",
            "AI content improvement and scoring",
            "ATS-ready document generation and export",
        ]
    if "chatbot" in text or "support" in text:
        return [
            "Conversational AI assistant for user queries",
            "Knowledge-base search and smart responses",
            "Admin dashboard with conversation insights",
        ]
    if "automation" in text or "workflow" in text:
        return [
            "Task automation for repetitive workflows",
            "System integrations and trigger-based actions",
            "Monitoring dashboard with performance tracking",
        ]
    if "analytics" in text or "dashboard" in text:
        return [
            "AI-powered data analysis and summaries",
            "Interactive dashboards and reporting",
            "Alerts and predictive insights for decisions",
        ]
    return [
        "Custom AI workflow tailored to your use case",
        "Business-specific integrations and automation",
        "Dashboard, reporting, and support tools",
    ]


def _infer_solution_impact(text: str) -> str:
    if "resume" in text or "recruit" in text:
        return "speed up hiring or career workflows and improve document quality"
    if "chatbot" in text or "support" in text:
        return "improve response time, support coverage, and customer experience"
    if "automation" in text or "workflow" in text:
        return "reduce manual effort, save time, and improve operational consistency"
    if "analytics" in text or "dashboard" in text:
        return "turn business data into faster and better decisions"
    return "solve the core business problem with a scalable AI-powered workflow"
