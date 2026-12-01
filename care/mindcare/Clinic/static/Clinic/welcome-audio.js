(() => {
  const configElement = document.getElementById('welcome-audio-config');
  const settingsScript = document.querySelector('script[data-settings-url]');
  if (!configElement || !settingsScript) return;

  const initialConfig = JSON.parse(configElement.textContent || '{}');
  const loginId = initialConfig.login_id;
  if (!loginId) return;

  const storageKey = `mindcare-welcome-audio-played-${loginId}`;
  const previewStatus = document.getElementById('welcomeAudioPreviewStatus');
  let settings = initialConfig;
  let autoPlaybackAttempted = false;
  let voiceCatalogWarningShown = false;

  const hasPlayedWelcome = () => {
    try {
      if (window.localStorage.getItem(storageKey) === '1') return true;
    } catch (error) {
      console.warn('Welcome audio playback state could not be read from local storage.', error);
    }
    try {
      return window.sessionStorage.getItem(storageKey) === '1';
    } catch (error) {
      console.warn('Welcome audio playback state could not be read from session storage.', error);
      return false;
    }
  };

  const markWelcomePlayed = () => {
    try {
      window.localStorage.setItem(storageKey, '1');
      return;
    } catch (error) {
      console.warn('Welcome audio playback state could not be saved to local storage.', error);
    }
    try {
      window.sessionStorage.setItem(storageKey, '1');
    } catch (error) {
      console.warn('Welcome audio playback state could not be saved to session storage.', error);
    }
  };

  const normalizeLanguage = (language) => String(language || '').toLowerCase().replace('_', '-');

  const findVoice = (language, preference, voices) => {
    const languageTag = normalizeLanguage(language);
    const languagePrefix = languageTag.split('-')[0];
    const languageVoices = voices.filter((voice) => (
      normalizeLanguage(voice.lang).split('-')[0] === languagePrefix
    ));
    const exactLocaleVoices = languageVoices.filter(
      (voice) => normalizeLanguage(voice.lang) === languageTag,
    );
    const candidates = exactLocaleVoices.length ? exactLocaleVoices : languageVoices;
    const femaleName = /\b(?:female|woman|zira|susan|samantha|karen|aria|jenny|ava|victoria|siri|moira|tessa|denise|julie|hortense|amandine|celine|pauline|amelie|lea)\b/i;
    const maleName = /\b(?:male|man|david|mark|daniel|guy|ryan|alex|james|george|thomas|matthew|fred|tom|henri|claude|paul|remy|nicolas)\b/i;
    const genderName = preference === 'female' ? femaleName : maleName;
    const declaredGender = (voice) => String(voice.gender || '').toLowerCase();
    const voice = candidates.find((candidate) => declaredGender(candidate) === preference)
      || candidates.find((candidate) => genderName.test(candidate.name))
      || candidates[0]
      || null;
    const genderMatched = Boolean(voice && (
      declaredGender(voice) === preference || genderName.test(voice.name)
    ));
    return { voice, languageMatched: Boolean(voice), genderMatched };
  };

  const speak = (text, language, voicePreference, statusElement) => {
    if (!('speechSynthesis' in window) || !('SpeechSynthesisUtterance' in window)) {
      if (statusElement) statusElement.textContent = 'Text-to-speech is not supported by this browser.';
      else console.warn('Welcome audio was not played because text-to-speech is unsupported.');
      return false;
    }
    try {
      const voices = window.speechSynthesis.getVoices();
      if (!voices.length) {
        const message = 'Browser voices are still loading. Try the preview again in a moment.';
        if (statusElement) statusElement.textContent = message;
        else if (!voiceCatalogWarningShown) {
          console.warn(message);
          voiceCatalogWarningShown = true;
        }
        return false;
      }
      const utterance = new SpeechSynthesisUtterance(text);
      const selectedVoice = findVoice(language, voicePreference, voices);
      utterance.lang = language;
      utterance.rate = 1;
      utterance.pitch = selectedVoice.genderMatched ? 1 : (voicePreference === 'female' ? 1.08 : 0.92);
      if (selectedVoice.voice) utterance.voice = selectedVoice.voice;
      const languageLabel = language.split('-')[0].toUpperCase();
      const selectionMessage = !selectedVoice.languageMatched
        ? `No installed ${languageLabel} voice was found; the browser will try its default voice.`
        : !selectedVoice.genderMatched
          ? `No identifiable ${voicePreference} ${languageLabel} voice was found; using ${selectedVoice.voice.name} with adjusted pitch.`
          : `Using ${selectedVoice.voice.name} (${selectedVoice.voice.lang}).`;
      if (statusElement) {
        statusElement.textContent = `${selectionMessage} Playing preview…`;
        utterance.onend = () => { statusElement.textContent = `Preview finished. ${selectionMessage}`; };
      }
      utterance.onerror = (event) => {
        if (event.error === 'canceled' || event.error === 'interrupted') return;
        if (statusElement) {
          statusElement.textContent = 'The preview could not be played. Check the browser audio settings and installed voices.';
        }
        console.error('Welcome text-to-speech failed:', event.error, selectionMessage);
      };
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(utterance);
      return true;
    } catch (error) {
      if (statusElement) statusElement.textContent = 'The preview could not be converted to speech.';
      console.error('Welcome text-to-speech conversion failed:', error);
      return false;
    }
  };

  const personalize = (message, name) => message.replace(/\{name\}/g, name);

  const announceOnce = () => {
    if (!settings.enabled || autoPlaybackAttempted || hasPlayedWelcome()) return false;
    if (!('speechSynthesis' in window) || !('SpeechSynthesisUtterance' in window)) {
      autoPlaybackAttempted = true;
      console.warn('Welcome audio was not played because text-to-speech is unsupported.');
      return false;
    }
    try {
      if (!window.speechSynthesis.getVoices().length) return false;
    } catch (error) {
      autoPlaybackAttempted = true;
      console.error('Browser speech voices could not be loaded:', error);
      return false;
    }

    autoPlaybackAttempted = true;
    markWelcomePlayed();
    const text = personalize(settings.message, settings.name || 'there');
    return speak(text, settings.language, settings.voice, null);
  };

  if ('speechSynthesis' in window) {
    window.speechSynthesis.addEventListener('voiceschanged', () => {
      try {
        if (window.speechSynthesis.getVoices().length) announceOnce();
      } catch (error) {
        console.error('Browser speech voices could not be loaded:', error);
      }
    });
  }

  const previewButton = document.getElementById('previewWelcomeAudio');
  previewButton?.addEventListener('click', () => {
    const form = document.getElementById('welcomeAudioForm');
    if (!form) return;
    const formData = new FormData(form);
    const previewName = document.getElementById('welcomeAudioPreviewName')?.value.trim()
      || settings.name
      || 'David';
    const formMessage = formData.get('welcome_audio_message');
    const formLanguage = formData.get('welcome_audio_language');
    const formVoice = formData.get('welcome_audio_voice');
    const message = String(formMessage === null ? settings.message : formMessage);
    const language = String(formLanguage === null ? settings.language : formLanguage);
    const voice = String(formVoice === null ? settings.voice : formVoice);
    const status = previewStatus;
    if (!message.includes('{name}')) {
      if (status) status.textContent = 'Add {name} to the message before previewing it.';
      return;
    }
    speak(personalize(message, previewName), language, voice, status);
  });

  const refreshSettings = async () => {
    try {
      const response = await fetch(settingsScript.dataset.settingsUrl, {
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { Accept: 'application/json' },
      });
      if (!response.ok) throw new Error(`Settings request failed (${response.status}).`);
      const updatedSettings = await response.json();
      const wasEnabled = settings.enabled;
      settings = { ...settings, ...updatedSettings };
      if (!settings.enabled && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      } else if (!wasEnabled && settings.enabled) {
        announceOnce();
      }
    } catch (error) {
      console.error('Welcome audio settings could not be refreshed:', error);
    }
  };

  announceOnce();
  window.setInterval(refreshSettings, 30000);
})();
