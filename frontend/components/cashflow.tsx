"use client";

import { useState, type FormEvent } from "react";
import { ArrowDownRight, ArrowUpRight, Plus, ReceiptText, TrendingUp, Wallet } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { cashflow, monthlyCashExample, transactionCategories, type Transaction } from "@/lib/mock-data";
import { axisInr, displayDate, inr } from "@/lib/utils";
import { DashboardDialog } from "./dashboard-dialog";
import { Card, ChartFrame, EmptyState, Metric, PanelHeader } from "./dashboard-ui";
import { FinancialTable, matchesSearch, RegisterActions, RegisterSearch, type FinancialColumn } from "./financial-table";

const history = cashflow.map(({ month, income, expenses }) => ({
  month, income: income * 1000, expenses: expenses * 1000,
}));

const chartTick = { fontSize: 11, fill: "#526d80" };
export function CashflowTrend() {
  return (
    <ChartFrame title="Income vs expenses" hint="Illustrative monthly cash flow">
      <div className="chart" role="region" aria-label="Sample income and expenses chart">
        <ResponsiveContainer width="100%" height="100%" minWidth={0}>
          <BarChart data={history} accessibilityLayer barGap={4} margin={{ top: 6, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid vertical={false} stroke="#edf1f3" />
            <XAxis dataKey="month" tick={chartTick} tickLine={false} axisLine={false} minTickGap={12} />
            <YAxis tickFormatter={axisInr} tick={chartTick} tickLine={false} axisLine={false} width={57} />
            <Tooltip formatter={inr} contentStyle={{ borderRadius: 8, border: "1px solid #e8edf2", fontSize: 12 }} />
            <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} />
            <Bar dataKey="income" name="Income" fill="#246e63" radius={[3, 3, 0, 0]} isAnimationActive={false} />
            <Bar dataKey="expenses" name="Expenses" fill="#b6803d" radius={[3, 3, 0, 0]} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </ChartFrame>
  );
}

export function CashflowPage({ records, add, edit, remove }: {
  records: Transaction[]; add: () => void; edit: (record: Transaction) => void; remove: (record: Transaction) => void;
}) {
  const [filter, setFilter] = useState("All entries");
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const byType = records.filter(record => filter === "All entries" || record.kind === filter);
  const categories = Array.from(new Set(byType.map(record => record.category))).sort();
  const view = byType.filter(record => (!category || category === record.category) &&
    matchesSearch(search, record.name, record.category, record.kind));
  const clearFilters = () => { setFilter("All entries"); setCategory(""); setSearch(""); };
  const columns: FinancialColumn<Transaction>[] = [
    { key: "description", label: "Description", rowHeading: true, sortBy: record => record.name, cell: record => record.name },
    { key: "kind", label: "Type", sortBy: record => record.kind, cell: record => (
      <span className={`tag ${record.kind === "Expense" ? "cashflow-expense-tag" : ""}`}>{record.kind}</span>
    ) },
    { key: "category", label: "Category", sortBy: record => record.category, cell: record => record.category },
    { key: "date", label: "Date", sortBy: record => record.date, cell: record => displayDate(record.date) },
    { key: "amount", label: "Amount", numeric: true, sortBy: record => record.kind === "Income" ? record.amount : -record.amount,
      cell: record => <span className={record.kind === "Income" ? "positive" : "negative-value"}>
        {record.kind === "Income" ? "+" : "−"}{inr(record.amount)}
      </span> },
    { key: "actions", label: "Actions", cell: record => (
      <RegisterActions name={record.name} edit={() => edit(record)} remove={() => remove(record)} />
    ) },
  ];
  const sample = monthlyCashExample;
  return (
    <div className="cashflow-page">
      <div className="grid cashflow-metrics">
        <Metric label="Monthly income" value={inr(sample.income)} note="Illustrative monthly view" icon={ArrowDownRight} />
        <Metric label="Monthly expenses" value={inr(sample.expenses)} note="Illustrative monthly view" icon={ArrowUpRight} />
        <Metric label="Monthly savings" value={inr(sample.savings)} note="Illustrative monthly view" icon={Wallet} />
        <Metric label="Savings rate" value={sample.savingsRate} note="Illustrative result" icon={TrendingUp} />
      </div>
      <div className="grid cashflow-analysis">
        <CashflowTrend />
        <Card>
          <PanelHeader title="Monthly income breakdown" hint="Illustrative income sources" icon={Wallet} />
          <dl className="cashflow-breakdown">
            {sample.incomeSources.map(source => (
              <div key={source.category}><dt>{source.category}</dt><dd>{inr(source.amount)}</dd></div>
            ))}
          </dl>
        </Card>
      </div>
      <Card>
        <PanelHeader title="Monthly expense breakdown" hint="Illustrative spending by category" icon={ReceiptText} />
        <div className="grid cashflow-expenses">
          {sample.expenseCategories.map(expense => (
            <div key={expense.category}>
              <div className="rowbetween"><span>{expense.category}</span><strong>{inr(expense.amount)}</strong></div>
              <progress className="cashflow-progress" max={100} value={expense.share}
                aria-label={`${expense.category} share of sample expenses`} />
            </div>
          ))}
        </div>
      </Card>
      <Card className="portfolio-register">
        <div className="portfolio-register-head">
          <div><h2>Transactions</h2><p aria-live="polite">{view.length} of {records.length} entries</p></div>
          <div className="portfolio-filters">
            <RegisterSearch label="Search transactions" value={search} onChange={setSearch} />
            <select className="select" aria-label="Filter transactions by type" value={filter} onChange={event => {
              setFilter(event.target.value); setCategory("");
            }}>
              <option>All entries</option><option>Income</option><option>Expense</option>
            </select>
            <select className="select" aria-label="Filter transaction category" value={category} onChange={event => setCategory(event.target.value)}>
              <option value="">All categories</option>
              {categories.map(value => <option key={value}>{value}</option>)}
            </select>
          </div>
        </div>
        {view.length ? (
          <FinancialTable filterKey={JSON.stringify([filter, search, category])} label="Transactions" rows={view} columns={columns}
            initialSort={{ key: "date", direction: "descending" }} />
        ) : <EmptyState title={records.length ? "No matching transactions" : "No transactions recorded"} icon={ReceiptText}
          detail={records.length ? "Try a different search or clear the filters." : "Add an entry to start tracking income and expenses."}>
          {records.length ? <button type="button" className="btn" onClick={clearFilters}>Clear filters</button> :
            <button type="button" className="btn primary" onClick={add}><Plus size={15} />Add entry</button>}
        </EmptyState>}
      </Card>
    </div>
  );
}

export function TransactionEditor({ item, close, save }: {
  item: Transaction | null; close: () => void; save: (record: Omit<Transaction, "id">) => string | undefined;
}) {
  const [kind, setKind] = useState<Transaction["kind"]>(item?.kind ?? "Expense");
  const [category, setCategory] = useState(item?.category ?? "");
  const [error, setError] = useState("");
  const categories: readonly string[] = transactionCategories[kind];
  const legacy = item?.kind === kind && !categories.includes(item.category) ? item.category : undefined;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const read = (key: string) => String(data.get(key) ?? "").trim();
    const name = read("transaction-name");
    if (!name) { setError("Enter a transaction description."); return; }
    setError(save({ name, kind, category, amount: Number(read("transaction-amount")), date: read("transaction-date") }) ?? "");
  }

  return (
    <DashboardDialog title={item ? "Edit cash flow entry" : "Add a cash flow entry"} close={close}>
      <form onSubmit={submit}>
        <div className="formgrid">
          <div className="fieldwrap portfolio-full-field"><label htmlFor="transaction-name">Description</label>
            <input className="field" id="transaction-name" name="transaction-name" maxLength={100}
              defaultValue={item?.name} required data-initial-focus /></div>
          <div className="fieldwrap"><label htmlFor="transaction-kind">Entry type</label>
            <select className="field" id="transaction-kind" value={kind} onChange={event => {
              setKind(event.target.value as Transaction["kind"]);
              setCategory("");
            }}>
              <option>Expense</option><option>Income</option>
            </select></div>
          <div className="fieldwrap"><label htmlFor="transaction-category">Category</label>
            <select className="field" id="transaction-category" value={category} onChange={event => setCategory(event.target.value)} required>
              <option value="" disabled>Select a category</option>
              {[...categories, ...(legacy ? [legacy] : [])].map(option => <option key={option}>{option}</option>)}
            </select></div>
          <div className="fieldwrap"><label htmlFor="transaction-amount">Amount (₹)</label>
            <input className="field" id="transaction-amount" name="transaction-amount" type="number" min="0.01"
              step="0.01" inputMode="decimal" defaultValue={item?.amount} required /></div>
          <div className="fieldwrap"><label htmlFor="transaction-date">Date</label>
            <input className="field" id="transaction-date" name="transaction-date" type="date" defaultValue={item?.date} required /></div>
        </div>
        {error && <p className="field-error" role="alert">{error}</p>}
        <div className="modalfoot"><button type="button" className="btn" onClick={close}>Cancel</button>
          <button type="submit" className="btn primary">Save changes</button></div>
      </form>
    </DashboardDialog>
  );
}
