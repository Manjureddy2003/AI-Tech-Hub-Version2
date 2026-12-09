# Solution Consultant Agent - Quick Start & Troubleshooting

## ✅ Quick Test (3 Steps)

### Step 1: Restart Backend with Debug Logging
```powershell
cd backend
set PYTHONUNBUFFERED=1
python -m uvicorn app.main:app --reload --log-level debug
```

**What to look for in the logs:**
```
INFO:app.services.chatbot:Solution Consultant Agent initialized successfully
INFO:app.services.solution_consultant_agent:✅ Solution Consultant Agent initialized with model: gpt-4.1-mini
```

If you see **ERROR** instead, note the error message and check Step 2.

---

### Step 2: Run Diagnostic Test
Open a NEW terminal window in the backend folder:

```powershell
python test_agent.py
```

This will:
- ✅ Verify configuration is loaded
- ✅ Test OpenAI client initialization
- ✅ Send a test message to Azure OpenAI
- 📝 Show the response

**Expected output:**
```
✅ ALL TESTS PASSED!
   The Solution Consultant Agent is working correctly.
```

---

### Step 3: Test in the App
1. Go to `http://localhost:5173`
2. Navigate to **"AI Products"** → **"AI Products & Solutions"**
3. Login if needed
4. Type: `"I want to build an AI chatbot"`
5. Press **Send**

**Expected response (NOT the old one):**
```
"Got it. Which industry or business area is this for?"
```

**Do NOT expect the repetitive old responses anymore!**

---

## 🔧 Configuration Checklist

Before testing, verify:

### .env File (`backend/.env`)
```
OPENAI_BASE_URL="https://empower-openai.openai.azure.com"     ✅ (NO trailing slash)
OPENAI_API_KEY="YOUR_AZURE_OPENAI_API_KEY"                    ✅ (Your Azure key)
OPENAI_MODEL=gpt-4.1-mini                                      ✅ (Your Azure deployment)
```

---

## ❌ Common Issues & Fixes

### Issue 1: Agent Not Responding (Old Logic Still Shows)
**Symptom:** Chat shows "Got it. Which industry..." twice

**Cause:** Agent initialization failed silently

**Fix:**
1. Check backend logs for ERROR messages
2. Run `python test_agent.py` to see what's wrong
3. Verify `.env` values are correct

---

### Issue 2: "401 Unauthorized" Error
**Symptom:** Test shows API call failed

**Cause:** API key is invalid or expired

**Fix:**
1. Verify `OPENAI_API_KEY` in `.env`
2. Sign into Azure Portal
3. Check if key is still valid
4. Regenerate if needed
5. Update `.env` and restart backend

---

### Issue 3: "Model not found" Error
**Symptom:** Error says "gpt-4.1-mini not found"

**Cause:** Deployment doesn't exist in your Azure account

**Fix:**
1. Check Azure Portal for available deployments
2. Your screenshot showed `gpt-4.1-mini` ✓ (exists)
3. Extract the exact deployment name
4. Update `OPENAI_MODEL` in `.env`
5. Restart backend

---

### Issue 4: "Connection refused" or "timeout"
**Symptom:** Can't connect to Azure OpenAI

**Cause:** Endpoint URL is wrong or network issue

**Fix:**
1. Verify `OPENAI_BASE_URL` is exactly: `https://empower-openai.openai.azure.com`
2. Try pinging the endpoint
3. Check firewall/VPN settings
4. Try from a different network

---

## 📊 What Should Happen

### Conversation Flow (Correct Behavior)
```
You:     "I need an AI chatbot"
Agent:   "Got it. Which industry is this for?"     ← Smart follow-up

You:     "E-commerce"
Agent:   "Who will use this solution?"             ← Continues naturally

You:     "Our customers"
Agent:   "What key features do you need?"          ← Still asking intelligently

You:     "24/7 support, recommendations"
Agent:   [SOLUTION PROPOSAL]                       ← Generates proposal
         "Shall we proceed?"

You:     "Yes"
Agent:   [PRICING WITH 3 TIERS]                    ← Shows dynamic pricing!
         • Basic: ₹XXX
         • Standard: ₹XXX
         • Advanced: ₹XXX
```

---

## 🔍 Debugging Tips

### Enable Full Debug Mode
Edit `backend/app/services/solution_consultant_agent.py` and change:
```python
temperature=0.7  # Lower = more consistent, Higher = more creative
max_tokens=800   # Increase for longer responses
```

### Check Conversation History
The agent sees ALL previous messages. If context seems wrong, it's likely responding to an earlier message.

### Test with Different Prompts
```
1. "Hi"                          (Greeting test)
2. "I want to automate resumes"  (Problem discovery)
3. "Yes"                         (Affirmative test)
4. "Too expensive"               (Negotiation test)
```

---

## ✨ Features Verification

After fixing, verify the agent does this:

- [ ] Greets users warmly when they say "Hi"
- [ ] Asks follow-up questions ONE AT A TIME
- [ ] Never repeats the same question twice
- [ ] Remembers what user already said
- [ ] Generates specific solution proposals
- [ ] Shows pricing with 3 tiers (Basic/Standard/Advanced)
- [ ] Handles "Yes", "No", and confusion properly
- [ ] Prices are DIFFERENT (dynamic, not hardcoded)
- [ ] Agent doesn't sound like a form/bot

---

## 📞 Still Having Issues?

1. **Check logs** - The backend logs will tell you exactly what's wrong
2. **Run test_agent.py** - Shows specific error details
3. **Verify Azure credentials** - Most issues are auth-related
4. **Look for ERROR lines** - Not just warnings, actual ERRORS in logs

---

**Quick Commands Reference:**

```powershell
# Start backend with debug
cd backend && python -m uvicorn app.main:app --reload --log-level debug

# Run diagnostics
python test_agent.py

# Start frontend
cd .. && npm run dev

# Access app
http://localhost:5173
```

---

**Your Setup:**
- ✅ Base URL: `https://empower-openai.openai.azure.com`
- ✅ Model: `gpt-4.1-mini` (confirmed in your Azure account)
- ✅ API Key: Set (but maybe expired?)

**Next Step:** Run Step 1 and share the logs if you see ERROR messages!
