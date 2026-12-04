import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const api = await readFile(new URL('../src/services/briefingApi.ts', import.meta.url), 'utf8');
const history = await readFile(new URL('../src/app/(main)/history.tsx', import.meta.url), 'utf8');
const offline = await readFile(new URL('../src/lib/offlineAudio.ts', import.meta.url), 'utf8');

test('briefing API exposes explicit content and audio availability states', () => {
  assert.match(api, /content_available\?: boolean/);
  assert.match(api, /audio_available\?: boolean/);
  assert.match(api, /rights_unavailable/);
});

test('history disables unavailable audio and explains expiry', () => {
  assert.match(history, /item\.audio_available === false/);
  assert.match(history, /သိမ်းဆည်းကာလ ကုန်ဆုံး/);
});

test('mobile offline audio retains the existing seven-day maximum', () => {
  assert.match(offline, /7 \* 86400_000/);
  assert.match(offline, /now\(\) - item\.saved_at/);
});
