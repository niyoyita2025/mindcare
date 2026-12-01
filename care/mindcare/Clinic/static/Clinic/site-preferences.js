// Dark mode and language controls shared by every page.
// Controls are found by data attribute, so one or more can sit in any header or card.
(() => {
    const LANGUAGES = ['en', 'rw', 'sw', 'fr'];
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

    const changeLanguage = (language) => {
        root.lang = language;
        saveSetting('mindcare-language', language);

        if (language === 'en') {
            // English is the original text: drop the translation cookie and reload.
            document.cookie = 'googtrans=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/';
            window.location.reload();
            return;
        }

        const translator = document.querySelector('.goog-te-combo');
        if (translator) {
            translator.value = language;
            translator.dispatchEvent(new Event('change'));
            return;
        }

        // The translator has not loaded yet: the cookie makes it translate on the next load.
        document.cookie = `googtrans=/en/${language}; path=/`;
        window.location.reload();
    };

    const init = () => {
        let language = readSetting('mindcare-language') || 'en';
        if (!LANGUAGES.includes(language)) language = 'en';
        root.lang = language;

        document.querySelectorAll('[data-language-select]').forEach((select) => {
            select.value = language;
            select.addEventListener('change', () => changeLanguage(select.value));
        });

        document.querySelectorAll('[data-theme-toggle]').forEach((button) => {
            button.addEventListener('click', toggleTheme);
        });

        paintThemeButtons();
    };

    // Google's translate loader calls this once it is ready (see _site_preferences_scripts.html).
    window.googleTranslateElementInit = () => {
        new google.translate.TranslateElement(
            { pageLanguage: 'en', includedLanguages: 'rw,en,sw,fr', autoDisplay: false },
            'google_translate_element'
        );
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
