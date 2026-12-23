import { treeOf } from "./tree";

test("paths become folders and files", () => {
  const root = treeOf([
    { path: "README.md" },
    { path: "backend/app/main.py" },
    { path: "backend/app/models/book.py" },
  ]);
  expect(root.files.map((file) => file.name)).toEqual(["README.md"]);
  const app = root.folders[0]?.folders[0];
  expect(app?.path).toBe("backend/app");
  expect(app?.files.map((file) => file.name)).toEqual(["main.py"]);
  expect(app?.folders[0]?.files[0]?.item.path).toBe("backend/app/models/book.py");
});
