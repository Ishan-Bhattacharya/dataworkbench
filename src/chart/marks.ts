export interface Point {
  series: number;
  point: number;
}

export function clicked<P extends Point>(
  current: P[],
  points: P[],
  extend: boolean,
): P[] {
  function includes(list: P[], wanted: P): boolean {
    function isSame({ series, point }: P): boolean {
      return series === wanted.series && point === wanted.point;
    }
    return list.some(isSame);
  }
  function isNew(point: P): boolean {
    return !includes(current, point);
  }
  function isKept(point: P): boolean {
    return !includes(points, point);
  }
  const added = points.filter(isNew);
  const kept = current.filter(isKept);
  if (extend && added.length > 0) {
    return [...current, ...added];
  }
  if (extend || (added.length === 0 && kept.length === 0)) {
    return kept;
  }
  return points;
}
