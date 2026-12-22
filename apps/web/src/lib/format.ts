const numberFormat = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 1 });
const pointsFormat = new Intl.NumberFormat("es-CO", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
  signDisplay: "exceptZero",
});

export function formatNumber(value: number): string {
  return numberFormat.format(value);
}

/** Una diferencia de probabilidad (-1..1) en puntos porcentuales con signo. */
export function formatPoints(delta: number): string {
  return pointsFormat.format(delta * 100);
}
