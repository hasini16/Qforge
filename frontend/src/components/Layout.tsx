import { Activity, AlertTriangle, Layers, LogOut, Plus } from "lucide-react";
import { NavLink } from "react-router-dom";
import type { ReactNode } from "react";

interface LayoutProps {
  children: ReactNode;
  email: string;
  onLogout: () => void;
  onOpenSubmit: () => void;
}

const navClass = ({ isActive }: { isActive: boolean }) =>
  `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
    isActive
      ? "bg-indigo-600/20 text-indigo-300 border border-indigo-500/30"
      : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-100 border border-transparent"
  }`;

export function Layout({ children, email, onLogout, onOpenSubmit }: LayoutProps) {
  return (
    <div className="min-h-screen flex bg-slate-950 text-slate-100">
      <aside className="w-60 shrink-0 border-r border-slate-800 bg-slate-900/60 p-4 flex flex-col">
        <div className="mb-6 flex items-center gap-2 px-2">
          <div className="h-8 w-8 rounded-lg bg-indigo-600 flex items-center justify-center font-bold">
            Q
          </div>
          <div>
            <div className="font-semibold leading-tight">QueueForge</div>
            <div className="text-xs text-slate-400">Ops Console</div>
          </div>
        </div>

        <button
          onClick={onOpenSubmit}
          className="mb-5 flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-500 transition"
        >
          <Plus className="h-4 w-4" /> Submit Job
        </button>

        <nav className="space-y-1 flex-1">
          <NavLink to="/" end className={navClass}>
            <Activity className="h-4 w-4" /> Overview
          </NavLink>
          <NavLink to="/jobs" className={navClass}>
            <Layers className="h-4 w-4" /> Jobs
          </NavLink>
          <NavLink to="/dlq" className={navClass}>
            <AlertTriangle className="h-4 w-4" /> Dead-Letter Queue
          </NavLink>
        </nav>

        <div className="border-t border-slate-800 pt-3 mt-4">
          <div className="truncate px-2 text-xs text-slate-400 mb-2">{email}</div>
          <button
            onClick={onLogout}
            className="w-full flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-slate-300 hover:bg-slate-800 transition"
          >
            <LogOut className="h-4 w-4" /> Sign out
          </button>
        </div>
      </aside>

      <main className="flex-1 p-6 md:p-8 overflow-auto">{children}</main>
    </div>
  );
}
