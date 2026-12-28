export function extractQuote(query) {
  if (!/["“”]/u.test(query)) return undefined;
  const match = /^[^"“”]*(?:"([^"]*)"|“([^“”]*)”)[^"“”]*$/u.exec(query);
  if (!match) return null;
  const value = (match[1] ?? match[2]).normalize('NFKC').replace(/\s+/gu,' ').trim();
  const length = [...value.toLowerCase()].length;
  return length >= 8 && length <= 180 && /[\p{L}\p{N}]/u.test(value) && !/\p{C}/u.test(value) ? value : null;
}
