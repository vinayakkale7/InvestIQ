import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <section className={`card ${className}`}>{children}</section>;
}

export function PanelHeader({ title, hint, icon: Icon, action }: {
  title: string; hint?: string; icon?: LucideIcon; action?: ReactNode;
}) {
  return (
    <div className="panel-header">
      {Icon && <span className="panel-icon"><Icon size={17} aria-hidden="true" /></span>}
      <div className="panel-heading">
        <h2 className="cardtitle">{title}</h2>
        {hint && <p className="cardhint">{hint}</p>}
      </div>
      {action && <div className="panel-action">{action}</div>}
    </div>
  );
}

export function EmptyState({ title, detail, icon: Icon, children }: {
  title: string; detail?: string; icon: LucideIcon; children?: ReactNode;
}) {
  return (
    <div className="empty financial-empty">
      <span className="panel-icon"><Icon size={19} aria-hidden="true" /></span>
      <strong>{title}</strong>
      {detail && <p>{detail}</p>}
      {children}
    </div>
  );
}

export function Metric({ label, value, note, icon: Icon, emphasis = false, negative = false }: {
  label: string; value: string; note?: string; icon: LucideIcon; emphasis?: boolean; negative?: boolean;
}) {
  return (
    <Card className={`metriccard${emphasis ? " metric-highlight" : ""}`}>
      <div className="metriclabel"><span className="metric-icon"><Icon size={15} aria-hidden="true" /></span>{label}</div>
      <div className={negative ? "metricval negative-value" : "metricval"}>{value}</div>
      {note && <p className="metricnote">{note}</p>}
    </Card>
  );
}

export function ChartFrame({ title, hint, children, action }: {
  title: string; hint?: string; children: ReactNode; action?: ReactNode;
}) {
  return (
    <Card>
      <PanelHeader title={title} hint={hint} action={action} />
      {children}
    </Card>
  );
}
