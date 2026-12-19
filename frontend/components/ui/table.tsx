import type { ComponentProps } from "react";

// Adapted from the shadcn/ui Table registry for native financial report tables.
export function Table({ className, ...props }: ComponentProps<"table">) {
  return <table data-slot="table" className={`w-full caption-bottom text-sm ${className ?? ""}`} {...props} />;
}

export function TableHeader(props: ComponentProps<"thead">) {
  return <thead data-slot="table-header" {...props} />;
}

export function TableBody(props: ComponentProps<"tbody">) {
  return <tbody data-slot="table-body" {...props} />;
}

export function TableRow(props: ComponentProps<"tr">) {
  return <tr data-slot="table-row" {...props} />;
}

export function TableHead(props: ComponentProps<"th">) {
  return <th data-slot="table-head" {...props} />;
}

export function TableCell(props: ComponentProps<"td">) {
  return <td data-slot="table-cell" {...props} />;
}
