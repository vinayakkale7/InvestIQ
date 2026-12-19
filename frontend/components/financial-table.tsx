"use client";

import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { ArrowDown, ArrowDownUp, ArrowUp, ChevronLeft, ChevronRight, Pencil, Search, Trash2 } from "lucide-react";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "./ui/table";

export type FinancialColumn<T> = {
  key: string;
  label: string;
  cell: (row: T) => ReactNode;
  sortBy?: (row: T) => string | number | undefined;
  numeric?: boolean;
  rowHeading?: boolean;
};

type Sort = { key: string; direction: "ascending" | "descending" };
const pageSize = 8;
const collator = new Intl.Collator("en-IN", { sensitivity: "base", numeric: true });

export function matchesSearch(query: string, ...fields: (string | undefined)[]) {
  const term = query.trim().toLocaleLowerCase();
  return !term || fields.some(field => field?.toLocaleLowerCase().includes(term));
}

export function RegisterSearch({ label, value, onChange }: {
  label: string; value: string; onChange: (value: string) => void;
}) {
  return <label className="portfolio-search">
    <Search size={15} aria-hidden="true" />
    <input className="field" type="search" aria-label={label} placeholder={label} value={value}
      onChange={event => onChange(event.target.value)} />
  </label>;
}

export function RegisterActions({ name, edit, remove }: { name: string; edit: () => void; remove: () => void }) {
  return <div className="portfolio-actions">
    <button className="iconbtn" type="button" aria-label={`Edit ${name}`} title="Edit" onClick={edit}><Pencil size={15} /></button>
    <button className="iconbtn portfolio-remove" type="button" aria-label={`Delete ${name}`} title="Delete" onClick={remove}><Trash2 size={15} /></button>
  </div>;
}

export function FinancialTable<T extends { id: number }>({ label, rows, columns, initialSort, filterKey }: {
  label: string; rows: T[]; columns: FinancialColumn<T>[]; initialSort?: Sort; filterKey: string;
}) {
  const [sort, setSort] = useState(initialSort);
  const [page, setPage] = useState(0);
  const [overflow, setOverflow] = useState(false);
  const container = useRef<HTMLDivElement>(null);
  const hint = useId();
  useEffect(() => setPage(0), [filterKey]);
  useEffect(() => {
    const region = container.current;
    const table = region?.querySelector("table");
    if (!region || !table) return;
    const update = () => setOverflow(region.scrollWidth > region.clientWidth + 1);
    const observer = new ResizeObserver(update);
    observer.observe(region);
    observer.observe(table);
    update();
    return () => observer.disconnect();
  }, []);
  const sortBy = columns.find(column => column.key === sort?.key)?.sortBy;
  const sorted = sortBy && sort ? [...rows].sort((a, b) => {
    const left = sortBy(a);
    const right = sortBy(b);
    if (left === undefined) return right === undefined ? 0 : 1;
    if (right === undefined) return -1;
    const order = typeof left === "number" && typeof right === "number" ? left - right : collator.compare(String(left), String(right));
    return sort.direction === "ascending" ? order : -order;
  }) : rows;
  const pageCount = Math.max(1, Math.ceil(sorted.length / pageSize));
  const activePage = Math.min(page, pageCount - 1);
  const start = activePage * pageSize;
  const visible = sorted.slice(start, start + pageSize);

  function sortColumn(column: FinancialColumn<T>) {
    setSort({
      key: column.key,
      direction: sort?.key === column.key && sort.direction === "ascending" ? "descending" : "ascending",
    });
    setPage(0);
  }

  return (
    <>
      {overflow && <p className="table-scroll-hint" id={hint}><ArrowDownUp size={13} aria-hidden="true" />Scroll across to see all columns</p>}
      <div ref={container} className="tablewrap financial-table-wrap" data-slot="table-container" tabIndex={0} role="region"
        aria-label={label} aria-describedby={overflow ? hint : undefined}>
        <Table className="table financial-table" aria-label={label}>
          <TableHeader>
            <TableRow>{columns.map(column => {
              const direction = sort?.key === column.key ? sort.direction : undefined;
              const Icon = direction === "ascending" ? ArrowUp : direction === "descending" ? ArrowDown : ArrowDownUp;
              return <TableHead key={column.key} scope="col" aria-sort={direction}
                className={column.numeric ? "financial-number" : undefined}>
                {column.sortBy ? <button type="button" className="financial-sort" onClick={() => sortColumn(column)}>
                  {column.label}<Icon size={13} aria-hidden="true" />
                </button> : column.label}
              </TableHead>;
            })}</TableRow>
          </TableHeader>
          <TableBody>
            {visible.map(row => <TableRow key={row.id}>{columns.map(column => column.rowHeading
              ? <TableHead key={column.key} scope="row">{column.cell(row)}</TableHead>
              : <TableCell key={column.key} className={column.numeric ? "financial-number" : undefined}>{column.cell(row)}</TableCell>
            )}</TableRow>)}
          </TableBody>
        </Table>
      </div>
      {pageCount > 1 && <div className="financial-pagination">
        <span aria-live="polite">Showing {start + 1}–{start + visible.length} of {sorted.length}</span>
        <div className="financial-page-controls" role="group" aria-label={`${label} pagination`}>
          <button className="btn" type="button" disabled={activePage === 0} aria-label="Previous page"
            onClick={() => setPage(activePage - 1)}><ChevronLeft size={15} aria-hidden="true" /></button>
          <span>{activePage + 1} / {pageCount}</span>
          <button className="btn" type="button" disabled={activePage >= pageCount - 1} aria-label="Next page"
            onClick={() => setPage(activePage + 1)}><ChevronRight size={15} aria-hidden="true" /></button>
        </div>
      </div>}
    </>
  );
}
