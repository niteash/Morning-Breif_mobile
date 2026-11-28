import { Alert, Platform, Pressable, Text } from "react-native";

import { useAds } from "../../features/ads/AdsProvider";

export default function PrivacyChoicesButton() {
  const {
    privacyOptionsRequired,
    umpDebugEnabled,
    openPrivacyOptions,
    resetConsentForTesting,
  } = useAds();

  if (
    Platform.OS !== "android" ||
    (!privacyOptionsRequired && !umpDebugEnabled)
  ) {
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

  function handleTestReset() {
    Alert.alert(
      "Reset UMP test consent?",
      "This development-only action clears the test consent state. Close and reopen the app to display the consent message again.",
      [
        { text: "Cancel", style: "cancel" },
        {
          text: "Reset",
          style: "destructive",
          onPress: () => {
            void resetConsentForTesting()
              .then(() => {
                Alert.alert(
                  "Test consent reset",
                  "Close and reopen the app to run the UMP consent flow again.",
                );
              })
              .catch((error) => {
                console.warn("NAYTHIT: UMP test reset error", error);
              });
          },
        },
      ],
    );
  }

  return (
    <>
      {privacyOptionsRequired ? (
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
      ) : null}

      {umpDebugEnabled ? (
        <Pressable
          accessibilityRole="button"
          accessibilityLabel="Reset UMP test consent"
          onPress={handleTestReset}
          style={{
            padding: 16,
            borderWidth: 1,
            borderColor: "#777",
            borderRadius: 12,
            marginVertical: 8,
          }}
        >
          <Text style={{ color: "#777", fontSize: 15 }}>
            Reset UMP test consent
          </Text>
        </Pressable>
      ) : null}
    </>
  );
}
