export type Item = { id:number; name:string; category:string; value:number; purchase?:number; date?:string; note?:string };
export type Loan = {id:number;name:string;type:string;original:number;outstanding:number;rate:number;emi:number;tenure:number};
export type Transaction = {
  id: number;
  name: string;
  kind: "Income" | "Expense";
  category: string;
  amount: number;
  date: string;
};
export type GoalPriority = "High" | "Medium" | "Low";
export type Goal = {
  id: number;
  name: string;
  category: string;
  target: number;
  saved: number;
  year: number;
  status: string;
  inflation?: number;
  priority?: GoalPriority;
  description?: string;
  snapshot?: { remaining: number; percent: number } | null;
};
export const initialAssets:Item[]=[{id:1,name:"HDFC Bank Savings",category:"Bank Savings",value:850000},{id:2,name:"Nifty 50 Index Fund",category:"Mutual Funds",value:1240000,purchase:980000},{id:3,name:"Infosys Limited",category:"Stocks",value:675000,purchase:540000},{id:4,name:"Gold jewellery",category:"Gold",value:420000},{id:5,name:"2 BHK Apartment · Pune",category:"Residential Flat",value:7850000,purchase:6200000},{id:6,name:"Hyundai Creta",category:"Vehicle",value:1050000,purchase:1480000}];
export const initialLoans:Loan[]=[{id:1,name:"Pune home loan",type:"Home Loan",original:5200000,outstanding:3640000,rate:8.45,emi:42500,tenure:142},{id:2,name:"Car loan",type:"Car Loan",original:950000,outstanding:510000,rate:9.1,emi:19600,tenure:31}];
export const initialGoals: Goal[] = [
  { id: 1, name: "Upgrade to a larger home", category: "Buy a Flat", target: 8000000, saved: 1850000, year: 2032,
    priority: "High", status: "On track", inflation: 5, description: "Build a fund for a larger flat near work and school.",
    snapshot: { remaining: 6150000, percent: 23 } },
  { id: 2, name: "Child’s higher education", category: "Higher Education", target: 3500000, saved: 640000, year: 2036,
    priority: "High", status: "On track", inflation: 7, description: "Set aside money for university tuition and living costs.",
    snapshot: { remaining: 2860000, percent: 18 } },
  { id: 3, name: "Retire with confidence", category: "Retirement", target: 50000000, saved: 4250000, year: 2050,
    priority: "High", status: "In progress", inflation: 5, description: "Build a retirement fund for living expenses and healthcare.",
    snapshot: { remaining: 45750000, percent: 9 } },
  { id: 4, name: "Family holiday in Japan", category: "Custom Goal", target: 650000, saved: 210000, year: 2028,
    priority: "Low", status: "On track", description: "Save for flights, accommodation, and a two week family trip.",
    snapshot: { remaining: 440000, percent: 32 } },
  { id: 5, name: "Replace the family car", category: "Buy a Car", target: 1500000, saved: 525000, year: 2029,
    priority: "Medium", status: "In progress", description: "Set aside money for a reliable car for work and weekend trips.",
    snapshot: { remaining: 975000, percent: 35 } },
  { id: 6, name: "Wedding celebration", category: "Marriage", target: 1200000, saved: 300000, year: 2028,
    priority: "Medium", status: "Needs attention", description: "Budget for the venue, catering, and a small ceremony.",
    snapshot: { remaining: 900000, percent: 25 } },
  { id: 7, name: "Buy a plot near Pune", category: "Buy a Plot", target: 4200000, saved: 840000, year: 2034,
    priority: "Low", status: "In progress", description: "Save towards a residential plot within driving distance of Pune.",
    snapshot: { remaining: 3360000, percent: 20 } },
];

export const emergencyFundExample = {
  savings: 450000,
  monthlyExpenses: 76000,
  targets: [
    { months: 3, amount: 228000, gap: 0, progress: 100, status: "Target reached", contribution: 0 },
    { months: 6, amount: 456000, gap: 6000, progress: 99, status: "Nearly funded", contribution: 3000 },
    { months: 9, amount: 684000, gap: 234000, progress: 66, status: "Building your fund", contribution: 15000 },
    { months: 12, amount: 912000, gap: 462000, progress: 49, status: "Building your fund", contribution: 20000 },
  ],
};

export const profileExample = {
  name: "Aarav Kulkarni", age: 32, employment: "Salaried", dependents: 2,
  salary: 185000, additional: 22000, bonus: 250000,
};

export const employmentTypes = [
  "Salaried", "Self-employed", "Business owner", "Retired", "Student", "Unemployed",
] as const;

export const transactionCategories = {
  Income: ["Salary", "Other income", "Bonus", "Investment income"],
  Expense: ["Rent", "Household", "Food", "Transport", "Utilities", "Healthcare", "EMI", "Education", "Other"],
} as const;

export const initialTransactions: Transaction[] = [
  { id: 1, name: "Monthly salary", kind: "Income", category: "Salary", amount: 185000, date: "2026-12-01" },
  { id: 2, name: "Rental income", kind: "Income", category: "Other income", amount: 22000, date: "2026-12-01" },
  { id: 3, name: "Home loan EMI", kind: "Expense", category: "EMI", amount: 42500, date: "2026-12-03" },
  { id: 4, name: "Household & groceries", kind: "Expense", category: "Household", amount: 24500, date: "2026-12-05" },
  { id: 5, name: "Utilities & subscriptions", kind: "Expense", category: "Utilities", amount: 8200, date: "2026-12-06" },
  { id: 6, name: "Rent", kind: "Expense", category: "Rent", amount: 12000, date: "2026-12-07" },
  { id: 7, name: "Food & dining", kind: "Expense", category: "Food", amount: 8200, date: "2026-12-08" },
  { id: 8, name: "Public transport & fuel", kind: "Expense", category: "Transport", amount: 5200, date: "2026-12-10" },
  { id: 9, name: "Healthcare", kind: "Expense", category: "Healthcare", amount: 3000, date: "2026-12-11" },
  { id: 10, name: "Other expenses", kind: "Expense", category: "Other", amount: 3800, date: "2026-12-12" },
];

export const monthlyCashExample = {
  income: 207000, expenses: 107400, savings: 99600, savingsRate: "48%",
  incomeSources: [
    { category: "Salary", amount: 185000 },
    { category: "Other income", amount: 22000 },
  ],
  expenseCategories: [
    { category: "Loan repayments", amount: 42500, share: 39.6 },
    { category: "Household", amount: 24500, share: 22.8 },
    { category: "Rent", amount: 12000, share: 11.2 },
    { category: "Food", amount: 8200, share: 7.6 },
    { category: "Utilities", amount: 8200, share: 7.6 },
    { category: "Transportation", amount: 5200, share: 4.8 },
    { category: "Other expenses", amount: 3800, share: 3.5 },
    { category: "Healthcare", amount: 3000, share: 2.8 },
  ],
};
export const cashflow=[{month:"Apr",income:205,expenses:88},{month:"May",income:198,expenses:94},{month:"Jun",income:218,expenses:91},{month:"Jul",income:210,expenses:102},{month:"Aug",income:228,expenses:96},{month:"Sep",income:214,expenses:92},{month:"Oct",income:235,expenses:108},{month:"Nov",income:224,expenses:99},{month:"Dec",income:207,expenses:107.4},{month:"Jan",income:230,expenses:97},{month:"Feb",income:238,expenses:103},{month:"Mar",income:240,expenses:98}];
