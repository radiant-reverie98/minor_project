// Browser-only playback; retain each utterance until its completion.
export function speechChunks(text) {
  const clean = String(text || '').replace(/!\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/https?:\/\/\S+/g, '').replace(/[*#`|]/g, ' ')
    .replace(/\s+/g, ' ').trim();
  return clean.match(/.{1,180}(?:\s|$)|\S{1,180}/gu)?.map(s => s.trim()).filter(Boolean) || [];
}

export function createSpeechPlayback(browser, onState, onError) {
  let active = null, utterance = null, timer = null;
  const synth = browser.speechSynthesis;
  const clear = () => { browser.clearTimeout(timer); timer = null; };
  function stop() {
    const hadActive = Boolean(active);
    active = null;
    clear();
    utterance = null;
    if (hadActive) synth?.cancel();
    onState(null);
  }
  function fail(message) { stop(); onError(message); }
  function play(id, text) {
    if (active?.id === id) { stop(); return; }
    if (!synth || !browser.SpeechSynthesisUtterance) {
      onError('Speech playback is not supported by this browser.'); return;
    }
    const chunks = speechChunks(text);
    if (!chunks.length) { onError('There is no readable text in this response.'); return; }
    if (active) stop();
    const session = { id, index: 0 };
    active = session;
    onState({ id, status: 'starting' });
    const next = () => {
      if (active !== session) return;
      if (session.index >= chunks.length) { stop(); return; }
      try {
        const current = new browser.SpeechSynthesisUtterance(chunks[session.index++]);
        utterance = current;
        const voices = synth.getVoices();
        const voice = voices.find(v => v.localService && /^en-IN$/i.test(v.lang))
          || voices.find(v => v.localService && /^en[-_]/i.test(v.lang))
          || voices.find(v => /^en-IN$/i.test(v.lang))
          || voices.find(v => /^en[-_]/i.test(v.lang));
        if (voice) { current.voice = voice; current.lang = voice.lang; }
        else current.lang = 'en-US';
        const valid = () => active === session && utterance === current;
        const watchdog = (ms) => {
          clear();
          timer = browser.setTimeout(() => {
            if (valid()) fail('Speech playback did not respond. Check your audio output and browser or system English voices, then try again.');
          }, ms);
        };
        current.onstart = () => {
          if (!valid()) return;
          onState({ id, status: 'playing' });
          watchdog(45000);
        };
        current.onend = () => { if (valid()) { clear(); next(); } };
        current.onerror = () => {
          if (valid()) fail('Speech playback failed. Check your browser and system speech voices and try again.');
        };
        watchdog(8000);
        if (synth.paused) synth.resume();
        synth.speak(current);
      } catch { fail('Could not start speech playback. Please try another browser or check your system voice settings.'); }
    };
    next();
  }
  // Warm up asynchronous voice discovery before the first click.
  try { synth?.getVoices(); } catch { /* playback will report an error if needed */ }
  return { play, stop };
}
