#!/usr/bin/env python3
"""Build static SPA and JSON CDN schemas for hummbl-broadcast.

Target Subdomain: broadcast.hummbl.dev
Zero Marginal Cost Floor: 100% client-side vanilla SPA, zero external scripts.

Honesty invariant: this builder MUST NOT emit operational state it cannot
observe. The published artifacts are static files on a CDN; they can describe
what the pipeline is *designed* to do, never what it is *currently* doing.
The pipeline is a skeleton with no verified real generation run (see README.md
"Status" and docs/benchmarks.md "Status: NOT RUN"), so every published surface
is labelled pre-alpha and all receipt data is labelled mock.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PUBLIC_DIR = REPO_ROOT / "public"
API_DIR = PUBLIC_DIR / "api"

# Single source of truth for pricing: the package's verified table. Imported
# rather than restated so the published page cannot drift from the code.
# Fail loud if unavailable -- never fall back to hardcoded guesses, because a
# stale rate on the published page is exactly the drift this import prevents.
#
# The repo uses a src layout, so fall back to importing from src/ directly when
# the package is not installed (a bare checkout, or a pre-push hook running
# pytest outside a venv). Raise ImportError, not SystemExit: this module is
# imported by tests, and SystemExit during collection aborts the whole pytest
# run with INTERNALERROR instead of reporting a normal collection error.
try:
    from hummbl_broadcast.models import PRICE_PER_SECOND, ModelTier
except ImportError:  # pragma: no cover - depends on install state
    sys.path.insert(0, str(REPO_ROOT / "src"))
    try:
        from hummbl_broadcast.models import PRICE_PER_SECOND, ModelTier
    except ImportError as exc:
        raise ImportError(
            "build_site.py needs hummbl_broadcast.models.PRICE_PER_SECOND so "
            "the published rate card cannot drift from the code. Install the "
            'package with: pip install -e ".[dev]"'
        ) from exc

# Same rule as the rate card, applied to the daily cost cap: the published cap
# is the governor default, not a figure typed into the page. Example TOML files
# may set a different cap, so the page must not restate one.
try:
    from hummbl_broadcast.config import CostGovernorConfig
except ImportError:  # pragma: no cover - depends on install state
    sys.path.insert(0, str(REPO_ROOT / "src"))
    try:
        from hummbl_broadcast.config import CostGovernorConfig
    except ImportError as exc:
        raise ImportError(
            "build_site.py needs hummbl_broadcast.config.CostGovernorConfig so "
            "the published daily cost cap cannot drift from the governor. "
            'Install the package with: pip install -e ".[dev]"'
        ) from exc

# The published status sentence comes from the claim contract, so the page
# cannot drift from the gate that decides which proofs may be called playback.
try:
    from hummbl_broadcast.claim import ClockGate, status_sentence
except ImportError:  # pragma: no cover - depends on install state
    sys.path.insert(0, str(REPO_ROOT / "src"))
    try:
        from hummbl_broadcast.claim import ClockGate, status_sentence
    except ImportError as exc:
        raise ImportError(
            "build_site.py needs hummbl_broadcast.claim so the published status "
            "sentence cannot drift from the claim contract. Install the package "
            'with: pip install -e ".[dev]"'
        ) from exc

# Published state. The pipeline has never completed a verified real run.
BROADCAST_STATE = status_sentence(ClockGate.DESIGN_NOTE)
PIPELINE_STAGE = "skeleton"

PRICE_H3 = PRICE_PER_SECOND[ModelTier.H3]
PRICE_H3_MAX_480 = PRICE_PER_SECOND[ModelTier.H3_MAX_480P]
PRICE_H3_MAX_768 = PRICE_PER_SECOND[ModelTier.H3_MAX_768P]

DAILY_COST_CAP_USD = CostGovernorConfig().max_cost_per_day_usd


SCHEDULE_DATA = [
    {
        "id": "morning-sitrep",
        "state": "planned",
        "time_utc": "08:00 - 08:30",
        "title": "Morning Fleet SITREP & Autonomous Briefing",
        "description": "Daily automated synthesis of git commits, coordination bus traffic, CI/CD telemetry, and overnight agent deliverables.",
        "segment_type": "briefing",
        "adapter": "MiniMax-H3 Max",
        "resolution": "768p"
    },
    {
        "id": "ai-safety-pulse",
        "state": "planned",
        "time_utc": "12:00 - 13:00",
        "title": "AI Governance, Compliance & Model Risk Pulse",
        "description": "Analysis of federal AI safety standards, NIST AI RMF profiles, adversarial red-team test findings, and model boundary audits.",
        "segment_type": "compliance",
        "adapter": "MiniMax-H3",
        "resolution": "768p"
    },
    {
        "id": "dev-live-mesh",
        "state": "planned",
        "time_utc": "16:00 - 17:00",
        "title": "Live Architecture & Multi-Agent Coordination",
        "description": "Live walkthrough of Crab Protocol implementations, zero-dependency client SPAs, and edge deployment automation.",
        "segment_type": "engineering",
        "adapter": "MiniMax-H3 Max",
        "resolution": "1080p"
    },
    {
        "id": "ambient-bus-sonification",
        "state": "planned",
        "time_utc": "20:00 - 04:00",
        "title": "Ambient Bus Sonification & Fleet Nightwatch",
        "description": "Algorithmic Web Audio acoustic stream mapped to live bus message frequency, system thermal states, and GPU research runs.",
        "segment_type": "ambient",
        "adapter": "Procedural Audio Synth",
        "resolution": "480p"
    }
]


PAGES_HEADERS = """/*
  Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'; object-src 'none'; upgrade-insecure-requests
  Strict-Transport-Security: max-age=31536000; includeSubDomains; preload
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()
  Cross-Origin-Opener-Policy: same-origin
  Cross-Origin-Resource-Policy: same-origin
  Cache-Control: public, max-age=0, must-revalidate, no-transform

/styles.css
  ! Cache-Control
  Cache-Control: public, max-age=31536000, immutable, no-transform

/app.js
  ! Cache-Control
  Cache-Control: public, max-age=31536000, immutable, no-transform

/api/*
  ! Cache-Control
  ! Cross-Origin-Resource-Policy
  Cache-Control: public, max-age=300, stale-while-revalidate=3600, no-transform
  Cross-Origin-Resource-Policy: cross-origin
  Access-Control-Allow-Origin: *
"""


STYLES_CSS = """:root {
  --bg: #090a10;
  --card-bg: rgba(18, 19, 29, 0.85);
  --card-border: #222538;
  --text: #f3f4f6;
  --text-muted: #9ca3af;
  --primary: #f43f5e;
  --primary-dim: rgba(244, 63, 94, 0.15);
  --accent: #38bdf8;
  --accent-dim: rgba(56, 189, 248, 0.15);
  --success: #10b981;
  --success-dim: rgba(16, 185, 129, 0.15);
  --font-mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
}

* {
  box-sizing: border-box;
  margin: 0;
  padding: 0;
}

body {
  background: var(--bg);
  color: var(--text);
  font-family: var(--font-sans);
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  line-height: 1.5;
}

.skip-link {
  position: absolute;
  top: -100px;
  left: 1rem;
  background: var(--accent);
  color: #090a10;
  padding: 0.5rem 0.9rem;
  border-radius: 6px;
  font-weight: 700;
  text-decoration: none;
  z-index: 1000;
}

.skip-link:focus {
  top: 0.75rem;
}

:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

header {
  background: rgba(9, 10, 16, 0.95);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--card-border);
  position: sticky;
  top: 0;
  z-index: 100;
  padding: 1rem 2rem;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 1rem;
}

.brand {
  display: flex;
  align-items: center;
  gap: 0.75rem;
}

.brand-subtitle {
  font-size: 0.75rem;
  color: var(--text-muted);
}

.offline-dot {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: var(--text-muted);
  border: 1px solid #4b5563;
}

.notice {
  background: var(--accent-dim);
  border: 1px solid var(--accent);
  color: var(--text);
  border-radius: 8px;
  padding: 0.9rem 1.1rem;
  margin-bottom: 1.5rem;
  font-size: 0.875rem;
  line-height: 1.55;
}

.notice strong {
  color: var(--accent);
}

.badge-mock {
  background: var(--accent-dim);
  color: var(--accent);
  border: 1px solid var(--accent);
  padding: 0.15rem 0.5rem;
  font-size: 0.7rem;
  border-radius: 4px;
  font-family: var(--font-mono);
  font-weight: 700;
  letter-spacing: 0.05em;
}

.brand h1 {
  font-size: 1.25rem;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.badge {
  background: var(--primary-dim);
  color: var(--primary);
  border: 1px solid var(--primary);
  padding: 0.15rem 0.5rem;
  font-size: 0.75rem;
  border-radius: 4px;
  font-family: var(--font-mono);
  font-weight: 700;
  letter-spacing: 0.05em;
}

nav {
  display: flex;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.nav-btn {
  background: transparent;
  border: 1px solid transparent;
  color: var(--text-muted);
  padding: 0.4rem 0.8rem;
  border-radius: 6px;
  cursor: pointer;
  font-size: 0.875rem;
  font-weight: 500;
  transition: all 0.15s ease;
}

.nav-btn:hover {
  color: var(--text);
  background: rgba(255, 255, 255, 0.05);
}

.nav-btn.active {
  color: var(--primary);
  background: var(--primary-dim);
  border-color: var(--primary);
}

main {
  max-width: 1200px;
  margin: 0 auto;
  padding: 2rem;
  width: 100%;
  flex: 1;
}

.hero {
  background: linear-gradient(180deg, rgba(244, 63, 94, 0.08) 0%, transparent 100%);
  border: 1px solid var(--card-border);
  border-radius: 12px;
  padding: 2rem;
  margin-bottom: 2rem;
}

.hero h2 {
  font-size: 1.75rem;
  font-weight: 800;
  margin-bottom: 0.5rem;
  color: #fff;
}

.hero p {
  color: var(--text-muted);
  max-width: 820px;
  font-size: 0.95rem;
  line-height: 1.6;
}

.stats-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 1.25rem;
  margin-bottom: 2rem;
}

.stat-card {
  background: var(--card-bg);
  border: 1px solid var(--card-border);
  border-radius: 10px;
  padding: 1.25rem;
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.stat-label {
  font-size: 0.8rem;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.stat-value {
  font-size: 1.75rem;
  font-weight: 700;
  color: var(--text);
  font-family: var(--font-mono);
}

.stat-value-state {
  color: var(--text-muted);
  font-size: 1.1rem;
}

.stat-value-cap {
  color: var(--success);
}

.stat-value-floor {
  font-size: 1.25rem;
  color: var(--accent);
}

.view-section {
  display: none;
}

.view-section.active {
  display: block;
}

.panel {
  background: var(--card-bg);
  border: 1px solid var(--card-border);
  border-radius: 10px;
  padding: 1.5rem;
  margin-bottom: 1.5rem;
}

.panel h3 {
  font-size: 1.15rem;
  margin-bottom: 1rem;
  color: #fff;
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.panel-lead {
  font-size: 0.85rem;
  color: var(--text-muted);
  margin-bottom: 1rem;
}

.schedule-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 1.25rem;
}

.sched-card {
  background: #0f1019;
  border: 1px solid var(--card-border);
  border-radius: 8px;
  padding: 1.25rem;
  display: flex;
  flex-direction: column;
  gap: 0.6rem;
}

.sched-time {
  font-family: var(--font-mono);
  font-size: 0.75rem;
  color: var(--primary);
  background: var(--primary-dim);
  padding: 0.15rem 0.5rem;
  border-radius: 4px;
  width: fit-content;
}

.sched-title {
  font-size: 1rem;
  font-weight: 700;
  color: #fff;
}

.sched-desc {
  font-size: 0.85rem;
  color: var(--text-muted);
  line-height: 1.5;
}

.sched-tags {
  display: flex;
  gap: 0.5rem;
  margin-top: auto;
  flex-wrap: wrap;
}

.tag {
  font-family: var(--font-mono);
  font-size: 0.7rem;
  padding: 0.15rem 0.4rem;
  border-radius: 4px;
  border: 1px solid var(--card-border);
  color: var(--text-muted);
}

.tag-accent {
  border-color: var(--accent);
  color: var(--accent);
}

.composer-layout {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 1.5rem;
}

@media (max-width: 800px) {
  .composer-layout {
    grid-template-columns: 1fr;
  }
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 0.4rem;
  margin-bottom: 1rem;
}

label {
  font-size: 0.8rem;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

input, textarea, select {
  background: #08090e;
  border: 1px solid var(--card-border);
  color: var(--text);
  padding: 0.6rem 0.8rem;
  border-radius: 6px;
  font-family: inherit;
  font-size: 0.875rem;
}

textarea {
  resize: vertical;
  min-height: 90px;
}

input:focus, textarea:focus, select:focus {
  border-color: var(--primary);
}

.cost-preview {
  background: #08090e;
  border: 1px solid var(--card-border);
  border-radius: 8px;
  padding: 1.25rem;
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.cost-preview h4 {
  color: #fff;
  font-size: 1rem;
}

.cost-disclaimer {
  font-size: 0.75rem;
  color: var(--text-muted);
}

.cost-row {
  display: flex;
  justify-content: space-between;
  font-size: 0.85rem;
  border-bottom: 1px solid var(--card-border);
  padding-bottom: 0.5rem;
}

.cost-row-last {
  display: flex;
  justify-content: space-between;
  font-size: 0.85rem;
}

.cost-row-label {
  color: var(--text-muted);
}

.cost-value-success {
  color: var(--success);
  font-family: var(--font-mono);
}

.cost-value-accent {
  color: var(--accent);
  font-family: var(--font-mono);
}

.cost-value-mono {
  font-family: var(--font-mono);
}

.watermark-note {
  margin-top: 1rem;
  font-size: 0.75rem;
  color: var(--text-muted);
  background: #0e0f17;
  padding: 0.75rem;
  border-radius: 6px;
}

.table-scroll {
  overflow-x: auto;
}

table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.85rem;
}

th, td {
  padding: 0.75rem;
  text-align: left;
  border-bottom: 1px solid var(--card-border);
}

th {
  color: var(--text-muted);
  font-weight: 600;
  text-transform: uppercase;
  font-size: 0.75rem;
  letter-spacing: 0.05em;
}

.cell-ts {
  color: var(--text-muted);
  font-size: 0.75rem;
  font-family: var(--font-mono);
}

.cell-event-code {
  color: var(--accent);
}

.cell-task-id {
  font-size: 0.7rem;
  font-family: var(--font-mono);
  color: var(--text-muted);
}

.cell-mono {
  font-family: var(--font-mono);
}

.cell-note {
  font-size: 0.75rem;
  color: var(--text-muted);
}

.cell-absent {
  color: var(--text-muted);
}

.cell-empty {
  text-align: center;
  color: var(--text-muted);
  padding: 1.5rem;
}

.api-list {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.api-card {
  background: #0f1019;
  padding: 1rem;
  border-radius: 8px;
  border: 1px solid var(--card-border);
}

.api-card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 0.5rem;
}

.api-path {
  font-family: var(--font-mono);
  color: var(--primary);
}

.api-link {
  color: var(--text-muted);
  font-size: 0.8rem;
  text-decoration: none;
  border: 1px solid var(--card-border);
  padding: 0.2rem 0.5rem;
  border-radius: 4px;
}

.api-link:hover {
  color: var(--text);
  border-color: var(--accent);
}

.api-desc {
  font-size: 0.8rem;
  color: var(--text-muted);
  margin-top: 0.25rem;
}

.not-found-panel {
  max-width: 680px;
  margin: 3rem auto;
  text-align: center;
}

.not-found-panel p {
  color: var(--text-muted);
  margin: 0.75rem 0 1.5rem;
}

.not-found-link {
  display: inline-block;
  background: var(--primary-dim);
  color: var(--primary);
  border: 1px solid var(--primary);
  padding: 0.5rem 1rem;
  border-radius: 6px;
  text-decoration: none;
  font-weight: 600;
}

footer {
  border-top: 1px solid var(--card-border);
  padding: 1.5rem 2rem;
  text-align: center;
  font-size: 0.8rem;
  color: var(--text-muted);
  background: #06070a;
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    transition-duration: 0.001ms !important;
    animation-duration: 0.001ms !important;
  }
}
"""


APP_JS = """(function () {
  'use strict';

  function loadBootstrap() {
    var node = document.getElementById('broadcast-bootstrap');
    if (!node) return { schedule: [], receipts: [], rates: {} };
    try {
      return JSON.parse(node.textContent || '{}');
    } catch (_err) {
      return { schedule: [], receipts: [], rates: {} };
    }
  }

  var DATA = loadBootstrap();
  var SCHEDULE = Array.isArray(DATA.schedule) ? DATA.schedule : [];
  var RECEIPTS = Array.isArray(DATA.receipts) ? DATA.receipts : [];
  var RATES = DATA.rates && typeof DATA.rates === 'object' ? DATA.rates : {};

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function switchTab(tabId) {
    var btns = Array.from(document.querySelectorAll('.nav-btn'));
    var views = Array.from(document.querySelectorAll('.view-section'));

    btns.forEach(function (btn) {
      var isTarget = btn.getAttribute('data-tab') === tabId;
      btn.classList.toggle('active', isTarget);
      btn.setAttribute('aria-selected', isTarget ? 'true' : 'false');
      btn.setAttribute('tabindex', isTarget ? '0' : '-1');
    });

    views.forEach(function (view) {
      var isTarget = view.id === 'view-' + tabId;
      view.classList.toggle('active', isTarget);
      view.hidden = !isTarget;
      view.setAttribute('tabindex', isTarget ? '0' : '-1');
    });
  }

  function renderSchedule() {
    var container = document.getElementById('scheduleContainer');
    if (!container) return;
    container.replaceChildren();

    SCHEDULE.forEach(function (s) {
      var card = el('div', 'sched-card');
      card.appendChild(el('div', 'sched-time', s.time_utc + ' UTC'));
      card.appendChild(el('div', 'sched-title', s.title));
      card.appendChild(el('div', 'sched-desc', s.description));

      var tags = el('div', 'sched-tags');
      tags.appendChild(el('span', 'tag', s.adapter));
      tags.appendChild(el('span', 'tag', s.resolution));
      tags.appendChild(el('span', 'tag tag-accent', s.state));
      card.appendChild(tags);

      container.appendChild(card);
    });
  }

  function updateCostForecast() {
    var adapterEl = document.getElementById('adapterSelect');
    var durationEl = document.getElementById('durationSelect');
    var costEl = document.getElementById('costEstimate');
    var latencyEl = document.getElementById('latencyEstimate');
    if (!adapterEl || !durationEl || !costEl || !latencyEl) return;

    var adapter = adapterEl.value;
    var duration = parseInt(durationEl.value, 10) || 4;
    var costRate = RATES[adapter] !== undefined ? Number(RATES[adapter]) : 0.0;
    var totalCost = (costRate * duration).toFixed(2);
    costEl.textContent = '$' + totalCost + ' USD';
    // Latency stays unasserted until docs/benchmarks.md is actually run.
    latencyEl.textContent = 'not measured';
  }

  // Render ONLY fields the Receipt model actually emits. An absent value is
  // shown as an em dash -- never substituted with a plausible-looking default.
  // Fabricating a cost, model, duration or status here would turn mock smoke
  // output into a false audit record.
  function appendValue(parent, v, prefix, suffix) {
    if (v === null || v === undefined || v === '') {
      parent.appendChild(el('span', 'cell-absent', '\\u2014'));
      return;
    }
    parent.appendChild(document.createTextNode((prefix || '') + String(v) + (suffix || '')));
  }

  function renderReceipts() {
    var tbody = document.getElementById('receiptsTableBody');
    if (!tbody) return;
    tbody.replaceChildren();

    if (!RECEIPTS || RECEIPTS.length === 0) {
      var emptyRow = el('tr');
      var emptyCell = el('td', 'cell-empty', 'No receipt log present in this build');
      emptyCell.colSpan = 8;
      emptyRow.appendChild(emptyCell);
      tbody.appendChild(emptyRow);
      return;
    }

    RECEIPTS.forEach(function (r) {
      var tr = el('tr');

      var tdTs = el('td', 'cell-ts');
      appendValue(tdTs, r.ts);
      tr.appendChild(tdTs);

      var tdEvent = el('td');
      var codeEvent = el('code', 'cell-event-code');
      appendValue(codeEvent, r.event);
      tdEvent.appendChild(codeEvent);
      tr.appendChild(tdEvent);

      var tdPrompt = el('td');
      appendValue(tdPrompt, r.prompt_id);
      tr.appendChild(tdPrompt);

      var tdTask = el('td', 'cell-task-id');
      appendValue(tdTask, r.task_id);
      tr.appendChild(tdTask);

      var tdTier = el('td');
      appendValue(tdTier, r.tier);
      tr.appendChild(tdTier);

      var tdLatency = el('td', 'cell-mono');
      appendValue(tdLatency, r.latency_seconds, '', 's');
      tr.appendChild(tdLatency);

      var tdCost = el('td', 'cell-mono');
      appendValue(tdCost, r.cost_usd, '$', '');
      tr.appendChild(tdCost);

      var tdNote = el('td', 'cell-note');
      appendValue(tdNote, r.note);
      tr.appendChild(tdNote);

      tbody.appendChild(tr);
    });
  }

  function bindEvents() {
    var btns = Array.from(document.querySelectorAll('.nav-btn'));
    btns.forEach(function (btn, idx) {
      btn.addEventListener('click', function () {
        var tabId = btn.getAttribute('data-tab');
        if (tabId) switchTab(tabId);
      });
      btn.addEventListener('keydown', function (ev) {
        var nextIdx = idx;
        if (ev.key === 'ArrowRight') nextIdx = (idx + 1) % btns.length;
        else if (ev.key === 'ArrowLeft') nextIdx = (idx - 1 + btns.length) % btns.length;
        else if (ev.key === 'Home') nextIdx = 0;
        else if (ev.key === 'End') nextIdx = btns.length - 1;
        else return;
        ev.preventDefault();
        var nextBtn = btns[nextIdx];
        nextBtn.focus();
        var nextTab = nextBtn.getAttribute('data-tab');
        if (nextTab) switchTab(nextTab);
      });
    });

    ['promptInput', 'adapterSelect', 'durationSelect', 'resSelect'].forEach(function (id) {
      var node = document.getElementById(id);
      if (node) {
        node.addEventListener('input', updateCostForecast);
        node.addEventListener('change', updateCostForecast);
      }
    });
  }

  window.addEventListener('DOMContentLoaded', function () {
    renderSchedule();
    updateCostForecast();
    renderReceipts();
    bindEvents();
  });
})();
"""


def _asset_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:12]


def load_mock_receipts() -> tuple[list[dict], bool]:
    """Load mock-adapter receipts, if a local smoke run left any.

    Returns (receipts, file_present). receipts.mock.jsonl is gitignored, so a
    clean CI checkout legitimately has none -- that must publish as an empty
    log, never as fabricated rows. The caller records provenance either way.
    """
    receipts_file = REPO_ROOT / "receipts.mock.jsonl"
    if not receipts_file.exists():
        return [], False
    receipts = []
    for line in receipts_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            # A malformed line is skipped rather than published as a receipt.
            with contextlib.suppress(json.JSONDecodeError):
                receipts.append(json.loads(line))
    return receipts, True


def generate_html(receipts: list[dict], css_hash: str, js_hash: str) -> str:
    bootstrap_payload = json.dumps(
        {
            "schedule": SCHEDULE_DATA,
            "receipts": receipts,
            "rates": {
                "h3_max_480": PRICE_H3_MAX_480,
                "h3_max_768": PRICE_H3_MAX_768,
                "h3": PRICE_H3,
                "mock": 0.0,
            },
        }
    ).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>HUMMBL Broadcast — pre-alpha, not broadcasting</title>
  <meta name="description" content="Explore a proposed broadcast schedule and sample receipts from a mock adapter. This static design preview has no live stream.">
  <link rel="canonical" href="https://hummbl-broadcast.pages.dev/">
  <link rel="icon" type="image/svg+xml" href="/favicon.svg">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="HUMMBL Broadcast">
  <meta property="og:url" content="https://hummbl-broadcast.pages.dev/">
  <meta property="og:title" content="HUMMBL Broadcast — pre-alpha, not broadcasting">
  <meta property="og:description" content="Explore a proposed broadcast schedule and sample receipts from a mock adapter. This static design preview has no live stream.">
  <meta property="og:image" content="https://hummbl-broadcast.pages.dev/broadcast.png">
  <meta property="og:image:type" content="image/png">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="HUMMBL Broadcast design preview. Pre-alpha, not broadcasting.">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="HUMMBL Broadcast — pre-alpha, not broadcasting">
  <meta name="twitter:description" content="Explore a proposed broadcast schedule and sample receipts from a mock adapter. This static design preview has no live stream.">
  <meta name="twitter:image" content="https://hummbl-broadcast.pages.dev/broadcast.png">
  <meta name="twitter:image:alt" content="HUMMBL Broadcast design preview. Pre-alpha, not broadcasting.">
  <link rel="stylesheet" href="/styles.css?v={css_hash}">
</head>
<body>
  <a class="skip-link" href="#main-content">Skip to main content</a>
  <header>
    <div class="brand">
      <div class="offline-dot" aria-hidden="true"></div>
      <div>
        <h1>HUMMBL Broadcast</h1>
        <div class="brand-subtitle">{BROADCAST_STATE}</div>
      </div>
      <span class="badge">NOT BROADCASTING</span>
    </div>
    <nav role="tablist" aria-label="Broadcast sections">
      <button type="button" class="nav-btn active" role="tab" id="tab-schedule" data-tab="schedule" aria-selected="true" aria-controls="view-schedule" tabindex="0">Broadcast Schedule</button>
      <button type="button" class="nav-btn" role="tab" id="tab-composer" data-tab="composer" aria-selected="false" aria-controls="view-composer" tabindex="-1">Clip Composer</button>
      <button type="button" class="nav-btn" role="tab" id="tab-receipts" data-tab="receipts" aria-selected="false" aria-controls="view-receipts" tabindex="-1">Receipts Log</button>
      <button type="button" class="nav-btn" role="tab" id="tab-api" data-tab="api" aria-selected="false" aria-controls="view-api" tabindex="-1">CDN Endpoints</button>
    </nav>
  </header>

  <main id="main-content" tabindex="-1">
    <div class="notice" role="status">
      <strong>PRE-ALPHA &mdash; NOT BROADCASTING.</strong>
      This page describes a design, not a running service. The pipeline is a skeleton:
      no verified real MiniMax generation run has ever completed, no stream is live, and
      no benchmarks have been measured (<code>docs/benchmarks.md</code> status: NOT RUN).
      Every receipt shown on this site is <strong>mock adapter output</strong>, every
      schedule block is <strong>planned</strong>, and every cost and latency figure is an
      <strong>unverified projection</strong>. These artifacts are static files on a CDN and
      cannot report live status.
    </div>

    <div class="hero">
      <h2>Autonomous Continuous Media Generation &mdash; design</h2>
      <p>
        <code>hummbl-broadcast</code> is intended to generate continuous video segments for
        the HUMMBL network. As designed, prompts are queued, rendered via pluggable AI
        adapters (MiniMax-H3 / H3 Max), watermarked, and dispatched, with a dual-mechanism
        kill switch and a cost governor bounding spend. Each event appends a plaintext
        JSONL receipt (event, prompt id, task id, tier, latency, cost). Receipt hashing and
        signing are <strong>specified but not implemented</strong> &mdash; the receipt log is
        append-only, not cryptographically verifiable.
      </p>
    </div>

    <div class="stats-grid">
      <div class="stat-card">
        <div class="stat-label">Broadcast State</div>
        <div class="stat-value stat-value-state">{BROADCAST_STATE}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Daily Segments (planned)</div>
        <div class="stat-value">4 Blocks</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Configured Cost Cap</div>
        <div class="stat-value stat-value-cap">${DAILY_COST_CAP_USD:.2f} / day</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Execution Floor</div>
        <div class="stat-value stat-value-floor">Zero Marginal Cost</div>
      </div>
    </div>

    <!-- Schedule View -->
    <section id="view-schedule" class="view-section active" role="tabpanel" aria-labelledby="tab-schedule" tabindex="0">
      <div class="panel">
        <h3>24-Hour Broadcast Lineup <span class="badge-mock">PLANNED &mdash; NOT AIRING</span></h3>
        <div class="schedule-grid" id="scheduleContainer">
          <!-- Populated via script -->
        </div>
      </div>
    </section>

    <!-- Composer View -->
    <section id="view-composer" class="view-section" role="tabpanel" aria-labelledby="tab-composer" tabindex="-1" hidden>
      <div class="panel">
        <h3>Interactive Clip Composer &amp; Cost Forecaster</h3>
        <div class="composer-layout">
          <div>
            <div class="form-group">
              <label for="promptInput">Video Generation Prompt</label>
              <textarea id="promptInput">A futuristic autonomous command center with neon holographic nodes and glowing Crab Protocol state transitions.</textarea>
            </div>

            <div class="form-group">
              <label for="adapterSelect">Adapter / Model</label>
              <select id="adapterSelect">
                <option value="h3_max_480" selected>MiniMax-H3 Max 480P (${PRICE_H3_MAX_480:.2f}/sec)</option>
                <option value="h3_max_768">MiniMax-H3 Max 768P (${PRICE_H3_MAX_768:.2f}/sec)</option>
                <option value="h3">MiniMax-H3 768P (${PRICE_H3:.2f}/sec)</option>
                <option value="mock">Mock Offline Adapter ($0.00)</option>
              </select>
            </div>

            <div class="form-group">
              <label for="durationSelect">Duration (Seconds)</label>
              <select id="durationSelect">
                <option value="4" selected>4 Seconds (Standard Clip)</option>
                <option value="6">6 Seconds</option>
                <option value="8">8 Seconds (Extended)</option>
              </select>
            </div>

            <div class="form-group">
              <label for="resSelect">Resolution</label>
              <select id="resSelect">
                <option value="768p" selected>768p (1360x768 widescreen)</option>
                <option value="1080p">1080p (Full HD 1920x1080)</option>
                <option value="480p">480p (Fast preview)</option>
              </select>
            </div>
          </div>

          <div>
            <div class="cost-preview">
              <h4>Cost Projection <span class="badge-mock">UNVERIFIED</span></h4>
              <p class="cost-disclaimer">
                Client-side arithmetic over the published rate card. Not a governor
                decision: the cost governor runs in the pipeline, not in this page.
                Rates are MiniMax list prices; no real spend has been measured.
              </p>
              <div class="cost-row">
                <span class="cost-row-label">Projected unit cost:</span>
                <output id="costEstimate" for="adapterSelect durationSelect" class="cost-value-success">$0.20 USD</output>
              </div>
              <div class="cost-row">
                <span class="cost-row-label">Measured latency:</span>
                <strong id="latencyEstimate" class="cost-value-accent">not measured</strong>
              </div>
              <div class="cost-row-last">
                <span class="cost-row-label">Configured daily cap:</span>
                <span class="cost-value-mono">${DAILY_COST_CAP_USD:.2f}</span>
              </div>
              <div class="watermark-note">
                <strong>Watermark invariant (designed):</strong> Every broadcast clip is
                intended to be composited with the Grove hummingbird badge
                (<code>#12633c</code>) before streaming. The compositor is a stub that
                raises rather than fake a real clip; it has not run against real video.
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- Receipts View -->
    <section id="view-receipts" class="view-section" role="tabpanel" aria-labelledby="tab-receipts" tabindex="-1" hidden>
      <div class="panel">
        <h3>Generation Receipts <span class="badge-mock">MOCK DATA</span></h3>
        <p class="panel-lead">
          Rows below are verbatim output of the <strong>mock</strong> adapter from a local
          or CI smoke run. No real clip was generated, no money was spent, and no cost or
          latency figure here reflects a real API call. Null fields are shown as
          <code>&mdash;</code> and are never substituted with placeholder values.
        </p>
        <div class="table-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Timestamp</th>
                <th scope="col">Event</th>
                <th scope="col">Prompt ID</th>
                <th scope="col">Task ID</th>
                <th scope="col">Tier</th>
                <th scope="col">Latency</th>
                <th scope="col">Cost (mock)</th>
                <th scope="col">Note</th>
              </tr>
            </thead>
            <tbody id="receiptsTableBody">
              <!-- Populated via script -->
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- API CDN View -->
    <section id="view-api" class="view-section" role="tabpanel" aria-labelledby="tab-api" tabindex="-1" hidden>
      <div class="panel">
        <h3>Machine-Readable CDN Schemas</h3>
        <div class="api-list">
          <div class="api-card">
            <div class="api-card-head">
              <span class="api-path">/api/schedule.json</span>
              <a href="/api/schedule.json" target="_blank" rel="noopener noreferrer" class="api-link" aria-label="View schedule JSON (opens in a new tab)">View schedule JSON</a>
            </div>
            <p class="api-desc">Planned 24/7 linear schedule. Every block has <code>state: planned</code>; none has aired.</p>
          </div>
          <div class="api-card">
            <div class="api-card-head">
              <span class="api-path">/api/receipts.json</span>
              <a href="/api/receipts.json" target="_blank" rel="noopener noreferrer" class="api-link" aria-label="View receipts JSON (opens in a new tab)">View receipts JSON</a>
            </div>
            <p class="api-desc">Mock-adapter receipt log wrapped in a provenance envelope. Not real audit receipts: <code>is_real_generation</code> is false.</p>
          </div>
          <div class="api-card">
            <div class="api-card-head">
              <span class="api-path">/api/summary.json</span>
              <a href="/api/summary.json" target="_blank" rel="noopener noreferrer" class="api-link" aria-label="View summary JSON (opens in a new tab)">View summary JSON</a>
            </div>
            <p class="api-desc">Designed capabilities and configuration. Describes intent, not runtime state.</p>
          </div>
          <div class="api-card">
            <div class="api-card-head">
              <span class="api-path">/api/health.json</span>
              <a href="/api/health.json" target="_blank" rel="noopener noreferrer" class="api-link" aria-label="View health JSON (opens in a new tab)">View health JSON</a>
            </div>
            <p class="api-desc">Static build marker. <strong>Not a liveness probe</strong> &mdash; it cannot observe the pipeline.</p>
          </div>
        </div>
      </div>
    </section>
  </main>

  <footer>
    HUMMBL Broadcast &mdash; pre-alpha, not broadcasting &bull; static site on Cloudflare Pages &bull; zero external dependencies
  </footer>

  <script id="broadcast-bootstrap" type="application/json">{bootstrap_payload}</script>
  <script src="/app.js?v={js_hash}" defer></script>
</body>
</html>
"""


def generate_404_html(css_hash: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>404 — HUMMBL Broadcast (pre-alpha, not broadcasting)</title>
  <meta name="robots" content="noindex, follow">
  <link rel="icon" type="image/svg+xml" href="/favicon.svg">
  <link rel="stylesheet" href="/styles.css?v={css_hash}">
</head>
<body>
  <main id="main-content" class="panel not-found-panel">
    <h1>404 &mdash; Page not found</h1>
    <p>We could not find that page. HUMMBL Broadcast is a pre-alpha design preview and is not broadcasting.</p>
    <a class="not-found-link" href="/">Return to HUMMBL Broadcast</a>
  </main>
</body>
</html>
"""


def build():
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    API_DIR.mkdir(parents=True, exist_ok=True)

    receipts, receipts_file_present = load_mock_receipts()
    css_hash = _asset_hash(STYLES_CSS)
    js_hash = _asset_hash(APP_JS)

    print("Building hummbl-broadcast static site...")
    print(f"  broadcast_state = {BROADCAST_STATE}")
    print(
        f"  receipts: {len(receipts)} mock rows "
        f"(receipts.mock.jsonl present={receipts_file_present})"
    )

    # Write static assets, headers, HTML, and 404 page
    (PUBLIC_DIR / "styles.css").write_text(STYLES_CSS, encoding="utf-8", newline="\n")
    (PUBLIC_DIR / "app.js").write_text(APP_JS, encoding="utf-8", newline="\n")
    (PUBLIC_DIR / "_headers").write_text(PAGES_HEADERS, encoding="utf-8", newline="\n")
    html_content = generate_html(receipts, css_hash, js_hash)
    (PUBLIC_DIR / "index.html").write_text(html_content, encoding="utf-8", newline="\n")
    (PUBLIC_DIR / "404.html").write_text(generate_404_html(css_hash), encoding="utf-8", newline="\n")

    # Write API endpoints
    (API_DIR / "schedule.json").write_text(json.dumps(SCHEDULE_DATA, indent=2), encoding="utf-8", newline="\n")
    # Envelope, not a bare array: a consumer must not be able to read these as
    # real audit receipts. The disclosure travels with the data.
    receipts_doc = {
        "data_source": "mock-adapter",
        "is_real_generation": False,
        "disclosure": (
            "These receipts are output of the mock adapter from a local or CI smoke "
            "run. No real MiniMax API call was made, no clip was generated, and no "
            "money was spent. Null fields are null, not zero."
        ),
        "receipt_log_present_at_build": receipts_file_present,
        "receipts_count": len(receipts),
        "receipts": receipts,
    }
    (API_DIR / "receipts.json").write_text(
        json.dumps(receipts_doc, indent=2), encoding="utf-8", newline="\n"
    )

    summary = {
        "repo": "hummbl-broadcast",
        "domain": "broadcast.hummbl.dev",
        "pipeline_stage": PIPELINE_STAGE,
        "broadcast_state": "not-broadcasting",
        "is_live": False,
        "verified_real_generation_runs": 0,
        "benchmarks_status": "not-run",
        "schedule_blocks_planned": len(SCHEDULE_DATA),
        "receipts_count": len(receipts),
        "receipts_are_mock": True,
        "adapters_implemented": ["Mock"],
        "adapters_specified_untested": ["MiniMax-H3", "MiniMax-H3 Max"],
        "receipt_hashing_implemented": False,
        "configured_daily_cost_cap_usd": DAILY_COST_CAP_USD,
        "cost_cap_source": "hummbl_broadcast.config.CostGovernorConfig.max_cost_per_day_usd",
        "pricing_source": "hummbl_broadcast.models.PRICE_PER_SECOND",
        "disclosure": (
            "Static build artifact. Describes design and configuration, not "
            "runtime state. Cannot report liveness."
        ),
    }
    (API_DIR / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8", newline="\n")
    # A static file on a CDN cannot observe the pipeline, so it must not claim
    # to. This endpoint reports only that the site build was published, and says
    # plainly that it is not a liveness probe.
    health = {
        "status": "not_measured",
        "service": "broadcast.hummbl.dev",
        "artifact_type": "static",
        "is_liveness_probe": False,
        "disclosure": (
            "This file is a build artifact served from a CDN. It has no "
            "connection to the broadcast pipeline and cannot report its health. "
            "Its presence means the site deployed, nothing more."
        ),
        "pipeline_broadcast_state": "not-broadcasting",
        "site_build_version": "0.1.0-prealpha",
    }
    (API_DIR / "health.json").write_text(json.dumps(health, indent=2), encoding="utf-8", newline="\n")

    print(f"Artifacts successfully written to {PUBLIC_DIR}")


if __name__ == "__main__":
    build()
