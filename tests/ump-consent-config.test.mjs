import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import test from 'node:test';
import ts from 'typescript';
import { fileURLToPath } from 'node:url';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const configPath = join(root, 'src/features/ads/umpDebugConfig.ts');
const source = readFileSync(configPath, 'utf8');
const transpiled = ts.transpileModule(source, {
  compilerOptions: {
    module: ts.ModuleKind.ES2022,
    target: ts.ScriptTarget.ES2022,
  },
  fileName: configPath,
});
const moduleUrl = `data:text/javascript;base64,${Buffer.from(transpiled.outputText).toString('base64')}`;
const { resolveUmpDebugConfig } = await import(moduleUrl);

const validId = '0123456789abcdef0123456789abcdef';

test('EEA simulation requires development mode, an explicit flag, and a valid hash', () => {
  assert.deepEqual(resolveUmpDebugConfig({
    isDevelopment: true,
    eeaTestRequested: true,
    testDeviceId: validId,
  }), {
    enabled: true,
    testDeviceId: validId.toUpperCase(),
  });

  assert.deepEqual(resolveUmpDebugConfig({
    isDevelopment: false,
    eeaTestRequested: true,
    testDeviceId: validId,
  }), { enabled: false });

  assert.deepEqual(resolveUmpDebugConfig({
    isDevelopment: true,
    eeaTestRequested: false,
    testDeviceId: validId,
  }), { enabled: false });
});

test('EEA simulation rejects missing, placeholder, and malformed device IDs', () => {
  for (const testDeviceId of [
    undefined,
    '',
    'TEST-DEVICE-HASHED-ID',
    '0123456789ABCDEF',
    'G123456789ABCDEF0123456789ABCDEF',
  ]) {
    assert.deepEqual(resolveUmpDebugConfig({
      isDevelopment: true,
      eeaTestRequested: true,
      testDeviceId,
    }), { enabled: false });
  }
});

test('provider has one consent initializer and reset is manual-only', () => {
  const provider = readFileSync(
    join(root, 'src/features/ads/AdsProvider.tsx'),
    'utf8',
  );

  assert.equal(provider.match(/AdsConsent\.gatherConsent\(/g)?.length, 1);
  assert.equal(provider.match(/AdsConsent\.reset\(\)/g)?.length, 1);
  assert.match(provider, /resetConsentForTesting = useCallback/);
  assert.match(provider, /debugGeography: AdsConsentDebugGeography\.EEA/);
  assert.match(provider, /testDeviceIdentifiers: \[UMP_DEBUG_CONFIG\.testDeviceId\]/);
  assert.match(provider, /if \(!consentInitializationStartedRef\.current\)/);
  assert.match(provider, /if \(!mobileAdsInitializationRef\.current\)/);
});
