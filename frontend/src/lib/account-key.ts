const ACCOUNT = "account";

/** Whose view preferences to read: accounts sharing a browser or the app share nothing. */
export const accountKey = (key: string) => `${key}:${localStorage.getItem(ACCOUNT) ?? ""}`;

export const rememberAccount = (email: string) =>
  localStorage.setItem(ACCOUNT, email.trim().toLowerCase());
