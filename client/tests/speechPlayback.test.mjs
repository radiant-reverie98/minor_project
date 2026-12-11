import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createSpeechPlayback, speechChunks } from '../src/components/student/speechPlayback.mjs';
function fixture() {
  const spoken = [], states = [], errors = [], timers = new Map();
  let seq = 0, cancels = 0;
  const browser = {
    SpeechSynthesisUtterance: class { constructor(text) { this.text = text; } },
    speechSynthesis: { getVoices: () => [{ lang: 'en-US', localService: true }], speak: u => spoken.push(u), cancel: () => { cancels++; } },
    setTimeout: fn => { timers.set(++seq, fn); return seq; },
    clearTimeout: id => timers.delete(id)
  };
  const playback = createSpeechPlayback(browser, s => states.push(s), e => errors.push(e));
  return { playback, browser, spoken, states, errors, timers, cancels: () => cancels };
}
test('voice fallback, retained utterance and long response sequencing', () => {
  const f = fixture();
  f.playback.play(1, 'hello world '.repeat(80));
  assert.equal(f.spoken[0].lang, 'en-US');
  assert.equal(f.cancels(), 0);
  f.spoken[0].onstart();
  assert.equal(f.states.at(-1).status, 'playing');
  for (let i = 0; i < f.spoken.length; i++) f.spoken[i].onend();
  assert.ok(f.spoken.length > 1);
  assert.equal(f.states.at(-1), null);
  assert.equal(f.timers.size, 0);
});
test('stop ignores stale callbacks', () => {
  const f = fixture();
  f.playback.play(1, 'hello');
  f.playback.play(1, 'hello');
  f.spoken[0].onerror();
  assert.equal(f.errors.length, 0);
  assert.equal(f.cancels(), 1);
});
test('silent browser failure is visible', () => {
  const f = fixture();
  f.playback.play(1, 'hello');
  [...f.timers.values()][0]();
  assert.match(f.errors[0], /did not respond/);
  assert.equal(f.states.at(-1), null);
});
test('unsupported browser and utterance errors are visible', () => {
  const f = fixture();
  f.playback.play(1, 'hello');
  f.spoken[0].onerror();
  assert.match(f.errors[0], /failed/);
  const errors = [];
  createSpeechPlayback({}, () => {}, e => errors.push(e)).play(1, 'hello');
  assert.match(errors[0], /not supported/);
});
test('markdown is cleaned and chunks are bounded', () => {
  assert.deepEqual(speechChunks('**Hi** [there](https://example.com)'), ['Hi there']);
  assert.ok(speechChunks('a'.repeat(600)).every(s => s.length <= 180));
});
