"use client";

import Link from "next/link";
import { ArrowDownRight, ArrowRight, ArrowUpRight, CreditCard, HeartPulse, Landmark, ShieldCheck, Sparkles, Wallet } from "lucide-react";
import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { emergencyFundExample, monthlyCashExample, type Goal, type Item, type Loan, type Transaction } from "@/lib/mock-data";
import { categoryColor } from "@/lib/chart-colors";
import { axisInr, displayDate, inr, shortInr } from "@/lib/utils";
import { CashflowTrend } from "./cashflow";
import { Card, ChartFrame, Metric } from "./dashboard-ui";
import { goalSnapshot } from "./planning-dashboard";
import { assetCategory } from "./portfolio-dashboard";

const investmentCategories = new Set(["Stocks", "Mutual Funds", "ETFs", "Gold", "Fixed Deposits", "Other Investments"]);
const chartTick = { fontSize: 11, fill: "#526d80" };
const tooltipStyle = { borderRadius: 8, border: "1px solid #e8edf2", fontSize: 12 };
const percent = new Intl.NumberFormat("en-IN", { style: "percent", maximumFractionDigits: 1 });

function allocationOf(assets: Item[]) {
  const grouped = new Map<string, number>();
  for (const asset of assets) {
    if (asset.value === 0) continue;
    const category = assetCategory(asset.category);
    grouped.set(category, (grouped.get(category) ?? 0) + asset.value);
  }
  return Array.from(grouped, ([name, value]) => ({ name, value })).sort((a, b) => b.value - a.value);
}

export function Overview({ assets, loans, goals, transactions, coverage, showActivity }: {
  assets: Item[]; loans: Loan[]; goals: Goal[]; transactions: Transaction[]; coverage: number;
  showActivity: boolean;
}) {
  const assetTotal = assets.reduce((sum, item) => sum + item.value, 0);
  const loanTotal = loans.reduce((sum, loan) => sum + loan.outstanding, 0);
  const net = assetTotal - loanTotal;
  const allocation = allocationOf(assets);
  const investments = allocationOf(assets.filter(asset => investmentCategories.has(asset.category)));
  const investmentTotal = investments.reduce((sum, item) => sum + item.value, 0);
  const cash = monthlyCashExample;
  const fund = emergencyFundExample.targets.find(target => target.months === coverage) ?? emergencyFundExample.targets[1];
  const wealth = [
    { year: "2022", value: 5100000 }, { year: "2023", value: 5800000 },
    { year: "2024", value: 6500000 }, { year: "2025", value: 7200000 }, { year: "Current", value: net },
  ];
  const upcoming = goals.filter(goal => goal.year >= new Date().getFullYear()).sort((a, b) => a.year - b.year).slice(0, 2);

  return (
    <div className="overview-page">
      <div className="overview-summary">
        <section aria-labelledby="position-heading">
          <h2 id="position-heading" className="overview-section-title">Financial position</h2>
          <div className="overview-metrics">
            <Metric label="Total net worth" value={inr(net)} note={net < 0 ? "Liabilities exceed assets" : "Assets less liabilities"} icon={Wallet} emphasis negative={net < 0} />
            <Metric label="Total assets" value={inr(assetTotal)} note={`${assets.length} recorded assets`} icon={Landmark} />
            <Metric label="Total liabilities" value={inr(loanTotal)} note="Outstanding principal" icon={CreditCard} />
          </div>
        </section>
        <section aria-labelledby="monthly-cash-heading">
          <div className="overview-section-head"><h2 id="monthly-cash-heading" className="overview-section-title">Monthly cash flow</h2>
            <span>Illustrative</span></div>
          <div className="overview-metrics">
            <Metric label="Monthly income" value={inr(cash.income)} icon={ArrowDownRight} />
            <Metric label="Monthly expenses" value={inr(cash.expenses)} icon={ArrowUpRight} />
            <Metric label="Monthly savings" value={inr(cash.savings)} note={`${cash.savingsRate} savings rate`} icon={Sparkles} />
          </div>
        </section>
      </div>
      <div className="grid overview-charts">
        <ChartFrame title="Net worth growth" hint="Illustrative history · current recorded balance"
          action={<ReportLink href="/dashboard/projections">Projections</ReportLink>}>
          <div className="chart" role="region" aria-label="Net worth history">
            <ResponsiveContainer width="100%" height="100%" minWidth={0}>
              <AreaChart data={wealth} accessibilityLayer margin={{ top: 8, right: 17, left: 0, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke="#edf1f3" />
                <XAxis dataKey="year" tick={chartTick} tickLine={false} axisLine={false} minTickGap={10} />
                <YAxis tickFormatter={axisInr} tick={chartTick} tickLine={false} axisLine={false} width={60} />
                <Tooltip formatter={inr} contentStyle={tooltipStyle} />
                <Area type="monotone" dataKey="value" name="Net worth" stroke="#315e96" strokeWidth={2.5}
                  fill="#e8f0fa" fillOpacity={1} activeDot={{ r: 4 }} isAnimationActive={false} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </ChartFrame>
        <Allocation title="Asset allocation" total={assetTotal} totalLabel="Total assets" values={allocation} />
      </div>
      <section aria-labelledby="planning-status">
        <h2 className="overview-section-title" id="planning-status">Planning progress</h2>
        <div className="overview-planning">
        <Card className="overview-planning-card">
          <div className="overview-planning-title"><HeartPulse size={16} aria-hidden="true" /><h3>Financial health</h3></div>
          <div className="overview-planning-value"><strong>82</strong><span>/ 100</span></div>
          <progress className="overview-progress" value={82} max={100} aria-label="Sample financial health score" />
          <p className="cardhint">Illustrative health score</p>
        </Card>
        <Card className="overview-planning-card">
          <div className="overview-planning-title"><ShieldCheck size={16} aria-hidden="true" /><h3>Emergency fund</h3></div>
          <div className="overview-planning-value"><strong>{fund.progress}%</strong><span>funded · sample</span></div>
          <progress className="overview-progress" value={fund.progress} max={100} aria-label="Illustrative emergency fund progress" />
          <p className="cardhint">{fund.gap ? `${inr(fund.gap)} gap for ${fund.months} months of coverage` : "Target reached in this example"}</p>
          <ReportLink href="/dashboard/emergency-fund">View fund</ReportLink>
        </Card>
        <Card className="overview-planning-card">
          <div className="rowbetween"><h3 className="cardtitle">Upcoming financial goals</h3><ReportLink href="/dashboard/goals">View goals</ReportLink></div>
          {upcoming.length ? upcoming.map(goal => {
            const snapshot = goalSnapshot(goal);
            return <div className="goal-mini" key={goal.id}>
              <div className="goalicon"><Sparkles size={16} /></div>
              <div className="overview-goal-text">
                <strong className="goal-mini-name">{goal.name}</strong>
                <div className="cardhint">{goal.year} · {inr(goal.saved)} saved</div>
                {snapshot && <progress className="overview-progress" value={snapshot.percent} max={100} aria-label={`${goal.name} progress snapshot`} />}
              </div>
            </div>;
          }) : <div className="empty compact-empty">No upcoming goals.</div>}
        </Card>
        </div>
      </section>
      <div className="grid overview-charts">
        <CashflowTrend />
        <Allocation title="Investment distribution" total={investmentTotal} totalLabel="Invested" values={investments} />
      </div>
      <div className={`grid ${showActivity ? "twocol" : ""}`}>
        <Card>
          <div className="rowbetween"><h2 className="cardtitle">Assets &amp; liabilities</h2><Link className="muted" href="/dashboard/assets">View assets →</Link></div>
          <div className="balance-summary">
            <div><span className="muted">Total assets</span><strong>{inr(assetTotal)}</strong></div>
            <div><span className="muted">Total liabilities</span><strong>{inr(loanTotal)}</strong></div>
            <div><span className="muted">Net worth</span><strong>{inr(net)}</strong></div>
          </div>
        </Card>
        {showActivity && <Card>
          <div className="rowbetween"><h2 className="cardtitle">Recent activity</h2><Link className="muted" href="/dashboard/cashflow">Transactions →</Link></div>
          {transactions.length ? transactions.slice(0, 4).map(record => (
            <div className="activity" key={record.id}>
              <div className="activityicon">{record.kind === "Income" ? <ArrowDownRight size={15} /> : <ArrowUpRight size={15} />}</div>
              <div className="overview-activity-text"><strong>{record.name}</strong><small>{record.category} · {displayDate(record.date)}</small></div>
              <strong className={record.kind === "Income" ? "positive" : ""}>{record.kind === "Income" ? "+" : "−"}{inr(record.amount)}</strong>
            </div>
          )) : <div className="empty compact-empty">No activity yet.</div>}
        </Card>}
      </div>
    </div>
  );
}

function ReportLink({ href, children }: { href: string; children: string }) {
  return <Link className="report-link" href={href}>{children}<ArrowRight size={13} aria-hidden="true" /></Link>;
}

function Allocation({ title, total, totalLabel, values }: {
  title: string; total: number; totalLabel: string; values: { name: string; value: number }[];
}) {
  return (
    <ChartFrame title={title} hint="Market value by category">
      {values.length ? <div className="overview-allocation">
        <div className="investment-donut" role="region" aria-label={title}>
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <PieChart>
              <Pie data={values} dataKey="value" nameKey="name" innerRadius={47} outerRadius={67}
                paddingAngle={values.length > 1 ? 2 : 0} stroke="none" isAnimationActive={false}>
                {values.map((item, index) => <Cell key={item.name} fill={categoryColor(item.name, index)}
                  aria-label={`${item.name}: ${inr(item.value)}`} />)}
              </Pie>
              <Tooltip formatter={inr} contentStyle={tooltipStyle} />
            </PieChart>
          </ResponsiveContainer>
          <div className="investment-center"><strong>{shortInr(total)}</strong><span>{totalLabel}</span></div>
        </div>
        <ul className="overview-legend" aria-label={`${title} legend`}>{values.map((item, index) => (
          <li key={item.name}><i style={{ background: categoryColor(item.name, index) }} aria-hidden="true" />
            <span>{item.name}</span><strong>{inr(item.value)}</strong>
            <span className="allocation-share">{percent.format(item.value / total)}</span></li>
        ))}</ul>
      </div> : <div className="empty compact-empty">No positive balances in this allocation.</div>}
    </ChartFrame>
  );
}
