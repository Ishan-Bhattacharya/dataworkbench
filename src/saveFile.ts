import { save } from "@tauri-apps/plugin-dialog";

export interface Destination {
  path: string;
  replace: boolean;
}

const UNSAFE = /[\\/:*?"<>|]/g;

export async function chooseFile(
  title: string,
  extension: string,
): Promise<Destination | null> {
  const ending = `.${extension}`;
  const path = await save({
    defaultPath: title.replace(UNSAFE, "_") + ending,
    filters: [{ name: extension.toUpperCase(), extensions: [extension] }],
  });
  if (path === null) {
    return null;
  }
  if (path.toLowerCase().endsWith(ending)) {
    return { path, replace: true };
  }
  return { path: path + ending, replace: false };
}
