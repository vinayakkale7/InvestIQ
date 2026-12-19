const categoryColors: Record<string, string> = {
  "Bank Savings": "#5078a7",
  "Mutual Funds": "#308178",
  Stocks: "#8066a6",
  ETFs: "#5c8d68",
  Gold: "#bb853c",
  "Fixed Deposits": "#638b99",
  "Residential Flat": "#294f80",
  House: "#89684b",
  "Plot / Land": "#568494",
  "Commercial Property": "#705283",
  Vehicle: "#9a6e58",
  "Other Assets": "#69798a",
  "Other Investments": "#657986",
  "Home Loan": "#294f80",
  "Car Loan": "#308178",
  "Personal Loan": "#8066a6",
  "Education Loan": "#bb853c",
  "Other Loans": "#69798a",
};

const fallbackColors = ["#446c9a", "#388678", "#a77843", "#8668a4", "#6d839a"];
export const categoryColor = (label: string, index: number) => categoryColors[label] ?? fallbackColors[index % fallbackColors.length];
