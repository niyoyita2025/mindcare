document.addEventListener('DOMContentLoaded', () => {
  const form = document.querySelector('.assignment-main-form');
  const hidden = document.getElementById('id_questions_json');
  const list = document.getElementById('assignment-question-list');
  const addQuestionButton = document.getElementById('add-assignment-question');
  if (!form || !hidden || !list || !addQuestionButton) return;
  const disabled = hidden.disabled;
  addQuestionButton.disabled = disabled;
  const readQuestions = () => {
    try {
      const value = JSON.parse(hidden.value || '[]');
      return Array.isArray(value) ? value : [];
    } catch (_) { return []; }
  };
  const sync = () => {
    const questions = [...list.querySelectorAll('.assignment-question-card')].map((card) => ({
      prompt: card.querySelector('.assignment-question-prompt').value,
      options: [...card.querySelectorAll('.assignment-question-option input')].map((input) => input.value),
    }));
    hidden.value = JSON.stringify(questions);
  };
  const addQuestion = (question = {}) => {
    const card = document.createElement('article');
    card.className = 'assignment-question-card';
    const head = document.createElement('div');
    head.className = 'assignment-question-card-head';
    const title = document.createElement('span');
    title.textContent = `Question ${list.children.length + 1}`;
    const removeQuestion = document.createElement('button');
    removeQuestion.className = 'assignment-remove-question';
    removeQuestion.type = 'button';
    removeQuestion.textContent = 'Remove question';
    removeQuestion.disabled = disabled;
    removeQuestion.addEventListener('click', () => { card.remove(); renumber(); sync(); });
    head.append(title, removeQuestion);
    const promptLabel = document.createElement('label');
    promptLabel.textContent = 'Question';
    const prompt = document.createElement('textarea');
    prompt.className = 'assignment-question-prompt';
    prompt.maxLength = 500;
    prompt.placeholder = 'Write the question clients will answer';
    prompt.value = question.prompt || '';
    prompt.required = true;
    prompt.disabled = disabled;
    prompt.addEventListener('input', sync);
    promptLabel.append(prompt);
    const optionsLabel = document.createElement('label');
    optionsLabel.textContent = 'Answer choices (2 to 8)';
    const options = document.createElement('div');
    options.className = 'assignment-question-options';
    const actions = document.createElement('div');
    actions.className = 'assignment-question-card-actions';
    const addOption = document.createElement('button');
    addOption.className = 'portal-button';
    addOption.type = 'button';
    addOption.textContent = 'Add answer choice';
    addOption.disabled = disabled;
    const addOptionRow = (value = '') => {
      if (options.children.length >= 8) return;
      const row = document.createElement('div');
      row.className = 'assignment-question-option';
      const icon = document.createElement('i');
      icon.className = 'fa-regular fa-circle';
      icon.setAttribute('aria-hidden', 'true');
      const input = document.createElement('input');
      input.type = 'text';
      input.maxLength = 160;
      input.placeholder = `Choice ${options.children.length + 1}`;
      input.value = value;
      input.required = true;
      input.disabled = disabled;
      input.addEventListener('input', sync);
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.className = 'assignment-remove-option';
      remove.textContent = 'Remove';
      remove.disabled = disabled;
      remove.addEventListener('click', () => { if (options.children.length > 2) { row.remove(); renumberOptions(); sync(); } });
      row.append(icon, input, remove);
      options.append(row);
      renumberOptions();
    };
    const renumberOptions = () => {
      [...options.querySelectorAll('input')].forEach((input, index) => { input.placeholder = `Choice ${index + 1}`; });
      [...options.querySelectorAll('.assignment-remove-option')].forEach((button) => { button.hidden = options.children.length <= 2; });
      addOption.disabled = disabled || options.children.length >= 8;
    };
    addOption.addEventListener('click', () => { addOptionRow(); sync(); });
    (Array.isArray(question.options) && question.options.length ? question.options : ['', '']).slice(0, 8).forEach(addOptionRow);
    optionsLabel.append(options);
    actions.append(addOption);
    card.append(head, promptLabel, optionsLabel, actions);
    list.append(card);
    renumber();
  };
  const renumber = () => [...list.querySelectorAll('.assignment-question-card-head span')].forEach((label, index) => { label.textContent = `Question ${index + 1}`; });
  readQuestions().forEach(addQuestion);
  if (!list.children.length) {
    const empty = document.createElement('div');
    empty.className = 'assignment-question-empty';
    empty.textContent = disabled ? 'Questions are locked because a client has started this assignment.' : 'No questions added. You can save the assignment without questions or add them now.';
    list.append(empty);
  }
  addQuestionButton.addEventListener('click', () => {
    list.querySelector('.assignment-question-empty')?.remove();
    if (list.querySelectorAll('.assignment-question-card').length < 30) addQuestion();
    sync();
  });
  form.addEventListener('submit', sync);
});
