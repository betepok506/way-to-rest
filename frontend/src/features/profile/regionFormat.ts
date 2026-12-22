export function republicLabel(value: string): string {
  const trimmed = value.trim()
  return /^республика\b/i.test(trimmed) ? trimmed : `Республика ${trimmed}`
}
