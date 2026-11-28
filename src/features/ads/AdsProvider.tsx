import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { Platform } from "react-native";

import mobileAds, {
  AdsConsent,
  AdsConsentDebugGeography,
  AdsConsentPrivacyOptionsRequirementStatus,
} from "react-native-google-mobile-ads";

import { resolveUmpDebugConfig } from "./umpDebugConfig";

type AdsContextValue = {
  ready: boolean;
  privacyOptionsRequired: boolean;
  umpDebugEnabled: boolean;
  openPrivacyOptions: () => Promise<void>;
  resetConsentForTesting: () => Promise<void>;
};

const AdsContext = createContext<AdsContextValue | null>(null);

const LIVE_ADS_ENABLED = process.env.EXPO_PUBLIC_ADMOB_LIVE_ENABLED === "true";

const ANDROID_BANNER_ID = process.env.EXPO_PUBLIC_ADMOB_ANDROID_BANNER_ID;

const UMP_DEBUG_CONFIG = resolveUmpDebugConfig({
  isDevelopment: __DEV__,
  eeaTestRequested: process.env.EXPO_PUBLIC_ADMOB_TEST_EEA === "true",
  testDeviceId: process.env.EXPO_PUBLIC_ADMOB_UMP_TEST_DEVICE_ID,
});

export function AdsProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [privacyOptionsRequired, setPrivacyOptionsRequired] = useState(false);
  const mountedRef = useRef(false);
  const consentInitializationStartedRef = useRef(false);
  const mobileAdsInitializationRef = useRef<Promise<void> | null>(null);

  const adsEnabled =
    __DEV__ || (LIVE_ADS_ENABLED && Boolean(ANDROID_BANNER_ID));

  const startMobileAds = useCallback(async (canRequestAds: boolean) => {
    if (!canRequestAds || !adsEnabled) {
      if (mountedRef.current) {
        setReady(false);
      }
      return;
    }

    if (!mobileAdsInitializationRef.current) {
      mobileAdsInitializationRef.current = mobileAds()
        .initialize()
        .then(() => undefined)
        .catch((error) => {
          mobileAdsInitializationRef.current = null;
          throw error;
        });
    }

    await mobileAdsInitializationRef.current;

    if (mountedRef.current) {
      setReady(true);
      console.log("NAYTHIT: Ads SDK ready");
    }
  }, [adsEnabled]);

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

    mountedRef.current = true;

    async function initializeAds() {
      console.log("NAYTHIT: App-level UMP check started");

      try {
        if (UMP_DEBUG_CONFIG.enabled) {
          console.log("NAYTHIT: Development UMP EEA simulation enabled");
        }

        // Google displays a consent form only when needed.
        await AdsConsent.gatherConsent({
          tagForUnderAgeOfConsent: false,
          ...(UMP_DEBUG_CONFIG.enabled
            ? {
                debugGeography: AdsConsentDebugGeography.EEA,
                testDeviceIdentifiers: [UMP_DEBUG_CONFIG.testDeviceId],
              }
            : {}),
        });

        const info = await AdsConsent.getConsentInfo();

        if (!mountedRef.current) return;

        setPrivacyOptionsRequired(
          info.privacyOptionsRequirementStatus ===
            AdsConsentPrivacyOptionsRequirementStatus.REQUIRED,
        );

        console.log("NAYTHIT: App-level UMP status", {
          status: info.status,
          canRequestAds: info.canRequestAds,
          privacyOptionsRequirementStatus: info.privacyOptionsRequirementStatus,
        });

        if (!adsEnabled) {
          console.log("NAYTHIT: Live ads disabled");
        }

        await startMobileAds(info.canRequestAds);
      } catch (error) {
        console.warn("NAYTHIT: UMP error", error);

        // Fail closed: do not start new ad requests
        // when the current permission cannot be verified.
        if (mountedRef.current) {
          setReady(false);
        }
      }
    }

    if (!consentInitializationStartedRef.current) {
      consentInitializationStartedRef.current = true;
      void initializeAds();
    }

    return () => {
      mountedRef.current = false;
    };
  }, [adsEnabled, startMobileAds]);

  const openPrivacyOptions = useCallback(async () => {
    await AdsConsent.showPrivacyOptionsForm();

    const info = await refreshConsent();

    await startMobileAds(info.canRequestAds);
  }, [refreshConsent, startMobileAds]);

  const resetConsentForTesting = useCallback(async () => {
    if (!UMP_DEBUG_CONFIG.enabled) {
      throw new Error("UMP consent reset is available only in EEA debug mode");
    }

    AdsConsent.reset();
    setReady(false);
    setPrivacyOptionsRequired(false);
  }, []);

  return (
    <AdsContext.Provider
      value={{
        ready,
        privacyOptionsRequired,
        umpDebugEnabled: UMP_DEBUG_CONFIG.enabled,
        openPrivacyOptions,
        resetConsentForTesting,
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
