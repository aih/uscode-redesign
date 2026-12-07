/**
 * Titles enacted as positive law, marked the way uscode.house.gov marks them: an
 * asterisk after the title number, and one legend beside the list.
 *
 * The flag is `Title.is_positive_law`, read from the `<property
 * role="is-positive-law">` in the `<meta>` of the title's newest loaded file.
 */
import type { Title } from "./types";

/** The legend's words after the asterisk, as uscode.house.gov prints them. */
export const POSITIVE_LAW_LEGEND =
  "This title has been enacted as positive law. However, any Appendix to this title has not been enacted as part of the title.";

/** What a screen reader hears after a marked title's number, in place of the asterisk. */
export const POSITIVE_LAW_SPOKEN = " (enacted as positive law)";

/** Whether any title in the list carries the mark, which is when the legend is shown. */
export function anyPositiveLaw(titles: readonly Pick<Title, "is_positive_law">[]): boolean {
  return titles.some((title) => title.is_positive_law);
}
