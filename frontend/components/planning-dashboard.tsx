"use client";

import { useState, type FormEvent } from "react";
import {
  ArrowRight, Banknote, Building2, CalendarDays, CarFront, Flag, GraduationCap,
  Heart, MapPin, Pencil, Plus, ShieldCheck, Target, Trash2, Umbrella, Wallet,
} from "lucide-react";
import { emergencyFundExample, initialGoals, type Goal, type GoalPriority } from "@/lib/mock-data";
import { inr } from "@/lib/utils";
import { Card, EmptyState, Metric, PanelHeader } from "./dashboard-ui";
import { DashboardDialog } from "./dashboard-dialog";
import { matchesSearch, RegisterSearch } from "./financial-table";

const categories = {
  "Buy a Car": { icon: CarFront, tone: "blue" },
  "Buy a Flat": { icon: Building2, tone: "green" },
  Marriage: { icon: Heart, tone: "rose" },
  "Higher Education": { icon: GraduationCap, tone: "violet" },
  Retirement: { icon: Umbrella, tone: "blue" },
  "Buy a Plot": { icon: MapPin, tone: "gold" },
  "Custom Goal": { icon: Flag, tone: "green" },
};
type Category = keyof typeof categories;
const categoryOptions = Object.keys(categories) as Category[];
const priorities: GoalPriority[] = ["High", "Medium", "Low"];
const statuses = ["Not started", "In progress", "On track", "Needs attention", "Funded"];
const money = new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", minimumFractionDigits: 0, maximumFractionDigits: 2,
});

function goalCategory(value: string): Category {
  if (value === "Home") return "Buy a Flat";
  if (value === "Car") return "Buy a Car";
  if (value === "Education") return "Higher Education";
  return categoryOptions.find(category => category === value) ?? "Custom Goal";
}

export function goalSnapshot(goal: Goal) {
  if (goal.snapshot !== undefined) return goal.snapshot;
  const sample = initialGoals.find(item => item.id === goal.id && item.target === goal.target && item.saved === goal.saved);
  return sample?.snapshot ?? null;
}

function statusTone(status: string) {
  if (["On track", "Funded", "Target reached"].includes(status)) return "good";
  if (["Needs attention", "Nearly funded"].includes(status)) return "caution";
  return "neutral";
}

export function EmergencyPage({ coverage, savings, save }: {
  coverage: number;
  savings: number;
  save: (coverage: number, savings: number) => void;
}) {
  const { monthlyExpenses, targets } = emergencyFundExample;
  const example = targets.find(target => target.months === coverage) ?? targets[1];

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    save(Number(data.get("fund-coverage")), Number(data.get("fund-savings")));
  }

  return (
    <div className="planning-page">
      <div className="planning-fund-metrics">
        <Metric icon={Wallet} label="Current emergency savings" value={money.format(savings)} note="Recorded savings" emphasis />
        <Metric icon={Banknote} label="Essential monthly expenses" value={inr(monthlyExpenses)} note="Sample monthly budget" />
        <Metric icon={CalendarDays} label="Target coverage" value={`${example.months} months`} note="Selected savings target" />
      </div>
      <div className="planning-fund-layout">
        <Card className="planning-fund-progress">
          <PanelHeader title="Funding progress" hint={`Illustrative result with ${inr(emergencyFundExample.savings)} in sample savings`}
            icon={ShieldCheck} action={<span className={`planning-status ${statusTone(example.status)}`}>{example.status}</span>} />
          <div className="planning-fund-content">
            <div className="planning-ring" style={{ background: `conic-gradient(var(--report-positive) ${example.progress}%, var(--report-track) 0)` }}>
              <div><strong>{example.progress}%</strong><span>funded</span></div>
            </div>
            <dl className="planning-fund-amounts">
              <div><dt>Target emergency fund</dt><dd>{inr(example.amount)}</dd></div>
              <div><dt>Current fund gap (example)</dt><dd>{inr(example.gap)}</dd></div>
            </dl>
          </div>
        </Card>
        <Card className="planning-settings">
          <PanelHeader title="Fund settings" hint="Choose your coverage and update your recorded balance." icon={Wallet} />
          <form key={`${coverage}:${savings}`} onSubmit={submit}>
            <div className="fieldwrap">
              <label htmlFor="fund-coverage">Target coverage in months</label>
              <select className="field" id="fund-coverage" name="fund-coverage" defaultValue={example.months}>
                {targets.map(target => <option key={target.months} value={target.months}>{target.months} months</option>)}
              </select>
            </div>
            <div className="fieldwrap">
              <label htmlFor="fund-savings">Current emergency savings (₹)</label>
              <input className="field" id="fund-savings" name="fund-savings" type="number" min="0" step="0.01"
                inputMode="decimal" defaultValue={savings} required />
            </div>
            <div className="planning-form-actions">
              <button className="btn" type="reset">Cancel</button>
              <button className="btn primary" type="submit">Save settings</button>
            </div>
          </form>
        </Card>
      </div>
      <Card className="planning-contribution">
        <div className="roundicon"><ShieldCheck size={20} aria-hidden="true" /></div>
        <div><h2>Suggested monthly contribution</h2><p>Sample contribution for the {example.months} month coverage scenario.</p></div>
        <strong>{inr(example.contribution)} <span>/ month</span></strong>
      </Card>
    </div>
  );
}

type GoalActions = { add: () => void; edit: (goal: Goal) => void; remove: (goal: Goal) => void; view: (goal: Goal) => void };

export function GoalsPage({ goals, add, edit, remove, view }: { goals: Goal[] } & GoalActions) {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [priority, setPriority] = useState("");
  const filtered = goals.filter(goal => (!category || goalCategory(goal.category) === category) &&
    (!priority || (goal.priority ?? "Medium") === priority) && matchesSearch(search, goal.name, goalCategory(goal.category)));

  return (
    <div className="planning-page">
      <Card className="planning-goal-summary">
        <div className="planning-summary-heading"><Target size={20} aria-hidden="true" /><h2>Goals by priority</h2></div>
        <div className="planning-priority-options" role="group" aria-label="Filter by priority">
          {[{ label: "All goals", value: "" }, ...priorities.map(value => ({ label: `${value} priority`, value }))].map(option => (
            <button type="button" key={option.value} aria-pressed={priority === option.value} onClick={() => setPriority(option.value)}>
              <strong>{option.value ? goals.filter(goal => (goal.priority ?? "Medium") === option.value).length : goals.length}</strong>
              <span>{option.label}</span>
            </button>
          ))}
        </div>
      </Card>
      <section aria-labelledby="planning-goals-heading">
        <div className="planning-list-heading">
          <div><h2 id="planning-goals-heading">Your goals</h2><p aria-live="polite">{filtered.length} of {goals.length} goals</p></div>
          <div className="portfolio-filters">
            <RegisterSearch label="Search goals" value={search} onChange={setSearch} />
            <select className="select" aria-label="Filter by category" value={category} onChange={event => setCategory(event.target.value)}>
              <option value="">All categories</option>
              {categoryOptions.map(option => <option key={option}>{option}</option>)}
            </select>
          </div>
        </div>
        {filtered.length ? (
          <div className="planning-goal-grid">
            {filtered.map(goal => <GoalCard key={goal.id} goal={goal} view={view} edit={edit} remove={remove} />)}
          </div>
        ) : (
          <Card><EmptyState title={goals.length ? "No goals match these filters" : "Start with one goal"} icon={Flag}
            detail={goals.length ? "Try another search or clear the filters." : "Choose a target amount and year for something you are saving towards."}>
            {goals.length
              ? <button type="button" className="btn" onClick={() => { setSearch(""); setCategory(""); setPriority(""); }}>Clear filters</button>
              : <button type="button" className="btn primary" onClick={add}><Plus size={15} /> Add a goal</button>}
          </EmptyState></Card>
        )}
      </section>
    </div>
  );
}

function GoalCard({ goal, view, edit, remove }: { goal: Goal } & Pick<GoalActions, "view" | "edit" | "remove">) {
  const category = goalCategory(goal.category);
  const { icon: Icon, tone } = categories[category];
  const snapshot = goalSnapshot(goal);

  return (
    <Card className={`planning-goal planning-${tone}`}>
      <div className="planning-goal-head">
        <div className="planning-goal-icon"><Icon size={20} aria-hidden="true" /></div>
        <span className={`planning-status ${statusTone(goal.status)}`}>{goal.status}</span>
      </div>
      <p className="planning-goal-category">{category} · {goal.priority ?? "Medium"} priority</p>
      <h3>{goal.name}</h3>
      <div className="planning-goal-target"><span>Target amount</span><strong>{money.format(goal.target)}</strong></div>
      <div className="planning-goal-progress">
        <div><span>{snapshot ? "Progress snapshot" : "Progress not recorded"}</span>{snapshot && <strong>{snapshot.percent}%</strong>}</div>
        {snapshot
          ? <progress max={100} value={snapshot.percent} aria-label={`Funding progress for ${goal.name}`} />
          : <div className="planning-empty-track" aria-hidden="true" />}
      </div>
      <dl className="planning-goal-amounts">
        <div><dt>Current savings</dt><dd>{money.format(goal.saved)}</dd></div>
        <div><dt>Remaining amount</dt><dd>{snapshot ? money.format(snapshot.remaining) : "Not recorded"}</dd></div>
      </dl>
      <div className="planning-goal-date"><CalendarDays size={14} aria-hidden="true" /> Target year {goal.year}</div>
      <div className="planning-goal-footer">
        <button type="button" className="btn planning-details-button" aria-label={`View details for ${goal.name}`} onClick={() => view(goal)}>
          View details <ArrowRight size={15} aria-hidden="true" />
        </button>
        <div className="toolbar">
          <button type="button" className="iconbtn" aria-label={`Edit ${goal.name}`} title="Edit" onClick={() => edit(goal)}><Pencil size={16} /></button>
          <button type="button" className="iconbtn planning-delete-button" aria-label={`Delete ${goal.name}`} title="Delete" onClick={() => remove(goal)}><Trash2 size={16} /></button>
        </div>
      </div>
    </Card>
  );
}

export function GoalDetails({ goal, close }: { goal: Goal; close: () => void }) {
  const snapshot = goalSnapshot(goal);
  const details = [
    ["Category", goalCategory(goal.category)],
    ["Priority", goal.priority ?? "Medium"],
    ["Status", goal.status],
    ["Target year", goal.year],
    ["Target amount", money.format(goal.target)],
    ["Current savings", money.format(goal.saved)],
    ["Remaining amount", snapshot ? money.format(snapshot.remaining) : "Not recorded"],
    ["Funding progress", snapshot ? `${snapshot.percent}%` : "Not recorded"],
    ["Expected inflation", goal.inflation === undefined ? "Not specified" : `${goal.inflation}% per year`],
  ];
  return (
    <DashboardDialog title={goal.name} close={close}>
      {goal.description && <p className="planning-description">{goal.description}</p>}
      <dl className="planning-detail-grid">
        {details.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
      </dl>
      <div className="modalfoot"><button type="button" className="btn" onClick={close} data-initial-focus>Done</button></div>
    </DashboardDialog>
  );
}

export function GoalEditor({ goal, close, save }: {
  goal: Goal | null; close: () => void; save: (goal: Omit<Goal, "id">) => string | undefined;
}) {
  const [error, setError] = useState("");
  const snapshot = goal ? goalSnapshot(goal) : null;
  const oldStatus = goal?.status;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const read = (key: string) => String(data.get(key) ?? "").trim();
    const name = read("goal-name");
    const remaining = read("goal-remaining");
    const progress = read("goal-progress");
    const inflation = read("goal-inflation");
    if (!name) { setError("Enter a goal name."); return; }
    if (Boolean(remaining) !== Boolean(progress)) {
      setError("Enter both snapshot fields or leave both blank.");
      return;
    }
    setError(save({
      name, category: read("goal-category"), priority: read("goal-priority") as GoalPriority,
      status: read("goal-status"), target: Number(read("goal-target")), saved: Number(read("goal-savings")),
      year: Number(read("goal-year")), inflation: inflation ? Number(inflation) : undefined,
      description: read("goal-description"),
      snapshot: remaining && progress ? { remaining: Number(remaining), percent: Number(progress) } : null,
    }) ?? "");
  }

  return (
    <DashboardDialog title={goal ? "Edit financial goal" : "Add a financial goal"} close={close}>
      <form className="planning-goal-form" onSubmit={submit}>
        <fieldset>
          <legend>Goal details</legend>
          <div className="formgrid">
            <div className="fieldwrap"><label htmlFor="goal-name">Goal name</label>
              <input className="field" id="goal-name" name="goal-name" maxLength={100} defaultValue={goal?.name}
                placeholder="e.g. Buy a family car" required data-initial-focus /></div>
            <div className="fieldwrap"><label htmlFor="goal-category">Category</label>
              <select className="field" id="goal-category" name="goal-category" defaultValue={goal ? goalCategory(goal.category) : ""} required>
                <option value="" disabled>Select a category</option>
                {categoryOptions.map(option => <option key={option}>{option}</option>)}
              </select></div>
            <div className="fieldwrap"><label htmlFor="goal-priority">Priority</label>
              <select className="field" id="goal-priority" name="goal-priority" defaultValue={goal?.priority ?? "Medium"}>
                {priorities.map(option => <option key={option}>{option}</option>)}
              </select></div>
            <div className="fieldwrap"><label htmlFor="goal-status">Status</label>
              <select className="field" id="goal-status" name="goal-status" defaultValue={oldStatus ?? "Not started"}>
                {oldStatus && !statuses.includes(oldStatus) && <option>{oldStatus}</option>}
                {statuses.map(option => <option key={option}>{option}</option>)}
              </select></div>
            <div className="fieldwrap portfolio-full-field"><label htmlFor="goal-description">Description (optional)</label>
              <textarea className="field" id="goal-description" name="goal-description" maxLength={500} rows={2} defaultValue={goal?.description} /></div>
          </div>
        </fieldset>
        <fieldset>
          <legend>Budget and timing</legend>
          <div className="formgrid">
            <NumericField name="goal-target" label="Target amount (₹)" min={0.01} value={goal?.target} required />
            <NumericField name="goal-savings" label="Current savings (₹)" value={goal?.saved ?? 0} required />
            <NumericField name="goal-year" label="Target year" min={1900} max={9999} step={1} value={goal?.year} required />
            <NumericField name="goal-inflation" label="Expected inflation (%, optional)" value={goal?.inflation} />
          </div>
        </fieldset>
        <details className="planning-snapshot-fields" onInvalid={event => { event.currentTarget.open = true; }}>
          <summary>Progress snapshot (optional)</summary>
          <p>Enter a snapshot you already have. Review these figures if the target amount or savings change.</p>
          <div className="formgrid">
            <NumericField name="goal-remaining" label="Remaining amount (₹)" value={snapshot?.remaining} />
            <NumericField name="goal-progress" label="Funding progress (%)" max={100} value={snapshot?.percent} />
          </div>
        </details>
        {error && <p className="field-error" role="alert">{error}</p>}
        <div className="modalfoot">
          <button type="button" className="btn" onClick={close}>Cancel</button>
          <button type="submit" className="btn primary">Save goal</button>
        </div>
      </form>
    </DashboardDialog>
  );
}

function NumericField({ name, label, value, min = 0, max, step = 0.01, required = false }: {
  name: string; label: string; value?: number; min?: number; max?: number; step?: number; required?: boolean;
}) {
  return <div className="fieldwrap">
    <label htmlFor={name}>{label}</label>
    <input className="field" id={name} name={name} defaultValue={value} type="number" min={min} max={max}
      step={step} inputMode={step === 1 ? "numeric" : "decimal"} required={required} />
  </div>;
}

export function DeleteGoal({ goal, close, remove }: { goal: Goal; close: () => void; remove: () => void }) {
  return (
    <DashboardDialog title="Delete goal?" close={close}>
      <p className="portfolio-delete-copy">Remove <strong>{goal.name}</strong> from your financial goals?</p>
      <div className="modalfoot">
        <button type="button" className="btn" onClick={close} data-initial-focus>Cancel</button>
        <button type="button" className="btn planning-danger" onClick={remove}>Delete goal</button>
      </div>
    </DashboardDialog>
  );
}
