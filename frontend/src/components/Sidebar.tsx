import { NavLink } from "react-router-dom";
import {
  LayoutDashboard, Users, ShieldCheck, Bell, FileWarning, ScrollText,
  BarChart3, Settings as SettingsIcon, Cpu, SlidersHorizontal, KeyRound, CalendarClock,
  Laptop,
} from "lucide-react";
import { cn } from "@/lib/cn";

const active = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/alerts", label: "Alerts", icon: Bell },
  { to: "/incidents", label: "Incidents", icon: FileWarning },
  { to: "/devices", label: "Devices", icon: Laptop },
  { to: "/policies", label: "Policies", icon: SlidersHorizontal },
  { to: "/authorizations", label: "Authorizations", icon: KeyRound },
  { to: "/access-windows", label: "Access Windows", icon: CalendarClock },
  { to: "/models", label: "Model Performance", icon: Cpu },
  { to: "/reports", label: "Reports", icon: BarChart3 },
  { to: "/audit", label: "Audit Logs", icon: ScrollText },
  { to: "/users", label: "Users", icon: Users },
  { to: "/roles", label: "Roles", icon: ShieldCheck },
  { to: "/settings", label: "Settings", icon: SettingsIcon },
];

export function Sidebar() {
  return (
    <aside className="hidden w-64 shrink-0 border-r border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900 md:block">
      <div className="mb-6 flex items-center gap-2 px-2">
        <ShieldCheck className="h-7 w-7 text-brand-600" />
        <div>
          <p className="text-sm font-semibold leading-tight">DLP System</p>
          <p className="text-xs text-slate-500">Accounting DLP</p>
        </div>
      </div>

      <nav className="space-y-1">
        {active.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end}
            className={({ isActive }) => cn(
              "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
              isActive
                ? "bg-brand-50 text-brand-700 dark:bg-brand-700/20 dark:text-brand-200"
                : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800",
            )}>
            <Icon className="h-4 w-4" />{label}
          </NavLink>
        ))}
      </nav>
    </aside>
  );
}
