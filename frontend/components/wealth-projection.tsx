"use client";

import { useState } from "react";
import { Banknote, ChartNoAxesCombined, CreditCard, Info, PieChart, SlidersHorizontal, Wallet } from "lucide-react";
import {
  Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { axisInr as axisCurrency, inr, shortInr } from "@/lib/utils";
import {
  affordabilityExamples, contributions, currentPosition, inflationOptions, periods, projectionExamples,
  readSnapshot, scenarios, type Contribution, type Inflation, type Milestone, type Period, type Scenario,
} from "@/lib/projection-data";
import { Card, Metric, PanelHeader } from "./dashboard-ui";

const scenarioNames = Object.keys(scenarios) as Scenario[];
const milestones = [0, ...periods] as const;
const tooltipCurrency = (value: number) => inr(value);
const axisTick = { fontSize: 11, fill: "#536e81" };
const tooltipStyle = { borderRadius: 10, border: "1px solid #dbe6eb", fontSize: 12 };
const displayYear = (milestone: Milestone) => milestone === 0 ? "Today" : `Year ${milestone}`;
const investmentColor = "#315e96";
const contributionColor = "#214d67";
const returnColor = "#4c9a83";
const startingColor = "#a5b8c5";

function LegendItems({ items }: { items: { label: string; color: string }[] }) {
  return <ul className="projection-legend" aria-label="Chart legend">
    {items.map(({ label, color }) => <li key={label}><i style={{ backgroundColor: color }} aria-hidden="true" />{label}</li>)}
  </ul>;
}

export default function WealthProjection() {
  const [period, setPeriod] = useState<Period>(10);
  const [scenario, setScenario] = useState<Scenario>("Moderate");
  const [monthly, setMonthly] = useState<Contribution>(50_000);
  const [inflation, setInflation] = useState<Inflation>(6);
  const examples = projectionExamples[monthly];
  const selected = readSnapshot(examples[scenario][period]);
  const years = milestones.filter(year => year <= period);
  const comparison = years.map(year => ({
    year: displayYear(year),
    Conservative: year === 0 ? currentPosition.netWorth : readSnapshot(examples.Conservative[year]).netWorth,
    Moderate: year === 0 ? currentPosition.netWorth : readSnapshot(examples.Moderate[year]).netWorth,
    Aggressive: year === 0 ? currentPosition.netWorth : readSnapshot(examples.Aggressive[year]).netWorth,
  }));
  const investments = years.map(year => ({
    year: displayYear(year),
    value: year === 0 ? currentPosition.investments : readSnapshot(examples[scenario][year]).investments,
  }));
  const funding = [{ period: `Year ${period}`, contributions: selected.contributions, returns: selected.returns }];
  const assetLabels = [
    { field: "equityAndFunds", label: "Equity & funds" },
    { field: "gold", label: "Gold" },
    { field: "cash", label: "Cash savings" },
    { field: "propertyAndVehicles", label: "Property & vehicles" },
  ] as const;
  const assets = assetLabels.map(({ field, label }) => ({
    asset: label, current: currentPosition[field], future: selected[field],
  }));

  return (
    <div className="projection-page">
      <div className="projection-notice">
        <Info size={19} aria-hidden="true" />
        <p><strong>Illustrative estimates. Returns are not guaranteed.</strong> These examples use a sample financial position and predefined outcomes.</p>
      </div>

      <section aria-labelledby="projection-position">
        <h2 id="projection-position" className="projection-section-heading">Current financial position</h2>
        <div className="projection-position">
          <Metric label="Current net worth" value={inr(currentPosition.netWorth)} note="Sample starting position" icon={Wallet} emphasis />
          <Metric label="Current investments" value={inr(currentPosition.investments)} note="Equity, funds, and gold" icon={PieChart} />
          <Metric label="Current savings" value={inr(currentPosition.cash)} note="Cash savings" icon={Banknote} />
          <Metric label="Existing liabilities" value={inr(currentPosition.liabilities)} note="Outstanding principal" icon={CreditCard} />
        </div>
      </section>

      <Card className="projection-controls">
        <PanelHeader title="Projection assumptions" icon={SlidersHorizontal} />
        <div className="projection-controls-grid">
          <div className="fieldwrap">
            <label htmlFor="projection-period">Projection period</label>
            <select id="projection-period" className="field" value={period} onChange={event => setPeriod(Number(event.target.value) as Period)}>
              {periods.map(value => <option key={value} value={value}>{value} years</option>)}
            </select>
          </div>
          <div className="fieldwrap">
            <label htmlFor="projection-return">Expected annual return</label>
            <select id="projection-return" className="field" value={scenario} onChange={event => setScenario(event.target.value as Scenario)}>
              {scenarioNames.map(name => <option key={name} value={name}>{scenarios[name].returnRate}% · {name}</option>)}
            </select>
          </div>
          <div className="fieldwrap">
            <label htmlFor="projection-monthly">Monthly investment contribution</label>
            <select id="projection-monthly" className="field" value={monthly} onChange={event => setMonthly(Number(event.target.value) as Contribution)}>
              {contributions.map(value => <option key={value} value={value}>{inr(value)}</option>)}
            </select>
          </div>
          <div className="fieldwrap">
            <label htmlFor="projection-inflation">Inflation assumption</label>
            <select id="projection-inflation" className="field" value={inflation} onChange={event => setInflation(Number(event.target.value) as Inflation)}>
              {inflationOptions.map(value => <option key={value} value={value}>{value}% annually</option>)}
            </select>
          </div>
        </div>
        <p>Choose from preset assumptions. Inflation changes the goal affordability examples.</p>
      </Card>

      <Card className="projection-main">
        <PanelHeader title="Projected net worth growth" hint={`Compare three return scenarios over ${period} years.`} icon={ChartNoAxesCombined}
          action={<div className="projection-selected-value" aria-live="polite"><span>{scenario} · Year {period}</span><strong>{shortInr(selected.netWorth)}</strong></div>} />
        <div className="projection-chart projection-chart-large" role="region" aria-label="Net worth by year and scenario">
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <LineChart data={comparison} accessibilityLayer margin={{ top: 10, right: 15, bottom: 4, left: 0 }}>
              <CartesianGrid vertical={false} stroke="#eaf0f3" />
              <XAxis dataKey="year" tick={axisTick} axisLine={false} tickLine={false} />
              <YAxis width={63} tickFormatter={axisCurrency} tick={axisTick} axisLine={false} tickLine={false} />
              <Tooltip formatter={tooltipCurrency} contentStyle={tooltipStyle} />
              {scenarioNames.map(name => (
                <Line key={name} dataKey={name} name={`${name} · ${scenarios[name].returnRate}%`}
                  type="linear" dot={name === scenario ? { r: 3 } : false}
                  stroke={scenarios[name].color} strokeWidth={name === scenario ? 3 : 1.8}
                  strokeDasharray={name === scenario ? undefined : name === "Conservative" ? "5 4" : "2 4"}
                  activeDot={{ r: 5 }} isAnimationActive={false} />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
        <div className="projection-scenarios" role="group" aria-label="Compare projection scenarios">
          {scenarioNames.map(name => (
            <button key={name} type="button" aria-pressed={scenario === name} onClick={() => setScenario(name)}>
              <span><i style={{ background: scenarios[name].color }} aria-hidden="true" />{name}</span>
              <small>{scenarios[name].returnRate}% annual return</small>
              <strong>{shortInr(readSnapshot(examples[name][period]).netWorth)}</strong>
            </button>
          ))}
        </div>
      </Card>

      <div className="projection-analysis">
        <Card>
          <PanelHeader title="Investment growth" hint={`Portfolio value over time · ${scenario}`}
            action={<strong className="projection-inline-value">{shortInr(selected.investments)}</strong>} />
          <div className="projection-chart" role="region" aria-label="Investment value by year">
            <ResponsiveContainer width="100%" height="100%" minWidth={0}>
              <LineChart data={investments} accessibilityLayer margin={{ top: 10, right: 15, bottom: 4, left: 0 }}>
                <CartesianGrid vertical={false} stroke="#eaf0f3" />
                <XAxis dataKey="year" tick={axisTick} axisLine={false} tickLine={false} />
                <YAxis width={63} tickFormatter={axisCurrency} tick={axisTick} axisLine={false} tickLine={false} />
                <Tooltip formatter={tooltipCurrency} contentStyle={tooltipStyle} />
                <Line type="linear" dataKey="value" name="Investment value" stroke={investmentColor}
                  dot={{ r: 3 }} strokeWidth={2.5} activeDot={{ r: 5 }} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <LegendItems items={[{ label: "Investment value", color: investmentColor }]} />
        </Card>

        <Card>
          <PanelHeader title="Contributions vs estimated returns" hint={`Contributions and estimated growth at year ${period}`} />
          <div className="projection-chart projection-chart-funding" role="region" aria-label="Contributions and estimated returns breakdown">
            <ResponsiveContainer width="100%" height="100%" minWidth={0}>
              <BarChart data={funding} layout="vertical" accessibilityLayer margin={{ top: 8, right: 17, bottom: 0, left: 16 }}>
                <CartesianGrid horizontal={false} stroke="#eaf0f3" />
                <XAxis type="number" tickFormatter={axisCurrency} tick={axisTick} axisLine={false} tickLine={false} />
                <YAxis dataKey="period" type="category" hide />
                <Tooltip formatter={tooltipCurrency} contentStyle={tooltipStyle} cursor={false} />
                <Bar dataKey="contributions" name="Contributions" stackId="funding" fill={contributionColor}
                  radius={[5, 0, 0, 5]} maxBarSize={36} isAnimationActive={false} />
                <Bar dataKey="returns" name="Estimated returns" stackId="funding" fill={returnColor}
                  radius={[0, 5, 5, 0]} maxBarSize={36} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <dl className="projection-funding-values">
            <div><dt><i style={{ backgroundColor: contributionColor }} aria-hidden="true" />Contributions</dt><dd>{inr(selected.contributions)}</dd></div>
            <div><dt><i style={{ backgroundColor: returnColor }} aria-hidden="true" />Estimated returns</dt><dd>{inr(selected.returns)}</dd></div>
          </dl>
        </Card>
      </div>

      <Card>
        <PanelHeader title="Asset-wise projected growth" hint={`Current and projected holdings · ${scenario}, ${period} years`} />
        <div className="projection-chart projection-chart-assets" role="region" aria-label="Current and projected asset values">
          <ResponsiveContainer width="100%" height="100%" minWidth={0}>
            <BarChart layout="vertical" data={assets} accessibilityLayer margin={{ top: 5, right: 18, bottom: 3, left: 0 }}>
              <CartesianGrid horizontal={false} stroke="#eaf0f3" />
              <YAxis type="category" dataKey="asset" width={120} tick={axisTick} axisLine={false} tickLine={false} />
              <XAxis type="number" tickFormatter={axisCurrency} tick={axisTick} axisLine={false} tickLine={false} />
              <Tooltip formatter={tooltipCurrency} contentStyle={tooltipStyle} />
              <Bar dataKey="current" name="Current value" fill={startingColor} radius={[0, 4, 4, 0]} maxBarSize={15} isAnimationActive={false} />
              <Bar dataKey="future" name="Projected value" fill={investmentColor} radius={[0, 4, 4, 0]} maxBarSize={15} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <LegendItems items={[{ label: "Current value", color: startingColor }, { label: `Projected value at year ${period}`, color: investmentColor }]} />
      </Card>

      <section aria-labelledby="projection-affordability">
        <div className="projection-affordability-heading">
          <h2 id="projection-affordability">Goal affordability</h2>
          <p>Sample goal costs in {period} years at {inflation}% inflation. Required monthly savings are illustrative.</p>
        </div>
        <div className="projection-goals">
          {affordabilityExamples.map(goal => {
            const [futureCost, required, shortfall] = goal.estimates[inflation][period];
            return <Card key={goal.name} className="projection-goal">
              <h3>{goal.name}</h3>
              <div className="projection-goal-cost"><span>Future goal cost</span><strong>{inr(futureCost)}</strong></div>
              <dl>
                <div><dt>Current savings</dt><dd>{inr(goal.currentSavings)}</dd></div>
                <div><dt>Estimated savings required</dt><dd>{inr(required)}<small> / month</small></dd></div>
                <div className="projection-shortfall"><dt>Illustrative shortfall</dt><dd>{inr(shortfall)}</dd></div>
              </dl>
            </Card>;
          })}
        </div>
      </section>
    </div>
  );
}
