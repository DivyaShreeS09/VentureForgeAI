/** Pictures and clips are found by name in src/assets/media (see its README for the list). A file
 * that has not been supplied is simply absent here, so nothing requests a missing address. */
const FILES = import.meta.glob<string>("../../assets/media/*.{webp,avif,png,jpg,mp4,webm}", { eager: true, query: "?url", import: "default" });

const byName = Object.fromEntries(Object.entries(FILES).map(([path, url]) => [path.slice(path.lastIndexOf("/") + 1), url]));

/** The address of `<name>-<theme>` or, failing that, `<name>`, in the first of the given formats. */
export function mediaUrl(name: string, dark: boolean, formats = ["avif", "webp", "png", "jpg"]): string | undefined {
  for (const stem of [`${name}-${dark ? "dark" : "light"}`, name]) {
    for (const format of formats) {
      const url = byName[`${stem}.${format}`];
      if (url) return url;
    }
  }
  return undefined;
}
