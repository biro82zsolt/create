(function () {
  const root = document.documentElement;
  const key = 'sociometry-theme';
  const current = localStorage.getItem(key) || 'light';
  root.setAttribute('data-theme', current);
  const btn = document.getElementById('themeToggle');
  if (btn) {
    btn.addEventListener('click', () => {
      const next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      localStorage.setItem(key, next);
    });
  }


  // Results dashboard report tabs
  const reportTabs = document.querySelectorAll('[data-tab]');
  if (reportTabs.length) {
    reportTabs.forEach((tab) => {
      tab.addEventListener('click', () => {
        const target = tab.dataset.tab;
        reportTabs.forEach((item) => {
          const active = item === tab;
          item.classList.toggle('active', active);
          item.setAttribute('aria-selected', active ? 'true' : 'false');
        });
        document.querySelectorAll('.report-panel').forEach((panel) => {
          panel.hidden = panel.id !== `tab-${target}`;
        });
      });
    });
  }

  // Filter the individual report tables by selected athlete.
  const athleteFilter = document.getElementById('athleteFilter');
  if (athleteFilter) {
    const profileNode = document.getElementById('individualProfilesData');
    let profiles = {};
    if (profileNode) {
      try { profiles = JSON.parse(profileNode.textContent || '{}'); } catch (_) { profiles = {}; }
    }
    const setText = (id, value) => {
      const node = document.getElementById(id);
      if (node) node.textContent = value;
    };
    const lang = document.documentElement.lang === 'en' ? 'en' : 'hu';
    const i18n = {
      hu: { none: 'Nincs ilyen választás a vizsgált hálózatban.', noData: 'Nincs elérhető hálózati adat.', mutualSuffix: 'kérdésben', mutual: 'kölcsönös', profile: 'egyéni kapcsolati profil', graphAlt: 'közvetlen kapcsolati hálója' },
      en: { none: 'No such choices appear in the examined network.', noData: 'No network data is available.', mutualSuffix: 'questions', mutual: 'mutual', profile: 'individual relationship profile', graphAlt: 'direct relationship network' }
    }[lang];
    const applyAthleteFilter = () => {
      const selected = athleteFilter.value;
      document.querySelectorAll('.person-filter-table tbody tr').forEach((row) => {
        row.hidden = row.dataset.person !== selected;
      });
      const profile = profiles[selected];
      if (!profile) return;
      setText('individualProfileTitle', `${selected} – ${i18n.profile}`);
      setText('individualNetworkStatus', profile.network_status || i18n.noData);
      setText('profileIncoming', profile.incoming_count ?? 0);
      setText('profileIncomingWeight', profile.incoming_weight ?? 0);
      setText('profileOutgoing', profile.outgoing_count ?? 0);
      setText('profileMutual', (profile.mutual_names || []).length);
      const weightedNames = (values, weights) => (values && values.length
        ? values.map((person) => `${person} (${weights && weights[person] ? weights[person] + '×' : '1×'})`).join(', ')
        : i18n.none);
      setText('profileIncomingNames', weightedNames(profile.incoming_names, profile.incoming_weights));
      setText('profileOutgoingNames', weightedNames(profile.outgoing_names, profile.outgoing_weights));
      setText('profileMutualNames', (profile.mutual_names && profile.mutual_names.length
        ? profile.mutual_names.map((person) => `${person} (${profile.mutual_levels && profile.mutual_levels[person] ? profile.mutual_levels[person] + ' ' + i18n.mutualSuffix : i18n.mutual})`).join(', ')
        : i18n.none));
      const notes = document.getElementById('profileNotes');
      if (notes) {
        notes.replaceChildren();
        (profile.notes || []).forEach((note) => {
          const item = document.createElement('li');
          item.textContent = note;
          notes.appendChild(item);
        });
      }
      const graph = document.getElementById('individualSociogram');
      if (graph && graph.dataset.endpoint) {
        graph.src = `${graph.dataset.endpoint}?name=${encodeURIComponent(selected)}&v=${Date.now()}`;
        graph.alt = `${selected} ${i18n.graphAlt}`;
      }
    };
    athleteFilter.addEventListener('change', applyAthleteFilter);
    applyAthleteFilter();
  }

  const questionnaireFields = Array.from(document.querySelectorAll('form fieldset'));
  const progressNode = document.getElementById('questionnaireProgress');
  const isEnglish = document.documentElement.lang === 'en';
  const updateQuestionnaireProgress = () => {
    let complete = 0;
    questionnaireFields.forEach((field) => {
      let counter = field.querySelector('.selection-count');
      if (!counter) {
        counter = document.createElement('p');
        counter.className = 'selection-count';
        counter.setAttribute('aria-live', 'polite');
        field.appendChild(counter);
      }
      const checked = field.querySelectorAll('input[type="checkbox"]:checked').length;
      if (checked === 3) complete += 1;
      counter.textContent = isEnglish ? `${checked} / 3 selected` : `${checked} / 3 kiválasztva`;
      counter.classList.toggle('complete', checked === 3);
    });
    if (progressNode) {
      progressNode.textContent = isEnglish
        ? `${complete} / ${questionnaireFields.length} questions completed`
        : `${complete} / ${questionnaireFields.length} kérdés kész`;
    }
  };
  questionnaireFields.forEach((field) => {
    field.addEventListener('change', (e) => {
      if (!e.target.matches('input[type="checkbox"]')) return;
      const checked = field.querySelectorAll('input[type="checkbox"]:checked');
      let warning = field.querySelector('.selection-warning');
      if (!warning) {
        warning = document.createElement('p');
        warning.className = 'selection-warning';
        warning.setAttribute('role', 'status');
        field.appendChild(warning);
      }
      if (checked.length > 3) {
        e.target.checked = false;
        warning.textContent = isEnglish ? 'Maximum 3 choices per question.' : 'Kérdésenként legfeljebb 3 választás lehetséges.';
      } else {
        warning.textContent = '';
      }
      updateQuestionnaireProgress();
    });
  });
  if (questionnaireFields.length) updateQuestionnaireProgress();
})();

// Guided measurement creation wizard (admin)
(function () {
  const form = document.getElementById('measurementWizard');
  if (!form) return;
  const parseData = (id) => {
    try { return JSON.parse(document.getElementById(id)?.textContent || '[]'); }
    catch (_) { return []; }
  };
  const questionnaires = parseData('questionnaireData');
  const rosters = parseData('rosterData');
  const lang = document.documentElement.lang === 'en' ? 'en' : 'hu';
  const copy = {
    hu: {
      sympathy: 'Rokonszenvi kérdés', functional: 'Funkciókérdés', type: 'Kérdéstípus',
      count: 'résztvevő', next: 'Válassz kérdéssort a kérdések besorolásához.'
    },
    en: {
      sympathy: 'Sympathy question', functional: 'Functional question', type: 'Question type',
      count: 'participants', next: 'Choose a question set to classify its questions.'
    }
  }[lang];
  const panel1 = document.getElementById('wizardPanel1');
  const panel2 = document.getElementById('wizardPanel2');
  const step1 = document.getElementById('wizardStepLabel1');
  const step2 = document.getElementById('wizardStepLabel2');
  const questionSelect = document.getElementById('questionnaireSelect');
  const rosterSelect = document.getElementById('rosterSelect');
  const questionList = document.getElementById('questionClassificationList');
  const rosterPreview = document.getElementById('rosterPreview');

  function renderRoster() {
    const roster = rosters.find((item) => String(item.id) === rosterSelect.value);
    if (!roster) {
      rosterPreview.hidden = true;
      rosterPreview.replaceChildren();
      return;
    }
    rosterPreview.hidden = false;
    const heading = document.createElement('strong');
    heading.textContent = `${roster.name} — ${roster.names.length} ${copy.count}`;
    const names = document.createElement('p');
    names.textContent = roster.names.join(', ');
    rosterPreview.replaceChildren(heading, names);
  }

  function renderQuestions() {
    const questionnaire = questionnaires.find((item) => String(item.id) === questionSelect.value);
    questionList.replaceChildren();
    if (!questionnaire) {
      const note = document.createElement('p');
      note.className = 'muted';
      note.textContent = copy.next;
      questionList.appendChild(note);
      return;
    }
    questionnaire.questions.forEach((question, index) => {
      const row = document.createElement('div');
      row.className = 'question-classification';
      const label = document.createElement('label');
      label.className = 'question-text';
      label.textContent = `${index + 1}. ${question}`;
      const selectLabel = document.createElement('label');
      selectLabel.className = 'question-type-label';
      selectLabel.textContent = copy.type;
      const select = document.createElement('select');
      select.name = `question_type_${index}`;
      select.required = true;
      const blank = document.createElement('option');
      blank.value = '';
      blank.textContent = '—';
      const sympathy = document.createElement('option');
      sympathy.value = 'sympathy';
      sympathy.textContent = copy.sympathy;
      const functional = document.createElement('option');
      functional.value = 'functional';
      functional.textContent = copy.functional;
      select.append(blank, sympathy, functional);
      selectLabel.appendChild(select);
      row.append(label, selectLabel);
      questionList.appendChild(row);
    });
  }

  function showStep(step) {
    const first = step === 1;
    panel1.hidden = !first;
    panel2.hidden = first;
    step1.classList.toggle('active', first);
    step2.classList.toggle('active', !first);
  }

  document.getElementById('wizardNext').addEventListener('click', () => {
    const requiredFields = panel1.querySelectorAll('input[required], select[required]');
    for (const field of requiredFields) {
      if (!field.reportValidity()) return;
    }
    renderQuestions();
    if (!questionList.querySelector('select')) return;
    showStep(2);
    questionList.querySelector('select')?.focus();
  });
  document.getElementById('wizardBack').addEventListener('click', () => showStep(1));
  questionSelect.addEventListener('change', renderQuestions);
  rosterSelect.addEventListener('change', renderRoster);
  form.addEventListener('submit', (event) => {
    if (panel2.hidden) {
      event.preventDefault();
      document.getElementById('wizardNext').click();
      return;
    }
    const questionTypes = questionList.querySelectorAll('select[required]');
    for (const field of questionTypes) {
      if (!field.reportValidity()) {
        event.preventDefault();
        return;
      }
    }
  });
  renderRoster();
  renderQuestions();
})();
