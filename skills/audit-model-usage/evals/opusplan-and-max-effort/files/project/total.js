export function total(lines) {
  return lines.reduce((sum, line) => sum + line.qty * line.price, 0);
}
