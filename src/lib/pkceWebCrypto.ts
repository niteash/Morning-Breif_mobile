type PkceCryptoCandidate = {
  getRandomValues?: unknown;
  subtle?: {
    digest?: unknown;
  };
};

export function hasPkceS256Support(value: unknown): boolean {
  if (!value || typeof value !== "object") {
    return false;
  }

  const candidate = value as PkceCryptoCandidate;

  return (
    typeof candidate.getRandomValues === "function" &&
    typeof candidate.subtle?.digest === "function" &&
    typeof TextEncoder === "function" &&
    typeof btoa === "function"
  );
}

export function assertPkceS256Support(value: unknown): void {
  if (!hasPkceS256Support(value)) {
    throw new Error(
      "Secure PKCE S256 support is unavailable; authentication cannot start",
    );
  }
}
