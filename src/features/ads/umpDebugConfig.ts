export type UmpDebugConfig =
  | { enabled: false }
  | { enabled: true; testDeviceId: string };

const HASHED_TEST_DEVICE_ID = /^[A-F0-9]{32}$/;

export function resolveUmpDebugConfig({
  isDevelopment,
  eeaTestRequested,
  testDeviceId,
}: {
  isDevelopment: boolean;
  eeaTestRequested: boolean;
  testDeviceId?: string;
}): UmpDebugConfig {
  if (!isDevelopment || !eeaTestRequested) {
    return { enabled: false };
  }

  const normalizedId = testDeviceId?.trim().toUpperCase();

  if (!normalizedId || !HASHED_TEST_DEVICE_ID.test(normalizedId)) {
    return { enabled: false };
  }

  return { enabled: true, testDeviceId: normalizedId };
}
