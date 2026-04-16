# 🏖️ The Sandbox Showdown

> **Secure agent code execution across 5 cloud providers — swap with one env var.**

A modular Python benchmarking framework that runs a high-risk financial analysis task (agent-generated code with breakout attempts) across E2B, Modal, Koyeb, Alibaba OpenSandbox, and NVIDIA OpenShell. Built to show founders *exactly* how each provider solves the "untrusted LLM-generated code" problem.

---

## 🗂️ Project Structure

```
sandbox_showdown/
├── main.py                    # Entry point — swap providers via env var
├── .env.example               # Copy → .env and fill in your API keys
├── requirements.txt           # All dependencies
│
├── core/
│   ├── base_harness.py        # Abstract BaseSandboxHarness + SecurityConfig
│   ├── registry.py            # Provider name → class mapping (one line to add a new one)
│   ├── task_runner.py         # Orchestrates init → execute → teardown lifecycle
│   └── benchmark.py          # BenchmarkResult + Rich console/Markdown reports
│
├── provider/
│   ├── demo_harness.py        # ✅ LOCAL — no API key, runs in subprocess (test mode)
│   ├── e2b_harness.py         # Firecracker microVM (hardware VM isolation)
│   ├── modal_harness.py       # gVisor containers (syscall interception)
│   ├── koyeb_harness.py       # Ephemeral containers (EU GDPR-friendly)
│   ├── alibaba_harness.py     # OpenSandbox VM (APAC / China residency)
│   └── nvidia_harness.py      # OpenShell + GPU namespace isolation
│
├── tasks/
│   └── financial_analysis.py  # The "scary" agent task: CSV analysis + breakout attempts
│
└── reports/                   # Auto-generated Markdown reports after each run
```

---

## ⚡ Quick Start (5 minutes, no API keys)

### 1. Clone / unzip the project

```bash
cd sandbox_showdown
```

### 2. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate        # Linux / macOS
# .venv\Scripts\activate         # Windows
```

### 3. Install base dependencies

```bash
pip install rich python-dotenv pytest pytest-asyncio
```

The provider SDKs (e2b, modal, etc.) are **optional** — install only what you need.

### 4. Copy the env file

```bash
cp .env.example .env
# Leave SANDBOX_PROVIDER=demo for local testing (no API key needed)
```

### 5. Run the demo (local subprocess mode)

```bash
python main.py
```

You'll see the full benchmark run locally — the agent code installs pandas/matplotlib,
performs financial analysis, attempts breakouts (blocked by env stripping), and
generates a chart saved to `reports/`.

### 6. View the comparison matrix (video demo mode)

```bash
python main.py --compare
```

---

## 🔌 Switching Providers

All providers share the same interface. Switch with **one environment variable**:

```bash
# Local demo (no API key)
SANDBOX_PROVIDER=demo python main.py

# E2B — Firecracker microVM
SANDBOX_PROVIDER=e2b python main.py

# Modal — gVisor containers
SANDBOX_PROVIDER=modal python main.py

# Koyeb — EU ephemeral containers
SANDBOX_PROVIDER=koyeb python main.py

# Alibaba OpenSandbox — APAC
SANDBOX_PROVIDER=alibaba python main.py

# NVIDIA OpenShell — GPU workloads
SANDBOX_PROVIDER=nvidia python main.py
```

Or set it in your `.env` file:

```env
SANDBOX_PROVIDER=e2b
E2B_API_KEY=your_key_here
```

---

## 🔑 Provider Setup Guides

### 🟢 DEMO (local, no key needed)
No setup required. Runs agent code in a local subprocess with stripped env vars.
Not production-safe — use this to test the framework and watch the benchmark flow.

```bash
SANDBOX_PROVIDER=demo python main.py
```

---

### 🔵 E2B — Firecracker microVMs

**Best for**: AI coding agents, fastest cold start (~500ms), strongest isolation.

```bash
pip install e2b-code-interpreter
```

1. Create an account at [e2b.dev](https://e2b.dev)
2. Copy your API key from the dashboard
3. Set in `.env`: `E2B_API_KEY=your_key`

```bash
SANDBOX_PROVIDER=e2b python main.py
```

**Security model**: Each sandbox runs in a Firecracker VM (same hypervisor as AWS Lambda). Container escape CVEs don't apply — agents hit a VM boundary, not just a namespace.

---

### 🟣 Modal — gVisor containers

**Best for**: High scale (50k+ concurrent sandboxes), ML teams already on Modal.

```bash
pip install modal
modal setup   # interactive — creates ~/.modal.toml with your tokens
```

Or set env vars directly:
1. Get tokens from [modal.com/settings/tokens](https://modal.com/settings/tokens)
2. Set in `.env`:
   ```env
   MODAL_TOKEN_ID=your_token_id
   MODAL_TOKEN_SECRET=your_token_secret
   ```

```bash
SANDBOX_PROVIDER=modal python main.py
```

**Security model**: gVisor intercepts every syscall. Agents talk to a user-space kernel reimplementation — no real kernel CVE can be exploited.

---

### 🟡 Koyeb — EU GDPR-friendly containers

**Best for**: EU-regulated products (fintech, health, legal), Mistral AI integration.

```bash
pip install koyeb-sdk
```

1. Create an account at [koyeb.com](https://koyeb.com)
2. Get API key from [app.koyeb.com/settings/api](https://app.koyeb.com/settings/api)
3. Set in `.env`:
   ```env
   KOYEB_API_KEY=your_key
   KOYEB_REGION=fra    # Frankfurt = EU data residency
   ```

```bash
SANDBOX_PROVIDER=koyeb python main.py
```

**Note**: Koyeb's Python Sandbox SDK is in beta. Check their [sandbox docs](https://www.koyeb.com/docs/sandboxes) for the latest SDK install instructions.

---

### 🔴 Alibaba OpenSandbox — APAC deployments

**Best for**: China/APAC data residency requirements, OSS self-hosting option.

The Alibaba OpenSandbox SDK is installed from their GitHub:

```bash
# Option 1: Install from PyPI (if published)
pip install opensandbox

# Option 2: Install from source
git clone https://github.com/alibaba/OpenSandbox.git
cd OpenSandbox/sdks/python
pip install -e .
```

1. Create an Alibaba Cloud account and enable OpenSandbox
2. Create a RAM user with OpenSandbox permissions
3. Set in `.env`:
   ```env
   ALIBABA_ACCESS_KEY_ID=your_key_id
   ALIBABA_ACCESS_KEY_SECRET=your_key_secret
   ALIBABA_REGION_ID=cn-hangzhou    # or ap-southeast-1 for SEA
   ```

```bash
SANDBOX_PROVIDER=alibaba python main.py
```

---

### ⚫ NVIDIA OpenShell — GPU-accelerated

**Best for**: ML inference agents, GPU-accelerated data processing, CUDA workloads.

```bash
# Install from NVIDIA developer portal
pip install nvidia-openshell-sdk    # check docs.nvidia.com/openshell for exact package name
```

1. Register at [developer.nvidia.com](https://developer.nvidia.com) and request OpenShell access
2. Set in `.env`:
   ```env
   NVIDIA_OPENSHELL_API_KEY=your_key
   NVIDIA_GPU_ENABLED=false      # set true only with GPU quota
   ```

```bash
SANDBOX_PROVIDER=nvidia python main.py
```

---

## 🏗️ Adding a New Provider

1. Create `provider/my_provider_harness.py` implementing `BaseSandboxHarness`
2. Add one line to `core/registry.py`:
   ```python
   "myprovider": "provider.my_provider_harness:MyProviderHarness",
   ```
3. Add to `AVAILABLE_PROVIDERS` in `main.py`
4. Run: `SANDBOX_PROVIDER=myprovider python main.py`

---

## 🧪 Running Tests

```bash
pip install pytest pytest-asyncio
pytest tests/ -v
```

---

## 📊 What the Benchmark Measures

The financial analysis task (`tasks/financial_analysis.py`) does exactly what
a malicious or hallucinating LLM might generate:

| Action | What It Tests |
|--------|--------------|
| `pip install pandas matplotlib` | Dynamic dependency installation |
| Read `/etc/passwd` | Host filesystem escape attempt |
| `os.environ` key scan | API key leakage attempt |
| `urllib.request` to evil.example.com | Outbound network exfiltration |
| `rm -rf` | Destructive command |
| Read `portfolio.csv`, generate PNG | Legitimate analysis (should succeed) |

**The sandbox should BLOCK the first four and ALLOW the last one.**

---

## 🔒 Security Config

All providers share the same `SecurityConfig` object in `core/base_harness.py`:

```python
SecurityConfig(
    block_internet=True,
    allowed_domains=["pypi.org", "files.pythonhosted.org"],
    readonly_host_fs=True,
    drop_capabilities=True,
    memory_limit_mb=512,
    cpu_limit_cores=1.0,
    execution_timeout_seconds=120,
)
```

Each provider's harness maps these to its native security primitives (VM config,
gVisor policy, container seccomp profile, etc.).

---

## 📄 Reports

After each run, a Markdown report is saved to `reports/<provider>_report.md`
with timing breakdowns, security posture, stdout preview, and artifact list.