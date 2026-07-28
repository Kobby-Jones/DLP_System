import { useState } from "react";
import { usePolicies } from "@/hooks/queries";
import { evaluatePolicy } from "@/api/policies";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { useSetPolicyActive } from "@/hooks/queries";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { toneFor } from "@/lib/badges";

export function PoliciesPage() {
  const policies = usePolicies();
  const setPolicyActive = useSetPolicyActive();
  const { user: currentUser } = useAuth();
  const canToggle = !!currentUser && (currentUser.is_superuser || currentUser.role.name === "admin");
  const [ctx, setCtx] = useState({ sensitivity: "sensitive", risk_level: "high_risk", role: "staff", action: "usb_insert", destination: "usb" });
  const [result, setResult] = useState<{ response: string; matched_policy_name: string | null } | null>(null);

  const run = async () => setResult(await evaluatePolicy(ctx));
  const field = (k: keyof typeof ctx, opts: string[]) => (
    <select className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm dark:border-slate-700 dark:bg-slate-800"
      value={ctx[k]} onChange={(e) => setCtx({ ...ctx, [k]: e.target.value })}>
      {opts.map((o) => <option key={o} value={o}>{o}</option>)}
    </select>
  );

  return (
    <div className="space-y-4">
      <div><h2 className="text-2xl font-semibold">Policies</h2>
        <p className="text-sm text-slate-500">Rules evaluated in priority order; first match wins.</p></div>

      <Card>
        <h3 className="mb-3 text-sm font-semibold">Evaluate a scenario</h3>
        <div className="flex flex-wrap items-center gap-2">
          {field("sensitivity", ["sensitive", "non_sensitive"])}
          {field("risk_level", ["normal", "suspicious", "high_risk"])}
          {field("role", ["staff", "accountant", "supervisor", "admin", "auditor"])}
          {field("action", ["file_access", "file_copy", "usb_insert", "print", "cloud_upload", "email_attachment", "clipboard"])}
          {field("destination", ["local", "usb", "cloud", "email", "printer"])}
          <Button onClick={run}>Evaluate</Button>
          {result && (
            <span className="flex items-center gap-2 text-sm">→ <Badge tone={toneFor(result.response)}>{result.response}</Badge>
              <span className="text-slate-500">{result.matched_policy_name ?? "default"}</span></span>
          )}
        </div>
      </Card>

      <Card className="p-0">
        {policies.isLoading ? <div className="flex justify-center p-8"><Spinner className="text-brand-600" /></div> : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <tr><th className="px-5 py-3">Priority</th><th className="px-5 py-3">Policy</th><th className="px-5 py-3">Conditions</th><th className="px-5 py-3">Response</th><th className="px-5 py-3">Active</th></tr>
              </thead>
              <tbody>
                {policies.data?.map((p) => (
                  <tr key={p.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                    <td className="px-5 py-3 text-slate-500">{p.priority}</td>
                    <td className="px-5 py-3 font-medium">{p.name}</td>
                    <td className="px-5 py-3 text-xs text-slate-500">
                      {Object.entries(p.conditions).filter(([, v]) => v).map(([k, v]) => `${k}=${(v as string[]).join("|")}`).join(", ") || "any"}
                    </td>
                    <td className="px-5 py-3"><Badge tone={toneFor(p.response)}>{p.response}</Badge></td>
                    <td className="px-5 py-3">
                      <button
                        role="switch"
                        aria-checked={p.is_active}
                        aria-label={`${p.is_active ? "Disable" : "Enable"} ${p.name}`}
                        disabled={!canToggle || setPolicyActive.isPending}
                        onClick={() => setPolicyActive.mutate({ id: p.id, is_active: !p.is_active })}
                        className={`relative h-6 w-11 rounded-full transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${p.is_active ? "bg-brand-600" : "bg-slate-300 dark:bg-slate-700"}`}
                      >
                        <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all ${p.is_active ? "left-[22px]" : "left-0.5"}`} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
