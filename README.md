<div align="center">
  
# 🌙 Hanoi Night-Tourism AI

### Context-Aware Smart Tourism & Night Economy Platform Powered by Two-Tower Contrastive Learning, Anti-Backtracking TOPTW Routing & Voice-Enabled Grounded RAG

<p>
  <a href="https://github.com/nqming/hanoi-night-tourism-ai/actions/workflows/ci-cd.yml">
    <img src="https://github.com/nqming/hanoi-night-tourism-ai/actions/workflows/ci-cd.yml/badge.svg" alt="CI/CD Pipeline" />
  </a>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?style=flat&logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/PyTorch-Two--Tower%20Contrastive-EE4C2C?style=flat&logo=pytorch&logoColor=white" alt="PyTorch" />
  <img src="https://img.shields.io/badge/FastAPI-0.115+-009688?style=flat&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Docker-Ready-2496ED?style=flat&logo=docker&logoColor=white" alt="Docker" />
  <img src="https://img.shields.io/badge/Dataset-486%20Hanoi%20POIs-F59E0B?style=flat" alt="486 POIs" />
  <img src="https://img.shields.io/badge/License-MIT-10B981?style=flat" alt="MIT License" />
</p>

<p>
  <strong>🇬🇧 English</strong> &nbsp;|&nbsp; <a href="README.vi.md">🇻🇳 Tiếng Việt</a>
</p>

<p>
  <a href="#-overview">Overview</a> •
  <a href="#-key-features">Key Features</a> •
  <a href="#%EF%B8%8F-system-architecture">Architecture</a> •
  <a href="#-methodology--math">Methodology</a> •
  <a href="#-benchmark-results">Benchmarks</a> •
  <a href="#-quick-start">Quick Start</a> •
  <a href="#-cicd--docker">CI/CD & Docker</a>
</p>

</div>

---

## 🎯 Overview

**Hanoi Night-Tourism AI** is an end-to-end, production-ready AI web platform built to address **Hanoi's Smart Tourism & Night Economy Challenge** (*Bài toán số 15: Phát triển du lịch thông minh và kinh tế đêm*) — supporting the capital's strategic goal of welcoming **12 million international visitors by 2030** by transforming fragmented night-time experiences into seamless, personalized, data-driven journeys.

Instead of relying on static top-10 lists or naive keyword search, the platform combines:
1. **Two-Tower Contrastive Learning (PyTorch Dual-Encoder)** trained with **Symmetric InfoNCE + Hard-Negative Mining** to map bilingual tourist intent and Hanoi destinations into a unified $\mathbb{R}^{64}$ hypersphere.
2. **Anti-Backtracking Time-Window Itinerary Optimizer (TOPTW)** handling overnight wrap-around schedules (`17:00 → 05:00 (+1)`) and exact permutation refinement so travelers never zig-zag or loop back to their starting point.
3. **Interactive Multi-Color Street Map (Leaflet + OpenStreetMap + OSRM)** with GPS geolocation, custom address geocoding, and **parallel lane offset rendering** so overlapping route legs appear cleanly side-by-side.
4. **Voice-Enabled Bilingual Grounded RAG Assistant** supporting real-time Vietnamese/English Speech-to-Text (`🎙️`) and Text-to-Speech (`🔊`) with strict category, post-midnight opening hour, and budget enforcement.

---

## ✨ Key Features

| Capability | Description |
| :--- | :--- |
| 🧠 **Two-Tower Contrastive Learning** | PyTorch Residual Dual-Encoder projecting bilingual queries + temporal/budget/weather context and POI embeddings into a shared L2-normalized space. Supports **Zero-Shot Cold-Start** encoding for newly added night events. |
| 🧭 **Anti-Backtracking TOPTW Solver** | Multi-objective Beam Search + Exact Permutation ($k!$) & 2-Opt refinement. Strictly respects opening hours (including past-midnight wrap-around `00:00–05:00`), budget caps, weather (indoor priority when raining), and start-proximity ordering. |
| 🎨 **Multi-Color Parallel Street Routing** | Every leg (`S → #1`, `#1 → #2`, ...) renders in a distinct high-contrast color along real Hanoi streets via **OSRM**, with **BRouter** and **Valhalla** as further sources when OSRM is slow or unreachable. Loaded routes are kept in the browser, and at most two requests run at a time. Legs that share a street lie side by side, a fixed number of pixels apart at every zoom. Legs under 300 m and pedestrian streets use walking routes; dotted lines are the parts done on foot. |
| 📍 **Dynamic Start Location** | Supports **Browser GPS Geolocation** with automatic Nominatim reverse geocoding, **free-text Hanoi address search**, and **interactive map clicking / draggable `S` marker**. |
| 🎙️ **Voice-Enabled Grounded RAG** | Bilingual (VI/EN) semantic retrieval assistant with strict intent parsing (e.g., *"sau 0h đêm đi ăn gì với tài chính 50k"* → filters strictly to open `night_food` venues `≤ 50,000đ` after `00:00 (+1)`), plus Web Speech API Mic & TTS playback. |
| 🗺️ **486 Real Crawled Hanoi POIs** | Automated crawler aggregating **OpenStreetMap Overpass API** + **Wikipedia REST API** + curated flagship night tours (`422` Night Economy POIs across 40 Hanoi wards, using the boundaries in force since July 2025) with live Admin CRUD. |
| 📅 **Opening Days** | Pick a date, or ask the assistant about "this Saturday": places closed on that day are left out. Days come from OpenStreetMap `opening_hours` or were looked up by hand with their source ([data/place_hours.py](data/place_hours.py)). Unknown days are shown as "call ahead", never guessed. Tet and public holidays get a reminder. |
| 🔁 **Replace, Remove & Add Stops** | Every stop offers alternatives that still fit the time and budget; times, route and comparison are worked out again, with undo. Places added by hand that are closed or over budget get a warning. |
| 🔗 **Share & Save** | A link holds the stops, with no account and nothing stored on the server. The starting point is included only if the visitor agrees. Saved itineraries stay in the browser. |
| 🌦️ **Live Forecast** | From [Open-Meteo](https://open-meteo.com/) (free, no key, up to 16 days ahead). Indoor places come first when rain is likely; visitors can choose for themselves. |
| 🚩 **Reports** | Visitors report closed places, wrong hours or wrong locations. The admin reviews them, corrects the opening days and marks them as done; a report never changes data by itself. |
| 🌐 **Vietnamese / English Interface** | Switch with the button in the header or `?lang=en`. Texts live in [frontend/i18n.js](frontend/i18n.js), and a test fails when a translation is missing. |
| 📊 **Evaluation & Analytics Dashboard** | Built-in interactive Chart.js analytics plotting InfoNCE training convergence, Benchmark comparisons (`NDCG@10`, `MRR`, `Recall@K`, `Cold-Start Hit@10`), and Before-vs-After route optimization gains. |

---

## 🏗️ System Architecture

```mermaid
flowchart LR
    subgraph Data["1. Automated Data Pipeline"]
        OSM["OpenStreetMap\nOverpass API"] --> CRAWL["crawl_hanoi_pois.py"]
        WIKI["Wikipedia VI/EN\nREST API"] --> CRAWL
        CUR["60 Flagship Night\nEconomy Venues"] --> CRAWL
        CRAWL --> DB[("486 Hanoi POIs\nJSON / CSV")]
    end

    subgraph ML["2. Contrastive Learning & Optimization Core"]
        DB --> FE["Bilingual TF-IDF + SVD\n& Cyclic Time Features"]
        FE --> TT["PyTorch Two-Tower\nDual-Encoder (InfoNCE)"]
        TT --> EMB[("L2-Normalized\nR^64 Embeddings")]
        EMB --> TOPTW["Anti-Backtracking\nTOPTW Solver"]
        EMB --> RAG["Grounded Bilingual\nRAG Engine"]
    end

    subgraph App["3. FastAPI + Interactive Web Client"]
        TOPTW --> API["FastAPI REST Server\n(/api/recommend, /optimize,\n/chat, /pois, /metrics)"]
        RAG --> API
        DB <--> API
        API <--> UI["Web App\nLeaflet + OSRM + Chart.js\n+ Web Speech Voice AI"]
    end
```

---

## 🔬 Methodology & Math

### 1. Two-Tower Contrastive Learning (Dual-Encoder InfoNCE)

Given a batch of $B$ triplets $`\{(\mathbf{x}_i^{\text{ctx}}, \mathbf{x}_i^{+}, \mathbf{x}_i^{-})\}_{i=1}^B`$ where $`\mathbf{x}_i^{-}`$ is an explicit **Hard Negative** (a venue that closes before the requested night window, exceeds budget, mismatches category, or is outdoors during rain), the Context Tower $`f_\theta`$ and POI Tower $`g_\phi`$ output unit-norm embeddings $`\mathbf{u}_i, \mathbf{v}_i^+, \mathbf{v}_i^- \in \mathbb{S}^{63}`$.

We optimize a **Symmetric InfoNCE Loss** with learnable temperature $\tau$ plus an explicit **Hard-Negative Margin Penalty**:

$$\mathcal{L}_{\text{c2p}} = -\frac{1}{B}\sum_{i=1}^{B} \log \frac{\exp(\mathbf{u}_i^\top \mathbf{v}_i^+ / \tau)}{\sum_{j=1}^{B}\exp(\mathbf{u}_i^\top \mathbf{v}_j^+ / \tau) + \sum_{k=1}^{B}\exp(\mathbf{u}_i^\top \mathbf{v}_k^- / \tau)}$$

$$\mathcal{L}_{\text{total}} = 0.65\,\mathcal{L}_{\text{c2p}} + 0.35\,\mathcal{L}_{\text{p2c}} + \lambda \cdot \frac{1}{B}\sum_{i=1}^{B}\max\big(0,\, m - (\mathbf{u}_i^\top \mathbf{v}_i^+ - \mathbf{u}_i^\top \mathbf{v}_i^-)\big)$$

### 2. Anti-Backtracking Day-to-Night TOPTW Objective

Over the Top-K Contrastive candidates, our solver finds an ordered itinerary $\mathcal{P} = (p_1, \dots, p_m)$ maximizing:

$$
U(\mathcal{P}) = \sum_{p \in \mathcal{P}} \text{sim}(\mathbf{u}, \mathbf{v}_p) + \alpha\,\text{Diversity}(\mathcal{P}) + \beta\,\text{NightStops}(\mathcal{P}) + \gamma\,\mathbb{I}_{\text{near-start}}(p_1) - \eta_1\,\text{Dist}(\mathcal{P}) - \eta_2\,\text{Wait}(\mathcal{P}) - \eta_3\,\text{Backtrack}(\mathcal{P})
$$

subject to strict opening-hour feasibility across overnight windows ($t \in [6.0, 30.0]$ where $24.0 = 00\text{:}00\text{ (+1)}$) and total budget $\sum_{p \in \mathcal{P}} \text{cost}(p) \le B_{\max}$.

---

## 📊 Benchmark Results

### 1. Natural questions (primary measure)

**60 hand-written questions** phrased the way visitors ask ([data/eval/independent_queries.json](data/eval/independent_queries.json)). They share neither wording nor scoring rule with the training data and go through the assistant's own parser. The blending weight was chosen on 35 separate `dev` questions.

| System | Correct place in the 4 shown | Recall@4 | MRR@4 | NDCG@4 |
| :--- | :---: | :---: | :---: | :---: |
| Popularity Baseline | 6.7% | 5.4% | 0.0347 | 0.0383 |
| Two-Tower alone | 35.0% | 19.9% | 0.2528 | 0.1883 |
| Keywords alone (TF-IDF) | 83.3% | 62.8% | 0.6569 | 0.5892 |
| **Full assistant (Two-Tower + keywords + filters)** | **96.7%** | **85.7%** | **0.9361** | **0.8624** |

> **Key Takeaway:** the Two-Tower model learns the general fit (kind of place, hours, price, weather) but does not recognise a specific dish or show, so on its own it is worse than keyword search. Combining both works best. The questions were written by the developers and the set is small; adding real user questions is encouraged.

### 2. Simulated questions

300 generated contexts across **206 Hanoi POIs** (the 49 minor sights that are never recommended are left out), including **30 Cold-Start POIs** never seen during training. The wording does not overlap with training, but the answers come from **the same scoring rule**, so this table shows how well the model learned that rule, not its accuracy for real users.

| Model | Recall@5 | Recall@10 | MRR | NDCG@10 | Constraint Sat. @5 | Cold-Start Hit@10 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Popularity Baseline | 0.1327 | 0.1309 | 0.2294 | 0.1205 | 71.7% | 40.8% |
| TF-IDF Content-Based | 0.2487 | 0.2885 | 0.4621 | 0.2829 | 77.5% | 48.3% |
| **Two-Tower Contrastive Learning** | **0.7827** | **0.7739** | **0.9194** | **0.7865** | **95.4%** | **62.2%** |

---

## 🚀 Quick Start

### Option 1: Docker Compose (Recommended)

```bash
git clone https://github.com/nqming/hanoi-night-tourism-ai.git
cd hanoi-night-tourism-ai
docker compose up -d --build
```

Open in your browser:
- **Web Application:** `http://localhost:8000`
- **Interactive Swagger API Docs:** `http://localhost:8000/docs`

### Option 2: Local Python Setup

```bash
git clone https://github.com/nqming/hanoi-night-tourism-ai.git
cd hanoi-night-tourism-ai

# Install dependencies
pip install -r requirements.txt

# (Optional) Add new Hanoi places from OpenStreetMap & Wikipedia; stored places are kept, repeats are skipped
python data/crawl_hanoi_pois.py

# (Optional) Regenerate contrastive triplets & retrain PyTorch model
python data/generate_training_pairs.py
python ml/train.py   # also runs ml/evaluate_independent.py

# Run the full test suite (90 tests; those that open the web app need Chrome or Edge)
python -m unittest discover -s tests -v

# Run the 20 report test cases (10 system, 10 attack) and save their pictures to docs/test-report
python tests/test_cases.py

# Launch FastAPI + Frontend server
cp .env.example .env.local   # then fill in the keys you need
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload --env-file .env.local
```

**Admin access:** adding, editing and deleting POIs requires the `ADMIN_API_KEY` environment variable on the server; the web app asks for this key on the first write (API clients send it as the `X-Admin-Key` header). While it is unset, those endpoints stay disabled. To call the API from another domain, list it in `ALLOWED_ORIGINS` (comma-separated).

*(Optional)* The chat can have Claude (`claude-opus-5-6`, change it with `CLAUDE_MODEL`) write its answers from the places the retriever found. On your own computer run `ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart` and set `ANTHROPIC_PROFILE=default`; on a server set `ANTHROPIC_API_KEY`. Usage is billed to your Claude Console organization, capped at `CLAUDE_DAILY_LIMIT` answers a day (default 200). Without a credential, or when a call fails, the built-in answers are used, free and offline.

**Abuse limits:** each visitor can call the AI endpoints 60 times a minute, and send 6 reports or 10 wrong admin keys in 10 minutes; request bodies are capped at 512 KB ([backend/protection.py](backend/protection.py)). Results of the attack tests are in [docs/test-report](docs/test-report/README.md) (Vietnamese).

**Estimated data:** OpenStreetMap has no prices and often no opening hours, so those are estimates, shown with `~`. Statues, plaques and zoo enclosures (`suggest: false`) stay on the map and can be found by name, but are never recommended.

**Where admin changes are stored:** by default in `data/processed/hanoi_pois.json`. On Render's free plan that file is lost on every restart, so set `DATABASE_URL` to a Postgres database (for example [Neon](https://neon.com), free plan). `/api/health` reports `"storage": "postgres"` once connected.

---

## 🔌 REST API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Service healthcheck, POI count, and learned Contrastive temperature $\tau$ |
| `GET` | `/api/pois` | Query/filter 480+ Hanoi POIs by ward or area, category, night-only, or keyword |
| `POST` | `/api/pois` | 🔑 Add a new destination/night event + instant Zero-Shot Contrastive encoding |
| `PUT` / `DELETE` | `/api/pois/{id}` | 🔑 Update or remove a POI and sync the vector index |
| `POST` | `/api/recommend` | Two-Tower Contrastive Learning ranked POI recommendations |
| `POST` | `/api/optimize-itinerary` | Anti-backtracking TOPTW Day-to-Night itinerary + Naive Baseline comparison |
| `POST` | `/api/chat` | Grounded Bilingual (VI/EN) RAG Assistant with strict time/budget/category parsing |
| `GET` | `/api/metrics` | Full Contrastive Learning benchmark metrics, training curves & dataset stats |

<details>
<summary><b>Example: Post-Midnight 50k Street Food RAG Query (curl)</b></summary>

```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "Sau 0h đêm thì đi ăn gì với tài chính 50k?"}'
```

</details>

---

## ⚙️ CI/CD & Docker

The repository ships with a complete production **GitHub Actions CI/CD pipeline** (`.github/workflows/ci-cd.yml`) triggered on every push and pull request:

1. **Lint & Test (`lint-and-test`)**: Runs `ruff` static analysis, executes all `pytest` unit & FastAPI integration tests, and enforces a strict **ML Quality Gate** (`NDCG@10 > 0.65`, plus at least 80% of the hand-written questions answered correctly and better than keyword search).
2. **Docker Build & Live Smoke Test (`docker-build-and-smoke-test`)**: Builds the non-root `python:3.12-slim` + CPU PyTorch image via Buildx cache, spins up a real container, and validates live HTTP responses from `/api/health`, `/api/recommend`, and `/api/optimize-itinerary`.
3. **Automated Registry Publishing (`ghcr.io`)**: Automatically tags (`latest`, `sha-<commit>`, `v*`) and pushes verified images to **GitHub Container Registry** (`ghcr.io/nqming/hanoi-night-tourism-ai:latest`).

---

## 📂 Project Structure

```text
hanoi-night-tourism-ai/
├── .github/workflows/ci-cd.yml     # Automated CI/CD: Lint -> Test -> Build -> Smoke Test -> GHCR Push
├── Dockerfile                      # Production container (Python 3.12 + CPU PyTorch + non-root + healthcheck)
├── docker-compose.yml              # One-command deployment with persistent POI volume
├── data/
│   ├── wards.py, hanoi_wards.json  # Current wards (July 2025), looked up from coordinates (OpenStreetMap, ODbL)
│   ├── curated_hanoi_night.py      # 60 curated flagship Hanoi Night Economy venues
│   ├── crawl_hanoi_pois.py         # Automated OpenStreetMap Overpass + Wikipedia crawler
│   ├── osm_picks.py                # Hand-picked OSM places with their own descriptions and prices
│   ├── generate_training_pairs.py  # Bilingual Positive & Hard-Negative triplet generator
│   └── processed/                  # hanoi_pois.json (486 POIs), hanoi_pois.csv, training_pairs.json
├── ml/
│   ├── features.py                 # Bilingual TF-IDF + SVD + cyclic temporal & structured encoders
│   ├── model.py                    # PyTorch Two-Tower Contrastive Net (InfoNCE + Hard-Negative Margin)
│   ├── train.py                    # End-to-end training & 3-way benchmark evaluator
│   ├── inference.py                # Thread-safe retrieval engine with Zero-Shot POI hot-encoding
│   ├── optimizer.py                # Anti-backtracking TOPTW solver & Naive Baseline comparator
│   ├── rag_assistant.py            # Grounded VI/EN RAG engine with strict midnight/budget/category parsing
│   └── checkpoints/                # Trained weights, feature extractor, embeddings & metrics.json
├── backend/                        # FastAPI app, Pydantic v2 schemas, thread-safe POI CRUD storage
├── frontend/                       # Tailwind UI, Leaflet + OSRM multi-color parallel legs, Web Speech Voice AI (colours, fonts, spacing: tokens at the top of styles.css)
└── tests/
    ├── test_suite.py               # 70 unit & FastAPI integration tests
    ├── test_cases.py               # 20 end-to-end cases for the report: 10 system, 10 attack
    └── browser.py, evidence.py     # Headless Chrome/Edge driver; pictures and tables of the results
```

---

## 👨‍💻 Author & Academic Attribution

- **Author:** Nguyễn Quang Minh ([@nqming](https://github.com/nqming))
- **Research Topic:** *Bài toán số 15 — Phát triển du lịch thông minh và kinh tế đêm tại Hà Nội* (Smart Tourism & Night Economy Development in Hanoi)
