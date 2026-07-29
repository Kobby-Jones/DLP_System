import { useState } from "react";
import { Laptop, Search } from "lucide-react";
import { useDevices, useUpdateDevice } from "@/hooks/queries";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Spinner } from "@/components/ui/Spinner";
import { DateFilter, defaultDateFilter } from "@/components/DateFilter";
import type { DateFilterValue, Device } from "@/lib/types";

/**
 * Every workstation running the agent.
 *
 * The point of this screen is coverage: which machines are protected, whose
 * they are, when they joined, and — the bit that actually matters day to day —
 * whether the agent is still checking in. A device that stopped reporting is a
 * device with no DLP protection, so liveness is given equal weight to the
 * enrollment record rather than buried in a detail view.
 */

const STATUSES = [
  { value: "", label: "All statuses" },
  { value: "enrolled", label: "Enrolled" },
  { value: "pending", label: "Pending" },
  { value: "revoked", label: "Revoked" },
];

const inputClass =
  "rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-700 " +
  "focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500 " +
  "dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200";

function AgentState({ device }: { device: Device }) {
  if (device.status === "revoked") return <Badge tone="slate">revoked</Badge>;
  if (device.status === "pending") return <Badge tone="blue">pending</Badge>;
  return device.is_online ? (
    <Badge tone="green">reporting</Badge>
  ) : (
    <Badge tone="red">not reporting</Badge>
  );
}

export function DevicesPage() {
  const [range, setRange] = useState<DateFilterValue>(defaultDateFilter);
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const devices = useDevices(range, status || undefined, search || undefined);
  const update = useUpdateDevice();

  const items = devices.data?.items ?? [];
  const reporting = items.filter((d) => d.is_online).length;
  const silent = items.filter((d) => d.status === "enrolled" && !d.is_online).length;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Devices</h2>
          <p className="text-sm text-slate-500">
            Workstations with the DLP agent installed.
            {items.length > 0 && (
              <>
                {" "}
                <span className="text-slate-600 dark:text-slate-300">{reporting} reporting</span>
                {silent > 0 && (
                  <span className="text-red-600 dark:text-red-400">, {silent} silent</span>
                )}
                .
              </>
            )}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              className={`${inputClass} pl-9`}
              placeholder="Search hostname"
              aria-label="Search by hostname"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <select
            className={inputClass}
            aria-label="Filter by status"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            {STATUSES.map((s) => (
              <option key={s.value} value={s.value}>{s.label}</option>
            ))}
          </select>
          <DateFilter value={range} onChange={setRange} />
        </div>
      </div>

      <Card className="p-0">
        {devices.isLoading ? (
          <div className="flex justify-center p-8"><Spinner className="text-brand-600" /></div>
        ) : items.length === 0 ? (
          <div className="flex flex-col items-center gap-2 p-10 text-center">
            <Laptop className="h-8 w-8 text-slate-300 dark:text-slate-600" />
            <p className="text-sm font-medium">No devices to show</p>
            <p className="max-w-sm text-sm text-slate-500">
              {search || status || range.period !== "all"
                ? "Nothing matches these filters. Widen the date range or clear the search."
                : "Install the agent on a workstation and it will enroll itself here."}
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <tr>
                  <th className="px-5 py-3">Device</th>
                  <th className="px-5 py-3">Assigned to</th>
                  <th className="px-5 py-3">Joined</th>
                  <th className="px-5 py-3">Last seen</th>
                  <th className="px-5 py-3">Agent</th>
                  <th className="px-5 py-3 text-right">Events</th>
                  <th className="px-5 py-3"></th>
                </tr>
              </thead>
              <tbody>
                {items.map((d) => (
                  <tr key={d.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                    <td className="px-5 py-3">
                      <div className="font-medium">{d.hostname}</div>
                      <div className="text-xs text-slate-500">
                        {[d.os, d.os_version].filter(Boolean).join(" ") || "unknown OS"}
                        {d.mac_address ? ` · ${d.mac_address}` : ""}
                      </div>
                    </td>
                    <td className="px-5 py-3">
                      {d.assigned_user_name ? (
                        <>
                          <div>{d.assigned_user_name}</div>
                          {d.assigned_user_email && (
                            <div className="text-xs text-slate-500">{d.assigned_user_email}</div>
                          )}
                        </>
                      ) : (
                        <span className="text-slate-400">unassigned</span>
                      )}
                    </td>
                    <td className="px-5 py-3 text-slate-500">
                      {new Date(d.enrolled_at).toLocaleString()}
                    </td>
                    <td className="px-5 py-3 text-slate-500">
                      <div><AgentState device={d} /></div>
                      <div className="mt-1 text-xs">{d.last_seen_label}</div>
                    </td>
                    <td className="px-5 py-3 text-slate-500">{d.agent_version ?? "-"}</td>
                    <td className="px-5 py-3 text-right tabular-nums text-slate-500">
                      {d.events_reported.toLocaleString()}
                    </td>
                    <td className="px-5 py-3 text-right">
                      {d.status === "revoked" ? (
                        <Button
                          variant="secondary"
                          onClick={() => update.mutate({ id: d.id, body: { status: "enrolled" } })}
                        >
                          Reinstate
                        </Button>
                      ) : (
                        <Button
                          variant="secondary"
                          onClick={() => update.mutate({ id: d.id, body: { status: "revoked" } })}
                        >
                          Revoke
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <p className="text-xs text-slate-500">
        Revoking stops the agent's token being accepted at its next request. The device's history
        stays intact so past events remain attributable.
      </p>
    </div>
  );
}
