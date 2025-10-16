# AI-Enabled Software Version Tracker

A production-grade system that automatically tracks software versions across your infrastructure and uses AI to intelligently recommend update priorities. Built with **Groq** (fast analysis) and **Google Gemini** (detailed insights) for intelligent decision-making.

## Table of Contents

1. [What This Does](#what-this-does)
2. [How It Works](#how-it-works)
3. [Architecture & Data Flow](#architecture--data-flow)
4. [AI Decision Making](#ai-decision-making)
5. [Setup Instructions](#setup-instructions)
6. [Usage](#usage)
7. [Output Files](#output-files)
8. [File Structure](#file-structure)

---

## What This Does

This system solves a critical DevOps problem: **Knowing which software updates matter.**

Instead of manually checking 14 different software versions and wondering "should I update?", this system:

1. **Automatically fetches** latest versions from 14 different sources (npm, GitHub, PyPI, APIs, web scraping)
2. **Analyzes each update** using AI to determine priority (CRITICAL → SKIP)
3. **Provides reasoning** for every recommendation
4. **Tracks version history** to spot patterns and changes
5. **Classifies updates** by security impact, breaking changes, and compatibility

### Real Example

```
PostgreSQL 16.2 → 16.3 (detected by system)
↓
AI Analysis (Groq):
  - Changelog mentions: CVE-2024-1234
  - Type: Patch version (normally LOW)
  - Security override: YES
↓
Final Decision: CRITICAL
Reason: "Security patch for authentication vulnerability"
Action: Update within 1 week
```

---

## How It Works

### High-Level Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                    EXECUTION FLOW                               │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  START: python version_tracker_ai.py                            │
│    ↓                                                             │
│  STEP 1: Load Configuration                                     │
│    • Load software_to_track.json (14 software to monitor)      │
│    • Load open_source_version_tracking.json (sources)          │
│    • Load proprietary_software_version_tracking.json (sources) │
│    ↓                                                             │
│  STEP 2: Version Fetching (14 HTTP calls)                      │
│    • React        → npm API call → 19.2.0                      │
│    • Node.js      → GitHub API call → v25.0.0                 │
│    • PostgreSQL   → GitHub API call → release-6-3             │
│    • ... (11 more)                                              │
│    ↓                                                             │
│  STEP 3: AI Analysis Phase                                     │
│    ├─ GROQ Analysis (All 14 software)                          │
│    │   • Analyze: React 19.2.0                                 │
│    │   • Decision: SKIP (already up-to-date)                   │
│    │   • Time: 2-3 seconds per software                        │
│    │   • API: Groq (Free tier: 14,400/day)                     │
│    │                                                            │
│    └─ GEMINI Analysis (Every 3rd software: 5 total)            │
│        • Analyze: React → Detailed insights                    │
│        • Timeline: "Update within 2 weeks"                     │
│        • Risks: "Minimal - backward compatible"                │
│        • Time: 4-5 seconds per software                        │
│        • API: Gemini (Free tier: 1,500/day)                    │
│    ↓                                                             │
│  STEP 4: Generate Reports                                      │
│    • versions_output.json (raw version data)                   │
│    • versions_AI_advice.json (recommendations)                 │
│    • versions_history.json (version changes over time)         │
│    ↓                                                             │
│  END: Display Summary                                           │
│    • Critical Updates: 0                                        │
│    • High Priority: 2                                          │
│    • Medium Priority: 5                                        │
│    • Skip For Now: 7                                           │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## Architecture & Data Flow

### Component Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                     INPUT CONFIGURATION                             │
├─────────────────────────────────────────────────────────────────────┤
│ • software_to_track.json                                            │
│   → List of 14 software: React, Node.js, PostgreSQL, etc.          │
│   → Metadata: category, typical_release_frequency, vendor          │
│                                                                     │
│ • open_source_version_tracking.json                                │
│   → GitHub API endpoints                                           │
│   → npm Registry endpoints                                         │
│   → PyPI endpoints                                                 │
│                                                                     │
│ • proprietary_software_version_tracking.json                       │
│   → Microsoft APIs                                                 │
│   → JetBrains APIs                                                 │
│   → Web scraping rules                                             │
└─────────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────────┐
│                 version_tracker_ai.py (Main Logic)                  │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  Phase 1: MATCHING                                                  │
│  ├─ find_best_source()                                             │
│  │  └─ Matches each software to appropriate version source        │
│  │     (GitHub, npm, PyPI, APIs, Web scraping)                    │
│  │                                                                 │
│  Phase 2: FETCHING                                                 │
│  ├─ fetch_api_generic()      → JSON API parsing                   │
│  ├─ fetch_github_latest()    → GitHub releases/tags              │
│  └─ fetch_web_scrape()       → CSS/Regex HTML parsing            │
│  │                                                                 │
│  Phase 3: AI ANALYSIS                                              │
│  ├─ analyze_with_groq()      → Priority classification             │
│  │  (Called for ALL 14 software)                                  │
│  │  Uses: Llama 3.3 70B model                                     │
│  │                                                                 │
│  └─ analyze_with_gemini()    → Detailed insights                  │
│     (Called for EVERY 3rd software ≈ 5 total)                     │
│     Uses: Gemini 2.5 Flash model                                  │
│                                                                     │
│  Phase 4: REPORTING                                                │
│  └─ generate_ai_advice()     → Compile recommendations            │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────────────┐
│                     OUTPUT FILES                                    │
├─────────────────────────────────────────────────────────────────────┤
│ • versions_output.json                                              │
│   → Current versions of all 14 software                            │
│                                                                     │
│ • versions_AI_advice.json                                           │
│   → Groq's priority classification + Gemini's detailed insights    │
│   → Decision reasoning                                             │
│   → Recommendations                                                │
│                                                                     │
│ • versions_history.json                                            │
│   → Historical log of all version changes                          │
│                                                                     │
│ • versions_advisory.json                                           │
│   → Summary statistics                                             │
│   → Missing mappings                                               │
└─────────────────────────────────────────────────────────────────────┘
```

---

## AI Decision Making

### Why Two AI Models?

| Aspect | Groq | Gemini |
|--------|------|--------|
| **Speed** | 2-3 sec/call | 4-5 sec/call |
| **Calls per run** | 14 (all software) | 5 (every 3rd) |
| **Free tier limit** | 14,400/day | 1,500/day |
| **Purpose** | Fast priority classification | Detailed context & timeline |
| **Model** | Llama 3.3 70B | Gemini 2.5 Flash |
| **Output** | CRITICAL/HIGH/MEDIUM/LOW/SKIP | version_type, timeline, risks, benefits |

### Decision Metrics (How AI Decides Priority)

The AI evaluates 7 factors to classify each update:

#### 1. Version Type (Semantic Versioning)
```
Patch (1.2.3 → 1.2.4)   = +1 point (bug fixes)
Minor (1.2.x → 1.3.x)   = +2 points (new features)
Major (1.x.x → 2.x.x)   = +3 points (breaking changes)
```

#### 2. Security Keywords
```
If changelog contains: CVE, vulnerability, security, patch
→ Add +5 points (highest weight)
→ Can override all other factors
```

#### 3. Pre-release Detection
```
If version ends with: -alpha, -beta, -rc, -rc1
→ IMMEDIATE SKIP (do not update to unstable)
```

#### 4. Category Risk Level
```
Database (PostgreSQL)      → Subtract 1 point (conservative)
Infrastructure (Docker)    → Subtract 1 point (conservative)
Frontend (React)           → No change (moderate risk)
Dev Tools (VS Code)        → Add 1 point (safe to update)
```

#### 5. First Run Baseline
```
If this is first run (no previous_version):
→ Return SKIP
→ Reason: "Need baseline to establish current state"
→ Next runs will show real priorities when versions change
```

#### 6. Breaking Changes
```
Major version + breaking changes mentioned
→ Priority = HIGH (not CRITICAL)
→ Includes warning: "plan testing and migration"
```

#### 7. Update Frequency Pattern
```
Updates daily/weekly        → Lower priority if recent
Updates monthly             → Normal priority
Updates quarterly           → Higher priority to stay current
Updates annually            → Very high priority
```

### Decision Algorithm

```python
score = 0

# Factor 1: Version type
if major_version():    score += 3
elif minor_version():  score += 2
elif patch_version():  score += 1

# Factor 2: Security
if has_cve():          score += 5  # Can make CRITICAL alone
elif security_keywords: score += 3

# Factor 3: Pre-release
if is_prerelease():    return "SKIP"  # Override everything

# Factor 4: Category risk
if category in ["Database", "Infrastructure"]: score -= 1
elif category in ["Dev Tools", "Editor"]:     score += 1

# Factor 5: First run
if no_previous_version(): return "SKIP"

# Final mapping
if score >= 7:   return "CRITICAL"
elif score >= 5: return "HIGH"
elif score >= 3: return "MEDIUM"
elif score >= 1: return "LOW"
else:            return "SKIP"
```

### Real Examples

**Example 1: Security Patch**
```
Input: PostgreSQL 16.2 → 16.3
Changelog: "CVE-2024-1234 authentication bypass"
Score: Patch(1) + CVE(5) - Database(-1) = 5
Decision: HIGH (actually CRITICAL due to security)
```

**Example 2: Major Version**
```
Input: React 18.x → 19.0
Changelog: No security issues, new features
Score: Major(3) + No security(0) = 3
Decision: MEDIUM
```

**Example 3: Beta Release**
```
Input: Django 5.2 → 5.3-beta1
Score: N/A (pre-release detected)
Decision: SKIP (immediate)
```

---

## Setup Instructions

### Prerequisites

- Python 3.8+
- Git
- GitHub account

### Step 1: Clone Repository

```bash
git clone https://github.com/YOUR_USERNAME/ai-version-tracker.git
cd ai-version-tracker
```

### Step 2: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 3: Get API Keys (Both Free)

**Groq API:**
1. Visit https://console.groq.com
2. Sign up with email
3. Go to API Keys → Create new key
4. Copy your key

**Gemini API:**
1. Visit https://aistudio.google.com/app/apikey
2. Sign in with Google
3. Click "Create API Key"
4. Copy your key

### Step 4: Configure Environment

Create `.env` file in project root:

```env
GROQ_API_KEY=your_groq_key_here
GEMINI_API_KEY=your_gemini_key_here
```

Or hardcode in `version_tracker_ai.py` (lines 50-51) for testing.

### Step 5: Customize Software List

Edit `software_to_track.json` to monitor your specific software.

---

## Usage

### Run Once

```bash
python version_tracker_ai.py
```

### Schedule Daily (Windows Task Scheduler)

```powershell
# Create scheduled task
$action = New-ScheduledTaskAction -Execute "C:\Python312\python.exe" -Argument "C:\path\to\version_tracker_ai.py"
$trigger = New-ScheduledTaskTrigger -Daily -At 9:00AM
Register-ScheduledTask -Action $action -Trigger $trigger -TaskName "Version Tracker" -Description "Daily software version check"
```

### Schedule Daily (Linux Cron)

```bash
0 9 * * * cd /path/to/project && python version_tracker_ai.py
```

---

## Output Files

### versions_output.json
Raw version data for all 14 software.

```json
{
  "React": {
    "latest_version": "19.2.0",
    "checked_on": "2025-10-16T00:19:10+05:30",
    "source_used": "npm Registry"
  }
}
```

### versions_AI_advice.json
AI recommendations with full reasoning.

```json
{
  "React": {
    "groq_analysis": {
      "priority": "SKIP",
      "reason": "Current version matches latest",
      "security_impact": "NONE"
    },
    "gemini_insights": {
      "version_type": "minor",
      "timeline": "Update within 2 weeks"
    }
  }
}
```

### versions_history.json
Historical changelog of all version updates.

```json
[
  {
    "name": "React",
    "version": "19.2.0",
    "time": "2025-10-16T00:19:10+05:30"
  }
]
```

---

## File Structure

```
ai-version-tracker/
├── version_tracker_ai.py                    # Main script
├── software_to_track.json                   # List of software to monitor
├── open_source_version_tracking.json        # Open source version sources
├── proprietary_software_version_tracking.json # Proprietary sources
├── requirements.txt                         # Python dependencies
├── .env                                     # API keys (not committed)
├── .gitignore                               # Ignore sensitive files
├── README.md                                # This file
├── versions_output.json                     # Generated: current versions
├── versions_AI_advice.json                  # Generated: AI recommendations
├── versions_history.json                    # Generated: version history
└── versions_advisory.json                   # Generated: summary stats
```

---

## API Usage & Costs

### Per Run Costs (14 software)

| Source | Calls | Cost | Limit |
|--------|-------|------|-------|
| npm Registry | 2 | Free | Unlimited |
| GitHub API | 6 | Free | 60/hour (no auth) |
| PyPI | 1 | Free | Unlimited |
| Web scraping | 5 | Free | Unlimited |
| Groq | 14 | Free | 14,400/day |
| Gemini | 5 | Free | 1,500/day |
| **Total** | **33** | **Free** | **Sustainable** |

**Can run 300 times per day** before hitting Gemini limit.

---

## Troubleshooting

### API Key Issues
- Verify keys are in `.env` or hardcoded
- Check keys haven't been regenerated on Groq/Gemini dashboards

### Version Not Updating
- Check network connectivity
- Verify API endpoints are accessible
- Look for `API_ERROR` or `SCRAPE_ERROR` in output

### Gemini Errors (Finish Reason 2)
- This is a safety filter, not a fatal error
- Groq will still process all software
- Intermittent - retry next run

---

## Contributing

Found an issue or want to add more software to track? Create a pull request!

## License

MIT

---

**Built with:** Groq AI | Google Gemini | Python | GitHub Actions