document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('input[type="password"]').forEach((input, index) => {
    const parent = input.parentElement;
    if (parent?.querySelector(`[data-password-toggle="${input.id}"]`)) return;

    if (!input.id) input.id = `password-input-${index + 1}`;
    const wrapper = document.createElement('span');
    wrapper.className = 'password-toggle-wrap';
    input.parentNode.insertBefore(wrapper, input);
    wrapper.appendChild(input);

    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'password-toggle';
    button.dataset.passwordToggle = input.id;
    button.setAttribute('aria-label', 'Show password');
    button.innerHTML = '<i class="fa-regular fa-eye" aria-hidden="true"></i>';
    wrapper.appendChild(button);
  });
});

document.addEventListener('click', (event) => {
  const toggle = event.target.closest('[data-password-toggle]');
  if (!toggle) return;

  const input = document.getElementById(toggle.dataset.passwordToggle);
  if (!input) return;

  const showPassword = input.type === 'password';
  input.type = showPassword ? 'text' : 'password';
  toggle.setAttribute('aria-label', showPassword ? 'Hide password' : 'Show password');
  toggle.setAttribute('aria-pressed', String(showPassword));
  const icon = toggle.querySelector('i');
  if (icon) {
    icon.classList.toggle('fa-eye', !showPassword);
    icon.classList.toggle('fa-eye-slash', showPassword);
  }
});
