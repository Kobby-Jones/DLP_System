import { FormEvent, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { AxiosError } from "axios";
import { useUsers, useRoles, useCreateUser, useDeleteUser, useReactivateUser } from "@/hooks/queries";
import { useAuth } from "@/context/AuthContext";
import { Card } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Badge } from "@/components/ui/Badge";
import { Spinner } from "@/components/ui/Spinner";
import { Modal } from "@/components/ui/Modal";

export function UsersPage() {
  const { user: me } = useAuth();
  const users = useUsers();
  const roles = useRoles();
  const createUser = useCreateUser();
  const deleteUser = useDeleteUser();
  const reactivateUser = useReactivateUser();
  const [removalNotice, setRemovalNotice] = useState<{ tone: "ok" | "bad"; text: string } | null>(null);

  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ email: "", full_name: "", password: "", role_id: 0 });
  const [error, setError] = useState<string | null>(null);

  const isAdmin = me?.role.name === "admin" || me?.is_superuser;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await createUser.mutateAsync({
        email: form.email,
        full_name: form.full_name,
        password: form.password,
        role_id: form.role_id || roles.data?.[0]?.id || 1,
      });
      setOpen(false);
      setForm({ email: "", full_name: "", password: "", role_id: 0 });
    } catch (err) {
      const ax = err as AxiosError<{ detail?: string }>;
      setError(ax.response?.data?.detail || "Failed to create user.");
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-semibold">Users</h2>
          <p className="text-sm text-slate-500">Manage accounts and role assignments.</p>
        </div>
        {isAdmin && (
          <Button onClick={() => setOpen(true)}>
            <Plus className="h-4 w-4" /> New user
          </Button>
        )}
      </div>

      {removalNotice && (
        <div
          className={`rounded-lg border px-4 py-3 text-sm ${
            removalNotice.tone === "ok"
              ? "border-brand-200 bg-brand-50 text-brand-800 dark:border-brand-800 dark:bg-brand-950 dark:text-brand-200"
              : "border-red-200 bg-red-50 text-red-700 dark:border-red-800 dark:bg-red-950 dark:text-red-300"
          }`}
        >
          <div className="flex items-start justify-between gap-3">
            <p>{removalNotice.text}</p>
            <button onClick={() => setRemovalNotice(null)} className="text-xs underline">
              dismiss
            </button>
          </div>
        </div>
      )}

      <Card className="p-0">
        {users.isLoading ? (
          <div className="flex justify-center p-8">
            <Spinner className="text-brand-600" />
          </div>
        ) : users.isError ? (
          <p className="p-6 text-sm text-red-600">Failed to load users.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <tr>
                  <th className="px-5 py-3">Name</th>
                  <th className="px-5 py-3">Email</th>
                  <th className="px-5 py-3">Role</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3"></th>
                </tr>
              </thead>
              <tbody>
                {users.data?.items.map((u) => (
                  <tr
                    key={u.id}
                    className="border-b border-slate-100 last:border-0 dark:border-slate-800"
                  >
                    <td className="px-5 py-3 font-medium">{u.full_name}</td>
                    <td className="px-5 py-3 text-slate-500">{u.email}</td>
                    <td className="px-5 py-3">
                      <Badge tone="blue">{u.role.name}</Badge>
                    </td>
                    <td className="px-5 py-3">
                      <Badge tone={u.is_active ? "green" : "red"}>
                        {u.is_active ? "Active" : "Inactive"}
                      </Badge>
                    </td>
                    <td className="px-5 py-3 text-right">
                      {isAdmin && u.id !== me?.id && (
                        <div className="flex items-center justify-end gap-3">
                          {!u.is_active && (
                            <button
                              onClick={() =>
                                reactivateUser.mutate(u.id, {
                                  onSuccess: () =>
                                    setRemovalNotice({ tone: "ok", text: `${u.full_name} can sign in again.` }),
                                })
                              }
                              className="text-xs font-medium text-brand-600 hover:underline"
                            >
                              Reactivate
                            </button>
                          )}
                          <button
                            onClick={() =>
                              deleteUser.mutate(u.id, {
                                onSuccess: (result) =>
                                  setRemovalNotice({ tone: "ok", text: result.detail }),
                                onError: (e: unknown) => {
                                  const detail = (e as { response?: { data?: { detail?: string } } })
                                    ?.response?.data?.detail;
                                  setRemovalNotice({
                                    tone: "bad",
                                    text: detail ?? "Could not remove this user.",
                                  });
                                },
                              })
                            }
                            disabled={deleteUser.isPending}
                            className="text-slate-400 hover:text-red-600 disabled:opacity-50"
                            aria-label={`Remove ${u.full_name}`}
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Modal open={open} title="Create user" onClose={() => setOpen(false)}>
        <form onSubmit={submit} className="space-y-3">
          <Input
            placeholder="Full name"
            value={form.full_name}
            onChange={(e) => setForm({ ...form, full_name: e.target.value })}
            required
          />
          <Input
            type="email"
            placeholder="Email"
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
            required
          />
          <Input
            type="password"
            placeholder="Password (min 8 chars)"
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
            minLength={8}
            required
          />
          <select
            className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm dark:border-slate-700 dark:bg-slate-800"
            value={form.role_id}
            onChange={(e) => setForm({ ...form, role_id: Number(e.target.value) })}
            required
          >
            <option value={0} disabled>
              Select role…
            </option>
            {roles.data?.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
          {error && <p className="text-sm text-red-600">{error}</p>}
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={createUser.isPending}>
              {createUser.isPending ? <Spinner className="h-4 w-4" /> : "Create"}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
