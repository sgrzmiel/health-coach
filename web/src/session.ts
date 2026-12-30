// What the browser keeps for one profile: unsent drafts and the picked variant.
// Cleared on sign-out, and when a different profile signs in on the same browser.
import { DRAFT_KEY } from "./screens/training/draft";

const PROFILE_KEY = "hc.profile";

export function clearProfileState() {
  localStorage.removeItem("hc.chatDraft");
  localStorage.removeItem(DRAFT_KEY);
  sessionStorage.removeItem("hc.focus");
}

/** Call with the signed-in e-mail (null for password or open access) before showing any screen. */
export function enterProfile(email: string | null) {
  const next = email ?? "";
  const previous = localStorage.getItem(PROFILE_KEY);
  if (previous !== null && previous !== next) clearProfileState();
  localStorage.setItem(PROFILE_KEY, next);
}
