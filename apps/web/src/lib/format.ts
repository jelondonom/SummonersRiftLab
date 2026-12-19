const numberFormat = new Intl.NumberFormat("es-CO");

export function formatNumber(value: number): string {
  return numberFormat.format(value);
}
