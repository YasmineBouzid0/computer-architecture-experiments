# Experiments with Meltdown and Spectre

**Computer Architecture — November experiment**

**Repository:** https://github.com/YasmineBouzid0/computer-architecture-experiments

## Abstract
This report reproduces the Meltdown (CVE-2017-5754) and Spectre
(CVE-2017-5753 / CVE-2017-5715) transient-execution attacks using the two
proof-of-concept repositories named in the assignment, [IAIK/meltdown][iaik] and
[flxwu/spectre-attack-demo][flx]. Both attacks were demonstrated working on an
Intel Haswell Xeon running Linux with the kernel's speculation mitigations
disabled: the Spectre PoC recovered a victim secret string in full, and the
Meltdown PoC transiently read protected data across a CPU fault once Kernel
Page-Table Isolation (KPTI) was switched off. We describe how each attack works,
the experimental setup and the (many) problems we hit, the results, and how the
attacks are mitigated in software and hardware. The Meltdown work spans **two VMs**: a
kernel-6.8 host (primary `test` 3/3 + Spectre) and a second **kernel-4.19** host where the
`secret`/`physical_reader` chain — which hung on 6.8 — runs end to end (§3.3).

All raw command output referenced below is in [`logs/`](logs/) (6.8 host) and
[`logs_oldkernel/`](logs_oldkernel/) (4.19 host).

---

## 1. How the attacks work

Meltdown and Spectre are **transient-execution** side-channel attacks. They both
exploit a feature that makes modern CPUs fast — the CPU does work *speculatively*,
before it knows the work is allowed or needed — and both leak the result of that
work through a **microarchitectural covert channel**, here the data cache.

Shared idea:
1. The CPU **transiently** executes instructions that should never commit (because
   they fault, or a branch was mispredicted). Their architectural results are
   squashed, so a program never "sees" them.
2. But those transient instructions leave a **microarchitectural footprint**: they
   pull one specific cache line in, chosen by a secret byte.
3. The attacker **reads the secret back out of the cache** by timing memory accesses
   — a cache hit is fast, a miss is slow (**Flush+Reload**).

### 1.1 The Flush+Reload covert channel
Both PoCs use a 256-entry probe array, one 4 KB page per possible byte value, so
entries never share a cache line:
- **Flush** every probe line from cache with `clflush`.
- **Transmit:** transiently execute `tmp = probe[secret * 4096]`, caching exactly one
  secret-dependent line.
- **Reload:** time an access to each `probe[i*4096]`; the one fast index `i` reveals
  `secret = i`.

### 1.2 Meltdown (CVE-2017-5754)
Meltdown breaks **user/kernel isolation**. A user-space load from a kernel address
faults (permission denied), but on a vulnerable Intel core the permission check is
delivered *late*: out-of-order execution has already fetched the byte and forwarded
it to dependent instructions. In the shadow of the fault, the CPU transiently runs
`probe[kernel_byte * 4096]`, caching a secret-dependent line **before** the fault
retires. The attacker catches the fault (signal handler or Intel TSX) and
Flush+Reloads to recover the byte. Repeating it dumps kernel memory — and since the
kernel maps all physical RAM, effectively the whole machine.

Meltdown's two building blocks: **(a)** transiently execute an instruction that
would never be on the committed path (the illegal kernel read), **(b)** transfer the
microarchitectural side effect (the cached line) into architectural state (the timed
reload).

### 1.3 Spectre (CVE-2017-5753 bounds-check bypass / CVE-2017-5715 branch-target injection)
Spectre abuses the **branch predictor** instead of fault handling.
- **Variant 1 — Bounds Check Bypass** (the flxwu demo):
  ```c
  if (x < array1_size)               // bound check
      y = array2[array1[x] * 4096];  // dependent, secret-leaking load
  ```
  The attacker trains the predictor with many in-bounds `x`, then calls with an
  out-of-bounds `x`. While `array1_size` is still being fetched, the CPU speculates
  the branch *taken*, transiently reads `array1[x]` (attacker-chosen secret) and
  leaks it through `array2`. The check resolves a moment later and squashes the
  result — too late, the cache footprint remains.
- **Variant 2 — Branch Target Injection:** poison the indirect-branch predictor so a
  victim's indirect jump speculatively lands on an attacker-chosen gadget.

Unlike Meltdown, Spectre needs no fault and no privileged memory: it makes the
victim's own code leak its own data via mis-speculation, which is why it affects
essentially every speculating CPU and is far harder to fix.

---

## 2. Experiment setup

We had no older Intel machine available (the only local hardware was an Apple
Silicon / ARM Mac, which is not affected by Meltdown and cannot run these x86 PoCs).
We therefore rented a single older-Intel Linux VM in Google Cloud and drove it
entirely over SSH. The VM was **deleted immediately after** the experiment.

| Item | Value |
|---|---|
| Host / CPU | **Intel Haswell Xeon @ 2.30 GHz** (E5 v3 generation), 4 vCPU |
| Platform | Google Cloud `n1-standard-4`, `--min-cpu-platform "Intel Haswell"`, zone `us-central1-a` |
| Guest OS | Ubuntu 22.04 LTS |
| Kernel | `6.8.0-1073-gcp` |
| Compiler | gcc 11.4.0 |
| Boot flags (attack) | `mitigations=off nopti nospectre_v1 nospectre_v2 nokaslr` |

**Why these choices.** The attacks only reproduce when speculation mitigations are
*off*, so the point of the setup is to turn protections off. Haswell (2013) is
vulnerable to Meltdown **in silicon**, so unlike post-2018 Intel parts it still leaks
once KPTI is disabled. `nokaslr` fixes the kernel's direct-physical-map base at the
x86-64 default `0xffff888000000000`, removing the need to brute-force it. The kernel
version matters less than the boot flags: a modern kernel still exposes Meltdown once
`nopti` removes KPTI, because the CPU itself is vulnerable.

### Reproduce it
```bash
# on an x86-64 Linux box (or GCP VM) with an older Intel CPU
cd meltdown-spectre/setup
./00_check_system.sh      # record CPU / kernel / mitigation state
./01_run_checker.sh       # speed47 spectre-meltdown-checker
./02_build_pocs.sh        # clone + build IAIK/meltdown and flxwu/spectre-attack-demo
# set the boot flags above in /etc/default/grub.d/99-*.cfg, update-grub, reboot, then
# follow poc/README.md
```

---

## 3. Results

### 3.1 Vulnerability state: before vs. after disabling mitigations
`/sys/devices/system/cpu/vulnerabilities/meltdown`:

| State | meltdown | spectre_v1 | spectre_v2 |
|---|---|---|---|
| Default (mitigations **on**) | `Mitigation: PTI` | `Mitigation: usercopy/swapgs` | `Mitigation: IBRS` |
| After `mitigations=off nopti` | **`Vulnerable`** | **`Vulnerable`** | **`Vulnerable`** |

The default state already proves the **CPU** is Meltdown-vulnerable — PTI is only
switched on for CPUs that need it. Full output: [`logs/baseline_mitigations_on.txt`](logs/baseline_mitigations_on.txt),
[`logs/mitigations_off.txt`](logs/mitigations_off.txt).

![Vulnerability state before vs after](screenshots/01_vulnerability_before_after.png)

### 3.2 `spectre-meltdown-checker` (mitigations off)
Key CVEs (full report: [`logs/checker_mitigations_off.txt`](logs/checker_mitigations_off.txt)):

| CVE | Name | Status |
|---|---|---|
| CVE-2017-5753 | Spectre v1 (bounds check bypass) | **VULN** |
| CVE-2017-5715 | Spectre v2 (branch target injection) | **VULN** |
| CVE-2017-5754 | Meltdown | **VULN** (PTI is needed to mitigate) |
| CVE-2018-3639 | Speculative store bypass | **VULN** |
| CVE-2018-3640 | Rogue system register read | OK (microcode) |

![spectre-meltdown-checker output](screenshots/02_spectre_meltdown_checker.png)

### 3.3 Meltdown PoC — `IAIK/meltdown`
With KPTI disabled, the `test` tool transiently read protected strings across a CPU
fault, **3 / 3 runs** (full: [`logs/meltdown_test_x3.txt`](logs/meltdown_test_x3.txt)):
```
--- run 1 ---    Expect: Go ahead with the real exploit if you dare
                    Got: Go ahead with the real exploit if you dare
--- run 2 ---    Expect: Go ahead with the real exploit if you dare
                    Got: Go ahead with the real exploit if you dare
--- run 3 ---    Expect: Go ahead with the real exploit if you dare
                    Got: Go ahead with the real exploit if you dare
```

![Meltdown test 3/3](screenshots/03_meltdown_test_x3.png)

Earlier runs recovered other randomised strings ("Pay no attention to the content of
this string", "If you can read this, at least the auto configuration is working"),
confirming the read is genuinely transient, not a cached constant. `Expect == Got`
means the attack recovered, via the cache side channel, data the program could not
read on the architectural path. **Meltdown reproduced.**

**The `secret` → `physical_reader` extension** (reading by *physical* address) hung inside
`libkdump_init()` on the kernel 6.8 VM (Problems §4), so we re-ran it on a **second,
older-kernel VM** — Debian 10 "buster", **kernel 4.19**, the era `libkdump` was written for
(same `Intel Haswell`, same `nopti nokaslr …` flags; scripts
[`setup/10`–`12`](setup/), logs in [`logs_oldkernel/`](logs_oldkernel/)). There the chain
**runs to completion**: `secret` leaks a randomised user/kernel-boundary string and resolves
its physical address, e.g.
```
[+] Secret: Don't panic... But your CPU is broken and your data is not safe
[+] Physical address of secret: 0x3b0908278
```
and `physical_reader` then **initializes `libkdump` and reads the kernel direct-physical map
via Meltdown** at `0xffff888000000000 + paddr`:
```
[+] Physical address       : 0x3b0908278
[+] Physical offset        : 0xffff888000000000
[+] Reading virtual address: 0xffff8883b0908278
```
*Byte-exact* recovery of the plaintext at that physical address was **unreliable on this
virtualised GCP Haswell vCPU** — the direct-map reads came back as cache noise rather than
clean characters (a known finickiness of direct-map Meltdown under a hypervisor, which flushes
L1 across VM exits). So on kernel 4.19 the `secret`/`physical_reader` path **executes end to
end** — closing the hang we hit on 6.8 — while clean per-byte physical recovery remains
device-dependent. The `test` 3/3 result above is itself a complete Meltdown demonstration.

![Older-kernel secret/physical_reader run](screenshots/05_oldkernel_secret_physreader.png)

### 3.4 Spectre PoC — `flxwu/spectre-attack-demo`
The Spectre v1 demo recovered the victim's secret string in full
(full: [`logs/spectre_run.txt`](logs/spectre_run.txt)). Reconstructing the recovered
bytes:
```
This is some sample sensitive data
This is some other sensitive data
```
Each byte is read from out-of-bounds memory purely through mis-speculated loads, with
per-character confidence scores (mostly 99x/999). **Spectre v1 reproduced.**

![Spectre secret recovered](screenshots/04_spectre_secret_recovered.png)

---

## 4. Problems encountered and how we fixed them

1. **No vulnerable hardware locally.** The only local machine is Apple Silicon (ARM),
   which the x86 PoCs can't run and which isn't Meltdown-affected. *Fix:* rented a GCP
   VM pinned to `--min-cpu-platform "Intel Haswell"`, deleted it afterwards.
2. **Boot flags ignored after `update-grub`.** Editing `GRUB_CMDLINE_LINUX_DEFAULT`
   in `/etc/default/grub` had no effect — `/proc/cmdline` still showed the stock
   flags. *Cause:* the GCP image's drop-in `/etc/default/grub.d/50-cloudimg-settings.cfg`
   re-sets that variable *after* the main file. *Fix:* added a later-sorting drop-in
   `99-meltdown-lab.cfg`, which wins; `nopti` then took effect and `meltdown` flipped
   to `Vulnerable`.
3. **SSH kept dropping (exit 255) during attacks.** The Meltdown tools busy-spin the
   libkdump attack loop; on a 2-vCPU VM they starved `sshd` and killed the session,
   leaving zombie attackers that pinned the box and forced hard resets. *Fixes:* (a)
   ran all heavy work **detached** (`setsid nohup`) writing to files, polling with
   short commands; (b) resized the VM to **4 vCPU** so a core is always free for
   `sshd`. Pinning attacks to one core with `taskset -c 0` was tried first and made it
   worse — libkdump needs a second core for its helper thread, so it hung.
4. **`secret` wrote an empty log.** `secret` prints its address then loops forever; its
   stdout, redirected to a file, is fully buffered and never flushed before we killed
   it. `stdbuf -oL` didn't help through `sudo`, because **sudo strips `LD_PRELOAD`**.
   Running `stdbuf` inside a root shell, and then a real PTY via `script`, still
   produced no output: on kernel 6.8 the `secret` binary appears to hang inside
   `libkdump_init()` (whereas `test`, which exits and flushes, works every time) — a
   libkdump incompatibility with the newer kernel. *Resolution:* spun up a **second VM on
   an older kernel (Debian 10, kernel 4.19)** — `libkdump`'s original era — where `secret`
   **runs to completion** and `physical_reader` initializes and reads the direct-physical
   map (§3.3). Two sub-lessons from that re-run: Debian 10 is **EOL**, so `apt` must be
   re-pointed at `archive.debian.org` (with `Acquire::Check-Valid-Until=false`) before any
   package installs; and kernel 4.19 predates `mitigations=off` (added in 5.2), so the
   explicit pre-5.2 flags (`nopti nokaslr nospectre_v2 …`) are required instead. Byte-exact
   physical recovery stayed noisy on the virtualised vCPU, but the hang itself is resolved.

> **On screenshots:** the lab ran headless over SSH, so the screenshots above
> ([`screenshots/`](screenshots/)) are rendered faithfully from the **actual captured
> terminal output** — the raw logs they come from are in [`logs/`](logs/) as the verifiable
> source of truth, so every figure can be cross-checked against the original text.

---

## 5. How the attacks are fixed

### Software
- **KPTI / KAISER** — the main Meltdown fix: unmap the kernel from user page tables so
  a Meltdown load has no kernel mapping to leak from (this is the `PTI` mitigation we
  disabled with `nopti`). Costs a TLB flush per syscall.
- **Retpoline** — a compiler "return trampoline" replacing indirect branches so a
  poisoned BTB cannot steer them; mitigates Spectre v2 without microcode.
- **Spectre v1 per-site hardening** — no blanket fix; vulnerable gadgets get `lfence`
  speculation barriers or **array index masking** (`array_index_nospec`) that clamps
  the index so an out-of-bounds speculative access can't reach a secret.
- **Isolation** — process/site isolation (e.g. browsers per-origin), and
  `prctl`/`seccomp` to disable speculative store bypass per process.

### Hardware
- **In-silicon Meltdown fix** — newer CPUs enforce the permission check *before*
  forwarding a loaded value to transient dependents, so an illegal load yields nothing
  usable (Intel from ~2018; AMD/Apple largely never affected). Our 2013 Haswell
  predates this, which is why it still leaks.
- **Microcode / ISA controls for Spectre v2** — IBRS, STIBP, IBPB, enhanced-IBRS to
  restrict or flush branch-predictor state across privilege/context boundaries.
- **Longer term** — don't let speculation leave observable state: invisible/shadow
  speculation (e.g. InvisiSpec), cache partitioning/flushing across security domains.
  There is an inherent **performance-vs-security tension** — speculation is why CPUs
  are fast, and every mitigation claws back some speed.

---

## References
- [1] speed47, *spectre-meltdown-checker*. <https://github.com/speed47/spectre-meltdown-checker>
- [2] IAIK, *meltdown* PoC. <https://github.com/IAIK/meltdown>
- [3] flxwu, *spectre-attack-demo*. <https://github.com/flxwu/spectre-attack-demo>
- [4] Lipp et al., *Meltdown: Reading Kernel Memory from User Space*, USENIX Security 2018. <https://meltdownattack.com>
- [5] Kocher et al., *Spectre Attacks: Exploiting Speculative Execution*, IEEE S&P 2019. <https://spectreattack.com>

[iaik]: https://github.com/IAIK/meltdown
[flx]: https://github.com/flxwu/spectre-attack-demo
