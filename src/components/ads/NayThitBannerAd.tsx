import { useCallback, useState } from "react";
import { Platform, View } from "react-native";

import {
  BannerAd,
  BannerAdSize,
  TestIds,
} from "react-native-google-mobile-ads";

import { useAdsReady } from "../../features/ads/AdsProvider";
import { useReadResource } from "../../hooks/useReadResource";
import { getEntitlement } from "../../services/entitlementApi";

const LIVE_ADS_ENABLED = process.env.EXPO_PUBLIC_ADMOB_LIVE_ENABLED === "true";

const ANDROID_BANNER_ID = process.env.EXPO_PUBLIC_ADMOB_ANDROID_BANNER_ID;

export default function NayThitBannerAd() {
  const ready = useAdsReady();
  const [failed, setFailed] = useState(false);
  const entitlement = useReadResource(useCallback(() => getEntitlement(), []));

  const testMode = __DEV__;

  const canShowLiveAds =
    !testMode && LIVE_ADS_ENABLED && Boolean(ANDROID_BANNER_ID);

  if (
    Platform.OS !== "android" ||
    !ready ||
    failed ||
    !entitlement.data ||
    entitlement.data?.entitlement_kind === "purchase" ||
    (!testMode && !canShowLiveAds)
  ) {
    return null;
  }

  return (
    <View
      style={{
        width: "100%",
        alignItems: "center",
        paddingVertical: 8,
      }}
    >
      <BannerAd
        unitId={testMode ? TestIds.ADAPTIVE_BANNER : ANDROID_BANNER_ID!}
        size={BannerAdSize.ANCHORED_ADAPTIVE_BANNER}
        onAdLoaded={() => {
          console.log("NAYTHIT: Banner loaded successfully");
        }}
        onAdFailedToLoad={(error) => {
          console.warn("NAYTHIT: Banner failed", error);
          setFailed(true);
        }}
      />
    </View>
  );
}
