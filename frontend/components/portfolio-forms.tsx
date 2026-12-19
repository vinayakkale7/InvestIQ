"use client";

import { useState, type FormEvent, type InputHTMLAttributes, type ReactNode } from "react";
import { DashboardDialog } from "./dashboard-dialog";
import type { Item, Loan } from "@/lib/mock-data";
import { assetCategory, financialCategories, isFinancialAsset, loanTypes, physicalCategories } from "./portfolio-dashboard";

function FormField({ label, name, children }: { label: string; name: string; children: ReactNode }) {
  return (
    <div className="fieldwrap">
      <label htmlFor={name}>{label}</label>
      {children}
    </div>
  );
}

function Input({ label, name, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string; name: string }) {
  return <FormField label={label} name={name}><input className="field" id={name} name={name} {...props} /></FormField>;
}

function AmountField({ label, name, value, required, min = 0 }: {
  label: string; name: string; value?: number; required?: boolean; min?: number;
}) {
  return <Input label={label} name={name} type="number" min={min} step="0.01"
    inputMode="decimal" defaultValue={value} required={required} />;
}

function Editor({ title, close, submit, error, children }: {
  title: string;
  close: () => void;
  submit: (data: FormData) => void;
  error: string;
  children: ReactNode;
}) {
  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    submit(new FormData(event.currentTarget));
  }

  return (
    <DashboardDialog title={title} close={close}>
      <form onSubmit={onSubmit}>
        {children}
        {error && <p className="field-error" role="alert">{error}</p>}
        <div className="modalfoot">
          <button type="button" className="btn" onClick={close}>Cancel</button>
          <button type="submit" className="btn primary">Save changes</button>
        </div>
      </form>
    </DashboardDialog>
  );
}

const read = (data: FormData, name: string) => String(data.get(name) ?? "").trim();

export function AssetEditor({ item, close, save }: {
  item: Item | null; close: () => void; save: (item: Omit<Item, "id">) => string | undefined;
}) {
  const [error, setError] = useState("");
  const selected = item ? assetCategory(item.category) : "";
  const legacy = selected && ![...financialCategories, ...physicalCategories].some(category => category === selected);

  function submit(data: FormData) {
    const name = read(data, "asset-name");
    if (!name) { setError("Enter an asset name."); return; }
    const purchase = read(data, "asset-purchase");
    setError(save({
      name,
      category: read(data, "asset-category"),
      value: Number(read(data, "asset-value")),
      purchase: purchase ? Number(purchase) : undefined,
      date: read(data, "asset-date") || undefined,
      note: read(data, "asset-note") || undefined,
    }) ?? "");
  }

  return (
    <Editor title={item ? "Edit asset" : "Add asset"} close={close} submit={submit} error={error}>
      <fieldset>
        <legend>Asset details</legend>
        <div className="formgrid">
          <Input label="Asset name" name="asset-name" required maxLength={100} defaultValue={item?.name}
            placeholder="e.g. Nifty 50 Index Fund" data-initial-focus />
          <FormField label="Category" name="asset-category">
            <select className="field" id="asset-category" name="asset-category" defaultValue={selected} required>
              <option value="" disabled>Select a category</option>
              <optgroup label="Financial assets">
                {financialCategories.map(category => <option key={category}>{category}</option>)}
                {legacy && isFinancialAsset(selected) && <option>{selected}</option>}
              </optgroup>
              <optgroup label="Physical assets">
                {physicalCategories.map(category => <option key={category}>{category}</option>)}
                {legacy && !isFinancialAsset(selected) && <option>{selected}</option>}
              </optgroup>
            </select>
          </FormField>
          <div className="portfolio-full-field">
            <FormField label="Description (optional)" name="asset-note">
              <textarea className="field" id="asset-note" name="asset-note" rows={2} maxLength={500}
                defaultValue={item?.note} placeholder="Add a note to identify this asset" />
            </FormField>
          </div>
        </div>
      </fieldset>
      <fieldset>
        <legend>Valuation and purchase</legend>
        <div className="formgrid">
          <AmountField label="Current market value (₹)" name="asset-value" value={item?.value} required />
          <AmountField label="Purchase value (₹, optional)" name="asset-purchase" value={item?.purchase} />
          <Input label="Purchase date (optional)" name="asset-date" type="date" defaultValue={item?.date} />
        </div>
      </fieldset>
    </Editor>
  );
}

export function LoanEditor({ item, close, save }: {
  item: Loan | null; close: () => void; save: (item: Omit<Loan, "id">) => string | undefined;
}) {
  const [error, setError] = useState("");

  function submit(data: FormData) {
    const name = read(data, "loan-name");
    const original = Number(read(data, "loan-original"));
    const outstanding = Number(read(data, "loan-outstanding"));
    if (!name) { setError("Enter a loan name."); return; }
    if (outstanding > original) {
      setError("Outstanding principal must be at or below the original principal.");
      return;
    }
    setError(save({
      name, original, outstanding,
      type: read(data, "loan-type"),
      rate: Number(read(data, "loan-rate")),
      emi: Number(read(data, "loan-emi")),
      tenure: Number(read(data, "loan-tenure")),
    }) ?? "");
  }

  return (
    <Editor title={item ? "Edit loan" : "Add loan"} close={close} submit={submit} error={error}>
      <fieldset>
        <legend>Loan details</legend>
        <div className="formgrid">
          <Input label="Loan name" name="loan-name" required maxLength={100} defaultValue={item?.name}
            placeholder="e.g. Home renovation loan" data-initial-focus />
          <FormField label="Loan type" name="loan-type">
            <select className="field" id="loan-type" name="loan-type" defaultValue={item?.type ?? ""} required>
              <option value="" disabled>Select a loan type</option>
              {loanTypes.map(type => <option key={type}>{type}</option>)}
              {item && !loanTypes.some(type => type === item.type) && <option>{item.type}</option>}
            </select>
          </FormField>
          <AmountField label="Original principal (₹)" name="loan-original" value={item?.original} required min={0.01} />
          <AmountField label="Outstanding principal (₹)" name="loan-outstanding" value={item?.outstanding} required />
        </div>
      </fieldset>
      <fieldset>
        <legend>Repayment terms</legend>
        <div className="formgrid">
          <Input label="Annual interest rate (%)" name="loan-rate" type="number" min={0} step="0.01"
            inputMode="decimal" defaultValue={item?.rate} required />
          <AmountField label="Monthly EMI (₹)" name="loan-emi" value={item?.emi} required />
          <Input label="Remaining tenure (months)" name="loan-tenure" type="number" min={0} step={1}
            inputMode="numeric" defaultValue={item?.tenure} required />
        </div>
      </fieldset>
    </Editor>
  );
}

export function DeletePortfolioEntry({ kind, name, close, confirm }: {
  kind: "asset" | "loan" | "transaction"; name: string; close: () => void; confirm: () => void;
}) {
  const collection = { asset: "asset register", loan: "loans", transaction: "transaction history" }[kind];
  return (
    <DashboardDialog title={`Delete ${kind}?`} close={close}>
      <p className="portfolio-delete-copy">Remove <strong>{name}</strong> from your {collection}?</p>
      <div className="modalfoot">
        <button type="button" className="btn" data-initial-focus onClick={close}>Cancel</button>
        <button type="button" className="btn portfolio-danger" onClick={confirm}>Delete {kind}</button>
      </div>
    </DashboardDialog>
  );
}
