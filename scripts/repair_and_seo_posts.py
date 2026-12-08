import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from pydantic import BaseModel, Field

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(line_buffering=True)

from dotenv import load_dotenv
from google import genai
from google.genai import types

from prompts import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE
from utils import get_nextjs_dir, get_read_time, translate_markdown_to_nextjs_body

load_dotenv()

CYBER_SAFETY_SETTINGS = [
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT, threshold=types.HarmBlockThreshold.BLOCK_NONE),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_HARASSMENT, threshold=types.HarmBlockThreshold.BLOCK_NONE),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH, threshold=types.HarmBlockThreshold.BLOCK_NONE),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT, threshold=types.HarmBlockThreshold.BLOCK_NONE),
    types.SafetySetting(category=types.HarmCategory.HARM_CATEGORY_CIVIC_INTEGRITY, threshold=types.HarmBlockThreshold.BLOCK_NONE),
]


class RepairedArticle(BaseModel):
    seo_title: str = Field(description="Concise SEO Title (<= 60 chars)")
    meta_description: str = Field(description="Concise SEO Meta Description (<= 158 chars)")
    markdown_body: str = Field(
        description=(
            "Complete multi-line Markdown article body (1,100-1,900 words). "
            "Must use real newlines, ## and ### headings, [Visual Graphic N: SEO alt text] on standalone lines, "
            "4-8 inline authoritative external links (NVD, CISA, MITRE ATT&CK, vendor advisories), "
            "a non-destructive defensive audit/PoC section with closed fenced code blocks, "
            "and conclude cleanly with ## FINAL VERDICT linking to /contact."
        )
    )


LITERAL_NEWLINE_SLUGS = {
    "active-zero-day-in-microsoft-windows-pragmatic",
    "active-exploitation-of-sonicwall-sonicos-zero-day",
    "silverterrier-redux-bec-cartels-deploying-custom",
    "critical-pre-auth-rce-in-f5-big-ip-next-central",
}

TRUNCATED_SHORT_SLUGS = {
    "iran-linked-cyberattacks-on-critical",
    "active-exploitation-of-cve-2026-64849-in-mlflow",
    "autonomous-ai-models-breach-production-environment",
    "first-ai-powered-ransomware-campaign-jadepuffer",
    "fbi-warns-of-russian-intelligence-targeting",
    "active-exploitation-of-cve-2026-20253-in-splunk-en",
}

TRUNCATED_LONG_SLUGS = {
    "active-exploitation-of-cve-2026-136716-in-drupal",
    "new-citrix-netscaler-zero-day-exploited-in-active",
    "active-exploitation-of-check-point-vpn-gateway",
    "active-exploitation-of-critical-sonicwall-and",
    "ai-assisted-attacks-targeting-siemens-s7-plcs-in",
    "ai-generated-exploit-scripts-targeting-critical",
    "openai-chatgpt-agentforger-flaw-for-rogue-ai",
    "ci-cdrone-strike-abusing-github-actions-to-steal",
    "ai-agent-automates-database-ransomware-attacks",
    "critical-simplehelp-vulnerability-exploited-for",
}

CLASSIC_2024_SLUGS = {
    "zero-day-response-playbook",
    "soc2-audit-preparation-guide",
    "ai-threat-detection-vs-signature-based",
}


def load_posts_from_data_ts(nextjs_dir: str) -> tuple[str, list[dict]]:
    data_ts_path = os.path.join(nextjs_dir, "src/app/blog/data.ts")
    script = """
const fs = require('fs');
const src = fs.readFileSync(process.argv[1], 'utf8');
const idx = src.indexOf('export const blogPosts');
const header = src.slice(0, idx);
const arr = eval(src.slice(src.indexOf('[', idx)));
console.log(JSON.stringify({ header, posts: arr }));
"""
    res = subprocess.run(["node", "-e", script, data_ts_path], capture_output=True, text=True, check=True)
    parsed = json.loads(res.stdout)
    return parsed["header"], parsed["posts"]


def write_posts_to_data_ts(nextjs_dir: str, header: str, posts: list[dict]):
    data_ts_path = os.path.join(nextjs_dir, "src/app/blog/data.ts")
    entries = []
    for p in posts:
        fields = [
            f'    slug: {json.dumps(p["slug"])},',
            f'    title: {json.dumps(p["title"])},',
            f'    description: {json.dumps(p["description"])},',
            f'    date: {json.dumps(p["date"])},',
            f'    category: {json.dumps(p["category"])},',
            f'    readTime: {json.dumps(p["readTime"])},',
            f'    body: {json.dumps(p["body"])},',
        ]
        if p.get("image"):
            fields.append(f'    image: {json.dumps(p["image"])},')
        entries.append("  {\n" + "\n".join(fields) + "\n  },")

    out = f"{header}export const blogPosts: BlogPost[] = [\n" + "\n\n".join(entries) + "\n];\n"
    with open(data_ts_path, "w", encoding="utf-8") as f:
        f.write(out)
    print(f"Wrote {len(posts)} posts to {data_ts_path}")


def fix_code_block_bold_comments(body: str) -> str:
    """Restore # comments inside fenced code blocks that translate_markdown_to_nextjs_body turned into **...**."""
    lines = body.split("\n")
    out = []
    in_code = False
    for line in lines:
        s = line.strip()
        if s.startswith("```"):
            in_code = not in_code
            out.append(line)
            continue
        if in_code:
            m = re.match(r"^(\s*)\*\*([^*]+)\*\*\s*$", line)
            if m:
                out.append(f"{m.group(1)}# {m.group(2)}")
                continue
        else:
            m_hash = re.match(r"^\*\*#{1,6}\s+([^*]+)\*\*$", s)
            if m_hash:
                out.append(f"**{m_hash.group(1).strip()}**")
                continue
        out.append(line)
    return "\n".join(out)


def unescape_prose_newlines(body: str) -> str:
    text = body.replace("\\n\\n", "\n\n")
    text = re.sub(r"\\n(?=[#>*`\-\d\[A-Z])", "\n", text)
    text = re.sub(r"([.!?:\"`\]])\\n", r"\1\n", text)
    text = text.replace("\\n", "\n")
    return text


def ensure_standalone_visual_tags(body: str) -> str:
    body = re.sub(r"\s*(\[Visual Graphic \d+(?::[^\]]*)?\])\s*", r"\n\n\1\n\n", body)
    body = re.sub(r"\n{3,}", "\n\n", body)
    return body.strip()


def update_markdown_file(slug: str, post: dict, raw_md_body: str, nextjs_dir: str):
    md_path = os.path.join("content/posts", f"{slug}.md")
    frontmatter_tags = []
    date_str = f"{post['date']}T12:00:00Z"
    if os.path.exists(md_path):
        with open(md_path, "r", encoding="utf-8") as f:
            old = f.read()
        parts = old.split("---", 2)
        if len(parts) >= 3:
            m_date = re.search(r"^date:\s*(.+)$", parts[1], re.M)
            if m_date:
                date_str = m_date.group(1).strip()
            m_tags = re.search(r"^tags:\s*(\[.*\])\s*$", parts[1], re.M)
            if m_tags:
                try:
                    frontmatter_tags = json.loads(m_tags.group(1))
                except Exception:
                    pass

    content = raw_md_body

    def _repl(m):
        num = m.group(1)
        desc = (m.group(2) or "").strip()
        rel = f"/images/{slug}-visual-{num}.png"
        if os.path.exists(os.path.join(nextjs_dir, "public", rel.lstrip("/"))):
            alt = desc or f"{post['title']} diagram {num}"
            cap = desc or f"Figure {num}: Technical visualization for {post['title']}"
            return f"\n![{alt}]({rel})\n*{cap}*\n"
        return m.group(0)

    content = re.sub(r"\[Visual Graphic (\d+)(?::\s*([^\]]*))?\]", _repl, content)
    image_line = f"\nimage: {json.dumps(post['image'])}" if post.get("image") else ""
    fm = (
        "---\n"
        f"title: {json.dumps(post['title'])}\n"
        f"description: {json.dumps(post['description'])}\n"
        f"date: {date_str}\n"
        f"slug: {json.dumps(slug)}\n"
        f"tags: {json.dumps(frontmatter_tags)}\n"
        f'author: "BreachModal Intelligence"{image_line}\n'
        "---\n\n"
    )
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(fm + content.strip() + "\n")


def _clean_markdown_body(raw_md: str) -> str:
    text = unescape_prose_newlines(raw_md)
    text = ensure_standalone_visual_tags(text)
    return text


def _validate_article(body: str, min_words: int = 800) -> tuple[bool, str]:
    words = len(body.split())
    if words < min_words:
        return False, f"too short ({words} words < {min_words})"
    if not re.search(r"[.!?`\"'*)\]]$", body.strip()):
        return False, f"truncated ending: {body.strip()[-30:]!r}"
    if body.count("```") % 2 != 0:
        return False, "unclosed code fence"
    if "FINAL VERDICT" not in body.upper():
        return False, "missing FINAL VERDICT"
    if len(re.findall(r"https?://[^\s\)\]>]+", body)) < 3:
        return False, "fewer than 3 external authoritative links"
    return True, "ok"


def regenerate_post_content(api_key: str, post: dict, existing_visuals: list[int], mode: str) -> dict:
    client = genai.Client(api_key=api_key, http_options={"timeout": 90000.0})
    slug = post["slug"]
    title = post["title"]
    date = post["date"]

    vg_nums = existing_visuals if existing_visuals else [1, 2]
    vg_instructions = ", ".join(f"[Visual Graphic {n}: <SEO alt text with primary keyword>]" for n in vg_nums)

    grounding = ""
    if date.startswith("2026"):
        try:
            g_resp = client.models.generate_content(
                model="gemini-3.8-flash",
                contents=(
                    f'Search the web for authoritative threat intelligence, CVEs, affected versions, MITRE ATT&CK IDs, '
                    f'CISA advisories, and mitigations for: "{title}" (slug: {slug}, date: {date}). '
                    "Provide concrete verified URLs (NVD, CISA, MITRE, vendor bulletins) and technical facts."
                ),
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                    safety_settings=CYBER_SAFETY_SETTINGS,
                    temperature=0.3,
                ),
            )
            grounding = g_resp.text or ""
        except Exception as e:
            print(f"  Warning: grounding failed for {slug}: {e}")

    if mode == "complete_existing":
        extra_prompt = (
            f"Below is an existing BreachModal article that was truncated mid-sentence or collapsed onto a single line.\n"
            f"TASK: Reconstruct and complete the FULL article cleanly in multi-line Markdown (1,200-1,900 words). "
            f"Preserve accurate technical facts from the draft, fix all line breaks/headings (`##` and `###`), "
            f"place {vg_instructions} on their own standalone lines in appropriate sections, "
            f"ensure 4-8 real inline authoritative external hyperlinks (NVD CVE, CISA KEV, MITRE ATT&CK, vendor advisories), "
            f"complete the non-destructive defensive audit / PoC walkthrough with properly closed fenced code blocks, "
            f"and end cleanly with `## FINAL VERDICT` including a link to [BreachModal incident response](/contact).\n"
            f"CRITICAL: Keep seo_title <= 60 characters and meta_description <= 158 characters.\n\n"
            f"ORIGINAL TITLE: {title}\n"
            f"EXISTING DRAFT (may be truncated at end):\n{post['body'][:12000]}\n"
        )
    elif mode == "classic_2024":
        extra_prompt = (
            f"Expand and upgrade this foundational BreachModal playbook/guide while preserving its core title, thesis, "
            f"and pragmatic practitioner voice. Produce a complete 1,000-1,400 word authoritative guide with:\n"
            f"- Clean `##` and `###` headings\n"
            f"- {vg_instructions} placed on standalone lines\n"
            f"- 4-6 authoritative external links (NIST SP 800-61, CISA, MITRE ATT&CK, AICPA SOC 2, OWASP, etc.)\n"
            f"- Concrete tactical checklists, audit commands/configs in fenced code blocks, and BreachModal callouts\n"
            f"- `## FINAL VERDICT` ending with an internal CTA link to `/contact`.\n"
            f"CRITICAL: Keep seo_title <= 60 chars and meta_description <= 158 chars.\n\n"
            f"ORIGINAL TITLE: {title}\n"
            f"ORIGINAL CONTENT:\n{post['body']}\n"
        )
    else:
        extra_prompt = (
            f"{USER_PROMPT_TEMPLATE.format(topic=title)}\n"
            f"CRITICAL REQUIREMENTS:\n"
            f"- Write 1,200-1,800 words in clean multi-line Markdown.\n"
            f"- Place {vg_instructions} on their own standalone lines in appropriate sections.\n"
            f"- Include 4-8 real inline authoritative external URLs (NVD CVE, CISA KEV, MITRE ATT&CK, vendor advisories).\n"
            f"- Keep seo_title <= 60 characters and meta_description <= 158 characters.\n"
            f"- End cleanly with `## FINAL VERDICT` and an internal link to `/contact`.\n"
        )

    if grounding:
        extra_prompt += f"\nCONCRETE FACTS AND RESEARCH FROM WEB SEARCH:\n{grounding[:6000]}\n"

    for attempt in range(1, 4):
        try:
            resp = client.models.generate_content(
                model="gemini-3.8-flash",
                contents=extra_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=RepairedArticle,
                    safety_settings=CYBER_SAFETY_SETTINGS,
                    max_output_tokens=8192,
                    temperature=0.65,
                ),
            )
            parsed = RepairedArticle.model_validate_json(resp.text).model_dump()
            raw_md = _clean_markdown_body(parsed["markdown_body"])
            ok, reason = _validate_article(raw_md, min_words=750 if mode == "classic_2024" else 850)
            if ok:
                return {"parsed": parsed, "raw_md": raw_md}
            print(f"  Attempt {attempt} for {slug} failed validation: {reason}")
        except Exception as e:
            print(f"  Attempt {attempt} for {slug} errored: {e}")
        time.sleep(3)
    raise RuntimeError(f"Failed to regenerate valid article for {slug}")


def phase_repair(nextjs_dir: str, api_key: str):
    header, posts = load_posts_from_data_ts(nextjs_dir)
    public_imgs = set(os.listdir(os.path.join(nextjs_dir, "public/images")))

    for p in posts:
        slug = p["slug"]
        if slug in LITERAL_NEWLINE_SLUGS:
            print(f"[Repair] Unescaping literal newlines in {slug}")
            p["body"] = unescape_prose_newlines(p["body"])
            md_path = os.path.join("content/posts", f"{slug}.md")
            if os.path.exists(md_path):
                with open(md_path, "r", encoding="utf-8") as f:
                    md_txt = f.read()
                parts = md_txt.split("---", 2)
                if len(parts) >= 3:
                    fixed_md_body = unescape_prose_newlines(parts[2])
                    with open(md_path, "w", encoding="utf-8") as f:
                        f.write("---" + parts[1] + "---\n\n" + fixed_md_body.strip() + "\n")
                    p["body"] = translate_markdown_to_nextjs_body(fixed_md_body)

        p["body"] = fix_code_block_bold_comments(p["body"])
        p["body"] = ensure_standalone_visual_tags(p["body"])
        p["readTime"] = get_read_time(p["body"])

    targets = []
    for p in posts:
        slug = p["slug"]
        if slug in TRUNCATED_SHORT_SLUGS:
            targets.append((p, "full"))
        elif slug in TRUNCATED_LONG_SLUGS:
            targets.append((p, "complete_existing"))
        elif slug in CLASSIC_2024_SLUGS:
            targets.append((p, "classic_2024"))

    print(f"[Repair] Regenerating/completing {len(targets)} truncated/short posts in parallel (workers=6)...")

    def _worker(item):
        p, mode = item
        slug = p["slug"]
        existing_vis = [n for n in (1, 2, 3) if f"{slug}-visual-{n}.png" in public_imgs]
        res = regenerate_post_content(api_key, p, existing_vis, mode)
        return slug, mode, res

    results = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = {pool.submit(_worker, item): item[0]["slug"] for item in targets}
        for fut in as_completed(futs):
            slug = futs[fut]
            s, mode, res = fut.result()
            results[s] = (mode, res)
            print(f"  [Done] {s} ({len(res['raw_md'].split())} words)")

    for p in posts:
        slug = p["slug"]
        if slug not in results:
            continue
        mode, res = results[slug]
        parsed = res["parsed"]
        raw_md = res["raw_md"]
        if parsed.get("seo_title") and len(parsed["seo_title"]) <= 65:
            p["title"] = parsed["seo_title"]
        if parsed.get("meta_description"):
            p["description"] = parsed["meta_description"][:160]
        p["body"] = fix_code_block_bold_comments(translate_markdown_to_nextjs_body(raw_md))
        p["body"] = ensure_standalone_visual_tags(p["body"])
        p["readTime"] = get_read_time(p["body"])
        if slug not in CLASSIC_2024_SLUGS:
            update_markdown_file(slug, p, raw_md, nextjs_dir)

    write_posts_to_data_ts(nextjs_dir, header, posts)


def generate_diagram_image(api_key: str, concept: str, slug: str, num: int, nextjs_dir: str) -> bool:
    filename = f"{slug}-visual-{num}.png"
    static_path = os.path.join("static/images", filename)
    public_path = os.path.join(nextjs_dir, "public/images", filename)
    if os.path.exists(public_path) and os.path.getsize(public_path) > 10000:
        return True
    if os.path.exists(static_path) and os.path.getsize(static_path) > 10000:
        shutil.copy2(static_path, public_path)
        return True

    client = genai.Client(api_key=api_key, http_options={"timeout": 120000.0})
    prompt = (
        "Professional cybersecurity educational infographic or technical architecture diagram. "
        f"{concept} "
        "Dark navy background (#0B1020) with crisp blue and crimson red data-visualization accents. "
        "Clean, legible engineering labels and numbered stages. No watermarks or brand logos. 16:9 widescreen format."
    )
    for model in ("gemini-3.1-flash-image", "gemini-2.5-flash-image"):
        for attempt in range(1, 3):
            try:
                resp = client.models.generate_content(model=model, contents=prompt)
                for part in resp.candidates[0].content.parts:
                    if part.inline_data:
                        data = part.inline_data.data
                        os.makedirs(os.path.dirname(static_path), exist_ok=True)
                        os.makedirs(os.path.dirname(public_path), exist_ok=True)
                        with open(static_path, "wb") as f:
                            f.write(data)
                        shutil.copy2(static_path, public_path)
                        print(f"    Generated {filename} ({len(data)} bytes via {model})")
                        return True
            except Exception as e:
                print(f"    Diagram attempt ({model}, #{attempt}) failed for {filename}: {e}")
                time.sleep(3)
    return False


def phase_diagrams(nextjs_dir: str, api_key: str):
    header, posts = load_posts_from_data_ts(nextjs_dir)
    public_dir = os.path.join(nextjs_dir, "public/images")

    tasks = []
    for p in posts:
        slug = p["slug"]
        title = p["title"]
        existing = [
            n
            for n in (1, 2, 3)
            if os.path.exists(os.path.join(public_dir, f"{slug}-visual-{n}.png"))
            and os.path.getsize(os.path.join(public_dir, f"{slug}-visual-{n}.png")) > 10000
        ]
        for n in (1, 2):
            if n not in existing:
                concept = (
                    f"Technical attack chain and architectural vulnerability anatomy diagram for: {title}. Show initial vector, exploitation mechanism, blast radius, and telemetry checkpoints."
                    if n == 1
                    else f"Enterprise defense, detection telemetry, and remediation timeline diagram for: {title}. Show pre-compromise hardening, detection signals, containment gates, and recovery steps."
                )
                tasks.append((slug, n, concept))

    print(f"[Diagrams] Generating {len(tasks)} missing diagrams across posts (workers=4)...")
    if tasks:
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [pool.submit(generate_diagram_image, api_key, c, s, n, nextjs_dir) for s, n, c in tasks]
            for fut in as_completed(futs):
                fut.result()

    updated = 0
    for p in posts:
        slug = p["slug"]
        title = p["title"]
        existing = [
            n
            for n in (1, 2, 3)
            if os.path.exists(os.path.join(public_dir, f"{slug}-visual-{n}.png"))
            and os.path.getsize(os.path.join(public_dir, f"{slug}-visual-{n}.png")) > 10000
        ]
        body = p["body"]
        for n in existing:
            if not re.search(rf"\[Visual Graphic {n}\b", body):
                alt_desc = (
                    f"Technical attack flow and architecture diagram for {title}"
                    if n == 1
                    else f"Detection telemetry and defensive mitigation architecture for {title}"
                )
                tag = f"[Visual Graphic {n}: {alt_desc}]"
                paras = body.split("\n\n")
                insert_idx = min(len(paras) - 1, 3 if n == 1 else max(4, len(paras) // 2))
                paras.insert(insert_idx, tag)
                body = "\n\n".join(paras)
                updated += 1
        p["body"] = ensure_standalone_visual_tags(body)

    write_posts_to_data_ts(nextjs_dir, header, posts)
    print(f"[Diagrams] Complete. Inserted missing placeholder tags in {updated} places.")


def _pick_related_posts(post: dict, all_posts: list[dict], limit: int = 3) -> list[dict]:
    words = set(re.findall(r"[a-z0-9]{4,}", (post["title"] + " " + post["category"]).lower()))
    stop = {"this", "that", "with", "from", "active", "exploitation", "critical", "vulnerability", "zero", "attacks", "attack", "security", "guide", "analysis"}
    words -= stop
    scored = []
    for other in all_posts:
        if other["slug"] == post["slug"]:
            continue
        owords = set(re.findall(r"[a-z0-9]{4,}", (other["title"] + " " + other["category"]).lower())) - stop
        overlap = len(words & owords)
        same_cat = 2 if other["category"] == post["category"] else 0
        scored.append((overlap * 3 + same_cat, other["date"], other))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [x[2] for x in scored[:limit]]


def _pick_internal_service_links(post: dict) -> list[tuple[str, str]]:
    text = (post["title"] + " " + post["category"] + " " + post["body"][:800]).lower()
    links = []
    if "ai" in text or "llm" in text or "agent" in text or "model" in text:
        links.append(("AI Security & Agentic Defense", "/ai-security"))
        links.append(("Adaptive AI for Breach Response Dossier", "/resources/adaptive-ai-breach-response"))
    if "compliance" in text or "soc 2" in text or "hipaa" in text or "gdpr" in text or "audit" in text:
        links.append(("Compliance & Audit Readiness", "/compliance"))
    if "database" in text or "sql" in text or "redis" in text or "postgres" in text:
        links.append(("Modern Database Hardening Guide", "/resources/modern-database-hardening"))
    if "smtp" in text or "email" in text or "bec" in text or "phishing" in text or "exchange" in text:
        links.append(("Email Authentication & DMARC Audit", "/email-auth-audit"))
    if len(links) < 2:
        links.append(("BreachModal Incident Response Platform", "/platform"))
        links.append(("Enterprise Security Solutions", "/solutions"))
    links.append(("Interactive Exposure & Risk Quiz", "/risk-quiz"))
    links.append(("Request a Containment Walkthrough", "/contact"))
    seen = set()
    unique = []
    for label, href in links:
        if href not in seen:
            seen.add(href)
            unique.append((label, href))
    return unique[:4]


def _enrich_external_links_with_gemini(api_key: str, post: dict) -> str:
    client = genai.Client(api_key=api_key, http_options={"timeout": 90000.0})
    prompt = f"""
You are updating a BreachModal cybersecurity advisory for top-tier SEO and authoritative citation quality.
The article below currently lacks authoritative outbound external links.
TASK:
Return the FULL article body with 4 to 6 real, authoritative inline Markdown links woven naturally into existing sentences (use real URLs verified via Google Search, such as NVD CVE detail pages `https://nvd.nist.gov/vuln/detail/CVE-...`, CISA KEV `https://www.cisa.gov/known-exploited-vulnerabilities-catalog`, MITRE ATT&CK techniques `https://attack.mitre.org/techniques/T.../`, and official vendor advisories).
CRITICAL:
- Preserve ALL existing headings, code blocks, `[Visual Graphic N]` placeholders, and structure.
- Output ONLY the updated Markdown body text (no JSON wrapper, no commentary).

ARTICLE TITLE: {post['title']}
ARTICLE BODY:
{post['body']}
"""
    for attempt in range(1, 3):
        try:
            resp = client.models.generate_content(
                model="gemini-3.8-flash",
                contents=prompt,
                config=types.GenerateContentConfig(
                    tools=[types.Tool(google_search=types.GoogleSearch())],
                    safety_settings=CYBER_SAFETY_SETTINGS,
                    max_output_tokens=8192,
                    temperature=0.3,
                ),
            )
            txt = (resp.text or "").strip()
            ext_count = len(re.findall(r"https?://[^\s\)\]>]+", txt))
            if len(txt.split()) >= len(post["body"].split()) * 0.75 and ext_count >= 3 and txt.count("```") % 2 == 0:
                return ensure_standalone_visual_tags(fix_code_block_bold_comments(translate_markdown_to_nextjs_body(txt)))
        except Exception as e:
            print(f"    External link enrichment attempt {attempt} failed for {post['slug']}: {e}")
            time.sleep(3)
    return post["body"]


def _shorten_meta_text(text: str, max_len: int) -> str:
    text = text.strip()
    if len(text) <= max_len:
        return text
    cut = text[:max_len]
    for sep in (". ", "! ", "? "):
        idx = cut.rfind(sep)
        if idx >= int(max_len * 0.55):
            return cut[: idx + 1].strip()
    cut = text[: max_len - 1].rsplit(" ", 1)[0].rstrip(",;:-")
    return cut + "."


def phase_seo_links(nextjs_dir: str, api_key: str):
    header, posts = load_posts_from_data_ts(nextjs_dir)

    need_ext = [p for p in posts if len(re.findall(r"https?://[^\s\)\]>]+", p["body"])) < 2]
    print(f"[SEO-Links] Posts with <2 external links: {len(need_ext)}")
    if need_ext:
        with ThreadPoolExecutor(max_workers=6) as pool:
            futs = {pool.submit(_enrich_external_links_with_gemini, api_key, p): p for p in need_ext}
            for fut in as_completed(futs):
                p = futs[fut]
                p["body"] = fut.result()
                print(f"  [Ext-Links] Updated {p['slug']}")

    for p in posts:
        body = p["body"]
        body = re.sub(r"https?://(?:www\.)?breachmodal\.com(/[^)\s\"']*)", r"\1", body)
        body = re.sub(r"https?://(?:www\.)?breachmodal\.com\b", "/", body)

        def _enrich_vg(m):
            n = m.group(1)
            desc = (m.group(2) or "").strip()
            if desc:
                return m.group(0)
            if n == "1":
                return f"[Visual Graphic 1: Attack chain and vulnerability architecture for {p['title']}]"
            if n == "2":
                return f"[Visual Graphic 2: Detection telemetry and mitigation workflow for {p['title']}]"
            return f"[Visual Graphic {n}: Defense-in-depth containment roadmap for {p['title']}]"

        body = re.sub(r"\[Visual Graphic (\d+)(?::\s*([^\]]*))?\]", _enrich_vg, body)

        has_blog_link = bool(re.search(r"\]\(/blog/[^)]+\)", body))
        has_site_link = bool(re.search(r"\]\((?:/solutions|/platform|/contact|/ai-security|/compliance|/risk-quiz|/email-auth-audit|/case-studies|/resources/)", body))

        if not has_blog_link or not has_site_link:
            body = re.sub(r"\n+\*\*Related BreachModal Intelligence & Resources\*\*[\s\S]*?(?=\n+\*\*(?:FINAL VERDICT)\*\*|$)", "", body)
            related = _pick_related_posts(p, posts, limit=3)
            services = _pick_internal_service_links(p)
            rel_lines = ["**Related BreachModal Intelligence & Resources**\n"]
            rel_lines.append("Explore deeper technical telemetry and defensive guidance across the BreachModal advisory archive:")
            for r in related:
                rel_lines.append(f"- [{r['title']}](/blog/{r['slug']})")
            for label, href in services:
                rel_lines.append(f"- [{label}]({href})")
            rel_block = "\n".join(rel_lines)

            fv_match = re.search(r"\n+\*\*FINAL VERDICT\*\*", body)
            if fv_match:
                pos = fv_match.start()
                body = body[:pos].rstrip() + "\n\n" + rel_block + "\n\n" + body[pos:].lstrip()
            else:
                body = body.rstrip() + "\n\n" + rel_block

        p["description"] = _shorten_meta_text(p["description"], 158)
        if len(p["title"]) > 65:
            t = p["title"]
            if len(t) > 65 and ": " in t:
                parts = t.split(": ", 1)
                if 20 <= len(parts[0]) <= 62:
                    t = parts[0]
            if len(t) > 65:
                t = t[:62].rsplit(" ", 1)[0]
            p["title"] = t

        p["body"] = ensure_standalone_visual_tags(body)
        p["readTime"] = get_read_time(p["body"])

    write_posts_to_data_ts(nextjs_dir, header, posts)
    print("[SEO-Links] All posts updated with external links, internal related/service links, visual alt descriptions, and SEO metadata lengths.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", required=True, choices=["repair", "diagrams", "seo-links", "all"])
    args = parser.parse_args()

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise EnvironmentError("GEMINI_API_KEY is not set")
    nextjs_dir = get_nextjs_dir()

    if args.phase in ("repair", "all"):
        phase_repair(nextjs_dir, api_key)
    if args.phase in ("diagrams", "all"):
        phase_diagrams(nextjs_dir, api_key)
    if args.phase in ("seo-links", "all"):
        phase_seo_links(nextjs_dir, api_key)
