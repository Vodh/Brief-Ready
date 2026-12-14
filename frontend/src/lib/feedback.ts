// The landing page's feedback link: only a Google Forms address is ever used.

/** Only a Google Forms address is ever used as the link (the server checks this too). */
export function isGoogleForm(url: string | null | undefined): url is string {
  if (!url) return false;
  try {
    const u = new URL(url);
    if (u.protocol !== "https:" || u.username || u.password) return false;
    if (u.hostname === "forms.gle") return u.pathname.length > 1;
    return u.hostname === "docs.google.com" && u.pathname.startsWith("/forms/");
  } catch {
    return false;
  }
}
