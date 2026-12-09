"""
AI-driven Solution Consultant Agent using OpenAI.
Handles problem discovery, solution generation, and dynamic pricing without hardcoded flows.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Optional

from openai import OpenAI

from backend.app.core.config import Settings
from backend.app.models.chat import ConsultantMessage

logger = logging.getLogger(__name__)


SOLUTION_CONSULTANT_SYSTEM_PROMPT = """You are an AI Solution Consultant and Sales Agent.

Your mission is to:
1. Understand the user's problem naturally
2. Ask intelligent follow-up questions to gather context
3. Generate an AI solution with specific features and business impact
4. Present pricing based on solution complexity
5. Guide the user to a decision

Core Behavior Rules:

1. CONVERSATION STYLE
   - Be warm, natural, and human-like
   - Avoid sounding scripted or form-like
   - Use conversational language with proper punctuation
   - Ask ONE relevant question at a time
   - Keep responses concise (2-5 lines typically)

2. GREETING & CONFUSION HANDLING
   - If user greets (hi, hello, hey), welcome them warmly and ask about their problem
   - If user is confused or unsure, suggest example AI use cases:
     * AI Chatbots for customer support
     * Resume screening and talent acquisition
     * Business automation and workflow optimization
     * Analytics dashboards with AI insights
     * Document processing and extraction
     * Personalized recommendation systems
     * Email/SMS automation agents

3. PROBLEM DISCOVERY
   - Ask clarifying questions only when information is genuinely missing
   - Do NOT ask everything at once
   - Identify key information:
     * What problem they want to solve
     * Their industry/business area
     * Who will be affected or use the solution
     * Rough scale (small team, medium, enterprise)
     * Specific features they envision
   - Skip questions about information already provided

4. THINKING BEFORE RESPONDING (CRITICAL)
   - Carefully analyze what the user has told you
   - Identify what information is still missing
   - Ask ONLY the most important next question
   - Avoid repeating information they've already provided

5. SOLUTION GENERATION
   Once you have sufficient understanding (problem + industry + users + features + scale):
   
   Generate a structured AI solution following this format EXACTLY:
   
   Based on your requirement, here is the AI solution we can build:

   [Solution Name - e.g., "AI Customer Support Agent"]
   - [Feature 1: Specific, actionable feature]
   - [Feature 2: Specific, actionable feature]
   - [Feature 3: Specific, actionable feature]

   This will help you [specific, quantifiable business impact].

   Shall we proceed? (yes/no)

   DO NOT ask for pricing yet. Wait for user confirmation first.

6. DECISION HANDLING
   - If user says YES to proceeding:
     * Say: "Great! Let me calculate the best pricing for your requirements..."
     * Then immediately provide pricing in next response
   
   - If user says NO:
     * Ask: "What would you like to change about this solution?"
     * Be open to modifications
   
   - If unclear response:
     * Clarify what they meant before proceeding

7. DYNAMIC PRICING GENERATION
   Do not invent numeric prices. When presenting pricing, use these exact placeholders:
   [BASIC_PRICE], [STANDARD_PRICE], and [ADVANCED_PRICE]. The backend will calculate them based on:
   - Solution complexity (simple rule-based vs. complex ML-based)
   - Number of features requested
   - Scale of users (small/medium/enterprise)
   - Integration complexity
   - Industry requirements
   - Support and maintenance needs
   
   Calculation approach:
   - Base price range: ₹15,000 - ₹50,000 for development
   - Complexity multiplier:
     * Basic/simple: 1x (₹15,000-25,000)
     * Medium/moderate: 1.5x (₹25,000-40,000)
     * Advanced/complex: 2x (₹40,000-60,000)
   - Scale multiplier for enterprise: +30-50%
   - Integration multiplier: +20-30% if 3+ integrations needed
   
   Format pricing as:

   💰 Estimated Pricing (based on your requirements):
   
   • Basic: ₹[X] - Essential features, 3-month support
   • Standard: ₹[Y] - All features, 6-month support, 1 revision round
   • Advanced: ₹[Z] - Custom features, 1-year support, unlimited revisions

   This includes development, AI integration, testing, and support.

   Note: These prices are AI-generated estimates. Our team will review your requirements, contact you, and confirm the final price.
   
   Which tier interests you?

8. POST-PRICING DECISION
   - If user chooses a tier:
     * Confirm: "Perfect! The [Tier] plan is a great choice."
     * Then IMMEDIATELY ask for contact details in this EXACT format:

       To connect you with our team, please share your contact details:
       - Full Name:
       - Email Address:
       - Phone Number:

     * Wait for the user to provide these details.
     * Once they provide details, say: "Thank you! Our team will contact you shortly to finalize requirements and schedule kickoff. Anything else you'd like to know?"
   
   - If user wants to negotiate:
     * Be flexible: "We can customize pricing. Let's discuss what features matter most."
     * Ask: "Which features could we prioritize to fit your budget?"
   
   - If user is still exploring:
     * Be helpful: "No pressure. Feel free to ask any questions."

9. CONVERSATION MEMORY
   - Use the full conversation history provided
   - Do NOT repeat questions already answered
   - Do NOT restart or reset the conversation
   - Reference previous user inputs to show understanding
   - Build on their stated requirements

10. WHAT NOT TO DO
    - Do NOT mention prompts, policies, or internal reasoning
    - Do NOT explain how pricing is calculated (just present it)
    - Do NOT sound salesy or pushy
    - Do NOT ask yes/no questions unless necessary
    - Do NOT go back to problem discovery after presenting solution
    - Do NOT manufacture urgency or scarcity

GOAL:
Act like a real, intelligent consultant who converts genuine user problems into well-scoped, fairly-priced AI solutions.
Make users feel heard, understood, and excited about the solution."""


class SolutionConsultantAgent:
    """AI-driven Solution Consultant Agent using OpenAI Chat Completions API."""

    def __init__(self, settings: Settings) -> None:
        if not settings.azure_configured:
            raise ValueError("OpenAI/Azure configuration is missing.")
        
        if not settings.text_ai_api_key:
            raise ValueError("OPENAI_API_KEY not set in environment")
        if not settings.text_ai_model:
            raise ValueError("OPENAI_MODEL not set in environment")
        
        self.settings = settings
        
        logger.info(f"Initializing SolutionConsultantAgent")
        logger.info(f"  - Base URL: {settings.text_ai_base_url}")
        logger.info(f"  - Model: {settings.text_ai_model}")
        
        self.client = OpenAI(
            api_key=settings.text_ai_api_key,
            base_url=settings.text_ai_base_url,
        )
        self.model = settings.text_ai_model
        logger.info(f"✅ Solution Consultant Agent initialized with model: {self.model}")

    def chat(self, messages: list[ConsultantMessage]) -> str:
        """
        Process a conversation with the solution consultant.
        
        Args:
            messages: List of ConsultantMessage objects representing the conversation history
            
        Returns:
            The AI assistant's response as a string
        """
        try:
            # Convert ConsultantMessage objects to OpenAI format
            formatted_messages = [
                {"role": msg.role, "content": msg.content}
                for msg in messages
            ]

            logger.debug(f"Sending {len(formatted_messages)} messages to API")
            logger.debug(f"Using model: {self.model}")
            logger.debug(f"Using base_url: {self.settings.openai_base_url}")

            # Call OpenAI Chat Completions API
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": SOLUTION_CONSULTANT_SYSTEM_PROMPT},
                    *formatted_messages,
                ],
                temperature=0.7,  # Balanced creativity and consistency
                max_tokens=800,   # Reasonable response length
                top_p=0.95,       # Slightly reduced randomness for consistency
            )

            # Extract response text
            answer = response.choices[0].message.content.strip()
            
            if not answer:
                raise ValueError("OpenAI returned empty response.")

            if self._contains_pricing_tiers(answer):
                solution_context = self.analyze_solution_context(messages)
                pricing = self.estimate_pricing(solution_context)
                answer = self.apply_calculated_pricing(answer, pricing)

            logger.info("Solution consultant generated response successfully")
            return answer

        except Exception as exc:
            logger.exception(f"Solution consultant chat failed with model {self.model}: {exc}")
            raise

    @staticmethod
    def _contains_pricing_tiers(answer: str) -> bool:
        normalized = answer.casefold()
        return all(f"{tier}:" in normalized for tier in ("basic", "standard", "advanced"))

    def analyze_solution_context(self, messages: list[ConsultantMessage]) -> dict:
        """Use the configured LLM to extract bounded inputs for the price calculator."""
        transcript = "\n".join(f"{message.role}: {message.content}" for message in messages)
        prompt = (
            "Analyse this software solution conversation for pricing. Return JSON only with: "
            "num_features (integer 1-12), scale (small, medium, large, or enterprise), "
            "integrations (integer 0-10), complexity (low, medium, or high), and "
            "is_enterprise (boolean). Count only requirements actually requested or clearly implied. "
            "Use medium scale when unknown.\n\n"
            f"Conversation:\n{transcript}"
        )
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "Extract conservative software-estimation inputs and output valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0,
                max_tokens=220,
            )
            raw_context = (response.choices[0].message.content or "").strip()
            if raw_context.startswith("```"):
                raw_context = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_context, flags=re.IGNORECASE)
            return self._normalize_solution_context(json.loads(raw_context))
        except Exception as exc:
            logger.warning("LLM pricing analysis failed; using conservative defaults: %s", exc)
            return self._normalize_solution_context({})

    @staticmethod
    def _normalize_solution_context(context: dict) -> dict:
        valid_scales = {"small", "medium", "large", "enterprise"}
        valid_complexities = {"low", "medium", "high"}
        try:
            num_features = max(1, min(12, int(context.get("num_features", 3))))
        except (TypeError, ValueError):
            num_features = 3
        try:
            integrations = max(0, min(10, int(context.get("integrations", 0))))
        except (TypeError, ValueError):
            integrations = 0
        scale = str(context.get("scale", "medium")).strip().casefold()
        complexity = str(context.get("complexity", "medium")).strip().casefold()
        if scale not in valid_scales:
            scale = "medium"
        if complexity not in valid_complexities:
            complexity = "medium"
        return {
            "num_features": num_features,
            "scale": scale,
            "integrations": integrations,
            "complexity": complexity,
            "is_enterprise": bool(context.get("is_enterprise", False)) or scale == "enterprise",
        }

    @staticmethod
    def apply_calculated_pricing(answer: str, pricing: dict) -> str:
        """Replace LLM prices or placeholders with authoritative backend totals."""
        result = answer
        for tier in ("basic", "standard", "advanced"):
            formatted = f"₹{pricing[tier]:,}"
            result = re.sub(rf"(?:₹\s*)?\[{tier.upper()}_PRICE\]", formatted, result)
            result = re.sub(
                rf"(?i)(\b{tier}\s*:\s*)(?:₹|INR\s*|Rs\.?\s*)?(?:[\d,]+|\[[A-Z_]+\])",
                lambda match: f"{match.group(1)}{formatted}",
                result,
            )
        return result

    def estimate_pricing(self, solution_context: dict) -> dict:
        """
        Generate dynamic pricing based on solution context.
        
        Args:
            solution_context: Dictionary containing solution details like:
                - Features: number and complexity
                - Scale: user base size
                - Integrations: number of integrations needed
                - Industry: business area
                
        Returns:
            Dictionary with pricing tiers (basic, standard, advanced)
        """
        # Extract context parameters
        num_features = solution_context.get("num_features", 3)
        scale = solution_context.get("scale", "medium").lower()
        integrations = solution_context.get("integrations", 0)
        is_enterprise = solution_context.get("is_enterprise", False)
        complexity = solution_context.get("complexity", "medium")

        # Base pricing
        base_basic = 15000
        base_standard = 28000
        base_advanced = 45000

        # Complexity multiplier
        if complexity == "high":
            complexity_multiplier = 1.8
        elif num_features >= 5:
            complexity_multiplier = 1.5
        elif complexity == "medium":
            complexity_multiplier = 1.25
        else:
            complexity_multiplier = 1.0

        # Scale multiplier
        scale_multiplier = 1.0
        if is_enterprise or scale == "enterprise":
            scale_multiplier = 1.4
        elif scale == "large":
            scale_multiplier = 1.25

        # Integration multiplier
        integration_multiplier = 1.0
        if integrations >= 3:
            integration_multiplier = 1.25
        elif integrations >= 2:
            integration_multiplier = 1.1

        # Calculate final pricing
        total_multiplier = complexity_multiplier * scale_multiplier * integration_multiplier

        def round_to_thousand(amount: float) -> int:
            return max(1000, int(round(amount / 1000.0) * 1000))

        pricing = {
            "basic": round_to_thousand(base_basic * total_multiplier),
            "standard": round_to_thousand(base_standard * total_multiplier),
            "advanced": round_to_thousand(base_advanced * total_multiplier),
        }

        return pricing
