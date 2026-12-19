"use client";

import { useState } from "react";
import { Banknote, CreditCard, Landmark, Layers3, Plus, Wallet } from "lucide-react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import type { Item, Loan } from "@/lib/mock-data";
import { categoryColor } from "@/lib/chart-colors";
import { displayDate, inr as amount, shortInr } from "@/lib/utils";
import { Card, ChartFrame, EmptyState, Metric } from "./dashboard-ui";
import { FinancialTable, matchesSearch, RegisterActions, RegisterSearch, type FinancialColumn } from "./financial-table";

export const financialCategories = [
  "Stocks", "Mutual Funds", "ETFs", "Gold", "Bank Savings", "Fixed Deposits",
] as const;
export const physicalCategories = [
  "Residential Flat", "House", "Plot / Land", "Commercial Property", "Vehicle", "Other Assets",
] as const;
export const loanTypes = ["Home Loan", "Car Loan", "Personal Loan", "Education Loan", "Other Loans"] as const;

export function assetCategory(category: string) {
  return category === "Other Physical Assets" ? "Other Assets" : category;
}

const financialSet = new Set<string>([...financialCategories, "Other Investments"]);
export const isFinancialAsset = (category: string) => financialSet.has(category);


type Slice = { label: string; value: number };
type CollectionProps<T> = {
  add: () => void;
  edit: (item: T) => void;
  remove: (item: T) => void;
};

function distribution<T>(items: T[], label: (item: T) => string, value: (item: T) => number) {
  const totals = new Map<string, number>();
  for (const item of items) {
    const key = label(item);
    totals.set(key, (totals.get(key) ?? 0) + value(item));
  }
  return Array.from(totals, ([label, value]) => ({ label, value }))
    .filter(slice => slice.value > 0)
    .sort((a, b) => b.value - a.value);
}

function DistributionChart({ title, hint, data, total, center, empty }: {
  title: string;
  hint: string;
  data: Slice[];
  total: number;
  center: string;
  empty: string;
}) {
  return (
    <ChartFrame title={title} hint={hint}>
      {data.length ? (
        <div className="portfolio-distribution">
          <div className="portfolio-donut">
            <ResponsiveContainer width="100%" height="100%" minWidth={0}>
              <PieChart>
                <Pie data={data} dataKey="value" nameKey="label" innerRadius="64%" outerRadius="92%"
                  paddingAngle={data.length > 1 ? 2 : 0} stroke="none" isAnimationActive={false}>
                  {data.map((slice, index) => (
                    <Cell key={slice.label} fill={categoryColor(slice.label, index)}
                      aria-label={`${slice.label}: ${amount(slice.value)}`} />
                  ))}
                </Pie>
                <Tooltip formatter={(value: number) => amount(value)} />
              </PieChart>
            </ResponsiveContainer>
            <div className="portfolio-donut-caption">
              <strong>{shortInr(total)}</strong>
              <span>{center}</span>
            </div>
          </div>
          <ul className="portfolio-legend" aria-label={title}>
            {data.map((slice, index) => (
              <li key={slice.label}>
                <i aria-hidden="true" style={{ background: categoryColor(slice.label, index) }} />
                <span>{slice.label}</span>
                <strong>{amount(slice.value)}</strong>
              </li>
            ))}
          </ul>
        </div>
      ) : <EmptyState title={empty} icon={Layers3} />}
    </ChartFrame>
  );
}

export function AssetsPage({ assets, add, edit, remove }: { assets: Item[] } & CollectionProps<Item>) {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const total = assets.reduce((sum, asset) => sum + asset.value, 0);
  const financial = assets.filter(asset => isFinancialAsset(asset.category)).reduce((sum, asset) => sum + asset.value, 0);
  const physical = total - financial;
  const financialShare = total ? Math.round(financial / total * 100) : 0;
  const physicalShare = total ? 100 - financialShare : 0;
  const data = distribution(assets, asset => assetCategory(asset.category), asset => asset.value);
  const legacyCategories = [...new Set(assets.map(asset => assetCategory(asset.category)))].filter(
    name => ![...financialCategories, ...physicalCategories].some(category => category === name),
  );
  const rows = assets.filter(asset => {
    const name = assetCategory(asset.category);
    const categoryMatches = category === "" ||
      (category === "financial" && isFinancialAsset(name)) ||
      (category === "physical" && !isFinancialAsset(name)) || category === name;
    return categoryMatches && matchesSearch(search, asset.name, name, asset.note);
  });
  const clear = () => { setSearch(""); setCategory(""); };
  const columns: FinancialColumn<Item>[] = [
    { key: "name", label: "Asset", rowHeading: true, sortBy: asset => asset.name, cell: asset => (
      <><strong>{asset.name}</strong>{asset.note && <small>{asset.note}</small>}</>
    ) },
    { key: "category", label: "Category", sortBy: asset => assetCategory(asset.category), cell: asset => (
      <span className={`tag ${isFinancialAsset(asset.category) ? "" : "portfolio-tag-physical"}`}>{assetCategory(asset.category)}</span>
    ) },
    { key: "value", label: "Market value", numeric: true, sortBy: asset => asset.value, cell: asset => <strong>{amount(asset.value)}</strong> },
    { key: "purchase", label: "Purchase value", numeric: true, sortBy: asset => asset.purchase,
      cell: asset => asset.purchase === undefined ? "—" : amount(asset.purchase) },
    { key: "date", label: "Purchase date", sortBy: asset => asset.date || undefined, cell: asset => displayDate(asset.date) },
    { key: "actions", label: "Actions", cell: asset => (
      <RegisterActions name={asset.name} edit={() => edit(asset)} remove={() => remove(asset)} />
    ) },
  ];

  return (
    <div className="portfolio-page">
      <div className="portfolio-overview">
        <Card className="portfolio-hero">
          <div className="portfolio-hero-label"><Wallet size={17} /> Total asset valuation</div>
          <strong className="portfolio-hero-value">{amount(total)}</strong>
          <div className="portfolio-hero-meta">{assets.length} {assets.length === 1 ? "asset" : "assets"} at current market value</div>
          <div className="portfolio-allocation">
            <h2>Financial vs physical allocation</h2>
            <div className="portfolio-track" aria-hidden="true">
              <span style={{ width: `${financialShare}%` }} />
              <span style={{ width: `${physicalShare}%` }} />
            </div>
            <div className="portfolio-allocation-labels">
              <div><span><i />Financial assets · {financialShare}%</span><strong>{amount(financial)}</strong></div>
              <div><span><i />Physical assets · {physicalShare}%</span><strong>{amount(physical)}</strong></div>
            </div>
          </div>
        </Card>
        <DistributionChart title="Asset distribution" hint="Current market value by category" data={data}
          total={total} center="Market value" empty="Asset values will appear here when you record them." />
      </div>
      <Card className="portfolio-register">
        <div className="portfolio-register-head">
          <div>
            <h2>Asset register</h2>
            <p aria-live="polite">{rows.length} of {assets.length} assets</p>
          </div>
          <div className="portfolio-filters">
            <RegisterSearch label="Search assets" value={search} onChange={setSearch} />
            <select className="select" aria-label="Filter by category" value={category} onChange={event => setCategory(event.target.value)}>
              <option value="">All categories</option>
              <option value="financial">All financial assets</option>
              <option value="physical">All physical assets</option>
              <optgroup label="Financial assets">
                {[...financialCategories, ...legacyCategories.filter(isFinancialAsset)].map(name => <option key={name}>{name}</option>)}
              </optgroup>
              <optgroup label="Physical assets">
                {[...physicalCategories, ...legacyCategories.filter(name => !isFinancialAsset(name))].map(name => <option key={name}>{name}</option>)}
              </optgroup>
            </select>
          </div>
        </div>
        {rows.length ? (
          <FinancialTable filterKey={JSON.stringify([search, category])} label="Asset details" rows={rows} columns={columns} />
        ) : (
          <EmptyState title={assets.length ? "No matching assets" : "No assets recorded"} icon={Layers3}
            detail={assets.length ? "Try a different search or clear the category filter." : "Add an asset to see it in your financial position."}>
            {assets.length ? <button className="btn" onClick={clear}>Clear filters</button> :
              <button className="btn primary" onClick={add}><Plus size={15} /> Add asset</button>}
          </EmptyState>
        )}
      </Card>
    </div>
  );
}

export function LoansPage({ loans, add, edit, remove }: { loans: Loan[] } & CollectionProps<Loan>) {
  const [search, setSearch] = useState("");
  const [type, setType] = useState("");
  const types = Array.from(new Set(loans.map(loan => loan.type))).sort();
  const rows = loans.filter(loan => (!type || type === loan.type) && matchesSearch(search, loan.name, loan.type));
  const outstanding = loans.reduce((sum, loan) => sum + loan.outstanding, 0);
  const emi = loans.reduce((sum, loan) => sum + loan.emi, 0);
  const data = distribution(loans, loan => loan.type, loan => loan.outstanding);
  const columns: FinancialColumn<Loan>[] = [
    { key: "name", label: "Loan", rowHeading: true, sortBy: loan => loan.name, cell: loan => (
      <><strong>{loan.name}</strong><small><span className="tag">{loan.type}</span></small></>
    ) },
    { key: "original", label: "Original principal", numeric: true, sortBy: loan => loan.original, cell: loan => amount(loan.original) },
    { key: "outstanding", label: "Outstanding", numeric: true, sortBy: loan => loan.outstanding, cell: loan => <strong>{amount(loan.outstanding)}</strong> },
    { key: "emi", label: "Monthly EMI", numeric: true, sortBy: loan => loan.emi, cell: loan => amount(loan.emi) },
    { key: "rate", label: "Rate (p.a.)", numeric: true, sortBy: loan => loan.rate, cell: loan => `${loan.rate}%` },
    { key: "tenure", label: "Months left", numeric: true, sortBy: loan => loan.tenure, cell: loan => loan.tenure },
    { key: "progress", label: "Principal repaid", cell: loan => <LoanRepayment loan={loan} /> },
    { key: "actions", label: "Actions", cell: loan => (
      <RegisterActions name={loan.name} edit={() => edit(loan)} remove={() => remove(loan)} />
    ) },
  ];
  return (
    <div className="portfolio-page">
      <div className="portfolio-loan-summary">
        <div className="portfolio-metrics">
          <Metric label="Total outstanding" value={amount(outstanding)} icon={Landmark} emphasis />
          <Metric label="Total monthly EMI" value={amount(emi)} icon={Banknote} />
          <Metric label="Loans recorded" value={String(loans.length)} icon={CreditCard} />
        </div>
        <DistributionChart title="Loan breakdown" hint="Outstanding principal by loan type" data={data}
          total={outstanding} center="Outstanding" empty="There is no outstanding principal to show." />
      </div>
      <Card className="portfolio-register">
        <div className="portfolio-register-head">
          <div><h2>Loan register</h2><p aria-live="polite">{rows.length} of {loans.length} loans</p></div>
          <div className="portfolio-filters">
            <RegisterSearch label="Search loans" value={search} onChange={setSearch} />
            <select className="select" aria-label="Filter by loan type" value={type} onChange={event => setType(event.target.value)}>
              <option value="">All loan types</option>
              {types.map(value => <option key={value}>{value}</option>)}
            </select>
          </div>
        </div>
        {rows.length ? (
          <FinancialTable filterKey={JSON.stringify([search, type])} label="Loan details" rows={rows} columns={columns}
            initialSort={{ key: "outstanding", direction: "descending" }} />
        ) : (
          <EmptyState title={loans.length ? "No matching loans" : "No loans recorded"} icon={CreditCard}
            detail={loans.length ? "Try a different search or clear the loan type filter." : "Add a loan to track its balance and EMI."}>
            {loans.length
              ? <button className="btn" onClick={() => { setSearch(""); setType(""); }}>Clear filters</button>
              : <button className="btn primary" onClick={add}><Plus size={15} /> Add loan</button>}
          </EmptyState>
        )}
      </Card>
    </div>
  );
}

function LoanRepayment({ loan }: { loan: Loan }) {
  const repaid = Math.max(0, loan.original - loan.outstanding);
  const share = loan.original > 0 ? repaid / loan.original * 100 : 0;
  return <div className="portfolio-repayment">
    <div><strong>{amount(repaid)}</strong><span>{new Intl.NumberFormat("en-IN", { maximumFractionDigits: 1 }).format(share)}%</span></div>
    <progress max={100} value={share} aria-label={`Principal repaid for ${loan.name}`} />
  </div>;
}
