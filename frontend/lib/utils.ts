const rupees = new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", minimumFractionDigits: 0, maximumFractionDigits: 2,
});
const compactRupees = new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", notation: "compact", maximumFractionDigits: 1,
});
const dateFormat = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeZone: "UTC" });

export const inr = (amount: number) => rupees.format(amount);
export const axisInr = (amount: number) => compactRupees.format(amount);
export function shortInr(amount: number) {
  const absolute = Math.abs(amount);
  const sign = amount < 0 ? "−" : "";
  if (absolute >= 10000000) return `${sign}₹${(absolute / 10000000).toFixed(2)} Cr`;
  if (absolute >= 100000) return `${sign}₹${(absolute / 100000).toFixed(2)} L`;
  return inr(amount);
}

export function displayDate(value?: string) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : dateFormat.format(date);
}
