#!/usr/bin/env python3
"""
Test script to verify Solution Consultant Agent setup
"""

import sys
import os
import logging
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))

# Enable verbose logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

from app.core.config import get_settings
from app.services.solution_consultant_agent import SolutionConsultantAgent
from app.models.chat import ConsultantMessage

def test_agent():
    """Test the Solution Consultant Agent"""
    print("=" * 70)
    print("AI SOLUTION CONSULTANT AGENT - DIAGNOSTIC TEST")
    print("=" * 70)
    
    # 1. Check configuration
    print("\n[1] Checking Configuration...")
    try:
        settings = get_settings()
        print(f"    ✅ Settings loaded")
        print(f"       • API Base URL: {settings.openai_base_url}")
        print(f"       • Model: {settings.openai_model}")
        print(f"       • API Key: {'***' + settings.openai_api_key[-4:] if settings.openai_api_key else 'NOT SET'}")
        print(f"       • Azure Configured: {settings.azure_configured}")
        
        if not settings.azure_configured:
            print(f"    ❌ ERROR: Azure not configured!")
            return False
            
        if not settings.openai_model:
            print(f"    ❌ ERROR: Model not set!")
            return False
            
    except Exception as e:
        print(f"    ❌ Failed to load settings: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    # 2. Initialize Agent
    print("\n[2] Initializing Agent...")
    try:
        agent = SolutionConsultantAgent(settings)
        print(f"    ✅ Agent initialized successfully")
        print(f"       • Model: {agent.model}")
    except Exception as e:
        print(f"    ❌ Failed to initialize agent: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    # 3. Test API Connection
    print("\n[3] Testing API Connection (This may take 10-30 seconds)...")
    try:
        messages = [
            ConsultantMessage(role="user", content="Hi, I need an AI chatbot for support")
        ]
        
        print("    📡 Sending request to Azure OpenAI...")
        response = agent.chat(messages)
        
        if response and len(response) > 10:
            print(f"    ✅ API responded successfully!")
            print(f"       • Response length: {len(response)} characters")
            print(f"       • Response preview:")
            print(f"         {response[:150]}...")
            return True
        else:
            print(f"    ❌ API returned empty or too short response: '{response}'")
            return False
            
    except Exception as e:
        print(f"    ❌ API call failed: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    finally:
        print("\n" + "=" * 70)

def main():
    success = test_agent()
    
    if success:
        print("✅ ALL TESTS PASSED!")
        print("   The Solution Consultant Agent is working correctly.")
        print("   Try it at: http://localhost:5173")
        print("   Navigate to: AI Products > AI Products & Solutions")
    else:
        print("❌ TESTS FAILED")
        print("\n   Troubleshooting steps:")
        print("   1. Check backend/.env has valid OPENAI_MODEL (you have: gpt-4.1-mini ✓)")
        print("   2. Ensure OPENAI_API_KEY is correct")
        print("   3. Verify OPENAI_BASE_URL endpoint is accessible")
        print("   4. Check if Azure OpenAI service is running")
        print("   5. Look at logs above for specific error messages")
    
    print("=" * 70)
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())
