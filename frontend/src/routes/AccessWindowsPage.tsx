import { useState } from "react";
import {
  useAccessCheck,
  useAccessWindows,
  useCreateAccessWindow,
  useDeleteAccessWindow,
  useSetAccessWindowActive,
  useUsers,
} from "@/hooks/queries";
import { useAuth } from "@/context/AuthContext";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { Spinner } from "@/components/ui/Spinner";
import type { AccessWindow } from "@/lib/types";

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function toMinutes(hhmm: string): number {
  const [h, m] = hhmm.split(":").map(Number);
  return (h || 0) * 60 + (m || 0);
}
function responseTone(r: string) {
  // Badge supports green | red | slate | blue.
  return r === "block" ? ("red" as const) : r === "alert" ? ("red" as const) : ("blue" as const);
}

function NewWindowForm({ canEdit }: { canEdit: boolean }) {
  const users = useUsers();
  const create = useCreateAccessWindow();
  const [userId, setUserId] = useState<string>("");
  const [label, setLabel] = useState("Permitted working hours");
  const [days, setDays] = useState<number[]>([0, 1, 2, 3, 4]);
  const [start, setStart] = useState("08:00");
  const [end, setEnd] = useState("17:00");
  const [outside, setOutside] = useState<"warn" | "alert" | "block">("block");
  const [sensitiveOnly, setSensitiveOnly] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const rows = Array.isArray(users.data) ? users.data : users.data?.items ?? [];
  const select =
    "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900";
  const label_ = "mb-1 block text-xs font-medium text-slate-500";

  const toggleDay = (d: number) =>
    setDays((cur) => (cur.includes(d) ? cur.filter((x) => x !== d) : [...cur, d].sort()));

  const submit = () => {
    setError(null);
    if (!userId) return setError("Choose the person this rule applies to.");
    if (!days.length) return setError("Select at least one day.");
    if (toMinutes(start) === toMinutes(end)) return setError("Start and end cannot be the same.");
    create.mutate(
      {
        user_id: Number(userId),
        label: label.trim() || "Permitted hours",
        days,
        start_minute: toMinutes(start),
        end_minute: toMinutes(end),
        outside_response: outside,
        sensitive_only: sensitiveOnly,
      },
      {
        onError: (e: unknown) => {
          const detail = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
          setError(detail ?? "Could not save the rule.");
        },
      },
    );
  };

  if (!canEdit) return null;

  return (
    <Card>
      <p className="mb-3 text-sm font-medium">Set permitted hours</p>
      <div className="grid gap-3 md:grid-cols-2">
        <div>
          <label className={label_}>Person</label>
          <select className={select} value={userId} onChange={(e) => setUserId(e.target.value)}>
            <option value="">Select a user…</option>
            {rows.map((u: { id: number; email: string; full_name: string }) => (
              <option key={u.id} value={u.id}>
                {u.full_name} ({u.email})
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className={label_}>Label</label>
          <Input value={label} onChange={(e) => setLabel(e.target.value)} />
        </div>
      </div>

      <div className="mt-3">
        <label className={label_}>Allowed days</label>
        <div className="flex flex-wrap gap-1">
          {DAY_NAMES.map((name, i) => (
            <button
              key={name}
              onClick={() => toggleDay(i)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                days.includes(i)
                  ? "bg-brand-600 text-white"
                  : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300"
              }`}
            >
              {name}
            </button>
          ))}
        </div>
      </div>

      <div className="mt-3 grid gap-3 sm:grid-cols-4">
        <div>
          <label className={label_}>From</label>
          <Input type="time" value={start} onChange={(e) => setStart(e.target.value)} />
        </div>
        <div>
          <label className={label_}>To</label>
          <Input type="time" value={end} onChange={(e) => setEnd(e.target.value)} />
        </div>
        <div>
          <label className={label_}>Outside these hours</label>
          <select
            className={select}
            value={outside}
            onChange={(e) => setOutside(e.target.value as "warn" | "alert" | "block")}
          >
            <option value="block">Block the file</option>
            <option value="alert">Alert a supervisor</option>
            <option value="warn">Warn the user</option>
          </select>
        </div>
        <div>
          <label className={label_}>Applies to</label>
          <select
            className={select}
            value={sensitiveOnly ? "sensitive" : "all"}
            onChange={(e) => setSensitiveOnly(e.target.value === "sensitive")}
          >
            <option value="sensitive">Sensitive files only</option>
            <option value="all">All activity</option>
          </select>
        </div>
      </div>

      {error && <p className="mt-2 text-xs text-red-600 dark:text-red-400">{error}</p>}
      <div className="mt-3 flex items-center justify-between gap-3">
        <p className="text-xs text-slate-500">
          Anything this person does outside the hours above is acted on immediately — the
          behaviour model is not consulted.
        </p>
        <Button disabled={create.isPending} onClick={submit}>
          {create.isPending ? "Saving…" : "Add rule"}
        </Button>
      </div>
    </Card>
  );
}

function StatusStrip({ userId }: { userId: number }) {
  const check = useAccessCheck(userId);
  if (!check.data) return null;
  const { allowed_now, local_time, outside_response } = check.data;
  return (
    <div className="flex items-center gap-2 text-xs">
      <Badge tone={allowed_now ? "green" : "red"}>
        {allowed_now ? "Allowed now" : `Blocked now (${outside_response ?? "block"})`}
      </Badge>
      <span className="text-slate-500">local time {local_time}</span>
    </div>
  );
}

export function AccessWindowsPage() {
  const { user } = useAuth();
  const canEdit =
    !!user && (user.is_superuser || ["admin", "supervisor"].includes(user.role.name));
  const windows = useAccessWindows();
  const setActive = useSetAccessWindowActive();
  const remove = useDeleteAccessWindow();

  const byUser = new Map<number, AccessWindow[]>();
  for (const w of windows.data ?? []) {
    byUser.set(w.user_id, [...(byUser.get(w.user_id) ?? []), w]);
  }

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-2xl font-semibold">Access Windows</h2>
        <p className="text-sm text-slate-500">
          You decide when each person may handle sensitive files. Outside their permitted
          hours the response you choose is applied instantly, whatever the behaviour model
          thinks. A person with no rule here is unrestricted.
        </p>
      </div>

      <NewWindowForm canEdit={canEdit} />

      {windows.isLoading ? (
        <div className="flex justify-center p-8">
          <Spinner className="text-brand-600" />
        </div>
      ) : !windows.data?.length ? (
        <Card>
          <p className="text-sm text-slate-500">
            No access windows yet — everyone is unrestricted and blocking follows the
            behaviour model alone.
          </p>
        </Card>
      ) : (
        [...byUser.entries()].map(([userId, rules]) => (
          <Card key={userId}>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm font-medium">{rules[0].user_email ?? `User #${userId}`}</p>
              <StatusStrip userId={userId} />
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                  <tr>
                    <th className="py-2 pr-4">Permitted</th>
                    <th className="py-2 pr-4">Outside</th>
                    <th className="py-2 pr-4">Applies to</th>
                    <th className="py-2 pr-4">Right now</th>
                    <th className="py-2 pr-4">Enabled</th>
                    {canEdit && <th className="py-2" />}
                  </tr>
                </thead>
                <tbody>
                  {rules.map((w) => (
                    <tr key={w.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                      <td className="py-2 pr-4">
                        <span className="font-medium">{w.summary}</span>
                        <span className="ml-2 text-xs text-slate-500">{w.label}</span>
                      </td>
                      <td className="py-2 pr-4">
                        <Badge tone={responseTone(w.outside_response)}>{w.outside_response}</Badge>
                      </td>
                      <td className="py-2 pr-4 text-slate-500">
                        {w.sensitive_only ? "sensitive files" : "all activity"}
                      </td>
                      <td className="py-2 pr-4 text-slate-500">
                        {w.currently_inside ? "inside window" : "outside window"}
                      </td>
                      <td className="py-2 pr-4">
                        <button
                          role="switch"
                          aria-checked={w.is_active}
                          disabled={!canEdit || setActive.isPending}
                          onClick={() => setActive.mutate({ id: w.id, is_active: !w.is_active })}
                          className={`relative h-6 w-11 rounded-full transition-colors disabled:opacity-60 ${
                            w.is_active ? "bg-brand-600" : "bg-slate-300 dark:bg-slate-700"
                          }`}
                        >
                          <span
                            className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all ${
                              w.is_active ? "left-[22px]" : "left-0.5"
                            }`}
                          />
                        </button>
                      </td>
                      {canEdit && (
                        <td className="py-2 text-right">
                          <Button
                            variant="danger"
                            className="px-3 py-1 text-xs"
                            disabled={remove.isPending}
                            onClick={() => remove.mutate(w.id)}
                          >
                            Remove
                          </Button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-xs text-slate-500">
              Times are shown in the organisation's timezone (Settings → organisation.timezone).
              A supervisor's Authorization still overrides these rules for approved work.
            </p>
          </Card>
        ))
      )}
    </div>
  );
}
