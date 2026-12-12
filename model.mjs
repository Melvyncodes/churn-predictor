// Invented observations: [days inactive, weekly visits, cancelled].
export const observations = [
  [0, 7, false], [1, 5, false], [3, 4, false],
  [7, 3, false], [12, 2, false], [14, 2, true],
  [18, 1, true], [22, 1, true], [30, 0, true]
];

export function estimate(days, visits) {
  for (const [value, max] of [[days, 30], [visits, 7]]) {
    if (!Number.isInteger(value) || value < 0 || value > max)
      throw new RangeError("Enter whole days (0–30) and visits (0–7).");
  }
  const ranked = observations.map(([idle, frequency, cancelled]) => ({
    distance: Math.hypot((idle - days) / 30, (frequency - visits) / 7),
    cancelled
  })).sort((a, b) => a.distance - b.distance);
  const count = ranked.slice(0, 3).filter(row => row.cancelled).length;
  return { count, percent: Math.round(count * 100 / 3) };
}

