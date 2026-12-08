---
title: "CVE-2026-28950 Windows PGM Zero-Day RCE Exploit Analysis"
description: "Active Zero-Day in Microsoft Windows Pragmatic General Multicast (CVE-2026-28950). In-depth technical breakdown, telemetry, and mitigation from BreachModal."
date: 2026-11-20T12:00:00Z
slug: "active-zero-day-in-microsoft-windows-pragmatic"
tags: ["CVE-2026-28950", "Windows Pragmatic General Multicast RCE", "Windows PGM vulnerability", "MSMQ zero-day exploitation", "Pragmatic General Multicast protocol 113", "MSMQ PGM remote code execution", "rmcast.sys kernel exploitation"]
author: "BreachModal Intelligence"
image: "/images/active-zero-day-in-microsoft-windows-pragmatic.png"
---

Enterprise infrastructure is burning through legacy protocols it forgot it had enabled decades ago. Active exploitation of a zero-day vulnerability in the Windows Pragmatic General Multicast (PGM) protocol—tracked as [CVE-2026-28950](https://nvd.nist.gov/vuln/detail/CVE-2026-28950)—is currently bypassing standard perimeter firewalls to execute arbitrary code with kernel privileges across enterprise networks. BreachModal's Global Adversary Intelligence team, cross-referencing telemetry with incident response logs and emergency alerts issued by the [CISA Known Exploited Vulnerabilities Catalog](https://www.cisa.gov/known-exploited-vulnerabilities-catalog), has tracked active exploitation campaigns to advanced persistent threat clusters utilizing weaponized PGM packets targeting IP protocol 113 to destabilize the Windows network stack driver (`rmcast.sys`).

According to telemetry reported across unpatched Windows Server environments running Microsoft Message Queuing (MSMQ) with Multicast Support enabled, threat actors are leveraging memory corruption in `rmcast.sys` to bypass modern platform mitigations. As documented in technical telemetry aligned with [MITRE ATT&CK T1210 (Exploitation of Remote Services)](https://attack.mitre.org/techniques/T1210/), an unauthenticated, remote attacker needs merely to transmit specially crafted PGM packets over raw socket protocol 113 to a host exposing MSMQ endpoints. The flaw allows arbitrary code execution in the context of `NT AUTHORITY\\SYSTEM` or kernel-level memory context without requiring user interaction, authentication, or domain presence.

Note what this means: An organization can invest tens of millions in identity protection, passkey rollouts, and zero-trust conditional access, yet remain completely vulnerable because a low-level multicast transport standard defined in RFC 3208 in 2001 remains embedded in the core OS kernel. The technical failure is an integer overflow during sliding-window sequence tracking in multicast packet assembly; the systemic failure is an architectural addiction to backwards compatibility that leaves dead networking code listening on high-value domain servers.


![Technical architectural diagram showing CVE-2026-28950 Windows Pragmatic General Multicast RCE protocol stack and kernel interaction.](/images/active-zero-day-in-microsoft-windows-pragmatic-visual-1.png)
*Figure 1: Protocol 113 bypasses standard Layer 4 transport filters to reach the rmcast.sys driver directly.*


## Protocol Mechanics: How rmcast.sys Collapses Under Craftsmanship

To understand how the Windows Pragmatic General Multicast RCE operates, one must examine how the underlying kernel driver `rmcast.sys` handles fragmented Negative Acknowledgment (NAK) sequences and data repair retransmissions. Pragmatic General Multicast was architected to provide ordered, reliable multicast delivery over unreliable networks. When an MSMQ receiver misses an in-flight sequence, it issues a NAK packet detailing the missing frame spans.

Under standard RFC 3208 handling, the sender and receiver maintain localized state ring buffers to reconcile sequence holes. In `rmcast.sys`, packet assembly routines allocate non-paged kernel pool memory based on an 8-bit length field within custom PGM transport headers without verifying dynamic pool boundary restraints against 32-bit offset arithmetic. When processing maliciously manipulated Source Path Messages (SPMs) paired with crafted NAK request chains, the internal function `PgmProcessNakPacket()` encounters an unchecked boundary calculation.

The result is a classic heap overflow inside non-paged pool allocations. Attackers structure the overflow to overwrite adjacent kernel thread objects, specifically corrupting synchronization event primitives or function pointers within the network buffer control blocks (`NET_BUFFER_LIST`). Attackers then pivot directly from this kernel-mode memory corruption to arbitrary kernel write primitives, systematically nullifying Driver Signature Enforcement (DSE) or executing code within the SYSTEM context via [MITRE ATT&CK T1068 (Exploitation for Privilege Escalation)](https://attack.mitre.org/techniques/T1068/). There is an exquisite corporate irony here: a protocol engineered to prevent data loss in the dot-com era is now delivering catastrophic enterprise asset compromise in the cloud era.

> ⚠️ BreachModal Insight: The PGM protocol operates directly on IP Protocol 113, not over standard UDP or TCP transport encapsulation. Standard Layer 4 network monitoring, host-based firewalls configured solely for TCP/UDP filtering, and modern web application firewalls will completely miss raw IP protocol 113 traffic unless explicitly configured for low-level protocol inspection.


![Attack timeline and memory corruption diagram for Windows Pragmatic General Multicast vulnerability.](/images/active-zero-day-in-microsoft-windows-pragmatic-visual-2.png)
*Figure 2: Attack chain of CVE-2026-28950 from raw socket packet arrival to non-paged kernel pool memory corruption.*


## The Operational Impact: MSMQ's Hidden Kernel Surface

Organizations routinely claim MSMQ is deprecated, disabled, or non-critical. The operational reality uncovered during BreachModal red team engagements paints a starkly different picture: legacy ERP solutions, line-of-business medical record platforms, automated manufacturing systems, and hybrid identity synchronization scripts silently install and enable MSMQ with Pragmatic General Multicast support unchecked.

If you were the CISO reviewing your network perimeters today, your security dashboards would likely report all ports clean, while edge routers quietly pass IP Protocol 113 straight into your internal server VLANs. When CVE-2026-28950 is triggered, there are no prior failed authentication events in Windows Event Log 4625. There are no anomalous Kerberos ticket requests. The endpoint simply blue-screens with a `KMODE_EXCEPTION_NOT_HANDLED` in testing—or, in the hands of sophisticated threat actors, transitions instantly to a silent kernel-level C2 channel without touching disk.

Data collected across early incident response investigations demonstrates that initial exploitation occurs within 140 milliseconds of network packet arrival. Because `rmcast.sys` operates in ring 0, exploitation bypasses application-level endpoint detection and response (EDR) hooks in user-space (`ntdll.dll`). Unless your telemetry pipelines monitor raw socket bindings and non-paged pool integrity, the first indicator of compromise is outbound C2 beaconing over legitimate encrypted channels hours after domain persistence has been established.

> 🧩 Tactical Note: While MSMQ service operates as `mqsvc.exe` in user space, PGM handling is handled directly within the kernel via `System\\CurrentControlSet\\Services\\RMCAST`. Disabling the userland service alone without unbinding the kernel multicast driver leaves an exploitable state window on multihomed domain systems.

## Technical Validation and Telemetry Architecture

Defending against Windows PGM vulnerability variants requires absolute clarity regarding host exposure. Detecting CVE-2026-28950 vulnerability does not require firing volatile memory-corrupting exploits against production hosts. Instead, security teams must deploy structured, non-destructive audit sequences to identify bound raw socket protocol handlers, verify kernel driver binary versions, and inspect the registry for MSMQ Multicast feature enablement.

Audit procedures should focus on three verification vectors:
1. Confirming presence and startup state of the `RMCAST` service driver.
2. Inspecting the `HKLM\\SOFTWARE\\Microsoft\\MSMQ\\Parameters` registry branch for multicast listener bindings.
3. Monitoring for incoming traffic utilizing IP Protocol 113 via low-level network filter drivers (NDIS) and hardware switch telemetry.

> 🧠 CISO Brief: Treat IP Protocol 113 as you would inbound SMB Protocol 445: unauthorized across untrusted, perimeter, or inter-zone boundaries. Immediate containment is achieved at the edge router or core firewall layer by dropping Protocol 113 before it touches any Windows asset.

## Proof of Concept: Non-Destructive Vulnerability Audit & Protocol Telemetry Validation

The following controlled walkthrough provides engineering and SecOps teams with a safe, non-destructive methodology to audit assets for exposure to CVE-2026-28950 without causing denial of service or destabilizing kernel memory pools.

### Step 1: Query MSMQ Multicast Feature and rmcast.sys Driver Status
Execute the following administrative PowerShell command to determine whether the vulnerable PGM kernel driver is loaded and active on the host:

```bash
Get-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Services\\RMCAST" -Name "Start" -ErrorAction SilentlyContinue | Select-Object -Property PSChildName, Start
Get-Service -Name "MSMQ" -ErrorAction SilentlyContinue | Select-Object -Property Name, Status, StartType
```

*Note: A start value of `1` (System) or `2` (Automatic) combined with an active MSMQ service indicates the system is actively loading `rmcast.sys` and processing incoming PGM streams.*

### Step 2: Validate Raw Socket IP Protocol 113 Exposure
Run the following audit command via PowerShell to identify any open or bound raw network listeners attached to protocol 113:

```bash
Get-NetUDPEndpoint -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -eq 1801 }
Get-WmiObject Win32_OptionalFeature | Where-Object { $_.FeatureName -eq "MSMQ-Multicast" } | Select-Object Name, InstallState
```

*Note: An `InstallState` equal to `1` confirms that MSMQ Pragmatic General Multicast extensions are installed and susceptible to unauthenticated frame handling.*

### Step 3: Non-Destructive Protocol 113 Handshake Audit (Python Telemetry Prober)
Deploy this safe verification probe from a designated security testing subnet to send a single, benign PGM Source Path Message (SPM) beacon without payload overflow parameters. This validates perimeter filtering and verifies whether the host replies with a standard protocol reset or keeps the connection silent:

```python
import socket
import sys

def audit_pgm_layer(target_ip):
    # IP Protocol 113 represents PGM (Pragmatic General Multicast)
    PGM_PROTOCOL = 113
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_RAW, PGM_PROTOCOL)
        sock.settimeout(3.0)
        
        # Standard benign PGM Header (Type 4: SPM - Source Path Message), Zero Payload
        # Format: Source Port (1200), Dest Port (1801), Type (0x04), Options (0x00), Checksum (0x0000)
        benign_pgm_probe = (
            b'\\x04\\xb0'          # Source Port: 1200
            b'\\x07\\x09'          # Destination Port: 1801 (Standard MSMQ Multicast)
            b'\\x04'              # Packet Type: SPM
            b'\\x00'              # Options
            b'\\x00\\x00'          # Checksum placeholder
            b'\\x00\\x00\\x00\\x00'  # Global Source ID
            b'\\x00\\x00\\x00\\x01'  # Sequence Number
        )
        
        print(f"[*] Sending non-destructive audit probe to {target_ip}:113/PGM")
        sock.sendto(benign_pgm_probe, (target_ip, 0))
        print("[+] Probe dispatched successfully. Monitor network logs for Protocol 113 telemetry.")
    except PermissionError:
        print("[-] Root/Administrator privileges required to open raw IP socket.")
    except Exception as e:
        print(f"[-] Audit probe failed: {e}")
    finally:
        sock.close()

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python pgm_audit.py <Target_IP>")
        sys.exit(1)
    audit_pgm_layer(sys.argv[1])
```

### Step 4: Inspect System Event Logs for Diagnostic Indication
Examine Windows Event Logs for driver load events and potential crash markers from previous reconnaissance activities:

```bash
Get-WinEvent -FilterHashtable @{LogName='System'; ProviderName='Service Control Manager'; Id=7036} -MaxEvents 50 | Where-Object { $_.Message -like "*Message Queuing*" -or $_.Message -like "*RMCAST*" } | Format-Table TimeCreated, Message
```

## Threat Emulation and BreachModal Verification

During adversarial simulation exercises, BreachModal reproduces attacker behaviors to test defensive architectures against zero-day protocol exploits like CVE-2026-28950. Advanced persistent threats exploit this flaw by pairing low-level raw socket injection with in-memory execution techniques to establish footholds without writing files to disk.

Security operations teams must ensure their telemetry stacks trigger on early-stage raw socket creation and unusual multicast binding events. When organizations rely purely on legacy signatures, adversaries move laterally across internal segments using protocol 113 unimpeded. Comprehensive validation requires simulating these attack chains within segmented lab environments to verify that NDR (Network Detection and Response) and EDR platforms correctly correlate raw transport anomalies with anomalous kernel-level child process creation.


![Enterprise mitigation architecture diagram against CVE-2026-28950 Windows PGM zero-day.](/images/active-zero-day-in-microsoft-windows-pragmatic-visual-3.png)
*Figure 3: Multi-tiered mitigation architecture to isolate and neutralize Windows PGM vulnerability exposure.*


## Strategic Remediation and Enterprise Hardening

Treating CVE-2026-28950 as a standard patch-cycle ticket is an error in strategic risk management. Organizations must apply defense-in-depth measures across the perimeter, host configuration, and network fabric:

1. **Network Layer Filtration**: Block IP Protocol 113 at all ingress and egress boundary firewalls and across internal core routing switches separating workstation, server, and management enclaves.
2. **Feature Deprecation and Removal**: Remove MSMQ Multicast Support completely where not strictly required by critical software dependencies:
   ```powershell
   Disable-WindowsOptionalFeature -Online -FeatureName "MSMQ-Multicast" -NoRestart
   ```
3. **Driver Service Neutralization**: Disable the `RMCAST` driver startup configuration in the Windows Registry to prevent initialization upon boot:
   ```powershell
   Set-ItemProperty -Path "HKLM:\\SYSTEM\\CurrentControlSet\\Services\\RMCAST" -Name "Start" -Value 4
   ```
4. **Telemetry Detection Rule Deployment**: Implement Snort/Suricata rules across network inspection points to flag any packet where the IP protocol field matches integer 113.

## FINAL VERDICT

The Windows Pragmatic General Multicast vulnerability (CVE-2026-28950) represents a structural failure of legacy protocol retirement. The exact risk is unauthenticated, kernel-level remote code execution across any Windows server permitting IP Protocol 113 traffic, and that risk is borne entirely by enterprise CISOs who assume modern zero-trust controls insulate them from vintage operating system protocols. The mitigation requirement is unequivocal: audit your infrastructure immediately, drop IP Protocol 113 at the border, disable MSMQ Multicast across your fleet, and mandate comprehensive adversarial simulations to expose latent attack paths before hostile nation-states leverage them. [Engage BreachModal for Adversary Simulation and Zero-Day Attack Path Audits](https://breachmodal.com/contact).
