// Small helpers shared by the review and brief screens.

/** A short name for the request, for the breadcrumb. */
export function requestTitle(text: string): string {
  const first = text.trim().split(/\s+/).slice(0, 7).join(" ");
  return first.length < text.trim().length ? `${first}…` : first;
}

/** Background of the review and brief screens (approved design). */
export const PAGE_BACKGROUND =
  "radial-gradient(1100px 520px at 100% 100%, rgba(242,194,197,0.45), rgba(242,194,197,0) 70%), radial-gradient(900px 480px at 0% 100%, rgba(168,218,220,0.55), rgba(168,218,220,0) 70%), linear-gradient(180deg, #F1FAEE 0%, #E4F3F0 50%, #D6ECEC 100%)";
