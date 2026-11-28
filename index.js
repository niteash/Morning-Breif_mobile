const { Platform } = require("react-native");

if (Platform.OS !== "web") {
  require("react-native-quick-crypto").install();
}

const { assertPkceS256Support } = require("./src/lib/pkceWebCrypto");

// Fail before Supabase Auth is imported rather than silently allowing PKCE
// to downgrade from S256 to plain.
assertPkceS256Support(globalThis.crypto);

// Expo Router must be registered after runtime prerequisites are installed.
require("expo-router/entry");
