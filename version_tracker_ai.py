#!/usr/bin/env python3
"""
version_tracker_ai.py - Enhanced with AI Analysis

PURPOSE: Automatically tracks software versions and uses AI to recommend update priorities.

WORKFLOW:
1. Load software list and version sources from JSON files
2. Fetch latest versions from APIs/websites
3. Use AI (Groq + Gemini) to analyze each version and recommend actions
4. Output results with priority classifications

Requirements:
    pip install requests beautifulsoup4 feedparser python-dateutil groq google-generativeai
    
Environment Variables:
    GROQ_API_KEY - Get free at https://console.groq.com
    GEMINI_API_KEY - Get free at https://aistudio.google.com/app/apikey
"""

import json
import os
import re
import logging
from datetime import datetime
from dateutil import tz
from typing import Any, Dict, List, Optional, Tuple

import requests
import feedparser
from bs4 import BeautifulSoup

# ========== AI LIBRARY IMPORTS ==========
# Try to import Groq (for fast AI analysis)
try:
    from groq import Groq
    GROQ_AVAILABLE = True
except ImportError:
    GROQ_AVAILABLE = False
    logging.warning("Groq not installed. Run: pip install groq")

# Try to import Google Gemini (for detailed insights)
try:
    import google.generativeai as genai
    GEMINI_AVAILABLE = True
except ImportError:
    GEMINI_AVAILABLE = False
    logging.warning("Gemini not installed. Run: pip install google-generativeai")

# ========== FILE CONFIGURATION ==========
SOFTWARE_FILE = "software_to_track.json"              # Input: List of software to monitor
OPEN_SRC_FILE = "open_source_version_tracking.json"   # Input: Open source version sources
PROP_SRC_FILE = "proprietary_software_version_tracking.json"  # Input: Proprietary sources
OUTPUT_FILE = "versions_output.json"                  # Output: Raw version data
HISTORY_FILE = "versions_history.json"                # Output: Version change history
AI_ADVICE_FILE = "versions_AI_advice.json"            # Output: AI recommendations

# ========== SETTINGS ==========
HTTP_TIMEOUT = 12  # Seconds to wait for HTTP requests
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")  # Optional: For higher GitHub API rate limits

# API Keys (hardcoded for testing - move to environment variables in production)
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


# ========== AI INITIALIZATION ==========
# Initialize Groq client (used for EVERY software analysis)
# Groq is FASTER and has HIGHER free tier limits (14,400 requests/day)
groq_client = None
if GROQ_AVAILABLE and GROQ_API_KEY:
    groq_client = Groq(api_key=GROQ_API_KEY)
    logging.info("✓ Groq AI initialized (Primary: Fast priority classification)")

# Initialize Gemini client (used for DETAILED insights on every 3rd software)
# Gemini provides DEEPER analysis but has LOWER free tier limits (1,500 requests/day)
gemini_model = None
if GEMINI_AVAILABLE and GEMINI_API_KEY:
    try:
        genai.configure(api_key=GEMINI_API_KEY)
        
        # Get list of available models to find the correct identifier
        available_models = genai.list_models()
        gemini_flash_models = [m for m in available_models if 'flash' in m.name.lower()]
        
        if gemini_flash_models:
            # Use the first available flash model
            model_to_use = gemini_flash_models[0].name
            gemini_model = genai.GenerativeModel(model_to_use)
            logging.info(f"✓ Gemini AI initialized (Secondary: Detailed insights) using {model_to_use}")
        else:
            # No flash model found, try gemini-pro
            gemini_model = genai.GenerativeModel('gemini-pro')
            logging.info("✓ Gemini AI initialized (Secondary: Detailed insights) using gemini-pro")
    
    except Exception as e:
        logging.error(f"Failed to initialize Gemini: {e}")
        logging.error("Gemini will be skipped. Groq will handle all AI analysis.")
        gemini_model = None


# ========== UTILITY FUNCTIONS ==========

def now_iso_local() -> str:
    """Return current timestamp in ISO format with local timezone."""
    return datetime.now(tz.tzlocal()).isoformat()


def load_json(path: str) -> Optional[dict]:
    """
    Load and parse a JSON file.
    Returns None if file doesn't exist or has invalid JSON.
    """
    if not os.path.exists(path):
        logging.error("File not found: %s", path)
        return None
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


# ========== VERSION FETCHING FUNCTIONS ==========
# These functions retrieve version information from different sources

def fetch_api_generic(endpoint: str, parse_rule: Optional[str] = None) -> str:
    """
    Fetch version from a JSON API endpoint.
    
    API CALL: YES - Makes HTTP request to the endpoint
    
    Args:
        endpoint: API URL (e.g., https://registry.npmjs.org/react)
        parse_rule: Dot notation path to version field (e.g., "dist-tags.latest")
    
    Returns:
        Version string or error message
    """
    try:
        headers = {"User-Agent": "version-tracker/1.0"}
        resp = requests.get(endpoint, headers=headers, timeout=HTTP_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
        
        # If no parse rule specified, try common field names
        if not parse_rule:
            for cand in ("version", "latest", "tag_name"):
                if cand in data:
                    return str(data[cand])
            # Check npm-style dist-tags
            if "dist-tags" in data and isinstance(data["dist-tags"], dict):
                if "latest" in data["dist-tags"]:
                    return str(data["dist-tags"]["latest"])
            # If response is an array, check first element
            if isinstance(data, list) and len(data) > 0:
                first = data[0]
                if isinstance(first, dict):
                    for cand in ("version", "name", "tag_name"):
                        if cand in first:
                            return str(first[cand])
            return json.dumps(data)[:500]
        
        # Parse using dot notation (e.g., "info.version" -> data["info"]["version"])
        parts = parse_rule.split(".")
        v = data
        for p in parts:
            if isinstance(v, dict) and p in v:
                v = v[p]
            elif isinstance(v, list):
                if p.isdigit():
                    idx = int(p)
                    if idx < len(v):
                        v = v[idx]
                    else:
                        return f"PARSE_ERROR: index {p} out of range"
                elif p == "0" or p == "first":
                    v = v[0] if v else None
                else:
                    return f"PARSE_ERROR: '{p}' not applicable to list"
            else:
                return f"PARSE_ERROR: '{p}' not found"
        
        if isinstance(v, (dict, list)):
            return json.dumps(v)[:200]
        return str(v)
    except Exception as e:
        return f"API_ERROR: {e}"


def fetch_github_latest(owner_repo: str) -> str:
    """
    Fetch latest release/tag from GitHub.
    
    API CALL: YES - Makes 1-2 GitHub API requests
    
    Args:
        owner_repo: Repository in format "owner/repo" (e.g., "facebook/react")
    
    Returns:
        Tag name of latest release or error message
    """
    try:
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "version-tracker/1.0"}
        if GITHUB_TOKEN:
            headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
        
        # Try releases API first
        api = f"https://api.github.com/repos/{owner_repo}/releases/latest"
        r = requests.get(api, headers=headers, timeout=HTTP_TIMEOUT)
        
        if r.status_code == 404:
            # No releases found, fallback to tags API
            tags_api = f"https://api.github.com/repos/{owner_repo}/tags"
            rt = requests.get(tags_api, headers=headers, timeout=HTTP_TIMEOUT)
            rt.raise_for_status()
            tags = rt.json()
            if tags:
                return tags[0].get("name") or "GITHUB_TAG_UNKNOWN"
            return "GITHUB_NO_TAGS"
        
        r.raise_for_status()
        data = r.json()
        return data.get("tag_name") or data.get("name") or "GITHUB_NO_TAG"
    except Exception as e:
        return f"GITHUB_ERROR: {e}"


def fetch_web_scrape(url: str, parse_rule: Optional[str] = None) -> str:
    """
    Scrape version from a web page.
    
    API CALL: YES - Makes HTTP request to fetch HTML
    
    Args:
        url: Web page URL
        parse_rule: CSS selector (css:...) or regex pattern (regex:...)
    
    Returns:
        Extracted version string or error message
    """
    try:
        headers = {"User-Agent": "version-tracker/1.0"}
        r = requests.get(url, headers=headers, timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        html = r.text
        
        # If no parse rule, just return page title
        if not parse_rule:
            soup = BeautifulSoup(html, "html.parser")
            return soup.title.string.strip() if soup.title and soup.title.string else "NO_TITLE"
        
        # CSS selector parsing (e.g., "css:.version-number")
        if parse_rule.startswith("css:"):
            sel = parse_rule[len("css:"):].strip()
            soup = BeautifulSoup(html, "html.parser")
            el = soup.select_one(sel)
            return el.get_text(strip=True) if el else f"CSS_NOT_FOUND:{sel}"
        
        # Regex parsing (e.g., "regex:Version (\d+\.\d+)")
        if parse_rule.startswith("regex:"):
            pat = parse_rule[len("regex:"):].strip()
            m = re.search(pat, html, re.I | re.M)
            if not m:
                return f"REGEX_NOT_FOUND:{pat}"
            return m.group(1) if m.groups() else m.group(0)
        
        return f"UNSUPPORTED_PARSE_RULE:{parse_rule}"
    except Exception as e:
        return f"SCRAPE_ERROR: {e}"


# ========== SOURCE MATCHING LOGIC ==========

def find_best_source(sw: Dict[str, Any], 
                     specific_sources: List[Dict[str, Any]], 
                     platform_sources: List[Dict[str, Any]]) -> Tuple[Optional[Dict[str, Any]], str]:
    """
    Match software to appropriate version source using two-tier strategy.
    
    NO API CALL - Just logic to find the right source
    
    TIER 1: Specific sources (tracked_examples)
        - Exact name match: "React" -> React entry with npm endpoint
        - Package ID match: "facebook/react" -> GitHub repo entry
    
    TIER 2: Platform sources (generic registries)
        - PyPI for Python packages
        - npm for JavaScript packages
        - GitHub for owner/repo format
    
    Args:
        sw: Software entry from software_to_track.json
        specific_sources: List of specific version endpoints
        platform_sources: List of generic platforms
    
    Returns:
        Tuple of (matched source dict, tier name)
    """
    name = sw.get("name", "").strip().lower()
    pkg = (sw.get("package_identifier") or "").strip().lower()
    primary_src = (sw.get("primary_source") or "").strip().lower()
    vendor = (sw.get("vendor") or "").strip().lower()
    
    if not name:
        return None, "no_name"
    
    # ===== TIER 1: SPECIFIC SOURCES =====
    # Look for exact matches in tracked_examples
    
    for s in specific_sources:
        src_name = s.get("name", "").strip().lower()
        if src_name == name:
            logging.debug("Matched '%s' via Tier 1: exact name", name)
            return s, "tier1_exact_name"
    
    # Match by package identifier (e.g., "kubernetes/kubernetes")
    if pkg and "/" in pkg and pkg.count("/") == 1:
        for s in specific_sources:
            s_pkg = (s.get("package_identifier") or "").strip().lower()
            if s_pkg == pkg:
                return s, "tier1_package_id"
    
    # ===== TIER 2: PLATFORM SOURCES =====
    # Match to generic registries when no specific source found
    
    if not pkg and not primary_src:
        return None, "no_pkg_or_primary_source"
    
    # Match by primary_source hint
    if primary_src:
        if "pypi" in primary_src:
            for s in platform_sources:
                if "pypi" in s.get("name", "").lower():
                    return s, "tier2_pypi"
        
        if "npm" in primary_src:
            for s in platform_sources:
                if "npm" in s.get("name", "").lower():
                    return s, "tier2_npm"
        
        if "github" in primary_src:
            for s in platform_sources:
                if "github" in s.get("name", "").lower():
                    return s, "tier2_github"
    
    return None, "no_match"


# ========== AI ANALYSIS FUNCTIONS ==========

def analyze_with_groq(software_name: str, version: str, category: str, 
                      vendor: str = "", prev_version: str = "") -> Dict[str, Any]:
    """
    *** GROQ API CALL HAPPENS HERE ***
    
    Fast AI analysis using Groq's Llama 3.3 70B model.
    Called for EVERY software (all 14 in your case).
    
    DECISION METRICS FOR UPDATE PRIORITY:
    
    1. VERSION COMPARISON (if prev_version available):
       - Major change (1.x -> 2.x): Likely HIGH/CRITICAL
       - Minor change (1.1.x -> 1.2.x): Likely MEDIUM
       - Patch change (1.1.1 -> 1.1.2): Likely LOW
    
    2. SECURITY KEYWORDS:
       - If version/changelog mentions CVE, security, vulnerability: CRITICAL
    
    3. RELEASE TYPE:
       - Stable releases: Recommend update
       - Beta/RC/Alpha: Recommend SKIP
    
    4. BREAKING CHANGES:
       - Major version bumps often have breaking changes: HIGH priority but cautious
    
    5. CATEGORY-BASED RISK:
       - Databases/Infrastructure: More cautious (higher testing needed)
       - Dev tools: More aggressive (lower risk)
    
    6. FIRST RUN (no prev_version):
       - Conservative approach: Mark as SKIP or LOW until we have baseline
    
    Args:
        software_name: Name of the software
        version: Latest version detected
        category: Software category (e.g., "Frontend Framework")
        vendor: Vendor name (if proprietary)
        prev_version: Previous version from last run (empty on first run)
    
    Returns:
        Dict with priority, reason, breaking_changes, security_impact, recommendation
    """
    if not groq_client:
        return {"error": "Groq not configured"}
    
    try:
        # Construct prompt for AI analysis
        prompt = f"""Analyze this software version update:

Software: {software_name}
Category: {category}
Vendor: {vendor or "Open Source"}
Current Version: {prev_version or "Unknown (First Check)"}
Latest Version: {version}

DECISION CRITERIA:
- CRITICAL: Security patches, major vulnerabilities, urgent fixes
- HIGH: Major versions with important features, significant improvements
- MEDIUM: Minor versions with new features but no breaking changes
- LOW: Patch versions with small bug fixes
- SKIP: Beta/RC versions, unstable releases, or if current version is unknown

Provide a JSON response with:
1. "priority": CRITICAL/HIGH/MEDIUM/LOW/SKIP
2. "reason": Brief explanation (1 sentence)
3. "breaking_changes": true/false
4. "security_impact": HIGH/MEDIUM/LOW/NONE
5. "recommendation": Short advice (1 sentence)

Respond ONLY with valid JSON, no other text."""

        # *** GROQ API CALL ***
        response = groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",  # 70B parameter model - very capable
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,  # Low temperature for consistent, factual responses
            max_tokens=300    # Enough for structured JSON response
        )
        
        result_text = response.choices[0].message.content.strip()
        
        # Clean up markdown code blocks if present
        if "```json" in result_text:
            result_text = result_text.split("```json")[1].split("```")[0].strip()
        elif "```" in result_text:
            result_text = result_text.split("```")[1].split("```")[0].strip()
        
        return json.loads(result_text)
        
    except Exception as e:
        logging.error(f"Groq analysis failed for {software_name}: {e}")
        return {"error": str(e)}


def analyze_with_gemini(software_name: str, version: str, category: str,
                        typical_frequency: str = "") -> Dict[str, Any]:
    """
    *** GEMINI API CALL HAPPENS HERE ***
    
    Detailed insights using Google's Gemini 1.5 Flash model.
    Called for EVERY 3rd software (to conserve free tier quota).
    
    PURPOSE: Provides more context than Groq:
    - Explains version significance
    - Suggests specific timeline for updates
    - Lists potential risks and benefits
    
    WHY EVERY 3rd?
    - Gemini free tier: 1,500 requests/day (lower than Groq's 14,400)
    - For 14 software, calling every 3rd = ~5 calls
    - Provides sample of detailed insights without exhausting quota
    
    Args:
        software_name: Name of the software
        version: Latest version detected
        category: Software category
        typical_frequency: How often this software usually releases
    
    Returns:
        Dict with version_type, timeline, risks, benefits
    """
    if not gemini_model:
        return {"error": "Gemini not configured"}
    
    try:
        prompt = f"""As a software version tracking expert, analyze this update:

Software: {software_name}
Category: {category}
Latest Version: {version}
Typical Update Frequency: {typical_frequency}

Provide detailed insights on:
1. Version significance (major/minor/patch)
2. Recommended action timeline (e.g., "Update within 2 weeks")
3. Potential risks of updating
4. Key benefits of updating

Respond with valid JSON only, using these exact keys:
- version_type
- timeline
- risks
- benefits

No other text, just JSON."""

        # Configure generation parameters
        generation_config = {
            "temperature": 0.4,       # Slightly higher for more detailed explanations
            "top_p": 0.95,
            "top_k": 40,
            "max_output_tokens": 500,  # More tokens for detailed insights
        }
        
        # *** GEMINI API CALL ***
        response = gemini_model.generate_content(
            prompt,
            generation_config=generation_config
        )
        
        result_text = response.text.strip()
        
        # Clean markdown formatting
        if "```json" in result_text:
            result_text = result_text.split("```json")[1].split("```")[0].strip()
        elif "```" in result_text:
            result_text = result_text.split("```")[1].split("```")[0].strip()
        
        # Remove any text before the JSON object
        json_start = result_text.find('{')
        if json_start > 0:
            result_text = result_text[json_start:]
        
        return json.loads(result_text)
        
    except Exception as e:
        logging.error(f"Gemini analysis failed for {software_name}: {e}")
        return {"error": str(e)}


def generate_ai_advice(results: Dict[str, Any], software_list: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Orchestrate AI analysis for all software.
    
    NO DIRECT API CALLS - Calls analyze_with_groq() and analyze_with_gemini()
    which make the actual API calls.
    
    WORKFLOW:
    1. Load previous versions for comparison
    2. For each software:
       a. Call Groq API for priority classification (ALL software)
       b. Call Gemini API for detailed insights (EVERY 3rd software)
       c. Categorize into priority buckets
    3. Return comprehensive advice JSON
    
    Returns:
        Dict with summary statistics and detailed analysis per software
    """
    
    ai_advice = {
        "generated_on": now_iso_local(),
        "ai_models_used": [],
        "summary": {
            "critical_updates": [],
            "high_priority": [],
            "medium_priority": [],
            "low_priority": [],
            "skip_for_now": []
        },
        "detailed_analysis": {}
    }
    
    # Record which AI models are active
    if groq_client:
        ai_advice["ai_models_used"].append("Groq (Llama 3.3 70B)")
    if gemini_model:
        ai_advice["ai_models_used"].append("Google Gemini 1.5 Flash")
    
    # Load previous run's versions for comparison
    prev_results = {}
    if os.path.exists(OUTPUT_FILE):
        try:
            with open(OUTPUT_FILE, "r", encoding="utf-8") as fh:
                prev_data = json.load(fh)
                for name, data in prev_data.items():
                    if isinstance(data, dict):
                        prev_results[name] = data.get("latest_version", "")
        except Exception:
            pass
    
    # Create lookup table for software metadata
    sw_lookup = {sw.get("name"): sw for sw in software_list}
    
    # Analyze each software
    for software_name, data in results.items():
        if not isinstance(data, dict):
            continue
            
        version = data.get("latest_version", "")
        
        # Skip if version fetch failed
        if any(err in str(version).upper() for err in ["ERROR", "MISSING", "NOT_FOUND"]):
            continue
        
        # Get software metadata
        sw_info = sw_lookup.get(software_name, {})
        category = sw_info.get("category", "Unknown")
        vendor = sw_info.get("vendor", "")
        prev_version = prev_results.get(software_name, "")
        typical_freq = sw_info.get("typical_release_frequency", "")
        
        analysis = {
            "software": software_name,
            "current_version": version,
            "previous_version": prev_version if prev_version else "First check",
            "category": category,
            "groq_analysis": {},
            "gemini_insights": {}
        }
        
        # ===== GROQ ANALYSIS (EVERY SOFTWARE) =====
        if groq_client:
            logging.info(f"🤖 Analyzing {software_name} with Groq...")
            # API CALL HAPPENS INSIDE THIS FUNCTION
            groq_result = analyze_with_groq(
                software_name, version, category, vendor, prev_version
            )
            analysis["groq_analysis"] = groq_result
            
            # Categorize by priority from Groq's response
            priority = groq_result.get("priority", "MEDIUM").upper()
            if "CRITICAL" in priority:
                ai_advice["summary"]["critical_updates"].append(software_name)
            elif "HIGH" in priority:
                ai_advice["summary"]["high_priority"].append(software_name)
            elif "MEDIUM" in priority:
                ai_advice["summary"]["medium_priority"].append(software_name)
            elif "SKIP" in priority:
                ai_advice["summary"]["skip_for_now"].append(software_name)
            else:
                ai_advice["summary"]["low_priority"].append(software_name)
        
        # ===== GEMINI INSIGHTS (EVERY 3rd SOFTWARE) =====
        # Use modulo operator to call Gemini every 3rd item
        if gemini_model and len(ai_advice["detailed_analysis"]) % 3 == 0:
            logging.info(f"🧠 Getting insights for {software_name} from Gemini...")
            # API CALL HAPPENS INSIDE THIS FUNCTION
            gemini_result = analyze_with_gemini(
                software_name, version, category, typical_freq
            )
            analysis["gemini_insights"] = gemini_result
        
        ai_advice["detailed_analysis"][software_name] = analysis
    
    return ai_advice


# ========== MAIN ORCHESTRATION ==========

def run():
    """
    Main execution flow.
    
    STEPS:
    1. Load configuration files (software list + version sources)
    2. Match each software to its version source
    3. Fetch latest versions (API/web scraping)
    4. Generate AI recommendations (Groq + Gemini)
    5. Write output files
    
    API CALLS SUMMARY:
    - Version fetching: 1 call per software (14 calls for 14 software)
    - Groq analysis: 1 call per software (14 calls)
    - Gemini analysis: 1 call per 3 software (~5 calls)
    Total: ~33 API calls per run
    """
    
    # ===== STEP 1: LOAD CONFIGURATION FILES =====
    software_json = load_json(SOFTWARE_FILE)
    if not software_json:
        logging.error("Please provide %s", SOFTWARE_FILE)
        return

    open_src_data = load_json(OPEN_SRC_FILE)
    prop_src_data = load_json(PROP_SRC_FILE)
    
    if not open_src_data or not prop_src_data:
        logging.error("Failed to load source JSON files")
        return
    
    # Separate specific sources from platform sources
    specific_sources = []
    platform_sources = []
    
    if "open_source_version_tracking" in open_src_data:
        osvt = open_src_data["open_source_version_tracking"]
        platform_sources.extend(osvt.get("platforms", []))
        specific_sources.extend(osvt.get("tracked_examples", []))
    
    if "proprietary_software_version_tracking" in prop_src_data:
        psvt = prop_src_data["proprietary_software_version_tracking"]
        platform_sources.extend(psvt.get("sources", []))
        specific_sources.extend(psvt.get("tracked_examples", []))
    
    # Extract software list
    sw_container = software_json.get("software_to_track") or software_json
    open_list = sw_container.get("open_source", []) or []
    prop_list = sw_container.get("proprietary", []) or []
    software_list = open_list + prop_list

    logging.info("Loaded %d software entries", len(software_list))

    # Load previous output for version comparison
    prev_out = {}
    if os.path.exists(OUTPUT_FILE):
        try:
            with open(OUTPUT_FILE, "r", encoding="utf-8") as fh:
                prev_out = json.load(fh)
        except Exception:
            prev_out = {}

    results = {}

    # ===== STEP 2 & 3: MATCH SOURCES AND FETCH VERSIONS =====
    for sw in software_list:
        sname = sw.get("name") or "<unnamed>"
        logging.info("Processing: %s", sname)

        # Find appropriate version source
        src, tier = find_best_source(sw, specific_sources, platform_sources)
        
        if not src:
            logging.warning("No source found for '%s'", sname)
            results[sname] = {
                "latest_version": "MISSING_SOURCE_MAPPING", 
                "checked_on": now_iso_local(),
                "match_tier": tier
            }
            continue

        # Determine access method
        access_raw = (src.get("access_method") or "").lower()
        uses_api = "api" in access_raw
        
        src_url = src.get("endpoint") or src.get("url") or ""
        parse_rule = (src.get("parse_rule") or src.get("version_location") or 
                     src.get("json_path") or None)
        
        pkgid = (sw.get("package_identifier") or "").strip()
        auto_endpoint = None
        
        # Auto-construct endpoints for platform sources
        if tier.startswith("tier2") and pkgid:
            src_name_lower = src.get("name", "").lower()
            
            if "pypi" in src_name_lower:
                auto_endpoint = f"https://pypi.org/pypi/{pkgid}/json"
                parse_rule = "info.version"
                uses_api = True
            elif "npm" in src_name_lower:
                auto_endpoint = f"https://registry.npmjs.org/{pkgid}"
                parse_rule = "dist-tags.latest"
                uses_api = True
            elif "github" in src_name_lower and "/" in pkgid:
                auto_endpoint = f"https://api.github.com/repos/{pkgid}/releases/latest"
                parse_rule = "tag_name"
                uses_api = True
        
        src_url_to_use = auto_endpoint or src_url
        
        if not src_url_to_use:
            results[sname] = {
                "latest_version": "SOURCE_MISSING_URL", 
                "checked_on": now_iso_local()
            }
            continue

        # Fetch version based on source type
        version_value = None
        is_github = "github.com" in src_url_to_use.lower()
        
        # *** VERSION FETCH API CALLS HAPPEN HERE ***
        if uses_api or auto_endpoint:
            if is_github and "/" in pkgid:
                version_value = fetch_github_latest(pkgid)  # GitHub API call
            else:
                version_value = fetch_api_generic(src_url_to_use, parse_rule)  # Generic API call
        else:
            version_value = fetch_web_scrape(src_url_to_use, parse_rule)  # Web scraping

        results[sname] = {
            "latest_version": version_value,
            "checked_on": now_iso_local(),
            "source_used": src.get("name", "unknown"),
            "source_url": src_url_to_use
        }

        # Update version history if changed
        prev = prev_out.get(sname, {}).get("latest_version")
        if prev != version_value:
            try:
                hist = []
                if os.path.exists(HISTORY_FILE):
                    with open(HISTORY_FILE, "r") as fh:
                        hist = json.load(fh)
                hist.append({
                    "name": sname, 
                    "version": version_value, 
                    "time": now_iso_local()
                })
                with open(HISTORY_FILE, "w") as fh:
                    json.dump(hist, fh, indent=2)
            except Exception as e:
                logging.warning(f"History update failed: {e}")

    # ===== STEP 4: WRITE VERSION OUTPUT =====
    with open(OUTPUT_FILE, "w") as fh:
        json.dump(results, fh, indent=2)
    logging.info("✓ Wrote %s", OUTPUT_FILE)

    # ===== STEP 5: GENERATE AI RECOMMENDATIONS =====
    if groq_client or gemini_model:
        logging.info("🤖 Generating AI advice...")
        # AI API CALLS HAPPEN INSIDE THIS FUNCTION
        # - Groq: Called for ALL software
        # - Gemini: Called for every 3rd software
        ai_advice = generate_ai_advice(results, software_list)
        
        with open(AI_ADVICE_FILE, "w") as fh:
            json.dump(ai_advice, fh, indent=2)
        
        logging.info("✓ Wrote %s", AI_ADVICE_FILE)
        
        # Print summary to console
        print("\n" + "="*60)
        print("🤖 AI ANALYSIS SUMMARY")
        print("="*60)
        print(f"Critical Updates: {len(ai_advice['summary']['critical_updates'])}")
        for sw in ai_advice['summary']['critical_updates']:
            print(f"  🔴 {sw}")
        
        print(f"\nHigh Priority: {len(ai_advice['summary']['high_priority'])}")
        for sw in ai_advice['summary']['high_priority']:
            print(f"  🟠 {sw}")
        
        print(f"\nMedium Priority: {len(ai_advice['summary']['medium_priority'])}")
        for sw in ai_advice['summary']['medium_priority']:
            print(f"  🟡 {sw}")
        
        print(f"\nLow Priority: {len(ai_advice['summary']['low_priority'])}")
        for sw in ai_advice['summary']['low_priority']:
            print(f"  🟢 {sw}")
        
        print(f"\nSkip For Now: {len(ai_advice['summary']['skip_for_now'])}")
        for sw in ai_advice['summary']['skip_for_now']:
            print(f"  ⚪ {sw}")
        
        print("="*60)
        print(f"\n📄 Detailed analysis saved to: {AI_ADVICE_FILE}")
        print(f"💡 Review the JSON file to see AI reasoning for each recommendation")
        print("="*60 + "\n")
    else:
        logging.warning("⚠ No AI providers configured. Set GROQ_API_KEY or GEMINI_API_KEY")

    return results


if __name__ == "__main__":
    """
    Entry point when running the script directly.
    
    TOTAL API CALLS PER RUN (for 14 software):
    ✓ Version fetching: 14 calls (1 per software)
    ✓ Groq analysis: 14 calls (all software)
    ✓ Gemini analysis: ~5 calls (every 3rd software)
    ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    TOTAL: ~33 API calls
    
    FREE TIER LIMITS:
    ✓ Groq: 14,400 requests/day → Can run 1,028 times/day
    ✓ Gemini: 1,500 requests/day → Can run 300 times/day
    ✓ BOTTLENECK: Gemini (limits to 300 runs/day)
    
    RECOMMENDED USAGE:
    - Run once per day for monitoring
    - Run on-demand before major deployments
    - Schedule as cron job: 0 9 * * * python version_tracker_ai.py
    """
    run()