import { useState } from "react";
import {
  useAuthorizations,
  useCreateAuthorization,
  useRevokeAuthorization,
} from "@/hooks/queries";
import { useAuth } from "@/context/AuthContext";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { Modal } from "@/components/ui/Modal";
import { Spinner } from "@/components/ui/Spinner";
import { toneFor } from "@/lib/badges";

const ACTIONS = [
  "", "file_access", "file_copy", "usb_insert", "print",
  "cloud_upload", "email_attachment", "clipboard",
];
const CHANNELS = ["", "local", "usb", "cloud", "printer", "email"];
const STATUSES = ["", "active", "scheduled", "expired", "revoked"];

function statusTone(status: string) {
  if (status === "active") return "green" as const;
  if (status === "scheduled") return "blue" as const;
  return toneFor(status); // revoked -> red-ish via slate/red mapping, expired -> slate
}

const EMPTY_FORM = {
  user_email: "",
  reason: "",
  expires_at: "",
  action: "",
  channel: "",
};

function GrantModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const create = useCreateAuthorization();
  const [form, setForm] = useState(EMPTY_FORM);
  const [error, setError] = useState<string | null>(null);

  const set = (key: keyof typeof EMPTY_FORM) => (value: string) =>
    setForm((f) => ({ ...f, [key]: value }));

  const submit = () => {
    setError(null);
    if (!form.user_email || !form.reason || !form.expires_at) {
      setError("Staff email, reason and expiry are all required.");
      return;
    }
    create.mutate(
      {
        user_email: form.user_email.trim(),
        reason: form.reason.trim(),
        // datetime-local has no zone; it's the granting supervisor's local time.
        expires_at: new Date(form.expires_at).toISOString(),
        action: form.action || null,
        channel: form.channel || null,
      },
      {
        onSuccess: () => {
          setForm(EMPTY_FORM);
          onClose();
        },
        onError: (e: unknown) => {
          const detail = (e as { response?: { data?: { detail?: string } } })
            ?.response?.data?.detail;
          setError(detail ?? "Grant failed — check the values.");
        },
      },
    );
  };

  const label = "mb-1 block text-xs font-medium text-slate-500";
  const select =
    "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900";

  return (
    <Modal open={open} title="Grant authorization" onClose={onClose}>
      <div className="space-y-3">
        <p className="text-xs text-slate-500">
          The named person's warn/alert/block decisions matching this scope are downgraded
          to <span className="font-medium">log</span> until expiry — the activity proceeds
          but stays fully recorded. You cannot authorize yourself.
        </p>
        <div>
          <label className={label}>Staff email</label>
          <Input value={form.user_email} placeholder="ama.mensah@yourfirm.com"
                 onChange={(e) => set("user_email")(e.target.value)} />
        </div>
        <div>
          <label className={label}>Reason (recorded on every covered decision)</label>
          <Input value={form.reason} placeholder="Year-end handover to external auditors"
                 onChange={(e) => set("reason")(e.target.value)} />
        </div>
        <div>
          <label className={label}>Expires at (max 30 days)</label>
          <Input type="datetime-local" value={form.expires_at}
                 onChange={(e) => set("expires_at")(e.target.value)} />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className={label}>Action (blank = any)</label>
            <select className={select} value={form.action}
                    onChange={(e) => set("action")(e.target.value)}>
              {ACTIONS.map((a) => (
                <option key={a} value={a}>{a || "any"}</option>
              ))}
            </select>
          </div>
          <div>
            <label className={label}>Channel (blank = any)</label>
            <select className={select} value={form.channel}
                    onChange={(e) => set("channel")(e.target.value)}>
              {CHANNELS.map((c) => (
                <option key={c} value={c}>{c || "any"}</option>
              ))}
            </select>
          </div>
        </div>
        {error && <p className="text-xs text-red-600 dark:text-red-400">{error}</p>}
        <div className="flex justify-end gap-2 pt-1">
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button disabled={create.isPending} onClick={submit}>
            {create.isPending ? "Granting…" : "Grant"}
          </Button>
        </div>
      </div>
    </Modal>
  );
}

export function AuthorizationsPage() {
  const { user } = useAuth();
  const canGrant =
    !!user &&
    (user.is_superuser || ["admin", "supervisor"].includes(user.role.name));
  const [status, setStatus] = useState("");
  const [modalOpen, setModalOpen] = useState(false);
  const grants = useAuthorizations(status || undefined);
  const revoke = useRevokeAuthorization();

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Authorizations</h2>
          <p className="text-sm text-slate-500">
            Time-boxed exemptions for sensitive actions. Covered activity is logged instead
            of blocked — never hidden.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-900"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            {STATUSES.map((s) => (
              <option key={s} value={s}>{s || "all statuses"}</option>
            ))}
          </select>
          {canGrant && <Button onClick={() => setModalOpen(true)}>Grant authorization</Button>}
        </div>
      </div>

      <Card className="p-0">
        {grants.isLoading ? (
          <div className="flex justify-center p-8">
            <Spinner className="text-brand-600" />
          </div>
        ) : !grants.data?.length ? (
          <p className="p-6 text-sm text-slate-500">
            No authorizations{status ? ` with status “${status}”` : ""}. Blocked but
            legitimate work? Grant a scoped, time-boxed exemption instead of weakening a policy.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <tr>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Staff</th>
                  <th className="px-5 py-3">Scope</th>
                  <th className="px-5 py-3">Reason</th>
                  <th className="px-5 py-3">Expires</th>
                  <th className="px-5 py-3">Granted by</th>
                  {canGrant && <th className="px-5 py-3" />}
                </tr>
              </thead>
              <tbody>
                {grants.data.map((g) => (
                  <tr key={g.id}
                      className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                    <td className="px-5 py-3">
                      <Badge tone={statusTone(g.status)}>{g.status}</Badge>
                    </td>
                    <td className="px-5 py-3">{g.user_email ?? `#${g.user_id}`}</td>
                    <td className="px-5 py-3 text-slate-500">
                      {(g.action ?? "any action")} · {(g.channel ?? "any channel")}
                    </td>
                    <td className="max-w-xs truncate px-5 py-3 text-slate-500" title={g.reason}>
                      {g.reason}
                    </td>
                    <td className="px-5 py-3 text-slate-500">
                      {new Date(g.expires_at).toLocaleString()}
                    </td>
                    <td className="px-5 py-3 text-slate-500">
                      {g.granted_by_email ?? `#${g.granted_by}`}
                    </td>
                    {canGrant && (
                      <td className="px-5 py-3 text-right">
                        {(g.status === "active" || g.status === "scheduled") && (
                          <Button
                            variant="danger"
                            className="px-3 py-1 text-xs"
                            disabled={revoke.isPending}
                            onClick={() => revoke.mutate(g.id)}
                          >
                            Revoke
                          </Button>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <GrantModal open={modalOpen} onClose={() => setModalOpen(false)} />
    </div>
  );
}
