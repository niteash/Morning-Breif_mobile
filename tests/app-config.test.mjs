import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);
const configure = require('../app.config.js');
const base = { android: { package: 'com.example.app', googleServicesFile: './google-services.json' } };
const names = [
  'EAS_BUILD_PROFILE', 'EAS_BUILD_PLATFORM', 'EXPO_PUBLIC_API_URL',
  'EXPO_PUBLIC_SUPABASE_URL', 'EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY',
  'EXPO_PUBLIC_REVENUECAT_ANDROID_API_KEY', 'EXPO_PUBLIC_REVENUECAT_ENTITLEMENT_ID',
  'GOOGLE_SERVICES_JSON', 'EXPO_PUBLIC_ADMOB_LIVE_ENABLED', 'ADMOB_ANDROID_APP_ID',
  'ADMOB_IOS_APP_ID', 'EXPO_PUBLIC_ADMOB_ANDROID_BANNER_ID',
  'EXPO_PUBLIC_ADMOB_TEST_EEA', 'EXPO_PUBLIC_ADMOB_UMP_TEST_DEVICE_ID',
];

const productionEnvironment = {
  EAS_BUILD_PROFILE: 'production',
  EAS_BUILD_PLATFORM: 'android',
  EXPO_PUBLIC_API_URL: 'https://api.naythit.example',
  EXPO_PUBLIC_SUPABASE_URL: 'https://project.supabase.co',
  EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY: 'public-key',
  EXPO_PUBLIC_REVENUECAT_ANDROID_API_KEY: 'goog_public-key',
  EXPO_PUBLIC_REVENUECAT_ENTITLEMENT_ID: 'premium',
  GOOGLE_SERVICES_JSON: '/run/secrets/google-services.json',
};

const defaultAndroidAdMobAppId = 'ca-app-pub-1864447674722680~6191695091';

function adMobPlugins(config) {
  return config.plugins.filter(plugin => (
    Array.isArray(plugin) ? plugin[0] : plugin
  ) === 'react-native-google-mobile-ads');
}

function quickCryptoPlugins(config) {
  return config.plugins.filter(plugin => (
    Array.isArray(plugin) ? plugin[0] : plugin
  ) === 'react-native-quick-crypto');
}

function withEnvironment(values, run) {
  const previous = Object.fromEntries(names.map(name => [name, process.env[name]]));
  for (const name of names) delete process.env[name];
  Object.assign(process.env, values);
  try { return run(); }
  finally {
    for (const name of names) {
      if (previous[name] === undefined) delete process.env[name];
      else process.env[name] = previous[name];
    }
  }
}

test('production Android config rejects incomplete or temporary infrastructure', () => {
  const common = { EAS_BUILD_PROFILE: 'production', EAS_BUILD_PLATFORM: 'android' };
  assert.throws(() => withEnvironment(common, () => configure({ config: base })), /EXPO_PUBLIC_API_URL/);
  assert.throws(() => withEnvironment({ ...common, EXPO_PUBLIC_API_URL: 'https://demo.trycloudflare.com' }, () => configure({ config: base })), /stable HTTPS/);
});

test('production Android config preserves all required service validation', () => {
  for (const name of [
    'EXPO_PUBLIC_SUPABASE_URL',
    'EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY',
    'EXPO_PUBLIC_REVENUECAT_ANDROID_API_KEY',
    'EXPO_PUBLIC_REVENUECAT_ENTITLEMENT_ID',
    'GOOGLE_SERVICES_JSON',
  ]) {
    const incomplete = { ...productionEnvironment };
    delete incomplete[name];
    assert.throws(
      () => withEnvironment(incomplete, () => configure({ config: base })),
      new RegExp(name),
    );
  }
});

test('live ads are disabled by default and the effective config has one AdMob plugin', () => {
  const configWithDuplicatePlugins = {
    ...base,
    plugins: [
      'expo-router',
      'react-native-quick-crypto',
      ['react-native-quick-crypto', {}],
      'react-native-google-mobile-ads',
      ['react-native-google-mobile-ads', { androidAppId: 'duplicate' }],
    ],
  };
  const result = withEnvironment(
    productionEnvironment,
    () => configure({ config: configWithDuplicatePlugins }),
  );
  const plugins = adMobPlugins(result);

  assert.equal(result.android.googleServicesFile, '/run/secrets/google-services.json');
  assert.equal(plugins.length, 1);
  assert.equal(plugins[0][1].androidAppId, defaultAndroidAdMobAppId);
  assert.equal(quickCryptoPlugins(result).length, 1);
  assert.ok(result.plugins.includes('expo-router'));
});

test('enabled production ads require real AdMob identifiers', () => {
  const common = {
    ...productionEnvironment,
    EXPO_PUBLIC_ADMOB_LIVE_ENABLED: 'true',
  };
  assert.throws(() => withEnvironment(common, () => configure({ config: base })), /ADMOB_ANDROID_APP_ID/);
  assert.throws(() => withEnvironment({
    ...common,
    ADMOB_ANDROID_APP_ID: 'ca-app-pub-real~app',
  }, () => configure({ config: base })), /EXPO_PUBLIC_ADMOB_ANDROID_BANNER_ID/);
  const result = withEnvironment({
    ...common,
    ADMOB_ANDROID_APP_ID: 'ca-app-pub-real~app',
    EXPO_PUBLIC_ADMOB_ANDROID_BANNER_ID: 'ca-app-pub-real/banner',
  }, () => configure({ config: base }));
  const plugins = adMobPlugins(result);
  assert.equal(plugins.length, 1);
  assert.equal(plugins[0][1].androidAppId, 'ca-app-pub-real~app');
});

test('production Android config rejects UMP debug settings', () => {
  assert.throws(
    () => withEnvironment({
      ...productionEnvironment,
      EXPO_PUBLIC_ADMOB_TEST_EEA: 'true',
      EXPO_PUBLIC_ADMOB_UMP_TEST_DEVICE_ID: '0123456789ABCDEF0123456789ABCDEF',
    }, () => configure({ config: base })),
    /forbidden in production builds/,
  );

  assert.throws(
    () => withEnvironment({
      ...productionEnvironment,
      EXPO_PUBLIC_ADMOB_UMP_TEST_DEVICE_ID: '0123456789ABCDEF0123456789ABCDEF',
    }, () => configure({ config: base })),
    /forbidden in production builds/,
  );
});
