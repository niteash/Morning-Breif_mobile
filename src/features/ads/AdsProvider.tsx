import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { Platform } from "react-native";

import mobileAds, {
  AdsConsent,
  AdsConsentPrivacyOptionsRequirementStatus,
} from "react-native-google-mobile-ads";

type AdsContextValue = {
  ready: boolean;
  privacyOptionsRequired: boolean;
  openPrivacyOptions: () => Promise<void>;
};

const AdsContext = createContext<AdsContextValue | null>(null);

const LIVE_ADS_ENABLED = process.env.EXPO_PUBLIC_ADMOB_LIVE_ENABLED === "true";

const ANDROID_BANNER_ID = process.env.EXPO_PUBLIC_ADMOB_ANDROID_BANNER_ID;

export function AdsProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [privacyOptionsRequired, setPrivacyOptionsRequired] = useState(false);

  const refreshConsent = useCallback(async () => {
    const info = await AdsConsent.getConsentInfo();

    setPrivacyOptionsRequired(
      info.privacyOptionsRequirementStatus ===
        AdsConsentPrivacyOptionsRequirementStatus.REQUIRED,
    );

    return info;
  }, []);

  useEffect(() => {
    if (Platform.OS !== "android") return;

    let active = true;

    async function initializeAds() {
      console.log("NAYTHIT: App-level UMP check started");

      try {
        // Google displays a consent form only when needed.
        await AdsConsent.gatherConsent({
          tagForUnderAgeOfConsent: false,
        });

        const info = await AdsConsent.getConsentInfo();

        if (!active) return;

        setPrivacyOptionsRequired(
          info.privacyOptionsRequirementStatus ===
            AdsConsentPrivacyOptionsRequirementStatus.REQUIRED,
        );

        console.log("NAYTHIT: App-level UMP status", {
          status: info.status,
          canRequestAds: info.canRequestAds,
          privacyOptionsRequirementStatus: info.privacyOptionsRequirementStatus,
        });

        if (!info.canRequestAds) {
          setReady(false);
          return;
        }

        const adsEnabled =
          __DEV__ || (LIVE_ADS_ENABLED && Boolean(ANDROID_BANNER_ID));

        if (!adsEnabled) {
          console.log("NAYTHIT: Live ads disabled");
          return;
        }

        await mobileAds().initialize();

        if (active) {
          setReady(true);
          console.log("NAYTHIT: Ads SDK ready");
        }
      } catch (error) {
        console.warn("NAYTHIT: UMP error", error);

        // Fail closed: do not start new ad requests
        // when the current permission cannot be verified.
        if (active) {
          setReady(false);
        }
      }
    }

    void initializeAds();

    return () => {
      active = false;
    };
  }, []);

  const openPrivacyOptions = useCallback(async () => {
    await AdsConsent.showPrivacyOptionsForm();

    const info = await refreshConsent();

    // Stop rendering new banner requests if consent
    // no longer permits them.
    if (!info.canRequestAds) {
      setReady(false);
    }
  }, [refreshConsent]);

  return (
    <AdsContext.Provider
      value={{
        ready,
        privacyOptionsRequired,
        openPrivacyOptions,
      }}
    >
      {children}
    </AdsContext.Provider>
  );
}

export function useAds() {
  const context = useContext(AdsContext);

  if (!context) {
    throw new Error("useAds must be used inside AdsProvider");
  }

  return context;
}

export function useAdsReady() {
  return useAds().ready;
}
