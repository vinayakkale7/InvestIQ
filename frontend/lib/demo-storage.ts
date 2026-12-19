"use client";

import { useEffect, useState } from "react";
import { z } from "zod";
import {
  emergencyFundExample, employmentTypes, initialAssets, initialGoals, initialLoans, initialTransactions, profileExample,
} from "./mock-data";

const label = z.string().trim().min(1).max(100);
const amount = z.number().min(0).max(Number.MAX_SAFE_INTEGER / 100);
const id = z.number().int().positive();
const optionalDate = z.union([z.iso.date(), z.literal("")]).optional();

export const profileSchema = z.object({
  name: label.max(80),
  age: z.number().int().min(18).max(100),
  employment: z.enum(employmentTypes),
  dependents: z.number().int().min(0).max(99),
  salary: amount,
  additional: amount,
  bonus: amount,
});

const assetSchema = z.object({
  id, name: label, category: label, value: amount,
  purchase: amount.optional(), date: optionalDate, note: z.string().max(500).optional(),
});
const loanSchema = z.object({
  id, name: label, type: label, original: amount.min(0.01), outstanding: amount,
  rate: amount, emi: amount, tenure: z.number().int().nonnegative(),
}).refine(value => value.outstanding <= value.original);
const goalSchema = z.object({
  id, name: label, category: label, target: amount.min(0.01), saved: amount,
  year: z.number().int().min(1900).max(9999), status: label,
  inflation: amount.optional(), priority: z.enum(["High", "Medium", "Low"]).optional(),
  description: z.string().max(500).optional(),
  snapshot: z.object({ remaining: amount, percent: z.number().min(0).max(100) }).nullish(),
});
const transactionSchema = z.object({
  id, name: label, kind: z.enum(["Income", "Expense"]), category: label,
  amount: amount.min(0.01), date: z.iso.date(),
});
const preferencesSchema = z.object({ showActivity: z.boolean() });

type Config<T> = { key: string; initial: T; schema: z.ZodType<T>; migrate?: () => T };
function config<T>(key: string, initial: T, schema: z.ZodType<T>): Config<T> {
  return { key: `investiq-${key}`, initial, schema };
}

function records<T extends { id: number; name: string }>(schema: z.ZodType<T>) {
  return z.array(z.unknown()).transform(values => {
    const valid: T[] = [];
    for (const raw of values) {
      const item = schema.safeParse(raw);
      if (item.success && !valid.some(other => other.id === item.data.id || matches(other, item.data))) {
        valid.push(item.data);
      }
    }
    return valid;
  });
}

const legacyCoverage = config<number>("coverage", 6, z.union([z.literal(3), z.literal(6), z.literal(9), z.literal(12)]));
const legacySavings = config("emergency-savings", emergencyFundExample.savings, amount);
const emergencySchema = z.object({ coverage: legacyCoverage.schema, savings: amount });

function readLegacy<T>(setting: Config<T>) {
  const raw = localStorage.getItem(setting.key);
  if (raw === null) return setting.initial;
  return setting.schema.parse(JSON.parse(raw));
}

export const demo = {
  assets: config("assets", initialAssets, records(assetSchema)),
  loans: config("loans", initialLoans, records(loanSchema)),
  goals: config("goals", initialGoals, records(goalSchema)),
  transactions: config("cashflow", initialTransactions, records(transactionSchema)),
  coverage: legacyCoverage,
  emergencySavings: legacySavings,
  emergencyPlan: {
    ...config("emergency-plan", { coverage: 6, savings: emergencyFundExample.savings }, emergencySchema),
    migrate: () => ({ coverage: readLegacy(legacyCoverage), savings: readLegacy(legacySavings) }),
  },
  profile: config("profile", profileExample, profileSchema),
  preferences: config("preferences", { showActivity: true }, preferencesSchema),
  collapsed: config("sidebar-collapsed", false, z.boolean()),
};

const changed = "investiq:storage";

export function useDemoStorage<T>({ key, initial, schema, migrate }: Config<T>) {
  const [value, setValue] = useState(initial);
  const [issue, setIssue] = useState(false);
  useEffect(() => {
    function load() {
      try {
        const raw = localStorage.getItem(key);
        if (raw === null) {
          setValue(migrate?.() ?? initial);
          setIssue(false);
          return;
        }
        const stored: unknown = JSON.parse(raw);
        const result = schema.safeParse(stored);
        setValue(result.success ? result.data : initial);
        setIssue(!result.success || (Array.isArray(stored) && Array.isArray(result.data) && result.data.length !== stored.length));
      } catch {
        setValue(initial);
        setIssue(true);
      }
    }
    function onStorage(event: StorageEvent) {
      if (event.key === null || event.key === key) load();
    }
    load();
    window.addEventListener("storage", onStorage);
    window.addEventListener(changed, load);
    return () => {
      window.removeEventListener("storage", onStorage);
      window.removeEventListener(changed, load);
    };
  }, [key, initial, schema, migrate]);

  function save(next: T) {
    const result = schema.safeParse(next);
    if (!result.success || (Array.isArray(next) && Array.isArray(result.data) && next.length !== result.data.length)) {
      return false;
    }
    try {
      localStorage.setItem(key, JSON.stringify(result.data));
      setValue(result.data);
      setIssue(false);
      return true;
    } catch {
      return false;
    }
  }
  return [value, save, issue] as const;
}

export function resetDemoStorage() {
  try {
    for (const item of Object.values(demo)) localStorage.removeItem(item.key);
    window.dispatchEvent(new Event(changed));
    return true;
  } catch {
    return false;
  }
}

function signature(item: { name: string }) {
  const fields = Object.entries(item).filter(([key, value]) =>
    key !== "id" && value !== undefined && value !== null && value !== "",
  );
  return JSON.stringify(fields.sort(([a], [b]) => a.localeCompare(b)).map(([key, value]) => [
    key, typeof value === "string" ? value.trim().replace(/\s+/g, " ").toLowerCase() : value,
  ]));
}

function matches(a: { name: string }, b: { name: string }) {
  return signature(a) === signature(b);
}

export function saveEntry<T extends { id: number; name: string }>(
  entries: T[], idToEdit: number | undefined, item: Omit<T, "id">, persist: (entries: T[]) => boolean,
) {
  if (entries.some(entry => entry.id !== idToEdit && matches(entry, item))) {
    return "An identical entry already exists.";
  }
  if (idToEdit !== undefined && !entries.some(entry => entry.id === idToEdit)) {
    return "This entry was removed. Close the form and add it again if needed.";
  }
  const id = idToEdit ?? entries.reduce((next, entry) => Math.max(next, entry.id + 1), Date.now());
  const updated = { ...item, id } as T;
  const next = idToEdit === undefined ? [updated, ...entries] :
    entries.map(entry => entry.id === idToEdit ? updated : entry);
  return persist(next) ? undefined : "Unable to save. Check the values or browser storage.";
}
