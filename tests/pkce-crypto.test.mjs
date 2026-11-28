import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import test from 'node:test';
import ts from 'typescript';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const root = join(dirname(fileURLToPath(import.meta.url)), '..');

function importTypeScriptModule(relativePath) {
  const filePath = join(root, relativePath);
  const source = readFileSync(filePath, 'utf8');
  const transpiled = ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.ES2022,
      target: ts.ScriptTarget.ES2022,
    },
    fileName: filePath,
  });
  const moduleUrl = `data:text/javascript;base64,${Buffer.from(transpiled.outputText).toString('base64')}`;
  return import(moduleUrl);
}

test('native WebCrypto is installed before Expo Router and Supabase modules load', () => {
  const entry = readFileSync(join(root, 'index.js'), 'utf8');
  const installAt = entry.indexOf('react-native-quick-crypto").install()');
  const routerAt = entry.indexOf('require("expo-router/entry")');

  assert.notEqual(installAt, -1);
  assert.ok(routerAt > installAt);
  assert.match(entry, /assertPkceS256Support\(globalThis\.crypto\)/);
});

test('PKCE capability guard requires secure randomness and SHA-256 digest', async () => {
  const { assertPkceS256Support, hasPkceS256Support } =
    await importTypeScriptModule('src/lib/pkceWebCrypto.ts');
  const supported = {
    getRandomValues() {},
    subtle: { async digest() {} },
  };

  assert.equal(hasPkceS256Support(supported), true);
  assert.doesNotThrow(() => assertPkceS256Support(supported));

  for (const unsupported of [
    undefined,
    {},
    { getRandomValues() {} },
    { subtle: { async digest() {} } },
  ]) {
    assert.equal(hasPkceS256Support(unsupported), false);
    assert.throws(
      () => assertPkceS256Support(unsupported),
      /Secure PKCE S256 support is unavailable/,
    );
  }
});

test('Supabase Auth generates the RFC 7636 S256 challenge and method', async () => {
  const authEntry = require.resolve('@supabase/auth-js');
  const helpers = require(join(dirname(authEntry), 'lib/helpers.js'));
  const verifier = 'dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk';

  assert.equal(
    await helpers.generatePKCEChallenge(verifier),
    'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM',
  );

  const values = new Map();
  const storage = {
    getItem: key => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
    removeItem: key => values.delete(key),
  };
  const [challenge, method] = await helpers.getCodeChallengeAndMethod(
    storage,
    'naythit-test',
  );

  assert.equal(method, 's256');
  assert.notEqual(challenge, values.get('naythit-test-code-verifier'));
});

test('Google OAuth construction stores a verifier and emits an S256 challenge', async () => {
  const { createClient } = require('@supabase/supabase-js');
  const values = new Map();
  const storage = {
    getItem: async key => values.get(key) ?? null,
    setItem: async (key, value) => values.set(key, value),
    removeItem: async key => values.delete(key),
  };
  const client = createClient(
    'https://example.supabase.co',
    'publishable-test-key',
    {
      auth: {
        autoRefreshToken: false,
        detectSessionInUrl: false,
        flowType: 'pkce',
        persistSession: true,
        storage,
      },
    },
  );

  const { data, error } = await client.auth.signInWithOAuth({
    provider: 'google',
    options: {
      redirectTo: 'morningbrief://auth/google',
      skipBrowserRedirect: true,
    },
  });

  assert.equal(error, null);
  const authorizationUrl = new URL(data.url);
  assert.equal(authorizationUrl.searchParams.get('code_challenge_method'), 's256');
  assert.ok(authorizationUrl.searchParams.get('code_challenge'));
  assert.ok([...values.keys()].some(key => key.endsWith('-code-verifier')));
});

test('native auth configuration preserves storage, redirects, and code exchange', () => {
  const supabaseClient = readFileSync(join(root, 'src/lib/supabase.ts'), 'utf8');
  const googleAuth = readFileSync(join(root, 'src/lib/googleAuth.ts'), 'utf8');
  const emailAuth = readFileSync(join(root, 'src/lib/emailAuth.ts'), 'utf8');

  assert.match(supabaseClient, /storage: AsyncStorage/);
  assert.match(supabaseClient, /persistSession: true/);
  assert.match(supabaseClient, /detectSessionInUrl: false/);
  assert.match(supabaseClient, /flowType: 'pkce'/);
  assert.match(googleAuth, /signInWithOAuth/);
  assert.match(googleAuth, /exchangeCodeForSession/);
  assert.match(emailAuth, /resetPasswordForEmail/);
  assert.match(emailAuth, /createCallbackConsumer/);
});
