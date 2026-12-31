export function baseName(name: string): string {
  return name.replace(/\.(csv|tsv|parquet)$/i, "");
}

export function fileName(path: string): string {
  return path.replace(/^.*[/\\]/, "");
}

export function freeName(wanted: string, taken: string[]): string {
  let name = wanted;
  for (let number = 2; taken.includes(name); number += 1) {
    name = `${wanted} ${number.toString()}`;
  }
  return name;
}
