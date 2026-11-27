import { Alert, Platform, Pressable, Text } from "react-native";

import { useAds } from "../../features/ads/AdsProvider";

export default function PrivacyChoicesButton() {
  const { privacyOptionsRequired, openPrivacyOptions } = useAds();

  if (Platform.OS !== "android" || !privacyOptionsRequired) {
    return null;
  }

  async function handlePress() {
    try {
      await openPrivacyOptions();
    } catch (error) {
      console.warn("NAYTHIT: Privacy options error", error);

      Alert.alert(
        "Privacy Choices",
        "Unable to open privacy options. Please try again.",
      );
    }
  }

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel="Privacy Choices"
      onPress={() => void handlePress()}
      style={{
        padding: 16,
        borderWidth: 1,
        borderColor: "#777",
        borderRadius: 12,
        marginVertical: 8,
      }}
    >
      <Text style={{ color: "#777", fontSize: 15 }}>Privacy Choices</Text>
    </Pressable>
  );
}
