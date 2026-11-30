(() => {
  const form = document.getElementById('assessment-builder-form');
  const questionList = document.getElementById('question-list');
  const questionInput = document.getElementById('id_questions_json');
  const questionCount = document.getElementById('question-count');
  const addButton = document.getElementById('add-question');
  const selectAllClients = document.getElementById('select-all-clients');
  const preview = document.getElementById('assessment-preview');
  if (!form || !questionList || !questionInput) return;

  const labels = {
    multiple_choice: 'Multiple choice',
    checkboxes: 'Checkboxes',
    short_answer: 'Short answer',
    true_false: 'True / False',
  };
  let questions = [];
  try {
    questions = JSON.parse(questionInput.value || '[]');
    if (!Array.isArray(questions)) questions = [];
  } catch {
    questions = [];
  }

  const sync = () => {
    questionInput.value = JSON.stringify(questions);
    questionCount.textContent = `${questions.length} / 10`;
    addButton.disabled = questions.length >= 10;
    addButton.title = addButton.disabled ? 'An assessment can contain at most 10 questions.' : 'Add a question';
  };

  const make = (tag, className, text) => {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  };

  const render = () => {
    questionList.replaceChildren();
    questions.forEach((question, questionIndex) => {
      const card = make('article', 'question-card');
      const head = make('div', 'question-card-head');
      head.append(make('strong', '', `Question ${questionIndex + 1}`));
      const remove = make('button', 'portal-button danger', 'Remove');
      remove.type = 'button';
      remove.addEventListener('click', () => {
        questions.splice(questionIndex, 1);
        render();
      });
      head.append(remove);
      card.append(head);

      const controls = make('div', 'question-controls');
      const prompt = document.createElement('input');
      prompt.type = 'text';
      prompt.maxLength = 500;
      prompt.placeholder = 'Write your question';
      prompt.value = question.prompt || '';
      prompt.setAttribute('aria-label', `Question ${questionIndex + 1} text`);
      prompt.addEventListener('input', () => {
        question.prompt = prompt.value;
        sync();
      });
      controls.append(prompt);

      const type = document.createElement('select');
      type.setAttribute('aria-label', `Question ${questionIndex + 1} type`);
      Object.entries(labels).forEach(([value, label]) => {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = label;
        type.append(option);
      });
      type.value = question.type || 'multiple_choice';
      type.addEventListener('change', () => {
        question.type = type.value;
        if (question.type === 'true_false') {
          question.options = ['True', 'False'];
          question.correct_answers = ['True'];
        } else if (question.type === 'multiple_choice' || question.type === 'checkboxes') {
          question.options = ['Option 1', 'Option 2'];
          question.correct_answers = ['Option 1'];
        } else {
          question.options = [];
          question.correct_answers = [];
        }
        render();
      });
      controls.append(type);

      const points = document.createElement('input');
      points.type = 'number';
      points.min = '1';
      points.max = '100';
      points.value = question.points || 1;
      points.setAttribute('aria-label', `Question ${questionIndex + 1} marks`);
      points.addEventListener('input', () => {
        question.points = points.value === '' ? '' : Number(points.value);
        sync();
      });
      controls.append(points);
      card.append(controls);

      if (question.type === 'multiple_choice' || question.type === 'checkboxes' || question.type === 'true_false') {
        const optionsList = make('div', 'question-option-list');
        (question.options || []).forEach((optionText, optionIndex) => {
          const row = make('div', 'question-option');
          const correct = document.createElement('input');
          correct.type = question.type === 'checkboxes' ? 'checkbox' : 'radio';
          correct.name = `correct-${questionIndex}`;
          correct.checked = (question.correct_answers || []).includes(optionText);
          correct.setAttribute('aria-label', `Mark ${optionText} correct`);
          correct.addEventListener('change', () => {
            if (question.type === 'checkboxes') {
              const answers = new Set(question.correct_answers || []);
              if (correct.checked) answers.add(optionText);
              else answers.delete(optionText);
              question.correct_answers = [...answers];
            } else {
              question.correct_answers = [optionText];
            }
            sync();
          });
          row.append(correct);
          const optionInput = document.createElement('input');
          optionInput.type = 'text';
          optionInput.value = optionText;
          optionInput.maxLength = 180;
          optionInput.disabled = question.type === 'true_false';
          optionInput.setAttribute('aria-label', `Option ${optionIndex + 1}`);
          optionInput.addEventListener('input', () => {
            const previous = question.options[optionIndex];
            question.options[optionIndex] = optionInput.value;
            question.correct_answers = (question.correct_answers || []).map(answer => answer === previous ? optionInput.value : answer);
            sync();
          });
          row.append(optionInput);
          if (question.type !== 'true_false') {
            const deleteOption = make('button', 'option-remove', '×');
            deleteOption.type = 'button';
            deleteOption.title = 'Remove option';
            deleteOption.setAttribute('aria-label', 'Remove option');
            deleteOption.addEventListener('click', () => {
              const removed = question.options.splice(optionIndex, 1)[0];
              question.correct_answers = (question.correct_answers || []).filter(answer => answer !== removed);
              render();
            });
            row.append(deleteOption);
          }
          optionsList.append(row);
        });
        if (question.type !== 'true_false') {
          const addOption = make('button', 'portal-button add-option', 'Add option');
          addOption.type = 'button';
          addOption.disabled = question.options.length >= 12;
          addOption.addEventListener('click', () => {
            question.options.push(`Option ${question.options.length + 1}`);
            render();
          });
          optionsList.append(addOption);
        }
        card.append(optionsList);
        card.append(make('small', 'portal-muted', question.type === 'checkboxes' ? 'Select every correct answer.' : 'Select the correct answer.'));
      } else if (question.type === 'short_answer') {
        const answerKey = make('div', 'answer-key');
        answerKey.append(make('label', '', 'Optional accepted answers for automatic grading'));
        const keyInput = document.createElement('textarea');
        keyInput.className = 'short-answer-key';
        keyInput.rows = 2;
        keyInput.placeholder = 'One accepted answer per line. Leave blank for staff review.';
        keyInput.value = (question.correct_answers || []).join('\n');
        keyInput.addEventListener('input', () => {
          question.correct_answers = keyInput.value.split('\n').map(value => value.trim()).filter(Boolean);
          sync();
        });
        answerKey.append(keyInput);
        card.append(answerKey);
      }
      questionList.append(card);
    });
    sync();
  };

  addButton.addEventListener('click', () => {
    if (questions.length >= 10) return;
    questions.push({
      prompt: '',
      type: 'multiple_choice',
      options: ['Option 1', 'Option 2'],
      correct_answers: ['Option 1'],
      points: 1,
    });
    render();
  });

  selectAllClients?.addEventListener('click', () => {
    const clients = document.getElementById('id_assigned_users');
    const shouldSelect = [...clients.options].some(option => !option.selected);
    [...clients.options].forEach(option => { option.selected = shouldSelect; });
    selectAllClients.textContent = shouldSelect ? 'Clear client selection' : 'Select all clients';
  });

  document.querySelector('[data-save-draft]')?.addEventListener('click', () => {
    document.getElementById('id_status').value = 'draft';
    form.requestSubmit();
  });
  document.querySelector('[data-publish]')?.addEventListener('click', () => {
    document.getElementById('id_status').value = 'published';
    form.requestSubmit();
  });

  document.getElementById('preview-assessment')?.addEventListener('click', () => {
    const title = document.getElementById('id_title').value.trim() || 'Assessment preview';
    preview.replaceChildren(make('h3', '', title));
    const description = document.getElementById('id_description').value.trim();
    if (description) preview.append(make('p', '', description));
    questions.forEach((question, index) => {
      const block = make('div', 'preview-question');
      block.append(make('strong', '', `${index + 1}. ${question.prompt || 'Question text'}`));
      if (question.type === 'short_answer') {
        const textarea = document.createElement('textarea');
        textarea.disabled = true;
        textarea.placeholder = 'Short answer';
        block.append(textarea);
      } else {
        const options = question.type === 'true_false' ? ['True', 'False'] : question.options;
        (options || []).forEach(optionText => {
          const label = document.createElement('label');
          const input = document.createElement('input');
          input.type = question.type === 'checkboxes' ? 'checkbox' : 'radio';
          input.disabled = true;
          label.append(input, document.createTextNode(` ${optionText}`));
          block.append(label, document.createElement('br'));
        });
      }
      preview.append(block);
    });
    preview.hidden = false;
    preview.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  });

  render();
})();
