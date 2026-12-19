"use client";

import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { AlertCircle, CheckCircle2, Plus } from "lucide-react";
import { demo, saveEntry, useDemoStorage } from "@/lib/demo-storage";
import type { Goal, Item, Loan, Transaction } from "@/lib/mock-data";
import { CashflowPage, TransactionEditor } from "./cashflow";
import { dashboardPages, DashboardNavigation } from "./dashboard-navigation";
import { Overview } from "./dashboard-overview";
import { AssetsPage, LoansPage } from "./portfolio-dashboard";
import { AssetEditor, DeletePortfolioEntry, LoanEditor } from "./portfolio-forms";
import { DeleteGoal, EmergencyPage, GoalDetails, GoalEditor, GoalsPage } from "./planning-dashboard";
import { Profile, SettingsPage } from "./profile-settings";
import WealthProjection from "./wealth-projection";

type Dialog =
  | { type: "asset"; item?: Item }
  | { type: "loan"; item?: Loan }
  | { type: "transaction"; item?: Transaction }
  | { type: "goal"; item?: Goal }
  | { type: "view-goal" | "delete-goal"; item: Goal }
  | { type: "delete-asset"; item: Item }
  | { type: "delete-loan"; item: Loan }
  | { type: "delete-transaction"; item: Transaction };

function AddAction({ label, onClick }: { label: string; onClick: () => void }) {
  return <button type="button" className="btn primary" onClick={onClick}><Plus size={15} aria-hidden="true" />{label}</button>;
}

export default function DashboardApp() {
  const pathname = usePathname();
  const page = dashboardPages.find(candidate => candidate.href === pathname) ?? dashboardPages[0];
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [hydrated, setHydrated] = useState(false);
  const [toast, setToast] = useState<{ message: string; error: boolean } | null>(null);
  const [assets, setAssets, assetIssue] = useDemoStorage(demo.assets);
  const [loans, setLoans, loanIssue] = useDemoStorage(demo.loans);
  const [goals, setGoals, goalIssue] = useDemoStorage(demo.goals);
  const [transactions, setTransactions, transactionIssue] = useDemoStorage(demo.transactions);
  const [emergency, setEmergency, emergencyIssue] = useDemoStorage(demo.emergencyPlan);
  const [profile, setProfile, profileIssue] = useDemoStorage(demo.profile);
  const [preferences, setPreferences, preferenceIssue] = useDemoStorage(demo.preferences);
  const storageIssue = assetIssue || loanIssue || goalIssue || transactionIssue || emergencyIssue || profileIssue || preferenceIssue;
  const recentFirst = [...transactions].sort((a, b) => b.date.localeCompare(a.date) || b.id - a.id);

  useEffect(() => setHydrated(true), []);
  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(null), 4000);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const close = () => setDialog(null);
  const notify = (message: string, error = false) => setToast({ message, error });

  function save<T extends { id: number; name: string }>(
    label: string, entries: T[], persist: (next: T[]) => boolean, item: Omit<T, "id">, id?: number,
  ) {
    const error = saveEntry(entries, id, item, persist);
    if (error) return error;
    close();
    notify(id === undefined ? `${label} added` : `${label} updated`);
  }

  function remove<T extends { id: number }>(label: string, entries: T[], persist: (next: T[]) => boolean, id: number) {
    if (!persist(entries.filter(entry => entry.id !== id))) {
      close();
      notify("Unable to delete in this browser.", true);
      return;
    }
    close();
    notify(`${label} deleted`);
  }

  return (
    <>
      <DashboardNavigation name={profile.name}>
        <div className="pagehead workspace-pagehead">
          <div className="page-identity">
            <span className="page-icon"><page.icon size={21} aria-hidden="true" /></span>
            <div><h1 className="title">{"title" in page ? page.title : page.label}</h1><p className="subtitle">{page.sub}</p></div>
          </div>
          {hydrated && page.href === "/dashboard/assets" && <AddAction label="Add asset" onClick={() => setDialog({ type: "asset" })} />}
          {hydrated && page.href === "/dashboard/liabilities" && <AddAction label="Add loan" onClick={() => setDialog({ type: "loan" })} />}
          {hydrated && page.href === "/dashboard/goals" && <AddAction label="Add a goal" onClick={() => setDialog({ type: "goal" })} />}
          {hydrated && page.href === "/dashboard/cashflow" && <AddAction label="Add entry" onClick={() => setDialog({ type: "transaction" })} />}
        </div>
        {!hydrated ? <div className="workspace-loading" role="status" aria-busy="true">
          <span>Loading saved workspace…</span>
          <div className="grid metrics" aria-hidden="true">{[0, 1, 2].map(item => <div key={item} className="card loading-card" />)}</div>
        </div> : <>
        {storageIssue && <div className="workspace-warning" role="alert"><AlertCircle size={18} aria-hidden="true" />
          <span>Some browser data could not be loaded. Review the displayed records before saving changes.</span>
        </div>}
        {page.href === "/dashboard" && <Overview assets={assets} loans={loans} goals={goals} transactions={recentFirst}
          coverage={emergency.coverage} showActivity={preferences.showActivity} />}
        {page.href === "/dashboard/profile" && <Profile profile={profile} save={next => {
          if (!setProfile(next)) return false;
          notify("Financial profile saved");
          return true;
        }} />}
        {page.href === "/dashboard/assets" && <AssetsPage assets={assets} add={() => setDialog({ type: "asset" })}
          edit={item => setDialog({ type: "asset", item })} remove={item => setDialog({ type: "delete-asset", item })} />}
        {page.href === "/dashboard/cashflow" && <CashflowPage records={recentFirst} add={() => setDialog({ type: "transaction" })}
          edit={item => setDialog({ type: "transaction", item })} remove={item => setDialog({ type: "delete-transaction", item })} />}
        {page.href === "/dashboard/liabilities" && <LoansPage loans={loans} add={() => setDialog({ type: "loan" })}
          edit={item => setDialog({ type: "loan", item })} remove={item => setDialog({ type: "delete-loan", item })} />}
        {page.href === "/dashboard/emergency-fund" && <EmergencyPage coverage={emergency.coverage} savings={emergency.savings}
          save={(coverage, savings) => {
            const succeeded = setEmergency({ coverage, savings });
            notify(succeeded ? "Emergency fund settings saved" : "Unable to save emergency fund settings.", !succeeded);
          }} />}
        {page.href === "/dashboard/goals" && <GoalsPage goals={goals} add={() => setDialog({ type: "goal" })}
          edit={item => setDialog({ type: "goal", item })} remove={item => setDialog({ type: "delete-goal", item })}
          view={item => setDialog({ type: "view-goal", item })} />}
        {page.href === "/dashboard/projections" && <WealthProjection />}
        {page.href === "/dashboard/settings" && <SettingsPage name={profile.name} showActivity={preferences.showActivity} notify={notify}
          save={showActivity => {
            const succeeded = setPreferences({ showActivity });
            notify(succeeded ? "Preferences saved" : "Unable to save preferences.", !succeeded);
            return succeeded;
          }} />}
        </>}
      </DashboardNavigation>
      {dialog?.type === "asset" && <AssetEditor item={dialog.item ?? null} close={close}
        save={item => save("Asset", assets, setAssets, item, dialog.item?.id)} />}
      {dialog?.type === "loan" && <LoanEditor item={dialog.item ?? null} close={close}
        save={item => save("Loan", loans, setLoans, item, dialog.item?.id)} />}
      {dialog?.type === "goal" && <GoalEditor goal={dialog.item ?? null} close={close}
        save={item => save("Goal", goals, setGoals, item, dialog.item?.id)} />}
      {dialog?.type === "transaction" && <TransactionEditor item={dialog.item ?? null} close={close}
        save={item => save("Transaction", transactions, setTransactions, item, dialog.item?.id)} />}
      {dialog?.type === "view-goal" && <GoalDetails goal={dialog.item} close={close} />}
      {dialog?.type === "delete-goal" && <DeleteGoal goal={dialog.item} close={close}
        remove={() => remove("Goal", goals, setGoals, dialog.item.id)} />}
      {dialog?.type === "delete-asset" && <DeletePortfolioEntry kind="asset" name={dialog.item.name} close={close}
        confirm={() => remove("Asset", assets, setAssets, dialog.item.id)} />}
      {dialog?.type === "delete-loan" && <DeletePortfolioEntry kind="loan" name={dialog.item.name} close={close}
        confirm={() => remove("Loan", loans, setLoans, dialog.item.id)} />}
      {dialog?.type === "delete-transaction" && <DeletePortfolioEntry kind="transaction" name={dialog.item.name} close={close}
        confirm={() => remove("Transaction", transactions, setTransactions, dialog.item.id)} />}
      <div role="status" aria-atomic="true" className={toast ? `toast workspace-toast ${toast.error ? "is-error" : ""}` : undefined}>
        {toast && <>{toast.error ? <AlertCircle size={17} aria-hidden="true" /> : <CheckCircle2 size={17} aria-hidden="true" />}{toast.message}</>}
      </div>
    </>
  );
}
