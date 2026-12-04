import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);
const configure = require('../app.config.js');
const appJson = JSON.parse(readFileSync(new URL('../app.json', import.meta.url), 'utf8')).expo;
const base = { android: { package: 'com.example.app', googleServicesFile: './google-services.json' } };
const names = [
  'EAS_BUILD_PROFILE', 'EAS_BUILD_PLATFORM', 'EXPO_PUBLIC_API_URL',
  'EXPO_PUBLIC_SUPABASE_URL', 'EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY',
  'EXPO_PUBLIC_LEGAL_BASE_URL',
  'EXPO_PUBLIC_REVENUECAT_ANDROID_API_KEY', 'EXPO_PUBLIC_REVENUECAT_ENTITLEMENT_ID',
  'GOOGLE_SERVICES_JSON', 'EXPO_PUBLIC_ADMOB_LIVE_ENABLED', 'ADMOB_ANDROID_APP_ID',
  'ADMOB_IOS_APP_ID', 'EXPO_PUBLIC_ADMOB_ANDROID_BANNER_ID',
  'EXPO_PUBLIC_ADMOB_TEST_EEA', 'EXPO_PUBLIC_ADMOB_UMP_TEST_DEVICE_ID',
];

const productionEnvironment = {
  EAS_BUILD_PROFILE: 'production',
  EAS_BUILD_PLATFORM: 'android',
  EXPO_PUBLIC_API_URL: 'https://api.naythit.app',
  EXPO_PUBLIC_SUPABASE_URL: 'https://kobsywjfynjvhcarbqxo.supabase.co',
  EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY: 'public-key',
  EXPO_PUBLIC_REVENUECAT_ANDROID_API_KEY: 'goog_public-key',
  EXPO_PUBLIC_REVENUECAT_ENTITLEMENT_ID: 'premium',
  GOOGLE_SERVICES_JSON: '/run/secrets/google-services.json',
  EXPO_PUBLIC_LEGAL_BASE_URL: 'https://naythitofficialapp.vercel.app',
};

const defaultAndroidAdMobAppId = 'ca-app-pub-1864447674722680~6191695091';

test('all banner surfaces use the current live-ad gate and suppress premium ads', () => {
  const banner = readFileSync(new URL('../src/components/ads/NayThitBannerAd.tsx', import.meta.url), 'utf8');
  const sponsored = readFileSync(new URL('../src/components/ads/SponsoredBanner.tsx', import.meta.url), 'utf8');
  const native = readFileSync(new URL('../src/components/ads/SponsoredBannerNative.tsx', import.meta.url), 'utf8');
  for (const source of [banner, sponsored, native]) {
    assert.doesNotMatch(source, /EXPO_PUBLIC_ADS_ENABLED|EXPO_PUBLIC_ADMOB_BANNER_UNIT_ID/);
  }
  assert.match(sponsored, /EXPO_PUBLIC_ADMOB_LIVE_ENABLED/);
  assert.match(sponsored, /EXPO_PUBLIC_ADMOB_ANDROID_BANNER_ID/);
  assert.match(native, /TestIds\.BANNER/);
  assert.match(banner, /!entitlement\.data/);
  assert.match(banner, /entitlement\.data\?\.entitlement_kind === "purchase"/);
  assert.match(sponsored, /!entitlement\.data/);
  assert.match(sponsored, /entitlement\.data\.entitlement_kind === 'purchase'/);
});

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

test('Android release metadata uses NayThit branding without microphone access', () => {
  assert.equal(appJson.name, 'NayThit');
  assert.equal(appJson.version, '1.0.0');
  assert.equal(appJson.android.package, 'com.shwewinaung.morningbriefing.morning_briefing_app');
  assert.ok(!appJson.android.permissions.includes('android.permission.RECORD_AUDIO'));
  assert.ok(appJson.android.blockedPermissions.includes('android.permission.RECORD_AUDIO'));
  const imagePicker = appJson.plugins.find(plugin => Array.isArray(plugin) && plugin[0] === 'expo-image-picker');
  assert.equal(imagePicker[1].cameraPermission, false);
  assert.equal(imagePicker[1].microphonePermission, false);
});

test('production Android config preserves all required service validation', () => {
  for (const name of [
    'EXPO_PUBLIC_SUPABASE_URL',
    'EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY',
    'EXPO_PUBLIC_REVENUECAT_ANDROID_API_KEY',
    'EXPO_PUBLIC_REVENUECAT_ENTITLEMENT_ID',
    'GOOGLE_SERVICES_JSON',
    'EXPO_PUBLIC_LEGAL_BASE_URL',
  ]) {
    const incomplete = { ...productionEnvironment };
    delete incomplete[name];
    assert.throws(
      () => withEnvironment(incomplete, () => configure({ config: base })),
      new RegExp(name),
    );
  }
});

test('production Android rejects staging Supabase and unapproved legal URLs', () => {
  assert.throws(
    () => withEnvironment({
      ...productionEnvironment,
      EXPO_PUBLIC_SUPABASE_URL: 'https://wwtntxknfjagdjdgiaxu.supabase.co',
    }, () => configure({ config: base })),
    /approved production Supabase project/,
  );
  assert.throws(
    () => withEnvironment({
      ...productionEnvironment,
      EXPO_PUBLIC_LEGAL_BASE_URL: 'https://example.com/privacy',
    }, () => configure({ config: base })),
    /approved NayThit website root/,
  );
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
