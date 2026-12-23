import { API } from "../../api/client";
import type { ApplicationOut } from "../../api/types";
import { sentence } from "../../lib/format";

export interface Picture {
  path: string;
  title: string;
  url: string;
}

/** Screenshots of the application, taken by the browser tests while they used it. */
export function picturesOf(application: ApplicationOut): Picture[] {
  const pictures = application.documents
    .filter((path) => path.endsWith(".png"))
    .map((path) => ({
      path,
      title: sentence(
        path
          .split("/")
          .at(-1)
          ?.replace(/\.png$/, "") ?? path,
      ),
      url: `${API}/applications/${application.id}/pictures?path=${encodeURIComponent(path)}`,
    }));
  return pictures.toSorted((a, b) => rank(a) - rank(b));
}

/** The first page of an application says the most about it. */
function rank(picture: Picture): number {
  return /overview|dashboard|home/i.test(picture.path) ? 0 : 1;
}
