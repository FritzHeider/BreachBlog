## LinkedIn Post

A critical zero-day is actively exploiting enterprise servers through a networking standard drafted during the dot-com era.\n\nBreachModal has released technical intelligence on CVE-2026-28950: an unauthenticated, zero-click Remote Code Execution vulnerability in the Windows Pragmatic General Multicast (PGM) protocol driver (`rmcast.sys`).\n\nHere is what makes this vulnerability uniquely dangerous for enterprise security teams:\n\n1. Protocol Layer Stealth: PGM operates on IP Protocol 113. It does not encapsulate inside TCP or UDP. If your edge firewalls and internal access control lists are configured solely to monitor TCP/UDP ports, raw protocol 113 traffic is passing into your core network uninspected.\n\n2. Direct Kernel Impact: The flaw triggers memory corruption within non-paged kernel pool allocations during NAK sequence assembly. Because exploitation takes place entirely within kernel mode (`rmcast.sys`), traditional endpoint detection and response (EDR) userland hooks (`ntdll.dll`) are structurally blind to the initial compromise.\n\n3. Legacy Exposure: Even modern Windows Server environments retain this surface when Microsoft Message Queuing (MSMQ) with Multicast Support is enabled—frequently configured by enterprise software packages decades ago and forgotten.\n\nImmediate Actions:\n- Block IP Protocol 113 at all perimeter, edge, and internal boundary inspection points.\n- Audit endpoints for the presence of the `RMCAST` service driver.\n- Deprecate the MSMQ-Multicast feature using PowerShell (`Disable-WindowsOptionalFeature -Online -FeatureName MSMQ-Multicast`).\n\nBackwards compatibility remains the adversary's greatest ally. Read BreachModal's comprehensive technical teardown and access our non-destructive verification scripts: https://breachmodal.com/research/cve-2026-28950-pgm-zero-day

## X Thread

1. 1/7 🚨 ACTIVE ZERO-DAY ALERT: Adversaries are exploiting an unauthenticated remote code execution vulnerability in Windows Pragmatic General Multicast (PGM)—tracked as CVE-2026-28950. Here is the technical breakdown. 🧵👇

2. 2/7 CVE-2026-28950 resides in `rmcast.sys`, the kernel driver handling PGM. The root cause is an integer overflow during NAK packet frame reassembly, permitting heap corruption directly in non-paged kernel pool memory.

3. 3/7 The blindspot: PGM communicates over raw IP Protocol 113—NOT TCP or UDP. Most corporate boundary firewalls filter Ports, not low-level IP protocols. Protocol 113 packets frequently sail right through to internal servers.

4. 4/7 Userland EDR cannot protect you here. Because exploitation occurs within ring 0 memory routines during raw packet handling, attackers achieve `NT AUTHORITY\SYSTEM` execution before standard endpoint monitoring hooks ever trigger.

5. 5/7 Immediate mitigation: 
1. Drop IP Protocol 113 at edge routers & perimeter firewalls.
2. Disable MSMQ Multicast: `Disable-WindowsOptionalFeature -Online -FeatureName MSMQ-Multicast`
3. Neutralize RMCAST: Set `HKLM:\SYSTEM\CurrentControlSet\Services\RMCAST\Start` to 4.

6. 6/7 BreachModal has engineered a non-destructive audit script allowing SecOps teams to safely test Protocol 113 exposure and verify kernel driver status without triggering memory corruption or crashing assets.

7. 7/7 Legacy protocols are silent liabilities. Read our complete technical intelligence pack, download telemetry signatures, and audit your attack surface: https://breachmodal.com/research/cve-2026-28950-pgm-zero-day

## Visual Brief

### Hero Image Concept
Cinematic 3D render of a glowing digital network router fractured by crimson light rays, visualizing IP protocol packets penetrating an enterprise firewall boundary against an obsidian dark background, with glowing cyan memory register diagrams floating in depth of field.

### Infographic Concept
Anatomy of a Protocol Zero-Day (CVE-2026-28950): Visual timeline split between legacy protocol history (RFC 3208 in 2001) and active 2026 exploitation, detailing the 140ms exploitation lifecycle, key network IOCs (Protocol 113), affected operating systems, and a 4-step hardening roadmap.

### LinkedIn Carousel
- Slide 1: A zero-day in a 25-year-old protocol is breaching modern enterprises right now. Inside CVE-2026-28950.
- Slide 2: What is PGM? IP Protocol 113 runs directly beneath TCP and UDP. Most firewalls let it pass without inspection.
- Slide 3: The Mechanics: rmcast.sys fails during NAK packet sliding-window reassembly, producing kernel-level non-paged pool corruption.
- Slide 4: The Blindspot: EDR userland hooks cannot detect this attack before kernel execution occurs. Detection must happen at the protocol layer.
- Slide 5: Action Required: Block IP Protocol 113, disable the MSMQ-Multicast feature, and audit host rmcast service configuration today.

### Short-form Video Script
Think your perimeter is secure? An active zero-day in Windows Pragmatic General Multicast—CVE-2026-28950—is bypassing firewalls. Why? It operates on raw IP Protocol 113, completely slipping past standard TCP and UDP inspection to corrupt the Windows kernel. Check your servers. Block Protocol 113 immediately. Full intelligence breakdown at BreachModal.com.

## Press Release

BreachModal Adversary Intelligence has released an urgent threat analysis regarding active in-the-wild exploitation of CVE-2026-28950, a critical zero-day Remote Code Execution vulnerability in the Microsoft Windows Pragmatic General Multicast protocol. The vulnerability allows remote attackers to compromise enterprise servers via IP Protocol 113, triggering kernel-level pool memory corruption in `rmcast.sys` without user authentication. Because PGM operates below standard Layer 4 transport inspection, default firewall configurations fail to isolate the traffic. BreachModal advises enterprise CISOs to enforce immediate boundary blocks on IP Protocol 113 and disable legacy MSMQ Multicast extensions across all server segments. Comprehensive non-destructive audit procedures and telemetry signatures have been deployed to BreachModal clients worldwide.

## Proof of Concept (Structured)

**Summary**: This proof of concept provides a non-destructive defensive verification sequence and non-intrusive protocol audit script designed to assess exposure to CVE-2026-28950. It verifies driver installation, queries MSMQ multicast configuration, and safely tests network ingress for raw IP Protocol 113 without triggering memory corruption or service disruption.

**CVSS v3.1**: `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H`

**Steps**:

### Step 1: Driver & Registry Audit
```
Get-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Services\RMCAST' -Name 'Start' -ErrorAction SilentlyContinue | Select-Object -Property PSChildName, Start
Get-WindowsOptionalFeature -Online -FeatureName MSMQ-Multicast
```
Audits the local system to verify if the rmcast.sys driver service is enabled and if MSMQ-Multicast support is installed.

### Step 2: Network Port and Protocol Binding Check
```
Get-NetUDPEndpoint -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -eq 1801 }
Get-NetIPInterface | Where-Object { $_.AddressFamily -eq 'IPv4' } | Select-Object InterfaceAlias, NlMtu
```
Validates whether the local network stack is exposing traditional MSMQ network bindings and multicast-capable network adapters.

### Step 3: Benign Raw Socket Telemetry Verification
```
python3 -c 'import socket; s = socket.socket(socket.AF_INET, socket.SOCK_RAW, 113); s.sendto(b"\x04\xb0\x07\x09\x04\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x01", ("TARGET_HOST", 0)); print("Non-destructive audit probe sent.")'
```
Transmits a benign, single 16-byte PGM Source Path Message header with zero payload to evaluate if perimeter firewalls block IP protocol 113.

### Step 4: Host-Side Event Log Telemetry Check
```
Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='Service Control Manager'} -MaxEvents 30 | Where-Object { $_.Message -match 'Message Queuing' }
```
Reviews system event telemetry to verify service status and monitor for abnormal service recycling or failure notices.

**Expected Output**: On vulnerable systems, the registry query returns a Start value of 1 (System) or 2 (Automatic), and MSMQ-Multicast state is Enabled. The network probe succeeds at the raw socket layer without network-level ICMP Protocol Unreachable errors returned by intermediate firewalls.

**Mitigations**:
- Block IP Protocol 113 (PGM) at all perimeter and inter-VLAN boundary firewalls.
- Disable the MSMQ Multicast feature via PowerShell: Disable-WindowsOptionalFeature -Online -FeatureName 'MSMQ-Multicast' -NoRestart
- Set the RMCAST driver startup type to Disabled: Set-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Services\RMCAST' -Name 'Start' -Value 4
- Deploy Snort/Suricata network signature: alert ip any any -> $HOME_NET any (msg:"BREACHMODAL - Inbound IP Protocol 113 (PGM) Detected"; ip_proto:113; classtype:bad-unknown; sid:9002895; rev:1;)

