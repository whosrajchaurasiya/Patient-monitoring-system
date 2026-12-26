(() => {
  const isClinicalView = document.querySelector('#vitals-form, #patient-table-body');
  if (!isClinicalView) return;

  let patientId = window.currentPatientId || null;

  const drawer = document.createElement('aside');
  drawer.id = 'copilot-drawer';
  drawer.className = 'copilot-drawer';
  drawer.setAttribute('aria-hidden', 'true');

  drawer.innerHTML = `
    <div class="copilot-header">
      <div>
        <p class="copilot-kicker">🧠 SENTINEL</p>
        <h2>Clinical Copilot</h2>
        <p class="copilot-connected">● Connected to live monitoring</p>
      </div>

      <div class="copilot-controls">
        <button type="button" id="copilot-minimize" aria-label="Minimize Copilot">−</button>
        <button type="button" id="copilot-close" aria-label="Close Copilot">×</button>
      </div>
    </div>

    <div class="copilot-safety">
      AI-assisted clinical decision support. Always verify recommendations with clinical judgment.
    </div>

    <div id="copilot-messages" class="copilot-messages">
      <div class="copilot-welcome">
        <strong>How can I help?</strong>
        <span>Select a patient or ask a question about the patient.</span>
      </div>
    </div>

    <div class="copilot-prompts">
      <button data-action="summary">Summarize patient</button>
      <button data-action="why">Why at risk?</button>
      <button data-action="changes">What changed?</button>
      <button data-action="review">What should I review?</button>
      <button data-action="news2">Explain NEWS2</button>
      <button data-action="sbar">Generate SBAR</button>
      <button data-action="unit">Who needs attention?</button>
    </div>

    <form id="copilot-form" class="copilot-input">
      <input
        id="copilot-question"
        placeholder="Ask about this patient..."
        autocomplete="off"
      >
      <button type="submit" aria-label="Send question">Send</button>
    </form>

    <p class="copilot-disclaimer">
      AI-generated monitoring insight. Verify with clinical assessment.
    </p>
  `;

  document.body.appendChild(drawer);

  const launcher = document.createElement('button');

  launcher.id = 'copilot-launcher';
  launcher.className = 'copilot-launcher';
  launcher.type = 'button';
  launcher.innerHTML = '🧠 <span>Sentinel Copilot</span>';
  launcher.setAttribute(
    'aria-label',
    'Open Sentinel Clinical Copilot'
  );

  document.body.appendChild(launcher);

  const messages = drawer.querySelector('#copilot-messages');

  // --------------------------------------------------
  // OPEN / CLOSE
  // --------------------------------------------------

  function open() {
    drawer.classList.add('open');
    drawer.setAttribute('aria-hidden', 'false');
    launcher.classList.add('hidden');

    refreshContext();
  }

  function close() {
    drawer.classList.remove('open');
    drawer.setAttribute('aria-hidden', 'true');
    launcher.classList.remove('hidden');
  }

  // --------------------------------------------------
  // DISPLAY MESSAGE
  // --------------------------------------------------

  function addMessage(text, user = false, summary = false) {
    const message = document.createElement('div');

    message.className =
      `copilot-message ${
        user ? 'copilot-user' : 'copilot-ai'
      }${summary ? ' copilot-summary' : ''}`;

    if (user) {
      message.textContent = text;
    } else {
      const title = document.createElement('strong');
      title.textContent = '🧠 Clinical insight';

      const pre = document.createElement('pre');
      pre.textContent = text;

      const small = document.createElement('small');

      small.textContent =
        `Based on latest recorded observations · Updated ${
          new Date().toLocaleTimeString([], {
            hour: '2-digit',
            minute: '2-digit'
          })
        }`;

      message.appendChild(title);
      message.appendChild(pre);
      message.appendChild(small);
    }

    messages.appendChild(message);
    messages.scrollTop = messages.scrollHeight;
  }

  // --------------------------------------------------
  // ASK BACKEND
  // --------------------------------------------------

  async function ask(action = 'question', question = '') {

    if (action === 'unit') {
      patientId = null;
    }

    const loading = document.createElement('div');

    loading.className = 'copilot-typing';
    loading.textContent =
      'Reviewing available observations...';

    messages.appendChild(loading);

    try {

      const response = await fetch('/api/copilot', {
        method: 'POST',

        headers: {
          'Content-Type': 'application/json'
        },

        body: JSON.stringify({
          patient_id: patientId,
          action: action,
          question: question
        })
      });

      const result = await response.json();

      loading.remove();

      if (!response.ok) {
        addMessage(
          result.error ||
          'Insufficient data to provide a reliable assessment.'
        );

        return;
      }

      // Remove old automatic summaries
      if (action === 'summary') {
        messages
          .querySelectorAll('.copilot-summary')
          .forEach((message) => message.remove());
      }

      addMessage(
        result.body || 'No response available.',
        false,
        action === 'summary'
      );

      if (action === 'sbar' && result.sbar) {
        populateSbar(result.sbar);
      }

    } catch (error) {

      loading.remove();

      console.error('Copilot error:', error);

      addMessage(
        'Unable to connect to the Clinical Copilot backend.'
      );
    }
  }

  // --------------------------------------------------
  // DETERMINE USER QUESTION TYPE
  // --------------------------------------------------

  function detectAction(question) {

    const q = question
      .toLowerCase()
      .trim();

    // Empty question
    if (!q) {
      return 'question';
    }

    // SBAR / handoff
    if (
      q.includes('sbar') ||
      q.includes('handoff') ||
      q.includes('handover')
    ) {
      return 'sbar';
    }

    // NEWS2
    if (
      q.includes('news2') ||
      q.includes('news 2') ||
      q.includes('news score')
    ) {
      return 'news2';
    }

    // Changes / trends
    if (
      q.includes('what changed') ||
      q.includes('changes') ||
      q.includes('change') ||
      q.includes('trend') ||
      q.includes('previous') ||
      q.includes('before') ||
      q.includes('improved') ||
      q.includes('worsened') ||
      q.includes('deteriorated')
    ) {
      return 'changes';
    }

    // Risk
    if (
      q.includes('why') ||
      q.includes('risk') ||
      q.includes('high risk') ||
      q.includes('unstable') ||
      q.includes('deteriorat') ||
      q.includes('concern') ||
      q.includes('danger')
    ) {
      return 'why';
    }

    // Review
    if (
      q.includes('what should i review') ||
      q.includes('what should i check') ||
      q.includes('what do i review') ||
      q.includes('what do i check') ||
      q.includes('review') ||
      q.includes('monitor')
    ) {
      return 'review';
    }

    // Unit-level questions
    if (
      q.includes('which patient') ||
      q.includes('who needs attention') ||
      q.includes('who is at risk') ||
      q.includes('who is critical') ||
      q.includes('who is unstable') ||
      q.includes('unit') ||
      q.includes('icu patients')
    ) {
      return 'unit';
    }

    // Summary
    if (
      q === 'summary' ||
      q === 'summarize' ||
      q === 'overview' ||
      q.includes('summarize patient') ||
      q.includes('patient summary') ||
      q.includes('patient overview')
    ) {
      return 'summary';
    }

    // IMPORTANT:
    // Anything else is treated as a real free-text question.
    return 'question';
  }

  // --------------------------------------------------
  // SBAR
  // --------------------------------------------------

  function populateSbar(text) {

    const sections = text.split(/\n\n/);

    const values = {};

    sections.forEach((section) => {

      const split = section.indexOf('\n');

      if (split > 0) {

        const heading =
          section
            .slice(0, split)
            .toLowerCase()
            .trim();

        const value =
          section
            .slice(split + 1)
            .trim();

        values[heading] = value;
      }
    });

    [
      'situation',
      'background',
      'assessment',
      'recommendation'
    ].forEach((name) => {

      const field =
        document.getElementById(`sbar-${name}`);

      if (field && values[name]) {
        field.value = values[name];
      }
    });
  }

  // --------------------------------------------------
  // REFRESH PATIENT CONTEXT
  // --------------------------------------------------

  async function refreshContext() {

    if (window.currentPatientId) {
      patientId = window.currentPatientId;
    }

    if (patientId) {
      await ask('summary');
    }
  }

  // --------------------------------------------------
  // LAUNCHER
  // --------------------------------------------------

  launcher.addEventListener('click', open);

  // --------------------------------------------------
  // CLOSE
  // --------------------------------------------------

  drawer
    .querySelector('#copilot-close')
    .addEventListener('click', close);

  // --------------------------------------------------
  // MINIMIZE
  // --------------------------------------------------

  drawer
    .querySelector('#copilot-minimize')
    .addEventListener('click', () => {

      drawer.classList.toggle('minimized');

    });

  // --------------------------------------------------
  // QUICK ACTION BUTTONS
  // --------------------------------------------------

  drawer
    .querySelectorAll('[data-action]')
    .forEach((button) => {

      button.addEventListener('click', () => {

        const action =
          button.dataset.action;

        ask(action);

      });

    });

  // --------------------------------------------------
  // FREE TEXT QUESTION
  // --------------------------------------------------

  drawer
    .querySelector('#copilot-form')
    .addEventListener('submit', async (event) => {

      event.preventDefault();

      const input =
        drawer.querySelector('#copilot-question');

      const question =
        input.value.trim();

      if (!question) return;

      // Show user's question
      addMessage(question, true);

      // Automatically understand question
      const action =
        detectAction(question);

      console.log(
        'Copilot question:',
        question
      );

      console.log(
        'Detected action:',
        action
      );

      // Send BOTH action and original question
      await ask(
        action,
        question
      );

      input.value = '';

    });

  // --------------------------------------------------
  // PATIENT SELECTION EVENT
  // --------------------------------------------------

  document.addEventListener(
    'sentinel:patient-selected',
    (event) => {

      if (
        event.detail &&
        event.detail.id
      ) {

        patientId =
          event.detail.id;

        if (drawer.classList.contains('open')) {
          ask('summary');
        }

      }

    }
  );

  // --------------------------------------------------
  // AUTO REFRESH
  // --------------------------------------------------

  setInterval(() => {

    if (
      drawer.classList.contains('open') &&
      patientId
    ) {

      ask('summary');

    }

  }, 8000);

})();