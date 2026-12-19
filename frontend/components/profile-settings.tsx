"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { ArrowRight, HardDrive, SlidersHorizontal, UserRound } from "lucide-react";
import { employmentTypes, profileExample } from "@/lib/mock-data";
import { profileSchema, resetDemoStorage } from "@/lib/demo-storage";
import { inr } from "@/lib/utils";
import { DashboardDialog } from "./dashboard-dialog";
import { Card, PanelHeader } from "./dashboard-ui";

const incomeFields = [
  ["salary", "Monthly salary (₹)"],
  ["additional", "Additional monthly income (₹)"],
  ["bonus", "Annual bonus (₹, optional)"],
] as const;

export function Profile({ profile, save }: {
  profile: typeof profileExample;
  save: (profile: typeof profileExample) => boolean;
}) {
  const [error, setError] = useState("");
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const name = String(data.get("name") ?? "").trim();
    if (!name) { setError("Enter a full name."); return; }
    const result = profileSchema.safeParse({
      name, employment: data.get("employment"),
      age: Number(data.get("age")), dependents: Number(data.get("dependents")),
      salary: Number(data.get("salary")), additional: Number(data.get("additional")), bonus: Number(data.get("bonus")),
    });
    if (!result.success) { setError("Check the profile values and try again."); return; }
    setError(save(result.data) ? "" : "Unable to save this profile in the browser.");
  }

  return (
    <>
      <div className="grid twocol profile-layout">
        <Card className="workspace-editor">
          <PanelHeader title="Financial details" hint="Update your household and income details." icon={UserRound} />
          <form key={JSON.stringify(profile)} onSubmit={submit} onReset={() => setError("")}>
            <fieldset className="profile-section">
              <legend>Personal information</legend>
              <div className="formgrid">
                <div className="fieldwrap"><label htmlFor="profile-name">Full name</label>
                  <input className="field" id="profile-name" name="name" maxLength={80} autoComplete="name" defaultValue={profile.name} required /></div>
                <div className="fieldwrap"><label htmlFor="profile-age">Age</label>
                  <input className="field" id="profile-age" name="age" type="number" min="18" max="100" step="1" defaultValue={profile.age} required /></div>
                <div className="fieldwrap"><label htmlFor="profile-employment">Employment type</label>
                  <select className="field" id="profile-employment" name="employment" defaultValue={profile.employment} required>
                    {employmentTypes.map(option => <option key={option}>{option}</option>)}
                  </select></div>
                <div className="fieldwrap"><label htmlFor="profile-dependents">Financial dependents</label>
                  <input className="field" id="profile-dependents" name="dependents" type="number" min="0" max="99" step="1" defaultValue={profile.dependents} required /></div>
              </div>
            </fieldset>
            <fieldset className="profile-section">
              <legend>Income information</legend>
              <div className="formgrid">
                {incomeFields.map(([key, label]) => (
                  <div className="fieldwrap" key={key}><label htmlFor={`profile-${key}`}>{label}</label>
                    <input className="field" id={`profile-${key}`} name={key} type="number" min="0" step="0.01"
                      inputMode="decimal" defaultValue={profile[key]} required={key !== "bonus"} /></div>
                ))}
              </div>
            </fieldset>
            {error && <p className="field-error" role="alert">{error}</p>}
            <div className="form-actions">
              <button type="reset" className="btn">Cancel</button><button type="submit" className="btn primary">Save profile</button>
            </div>
          </form>
        </Card>
        <Card className="workspace-summary">
          <PanelHeader title="Saved profile" hint="Last saved in this browser" icon={HardDrive} />
          <dl className="profile-snapshot">
            <div><dt>Name</dt><dd>{profile.name}</dd></div>
            <div><dt>Age &amp; employment</dt><dd>{profile.age} · {profile.employment}</dd></div>
            <div><dt>Financial dependents</dt><dd>{profile.dependents}</dd></div>
            {incomeFields.map(([key, label]) => <div key={key}><dt>{label.split(" (")[0]}</dt><dd>{inr(profile[key])}</dd></div>)}
          </dl>
        </Card>
      </div>
    </>
  );
}

export function SettingsPage({ name, showActivity, save, notify }: {
  name: string; showActivity: boolean; save: (showActivity: boolean) => boolean; notify: (message: string, error?: boolean) => void;
}) {
  const [confirmReset, setConfirmReset] = useState(false);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    save(data.has("activity"));
  }

  return (
    <div className="grid twocol settings-layout">
      <Card className="workspace-editor">
        <PanelHeader title="Dashboard preferences" icon={SlidersHorizontal} />
        <div className="activity"><div><strong>Currency</strong><small>Indian Rupee (INR)</small></div></div>
        <div className="activity"><div><strong>Number format</strong><small>Indian digit grouping · ₹1,00,000</small></div></div>
        <form key={String(showActivity)} onSubmit={submit}>
          <label className="activity settings-toggle">
            <span><strong>Recent activity</strong><small>Show transactions on the overview.</small></span>
            <input type="checkbox" name="activity" defaultChecked={showActivity} />
          </label>
          <div className="form-actions">
            <button type="reset" className="btn">Cancel</button><button type="submit" className="btn primary">Save preferences</button>
          </div>
        </form>
      </Card>
      <div className="settings-secondary">
        <Card>
          <PanelHeader title="Profile" hint={name} icon={UserRound}
            action={<Link className="report-link" href="/dashboard/profile">Edit profile <ArrowRight size={14} aria-hidden="true" /></Link>} />
        </Card>
        <Card>
          <PanelHeader title="Your data" hint="Your edits and preferences are stored in this browser." icon={HardDrive} />
          <button type="button" className="btn" onClick={() => setConfirmReset(true)}>Reset local demo data</button>
        </Card>
      </div>
      {confirmReset && (
        <DashboardDialog title="Reset local demo data?" close={() => setConfirmReset(false)}>
          <p className="portfolio-delete-copy">This removes your InvestIQ edits and restores the original sample data and preferences.</p>
          <div className="modalfoot">
            <button type="button" className="btn" data-initial-focus onClick={() => setConfirmReset(false)}>Cancel</button>
            <button type="button" className="btn portfolio-danger" onClick={() => {
              const success = resetDemoStorage();
              setConfirmReset(false);
              notify(success ? "Sample data restored" : "Unable to reset browser data.", !success);
            }}>Reset demo data</button>
          </div>
        </DashboardDialog>
      )}
    </div>
  );
}
