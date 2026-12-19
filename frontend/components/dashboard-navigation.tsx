"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BriefcaseBusiness, ChartNoAxesCombined, ChevronDown, ChevronLeft, ChevronRight, CreditCard,
  Goal, Landmark, LayoutDashboard, Menu, Settings, ShieldCheck, UserRound, Wallet, X,
} from "lucide-react";
import { demo, useDemoStorage } from "@/lib/demo-storage";

export const dashboardPages = [
  { label: "Overview", title: "Portfolio overview", sub: "Financial position, cash flow, and planning progress.", href: "/dashboard", icon: LayoutDashboard },
  { label: "Financial profile", sub: "Keep your personal and financial baseline up to date.", href: "/dashboard/profile", icon: BriefcaseBusiness },
  { label: "Assets & investments", sub: "Review owned assets and invested wealth.", href: "/dashboard/assets", icon: Landmark },
  { label: "Income & expenses", sub: "Review monthly cash flow and manage transactions.", href: "/dashboard/cashflow", icon: Wallet },
  { label: "Liabilities & loans", sub: "Track outstanding balances and repayments.", href: "/dashboard/liabilities", icon: CreditCard },
  { label: "Emergency fund", sub: "Set your target for a financial safety net.", href: "/dashboard/emergency-fund", icon: ShieldCheck },
  { label: "Financial goals", sub: "Set your targets and track progress.", href: "/dashboard/goals", icon: Goal },
  { label: "Wealth projection", sub: "Compare illustrative scenarios for your long-term financial future.", href: "/dashboard/projections", icon: ChartNoAxesCombined },
  { label: "Settings", sub: "Manage your dashboard preferences and local data.", href: "/dashboard/settings", icon: Settings },
] as const;

export function DashboardNavigation({ name, children }: { name: string; children: ReactNode }) {
  const pathname = usePathname();
  const current = dashboardPages.find(page => page.href === pathname) ?? dashboardPages[0];
  const [storedCollapsed, setCollapsed] = useDemoStorage(demo.collapsed);
  const [temporaryCollapsed, setTemporaryCollapsed] = useState<boolean>();
  const collapsed = temporaryCollapsed ?? storedCollapsed;
  const [drawer, setDrawer] = useState(false);
  const [popover, setPopover] = useState<"profile" | null>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  const sidebar = useRef<HTMLElement>(null);
  const headerActions = useRef<HTMLDivElement>(null);
  const initials = name.trim().split(/\s+/).slice(0, 2).map(part => part[0]).join("").toUpperCase();

  useEffect(() => {
    setDrawer(false);
    setPopover(null);
  }, [pathname]);

  useEffect(() => {
    if (!drawer) return;
    const media = window.matchMedia("(max-width: 900px)");
    const closeOnResize = () => { if (!media.matches) setDrawer(false); };
    media.addEventListener("change", closeOnResize);
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const focusTimer = window.setTimeout(() => {
      if (!sidebar.current?.contains(document.activeElement)) {
        sidebar.current?.querySelector<HTMLElement>('[aria-current="page"]')?.focus();
      }
    }, 220);
    const onDrawerKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setDrawer(false);
        requestAnimationFrame(() => menuButton.current?.focus());
      }
      if (event.key !== "Tab") return;
      const controls = sidebar.current?.querySelectorAll<HTMLElement>(".mobile-nav-close, a[href]");
      if (!controls?.length) return;
      const first = controls[0];
      const last = controls[controls.length - 1];
      const active = document.activeElement;
      if (sidebar.current?.contains(active) && (event.shiftKey ? active !== first : active !== last)) return;
      event.preventDefault();
      (event.shiftKey ? last : first).focus();
    };
    window.addEventListener("keydown", onDrawerKey);
    return () => {
      window.clearTimeout(focusTimer);
      document.body.style.overflow = previous;
      media.removeEventListener("change", closeOnResize);
      window.removeEventListener("keydown", onDrawerKey);
    };
  }, [drawer]);

  useEffect(() => {
    if (!popover) return;
    const dismiss = (event: PointerEvent) => {
      if (event.target instanceof Node && !headerActions.current?.contains(event.target)) setPopover(null);
    };
    document.addEventListener("pointerdown", dismiss);
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [popover]);

  function closeDrawer(restoreFocus: boolean) {
    setDrawer(false);
    if (restoreFocus) requestAnimationFrame(() => menuButton.current?.focus());
  }

  function followNavigation() {
    if (!drawer) return;
    closeDrawer(false);
    requestAnimationFrame(() => document.getElementById("dashboard-content")?.focus());
  }

  return (
    <div className={`shell ${collapsed ? "collapsed" : ""}`}
      onKeyDown={event => {
        if (event.key === "Escape") {
          if (popover) setPopover(null);
        }
      }}>
      <a className="skip-link" href="#dashboard-content">Skip to content</a>
      {drawer && <div className="mobileoverlay show" onClick={() => closeDrawer(true)} aria-hidden="true" />}
      <aside id="dashboard-sidebar" ref={sidebar} className={`sidebar ${drawer ? "open" : ""}`}
        role={drawer ? "dialog" : undefined} aria-modal={drawer || undefined} aria-label={drawer ? "Workspace navigation" : undefined}>
        <button className="iconbtn mobile-nav-close" type="button" aria-label="Close navigation" onClick={() => closeDrawer(true)}><X size={19} /></button>
        <div className="brandrow">
          <Link href="/dashboard" className="brand" aria-label="InvestIQ overview" onClick={followNavigation}>
            <span className="brandmark"><ChartNoAxesCombined size={19} /></span><span className="brandname">InvestIQ</span>
          </Link>
          <button className="collapsebtn" onClick={() => {
            const next = !collapsed;
            setTemporaryCollapsed(setCollapsed(next) ? undefined : next);
          }} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}>
            {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
          </button>
        </div>
        <div className="navlabel">Workspace</div>
        <nav className="sidebar-nav" aria-label="Workspace">
          {dashboardPages.filter(page => page.href !== "/dashboard/profile" && page.href !== "/dashboard/settings").map(({ label, href, icon: Icon }) => (
            <Link key={href} href={href} aria-label={label} title={collapsed ? label : undefined}
              aria-current={pathname === href ? "page" : undefined} onClick={followNavigation}
              className={`navlink ${pathname === href ? "active" : ""}`}>
              <Icon size={17} aria-hidden="true" /><span>{label}</span>
            </Link>
          ))}
        </nav>
        <div className="navfoot"><div className="user">
          <div className="avatar" aria-hidden="true">{initials}</div>
          <div className="usercopy"><strong>{name}</strong><small>Personal account</small></div>
        </div></div>
      </aside>

      <div className="main" inert={drawer || undefined}>
        <header className="topbar">
          <div className="topbar-left">
            <button ref={menuButton} className="iconbtn mobilemenu" onClick={() => setDrawer(true)}
              aria-label="Open navigation" aria-expanded={drawer} aria-controls="dashboard-sidebar"><Menu size={19} /></button>
            <nav className="breadcrumb" aria-label="Breadcrumb">
              <Link href="/dashboard">Workspace</Link><ChevronRight size={12} aria-hidden="true" />
              <span aria-current="page">{current.label}</span>
            </nav>
          </div>
          <div className="topright" ref={headerActions}>
            <div className="dropdown-anchor">
              <button className="profile-trigger" aria-label={`${name} account menu`} aria-expanded={popover === "profile"}
                onClick={() => setPopover(popover === "profile" ? null : "profile")}>
                <span className="avatar" aria-hidden="true"><UserRound size={16} /></span>
                <span className="profile-trigger-copy">{name}</span><ChevronDown size={14} aria-hidden="true" />
              </button>
              {popover === "profile" && <div className="nav-dropdown profile-pop">
                <div className="profile-pop-head"><span className="avatar">{initials}</span><div><strong>{name}</strong><small>Personal account</small></div></div>
                <Link href="/dashboard/profile" onClick={() => setPopover(null)}><UserRound size={14} />Financial profile</Link>
                <Link href="/dashboard/settings" onClick={() => setPopover(null)}><Settings size={14} />Settings</Link>
              </div>}
            </div>
          </div>
        </header>
        <main className="content" id="dashboard-content" tabIndex={-1}>{children}</main>
      </div>
    </div>
  );
}
