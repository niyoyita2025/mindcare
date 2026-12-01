// Progressive enhancement for six-digit code entry. The form still works without this script:
// each box is a normal named input, and the server reads all six digits.
(() => {
    const pad = (value) => String(value).padStart(2, '0');
    const formatClock = (seconds) => `${pad(Math.floor(seconds / 60))}:${pad(seconds % 60)}`;

    const setupBoxes = (container) => {
        const form = container.closest('form');
        const boxes = Array.from(container.querySelectorAll('[data-otp-box]'));
        let submitting = false;

        const isComplete = () => boxes.every((box) => box.value.length === 1);

        const maybeSubmit = () => {
            // Submit only when all six digits are present. Submitting is harmless when the
            // countdown has already disabled the fields: the server rejects the expired code.
            if (!submitting && form && isComplete() && !form.querySelector('[data-otp-submit]')?.disabled) {
                submitting = true;
                form.requestSubmit();
            }
        };

        const fillFrom = (startIndex, digits) => {
            const count = Math.min(digits.length, boxes.length - startIndex);
            for (let offset = 0; offset < count; offset += 1) {
                boxes[startIndex + offset].value = digits[offset];
                boxes[startIndex + offset].classList.add('is-filled');
            }
            const next = Math.min(startIndex + count, boxes.length - 1);
            boxes[next].focus();
            maybeSubmit();
        };

        boxes.forEach((box, index) => {
            box.addEventListener('focus', () => box.select());

            box.addEventListener('input', () => {
                const digits = box.value.replace(/\D/g, '');
                if (digits.length > 1) {
                    // Browser autofill or a fast double key press: spread the digits across the boxes.
                    fillFrom(index, digits);
                    return;
                }
                box.value = digits;
                box.classList.toggle('is-filled', digits.length === 1);
                if (digits && index < boxes.length - 1) {
                    boxes[index + 1].focus();
                }
                maybeSubmit();
            });

            box.addEventListener('keydown', (event) => {
                if (event.key === 'Backspace' && !box.value && index > 0) {
                    event.preventDefault();
                    boxes[index - 1].value = '';
                    boxes[index - 1].classList.remove('is-filled');
                    boxes[index - 1].focus();
                } else if (event.key === 'ArrowLeft' && index > 0) {
                    event.preventDefault();
                    boxes[index - 1].focus();
                } else if (event.key === 'ArrowRight' && index < boxes.length - 1) {
                    event.preventDefault();
                    boxes[index + 1].focus();
                }
            });

            box.addEventListener('paste', (event) => {
                event.preventDefault();
                const text = (event.clipboardData || window.clipboardData).getData('text');
                const digits = text.replace(/\D/g, '');
                if (digits) {
                    fillFrom(index, digits);
                }
            });
        });
    };

    const setupCountdown = (timer) => {
        const seconds = parseInt(timer.dataset.seconds || '0', 10);
        const clock = timer.querySelector('[data-otp-clock]');
        const scope = timer.closest('[data-otp-scope]') || document;
        if (!clock || !(seconds > 0)) {
            return;
        }
        // The deadline is measured against the browser clock at render time. Background tabs
        // throttle timers, so each tick recalculates from the deadline rather than counting ticks.
        const deadline = Date.now() + seconds * 1000;
        const fieldset = scope.querySelector('[data-otp-fieldset]');
        const submit = scope.querySelector('[data-otp-submit]');
        const expiredNotice = scope.querySelector('[data-otp-expired]');

        const expire = () => {
            timer.classList.add('is-expired');
            clock.textContent = '00:00';
            if (fieldset) fieldset.disabled = true;
            if (submit) submit.disabled = true;
            if (expiredNotice) {
                expiredNotice.hidden = false;
                expiredNotice.setAttribute('role', 'alert');
            }
        };

        const tick = () => {
            const remaining = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
            clock.textContent = formatClock(remaining);
            if (remaining === 0) {
                window.clearInterval(handle);
                expire();
            }
        };
        const handle = window.setInterval(tick, 250);
        tick();
    };

    const setupResendCooldown = (button) => {
        // data-locked means the resend limit is reached: the cooldown must never re-enable it.
        if (button.hasAttribute('data-locked')) {
            return;
        }
        const wait = parseInt(button.dataset.wait || '0', 10);
        if (!(wait > 0)) {
            return;
        }
        button.disabled = true;
        window.setTimeout(() => { button.disabled = false; }, wait * 1000);
    };

    const init = () => {
        document.querySelectorAll('[data-otp-boxes]').forEach(setupBoxes);
        document.querySelectorAll('[data-otp-timer]').forEach(setupCountdown);
        document.querySelectorAll('[data-otp-resend]').forEach(setupResendCooldown);
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
