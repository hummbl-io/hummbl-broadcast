(function () {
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
      parent.appendChild(el('span', 'cell-absent', '\u2014'));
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
