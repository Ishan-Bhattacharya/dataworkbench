export function baseName(name: string): string {
  return name.replace(/\.(csv|tsv|parquet|xlsx|xlsm)$/i, "");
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

export function isWorkbook(path: string): boolean {
  return /\.(xlsx|xlsm)$/i.test(path);
}
