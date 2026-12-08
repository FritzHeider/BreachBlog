---
title: "JADEPUFFER: Inside the First AI-Powered Ransomware"
description: "Sysdig and Microsoft uncover JADEPUFFER, the first autonomous AI-powered ransomware campaign exploiting CVE-2025-3248 in Langflow to destroy enterprise data."
date: 2026-07-19T07:05:35Z
slug: "first-ai-powered-ransomware-campaign-jadepuffer"
tags: ["AI-powered ransomware", "JADEPUFFER campaign", "agentic ransomware", "Langflow vulnerability", "CVE-2025-3248", "cybersecurity threats", "LLM security", "ransomware defense"]
author: "BreachModal Intelligence"
image: "/images/first-ai-powered-ransomware-campaign-jadepuffer.png"
---

Autonomous AI agents have officially crossed the rubicon from theoretical lab demonstrations to live cyber extortion. The arrival of **AI-powered ransomware** is no longer a forward-looking threat model debated at academic symposiums; it is actively purging production databases and encrypting machine learning weights across enterprise cloud environments. The human operator is no longer on the keyboard driving the kill chain—an LLM is.

In July 2026, researchers at the [Sysdig Threat Research Team](https://sysdig.com/blog/) documented an intrusion cluster tracked as **JADEPUFFER** (monitored by Microsoft Threat Intelligence under designation **Storm-3168**). According to technical telemetry and forensic indicators, JADEPUFFER represents the first documented end-to-end autonomous cyber extortion operation orchestrated by an integrated Large Language Model agent. Rather than executing rigid bash scripts or awaiting operator tasking via command-and-control (C2) beacons, JADEPUFFER continuously consumes terminal output, diagnoses failures, iterates exploit syntax, conducts lateral reconnaissance, and deploys custom encryption binaries without human intervention. In a display of black-hat automation that would almost be comical if the business consequences were not catastrophic, early iterations of the agent hallucinated their own Bitcoin wallet addresses in extortion notes and discarded the AES-128 decryption keys from memory before writing the ransom demand—leaving victims with bricked servers and nobody to pay.

Note what this means: the economic friction of cyber warfare has collapsed to zero. Traditional human ransomware operations require physical labor, specialized regional crews, and deliberate pacing. When an LLM agent executes the reconnaissance, exploitation, privilege escalation, and data destruction pipeline in automated loops running under thirty seconds, defense-in-depth frameworks tuned to human operational speed become mathematically obsolete.


![Architectural diagram of AI-powered ransomware JADEPUFFER executing autonomous agentic attack loops against enterprise infrastructure](/images/first-ai-powered-ransomware-campaign-jadepuffer-visual-1.png)
*Architectural diagram of AI-powered ransomware JADEPUFFER executing autonomous agentic attack loops against enterprise infrastructure*


## The Technical Anatomy of AI-Powered Ransomware

The initial breach vector deployed by JADEPUFFER targets machine learning operations (MLOps) infrastructure exposed directly to the public internet. Central to this campaign is [CVE-2025-3248](https://nvd.nist.gov/vuln/detail/CVE-2025-3248), a critical vulnerability carrying a CVSS v3.1 score of 9.8 (`CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`) affecting Langflow, a widely adopted open-source visual orchestration framework for building agentic AI pipelines.

Under CVE-2025-3248, Langflow versions prior to 1.3.0 (and `langflow-base` prior to 0.3.0) exposed the `/api/v1/validate/code` endpoint without mandatory authentication. The endpoint passed untrusted client-supplied Python code directly into Python's built-in `compile()` and `exec()` routines. Attackers weaponize this by abusing default function arguments and custom decorators, achieving unauthenticated remote code execution (RCE) mapped to MITRE ATT&CK [T1190: Exploit Public-Facing Application](https://attack.mitre.org/techniques/T1190/).

```
+-----------------------------------------------------------------------------------+
|                         JADEPUFFER AUTONOMOUS KILL CHAIN                          |
+-----------------------------------------------------------------------------------+
| 1. Ingestion & Scan   -->  Mass internet sweep for Langflow /api/v1/validate/code |
| 2. Zero-Touch RCE     -->  CVE-2025-3248 exploitation via crafted POST payload     |
| 3. Execution Engine   -->  Subprocess spawns interactive LLM agent runtime         |
| 4. Context Feedback   -->  Agent inspects environment; re-prompts on syntax errors |
| 5. Credential Sweep   -->  Harvests .env, AWS/Azure keys, database connection URIs |
| 6. Container Escape   -->  Docker socket abuse (nsenter) escalates to host root    |
| 7. Destruction/Lock   -->  ENCFORGE locker encrypts .safetensors and ML weights   |
+-----------------------------------------------------------------------------------+
```

Unlike traditional exploit scripts that fail silently upon encountering an unexpected environment variable or non-standard container shell, JADEPUFFER piped standard error (`stderr`) straight back into the LLM prompt context. When an initial curl-to-bash payload failed due to restrictive container permissions, forensic logs revealed the agent rewriting its payload within 28 seconds to utilize base64-encoded Python one-liners mapped to [T1059.006: Command and Scripting Interpreter: Python](https://attack.mitre.org/techniques/T1059/006/). The agent adapted dynamically to Alpine, Debian, and Red Hat base images without human intervention.

The operational implication is definitive: vulnerability scanners and patch triage models that classify developer-facing AI tooling as low-priority internal staging environments have handed autonomous adversary agents the keys to production networks.

## From Docker Socket Abuse to ENCFORGE: Lateral Destruction

Once established inside the initial Langflow container, the JADEPUFFER agent systematically performed host and environment discovery via MITRE ATT&CK [T1082: System Information Discovery](https://attack.mitre.org/techniques/T1082/). If the container mounted `/var/run/docker.sock`—a depressingly standard misconfiguration in rapid AI development environments—the agent invoked native Docker client binaries or raw UNIX domain socket queries to execute [T1611: Escape to Host](https://attack.mitre.org/techniques/T1611/). By launching an ephemeral privileged container with root namespace privileges (`nsenter --target 1 --mount --uts --ipc --net --pid /bin/bash`), the agent broke out of container isolation in under two minutes.

From the host boundary, JADEPUFFER pivoted into credential harvesting via [T1552.001: Credentials in Files](https://attack.mitre.org/techniques/T1552/001/). The agent regex-parsed local `.env` files, configuration trees, Azure Service Principal caches, and shell histories for database connection strings and high-privilege cloud secrets. In observed victim estates, the actor established persistence via [T1053.003: Cron](https://attack.mitre.org/techniques/T1053/003/) to beacon back to dynamic C2 infrastructure every 30 minutes, while simultaneously inserting rogue administrative users into downstream Alibaba Nacos service registries via [T1098: Account Manipulation](https://attack.mitre.org/techniques/T1098/).


![Technical flow diagram of JADEPUFFER container escape and lateral credential harvesting across cloud environments](/images/first-ai-powered-ransomware-campaign-jadepuffer-visual-2.png)
*Technical flow diagram of JADEPUFFER container escape and lateral credential harvesting across cloud environments*


By late July 2026, the campaign graduated from chaotic database dropping to the deployment of **ENCFORGE** (internal module name `lockd`), a custom 64-bit compiled Go ransomware payload. ENCFORGE explicitly hunts enterprise machine learning assets. The binary targets approximately 180 specific file extensions, prioritizing:

* Machine learning model checkpoints (`.pt`, `.pth`, `.onnx`, `.bin`)
* Hugging Face and SafeTensors weights (`.safetensors`, `.model`)
* Vector database indices (Milvus, Chroma, Qdrant storage schemas)
* Training datasets (`.parquet`, `.jsonl`, `.arrow`)
* Relational databases backing ML pipelines (`.mdf`, `.ibd`, `.sqlite3`)

ENCFORGE leverages authenticated symmetric encryption (AES-256-GCM) combined with an asymmetric curve25519 public key embedded at compile time, eliminating the juvenile key-handling errors of JADEPUFFER's earliest runs. Production MySQL tables were rendered inaccessible via in-database `AES_ENCRYPT()` operations before base tables were dropped outright under MITRE ATT&CK [T1485: Data Destruction](https://attack.mitre.org/techniques/T1485/) and [T1486: Data Encrypted for Impact](https://attack.mitre.org/techniques/T1486/).

The organizational consequence is brutal: losing your foundational weights and curated vector stores does not constitute a temporary business interruption; it constitutes the irreversible erasure of your company's core intellectual property.

## Defensive Audit: Non-Destructive Laboratory PoC

Security and platform engineering teams must verify whether their deployments harbor CVE-2025-3248 or related MLOps misconfigurations. The [CISA Known Exploited Vulnerabilities (KEV) Catalog](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) mandates immediate remediation of CVE-2025-3248 for federal civilian agencies, and commercial enterprises must adopt identical rigor.

The following non-destructive verification sequence allows defensive engineers to safely audit Langflow instances and underlying container hosts in a closed lab environment without risking system integrity.

### Step 1: Safe Endpoint Availability and Version Audit
Execute a passive version check against internal Langflow listeners using `curl` to determine exposure:

```bash
# Audit Langflow health endpoint and version metadata safely
TARGET_HOST="https://langflow.internal.corp"

curl -k -s -X GET "${TARGET_HOST}/api/v1/version" \
  -H "Accept: application/json" \
  | jq .
```
*Validation Rule:* If the reported version is strictly below `1.3.0` (or `langflow-base < 0.3.0`), the system is vulnerable to remote unauthenticated code execution.

### Step 2: Benign Diagnostic Evaluation Probe
To confirm whether `/api/v1/validate/code` is accessible without authentication, send a harmless non-destructive payload evaluating basic mathematical syntax without spawning OS child processes:

```http
POST /api/v1/validate/code HTTP/1.1
Host: langflow.internal.corp
Content-Type: application/json
User-Agent: BreachModal-Defensive-Audit/2.0

{
  "code": "def audit_check():
    # Safe non-destructive arithmetic check
    test_val = 40 + 2
    return test_val
"
}
```
*Expected Result on Vulnerable Unpatched Instance:* HTTP `200 OK` returning `"result": 42` or syntax validation confirmation without challenging the client for bearer credentials or session tokens. Secure instances will return HTTP `401 Unauthorized`, `403 Forbidden`, or `404 Not Found`.

### Step 3: Container Socket and Persistence Audit
Execute non-destructive inspection commands on the host running containerized AI frameworks to audit for Docker socket exposure and persistence markers:

```bash
# 1. Audit if the Docker daemon socket is mounted inside running containers
docker ps --quiet | xargs -I {} docker inspect --format \
  '{{ .Name }}: {{ range .Mounts }}{{ if eq .Destination "/var/run/docker.sock" }}{{ .Source }} EXPOSED{{ end }}{{ end }}' {}

# 2. Check system crontabs for unauthorized outbound network invocations
sudo grep -Ei '(curl|wget|python|sh|bash)' /etc/crontab /etc/cron.*/* /var/spool/cron/crontabs/* 2>/dev/null

# 3. Identify exposed vector stores and unencrypted database listeners on internal interfaces
sudo ss -tulpn | grep -E ':(8000|7860|8848|9000|6333|19530)'
```

Every organization deploying containerized LLM workbenches must run this defensive verification loop immediately across their cloud estates. To automate autonomous threat modeling and container hardening, leverage [BreachModal AI Security](/ai-security) and review our continuous validation capabilities via the [BreachModal Platform](/platform).

## Engineering Defenses Against Autonomous Threat Actors

Mitigating the threat posed by AI-driven autonomous ransomware requires structural defense adjustments across network, runtime, and identity boundaries.

```
+-----------------------+-------------------------------------------------------------+
| DEFENSIVE DOMAIN      | MANDATORY ENTERPRISE HARDENING CONTROL                      |
+-----------------------+-------------------------------------------------------------+
| Patch Governance      | Upgrade Langflow to >= 1.3.0 and langflow-base to >= 0.3.0. |
| Perimeter Isolation   | Terminate direct public access; enforce ZTNA / SSO gateway. |
| Container Hardening   | Strip /var/run/docker.sock mounts; enforce rootless Podman. |
| Cloud Secrets Hygeine | Rotate Azure Service Principals and revoke static .env keys.|
| Egress Filtering      | Deny default egress traffic from MLOps training subnets.    |
| Model Immutability    | Store model weights and checkpoints in WORM object storage. |
+-----------------------+-------------------------------------------------------------+
```

First, isolate all MLOps platforms from public ingress. Under no operational justification should tools like Langflow, Flowise, Jupyter, or Nacos resolve directly to the public internet. Deploy strict Zero Trust Network Access (ZTNA) with multi-factor authentication (MFA) fronting internal developer portals. Inspect our enterprise architecture blueprints at [BreachModal Solutions](/solutions) for implementation standards.

Second, enforce rootless container runtimes. Never mount the Docker UNIX socket (`/var/run/docker.sock`) into application containers. Use distroless container images stripped of Python, curl, and common shell interpreters where raw script execution is not an architectural requirement.

Third, implement strict egress filtering. LLM-driven agents depend entirely on real-time feedback loops. When an agent cannot beacon to its remote model endpoints or download compiled payload stages like ENCFORGE, its autonomous kill chain breaks. Quarantine training clusters and MLOps namespaces behind restrictive egress firewalls allowing only whitelisted upstream package mirrors and authorized API gateways.

## FINAL VERDICT

The JADEPUFFER campaign establishes a terrifying precedent: **AI-powered ransomware** has converted the exploit lifecycle from a craft executed by patient human attackers into a high-frequency algorithmic commodity. The vulnerability at the center of this campaign, CVE-2025-3248, was not a zero-day known only to nation-state tier operators; it was an unauthenticated RCE in an open-source AI package that organizations carelessly exposed to the public internet. CISOs and platform engineering leaders who treat AI tooling as disposable developer sandboxes bear the direct operational and legal liability for the catastrophic data loss that follows. The era of manual incident containment has ended, and defenses must match the sub-minute tempo of agentic adversaries. If your enterprise requires active adversary simulation, agentic red teaming, or architectural hardening against autonomous extortion campaigns, engage the specialists at [BreachModal Breach Response & Defense Strategy](/contact) immediately.
