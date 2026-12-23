export interface Folder<T> {
  name: string;
  path: string;
  folders: Folder<T>[];
  files: { name: string; item: T }[];
}

/** Turn a list of paths into folders. */
export function treeOf<T extends { path: string }>(items: T[]): Folder<T> {
  const root: Folder<T> = { name: "", path: "", folders: [], files: [] };
  for (const item of items) {
    const parts = item.path.split("/");
    const name = parts.pop() ?? "";
    let folder = root;
    for (const part of parts) {
      const path = folder.path ? `${folder.path}/${part}` : part;
      let next = folder.folders.find((candidate) => candidate.name === part);
      if (!next) {
        next = { name: part, path, folders: [], files: [] };
        folder.folders.push(next);
      }
      folder = next;
    }
    folder.files.push({ name, item });
  }
  return root;
}
