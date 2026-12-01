document.addEventListener('DOMContentLoaded', () => {
  const form = document.querySelector('.clinic-form-builder');
  const hidden = form?.querySelector('[name="questions_json"]');
  const list = document.getElementById('form-question-list');
  const addButton = document.getElementById('add-form-question');
  if (!form || !hidden || !list || !addButton) return;
  const locked = hidden.disabled;
  const choiceTypes = new Set(['select', 'radio', 'multiselect']);
  addButton.disabled = locked;
  const readQuestions = () => {
    try { const items = JSON.parse(hidden.value || '[]'); return Array.isArray(items) ? items : []; }
    catch (_) { return []; }
  };
  const renumber = () => [...list.querySelectorAll('.form-question-card')].forEach((card, i) => {
    card.querySelector('.form-question-number').textContent = `Question ${i + 1}`;
  });
  const sync = () => {
    hidden.value = JSON.stringify([...list.querySelectorAll('.form-question-card')].map((card) => ({
      label: card.querySelector('.form-question-label').value,
      type: card.querySelector('.form-question-type').value,
      required: card.querySelector('.form-question-required').checked,
      choices: choiceTypes.has(card.querySelector('.form-question-type').value)
        ? [...card.querySelectorAll('.form-question-choice')].map((input) => input.value) : [],
      section: card.querySelector('.form-question-section').value,
      url: card.querySelector('.form-question-type').value === 'link' ? card.querySelector('.form-question-url').value : '',
    })));
  };
  const addQuestion = (data = {}) => {
    if (list.querySelectorAll('.form-question-card').length >= 50) return;
    list.querySelector('.form-question-empty')?.remove();
    const card = document.createElement('article');
    card.className = 'form-question-card';
    const header = document.createElement('div');
    header.className = 'form-question-card-header';
    const number = document.createElement('strong');
    number.className = 'form-question-number';
    const remove = document.createElement('button');
    remove.type = 'button'; remove.className = 'form-question-remove'; remove.textContent = 'Remove'; remove.disabled = locked;
    remove.addEventListener('click', () => { card.remove(); renumber(); sync(); if (!list.children.length) showEmpty(); });
    header.append(number, remove);
    const promptLabel = document.createElement('label'); promptLabel.textContent = 'Question text';
    const prompt = document.createElement('textarea'); prompt.className = 'form-question-label'; prompt.maxLength = 180; prompt.required = true; prompt.placeholder = 'Type the question clients will answer'; prompt.value = data.label || ''; prompt.disabled = locked; prompt.addEventListener('input', sync); promptLabel.append(prompt);
    const controls = document.createElement('div'); controls.className = 'form-question-controls';
    const typeWrap = document.createElement('label'); typeWrap.textContent = 'Answer format';
    const type = document.createElement('select'); type.className = 'form-question-type'; type.disabled = locked;
    [['text','Short text'],['textarea','Long text'],['email','Email address'],['number','Number'],['date','Date'],['select','Dropdown choices'],['radio','Single choice'],['multiselect','Multiple choice'],['checkbox','Checkbox'],['yesno','Yes / No'],['rating','Rating scale (1-5)'],['link','Clickable link']].forEach(([value,label]) => { const option=document.createElement('option'); option.value=value; option.textContent=label; type.append(option); });
    type.value = data.type || 'text'; typeWrap.append(type);
    const sectionWrap = document.createElement('label'); sectionWrap.textContent = 'Section (optional)';
    const section = document.createElement('input'); section.className = 'form-question-section'; section.maxLength = 120; section.placeholder = 'For example: About you'; section.value = data.section || ''; section.disabled = locked; section.addEventListener('input', sync); sectionWrap.append(section);
    controls.append(typeWrap, sectionWrap);
    const requiredLabel = document.createElement('label'); requiredLabel.className = 'form-question-required-label';
    const required = document.createElement('input'); required.type = 'checkbox'; required.className = 'form-question-required'; required.checked = data.required !== false; required.disabled = locked; required.addEventListener('change', sync);
    requiredLabel.append(required, document.createTextNode(' Required question'));
    const linkBox = document.createElement('label'); linkBox.className = 'form-question-link'; linkBox.textContent = 'Destination URL (http:// or https://)';
    const linkUrl = document.createElement('input'); linkUrl.type = 'url'; linkUrl.className = 'form-question-url'; linkUrl.maxLength = 2048; linkUrl.placeholder = 'https://example.com/resource'; linkUrl.value = data.url || ''; linkUrl.required = true; linkUrl.disabled = locked; linkUrl.addEventListener('input', sync); linkBox.append(linkUrl);
    const choicesBox = document.createElement('div'); choicesBox.className = 'form-question-choices';
    const choicesHeading = document.createElement('strong'); choicesHeading.textContent = 'Answer choices';
    const choicesList = document.createElement('div'); choicesList.className = 'form-question-choice-list';
    const addChoice = document.createElement('button'); addChoice.type = 'button'; addChoice.className = 'portal-button form-add-choice'; addChoice.textContent = 'Add choice'; addChoice.disabled = locked;
    const addChoiceRow = (value = '') => {
      if (choicesList.children.length >= 20) return;
      const row = document.createElement('div'); row.className = 'form-choice-row';
      const input = document.createElement('input'); input.className = 'form-question-choice'; input.maxLength = 180; input.required = true; input.placeholder = `Choice ${choicesList.children.length + 1}`; input.value = value; input.disabled = locked; input.addEventListener('input', sync);
      const removeChoice = document.createElement('button'); removeChoice.type = 'button'; removeChoice.className = 'form-choice-remove'; removeChoice.textContent = 'Remove'; removeChoice.disabled = locked;
      removeChoice.addEventListener('click', () => { if (choicesList.children.length > 2) { row.remove(); renumberChoices(); sync(); } });
      row.append(input, removeChoice); choicesList.append(row); renumberChoices();
    };
    const renumberChoices = () => {
      [...choicesList.querySelectorAll('input')].forEach((input, i) => { input.placeholder = `Choice ${i + 1}`; });
      [...choicesList.querySelectorAll('button')].forEach((button) => { button.hidden = choicesList.children.length <= 2; });
      addChoice.disabled = locked || choicesList.children.length >= 20;
    };
    addChoice.addEventListener('click', () => { addChoiceRow(); sync(); });
    const updateChoiceVisibility = () => { choicesBox.hidden = !choiceTypes.has(type.value); linkBox.hidden = type.value !== 'link'; requiredLabel.hidden = type.value === 'link'; required.disabled = locked || type.value === 'link'; if (choicesBox.hidden) choicesList.replaceChildren(); else if (choicesList.children.length < 2) { addChoiceRow(); addChoiceRow(); } renumberChoices(); sync(); };
    (Array.isArray(data.choices) && data.choices.length ? data.choices : (choiceTypes.has(type.value) ? ['', ''] : [])).slice(0,20).forEach(addChoiceRow);
    choicesBox.append(choicesHeading, choicesList, addChoice);
    type.addEventListener('change', updateChoiceVisibility);
    card.append(header, promptLabel, controls, requiredLabel, linkBox, choicesBox);
    list.append(card); updateChoiceVisibility(); renumber();
  };
  const showEmpty = () => { const empty=document.createElement('div'); empty.className='form-question-empty'; empty.textContent=locked ? 'Questions are locked because clients have already responded.' : 'No questions yet. Select “Add question” to start building your form.'; list.append(empty); };
  readQuestions().forEach(addQuestion);
  if (!list.children.length) showEmpty();
  addButton.addEventListener('click', () => addQuestion());
  form.addEventListener('submit', sync);
});
