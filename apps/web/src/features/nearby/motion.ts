// Keep the last row within the same short reading beat on every page.
export function resultDelay(index: number): string {
  return Math.min(index, 5) * 20 + "ms";
}
