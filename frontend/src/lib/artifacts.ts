import type { ArtifactOut } from "../api/types";

/** What a document says, as data. The API validates each kind before it stores it. */
export function dataOf<T>(item: ArtifactOut): T {
  return item.data as T;
}
