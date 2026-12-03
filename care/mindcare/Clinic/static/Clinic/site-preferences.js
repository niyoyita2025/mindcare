// Shared controls on every page: dark mode, the language selector and the mobile menu.
// Controls are found by data attribute, so they can sit in any header or card.
// Everything works without this script: the language form has an Apply button, and the
// mobile menu is shown in full when the page is not marked as scripted (see _theme_init.html).
(() => {
    const root = document.documentElement;

    const readSetting = (key) => {
        try { return localStorage.getItem(key); } catch (_) { return null; }
    };

    const saveSetting = (key, value) => {
        try { localStorage.setItem(key, value); } catch (_) { /* storage blocked: the choice lasts for this page only */ }
    };

    const isDark = () => root.dataset.theme === 'dark';

    const paintThemeButtons = () => {
        const dark = isDark();
        document.querySelectorAll('[data-theme-toggle]').forEach((button) => {
            button.innerHTML = dark
                ? '<i class="fa-solid fa-moon" aria-hidden="true"></i>'
                : '<i class="fa-solid fa-sun" aria-hidden="true"></i>';
            button.setAttribute('aria-label', dark ? 'Switch to light mode' : 'Switch to dark mode');
            button.setAttribute('title', dark ? 'Light mode' : 'Dark mode');
            button.setAttribute('aria-pressed', String(dark));
        });
    };

    const toggleTheme = () => {
        const theme = isDark() ? 'light' : 'dark';
        root.dataset.theme = theme;
        saveSetting('mindcare-theme', theme);
        paintThemeButtons();
    };

    const toggleMenu = (button) => {
        const menu = document.getElementById(button.getAttribute('aria-controls'));
        if (!menu) return;
        const open = button.getAttribute('aria-expanded') !== 'true';
        button.setAttribute('aria-expanded', String(open));
        menu.classList.toggle('is-open', open);
    };

    const init = () => {
        // Changing the language submits the form; the cookie then keeps it on every page.
        document.querySelectorAll('[data-language-select]').forEach((select) => {
            select.addEventListener('change', () => {
                if (select.form) select.form.submit();
            });
        });

        document.querySelectorAll('[data-theme-toggle]').forEach((button) => {
            button.addEventListener('click', toggleTheme);
        });

        document.querySelectorAll('[data-nav-toggle]').forEach((button) => {
            button.addEventListener('click', () => toggleMenu(button));
        });

        // Account dropdown: close on outside click, Escape, or after choosing an item.
        const accountMenus = document.querySelectorAll('[data-account-menu]');
        accountMenus.forEach((menu) => {
            menu.addEventListener('click', (event) => {
                if (event.target.closest('a')) {
                    menu.open = false;
                }
            });
        });
        document.addEventListener('click', (event) => {
            accountMenus.forEach((menu) => {
                if (menu.open && !menu.contains(event.target)) {
                    menu.open = false;
                }
            });
        });
        document.addEventListener('keydown', (event) => {
            if (event.key !== 'Escape') return;
            accountMenus.forEach((menu) => {
                if (menu.open) {
                    menu.open = false;
                    menu.querySelector('summary')?.focus();
                }
            });
        });

        paintThemeButtons();
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
