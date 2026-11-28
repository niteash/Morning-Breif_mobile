function requiredProductionValue(name, value) {
  if (!value || !value.trim()) {
    throw new Error(`Missing production build variable: ${name}`);
  }

  return value.trim();
}

module.exports = ({ config }) => {
  const productionAndroid =
    process.env.EAS_BUILD_PROFILE === "production" &&
    process.env.EAS_BUILD_PLATFORM === "android";

  const apiUrl = productionAndroid
    ? requiredProductionValue(
        "EXPO_PUBLIC_API_URL",
        process.env.EXPO_PUBLIC_API_URL,
      )
    : process.env.EXPO_PUBLIC_API_URL;

  // Live advertising is disabled by default.
  const adsEnabled = process.env.EXPO_PUBLIC_ADMOB_LIVE_ENABLED === "true";
  const umpEeaTestEnabled =
    process.env.EXPO_PUBLIC_ADMOB_TEST_EEA === "true";
  const umpTestDeviceId =
    process.env.EXPO_PUBLIC_ADMOB_UMP_TEST_DEVICE_ID?.trim();

  // NayThit's real Android AdMob App ID.
  // This can be used with Google's test ad units during development.
  const androidAdMobAppId =
    process.env.ADMOB_ANDROID_APP_ID ||
    "ca-app-pub-1864447674722680~6191695091";

  // Temporary iOS test App ID.
  // Replace with NayThit's real iOS App ID before an iOS build.
  const iosAdMobAppId =
    process.env.ADMOB_IOS_APP_ID || "ca-app-pub-3940256099942544~1458002511";

  // Existing production configuration safeguards.
  if (productionAndroid) {
    if (umpEeaTestEnabled || umpTestDeviceId) {
      throw new Error(
        "UMP debug geography and test-device IDs are forbidden in production builds",
      );
    }

    const parsed = new URL(apiUrl);

    const blocked =
      parsed.protocol !== "https:" ||
      ["localhost", "127.0.0.1"].includes(parsed.hostname) ||
      parsed.hostname.endsWith(".trycloudflare.com") ||
      parsed.hostname.endsWith(".ngrok-free.app") ||
      parsed.hostname.endsWith(".example") ||
      parsed.hostname === "api.example.com";

    if (blocked) {
      throw new Error(
        "Production EXPO_PUBLIC_API_URL must be a stable HTTPS backend",
      );
    }

    const supabaseUrl = requiredProductionValue(
      "EXPO_PUBLIC_SUPABASE_URL",
      process.env.EXPO_PUBLIC_SUPABASE_URL,
    );

    const parsedSupabase = new URL(supabaseUrl);
    if (
      parsedSupabase.protocol !== "https:" ||
      !parsedSupabase.hostname.endsWith(".supabase.co") ||
      parsedSupabase.hostname === "wwtntxknfjagdjdgiaxu.supabase.co" ||
      parsedSupabase.hostname === "project.supabase.co"
    ) {
      throw new Error(
        "Production EXPO_PUBLIC_SUPABASE_URL must target the approved production Supabase project",
      );
    }

    requiredProductionValue(
      "EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY",
      process.env.EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY,
    );

    requiredProductionValue(
      "EXPO_PUBLIC_REVENUECAT_ANDROID_API_KEY",
      process.env.EXPO_PUBLIC_REVENUECAT_ANDROID_API_KEY,
    );

    requiredProductionValue(
      "EXPO_PUBLIC_REVENUECAT_ENTITLEMENT_ID",
      process.env.EXPO_PUBLIC_REVENUECAT_ENTITLEMENT_ID,
    );

    requiredProductionValue(
      "GOOGLE_SERVICES_JSON",
      process.env.GOOGLE_SERVICES_JSON,
    );

    const legalBaseUrl = requiredProductionValue(
      "EXPO_PUBLIC_LEGAL_BASE_URL",
      process.env.EXPO_PUBLIC_LEGAL_BASE_URL,
    );
    const parsedLegal = new URL(legalBaseUrl);
    if (
      parsedLegal.protocol !== "https:" ||
      parsedLegal.hostname !== "naythitofficialapp.vercel.app" ||
      parsedLegal.pathname.replace(/\/$/, "") !== ""
    ) {
      throw new Error(
        "Production EXPO_PUBLIC_LEGAL_BASE_URL must use the approved NayThit website root",
      );
    }

    // Real ad configuration is required only when
    // live ads are explicitly enabled.
    if (adsEnabled) {
      const productionAdMobAppId = requiredProductionValue(
        "ADMOB_ANDROID_APP_ID",
        process.env.ADMOB_ANDROID_APP_ID,
      );

      requiredProductionValue(
        "EXPO_PUBLIC_ADMOB_ANDROID_BANNER_ID",
        process.env.EXPO_PUBLIC_ADMOB_ANDROID_BANNER_ID,
      );

      if (productionAdMobAppId !== androidAdMobAppId) {
        throw new Error("Production Android AdMob App ID mismatch");
      }
    }
  }

  // Remove managed plugin entries before adding exactly one of each.
  const existingPlugins = (config.plugins || []).filter((plugin) => {
    const pluginName = Array.isArray(plugin) ? plugin[0] : plugin;

    return ![
      "react-native-google-mobile-ads",
      "react-native-quick-crypto",
    ].includes(pluginName);
  });

  return {
    ...config,

    plugins: [
      ...existingPlugins,

      "react-native-quick-crypto",

      [
        "react-native-google-mobile-ads",
        {
          androidAppId: androidAdMobAppId,
          iosAppId: iosAdMobAppId,
          delayAppMeasurementInit: true,
          optimizeInitialization: true,
          optimizeAdLoading: true,
        },
      ],
    ],

    android: {
      ...config.android,

      googleServicesFile:
        process.env.GOOGLE_SERVICES_JSON ?? config.android?.googleServicesFile,
    },
  };
};
