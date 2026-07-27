import { useState } from "react";
import { useResetSetting, useSettings, useUpdateSetting } from "@/hooks/queries";
import { useAuth } from "@/context/AuthContext";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { Spinner } from "@/components/ui/Spinner";
import type { Setting } from "@/lib/types";

const CATEGORY_LABELS: Record<string, string> = {
  organisation: "Organisation",
  alerts: "Alerts & incidents",
  retention: "Data retention",
  agents: "Endpoint agents",
};

function SettingRow({ setting, canEdit }: { setting: Setting; canEdit: boolean }) {
  const update = useUpdateSetting();
  const reset = useResetSetting();
  const [draft, setDraft] = useState<string>(String(setting.value));
  const [error, setError] = useState<string | null>(null);

  const dirty =
    setting.value_type === "boolean" ? false : draft !== String(setting.value);

  const save = () => {
    setError(null);
    let value: string | number | boolean = draft;
    if (setting.value_type === "integer") {
      const parsed = Number(draft);
      if (!Number.isInteger(parsed) || parsed < 0) {
        setError("Enter a non-negative whole number.");
        return;
      }
      value = parsed;
    } else if (!draft.trim()) {
      setError("Value cannot be empty.");
      return;
    }
    update.mutate(
      { key: setting.key, value },
      { onError: () => setError("Save failed — check the value and try again.") },
    );
  };

  const toggle = () =>
    update.mutate({ key: setting.key, value: !(setting.value as boolean) });

  return (
    <div className="flex flex-col gap-3 border-b border-slate-100 py-4 last:border-0 dark:border-slate-800 sm:flex-row sm:items-center">
      <div className="flex-1">
        <div className="flex items-center gap-2">
          <p className="text-sm font-medium">{setting.key}</p>
          {setting.is_default ? (
            <Badge tone="slate">default</Badge>
          ) : (
            <Badge tone="blue">customised</Badge>
          )}
        </div>
        <p className="mt-0.5 text-xs text-slate-500">{setting.description}</p>
        {error && <p className="mt-1 text-xs text-red-600 dark:text-red-400">{error}</p>}
      </div>
      <div className="flex items-center gap-2">
        {setting.value_type === "boolean" ? (
          <button
            role="switch"
            aria-checked={setting.value as boolean}
            disabled={!canEdit || update.isPending}
            onClick={toggle}
            className={`relative h-6 w-11 rounded-full transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${
              setting.value ? "bg-brand-600" : "bg-slate-300 dark:bg-slate-700"
            }`}
          >
            <span
              className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all ${
                setting.value ? "left-[22px]" : "left-0.5"
              }`}
            />
          </button>
        ) : (
          <>
            <Input
              className="w-44"
              value={draft}
              disabled={!canEdit}
              inputMode={setting.value_type === "integer" ? "numeric" : undefined}
              onChange={(e) => setDraft(e.target.value)}
            />
            {canEdit && dirty && (
              <Button
                className="px-3 py-1.5 text-xs"
                disabled={update.isPending}
                onClick={save}
              >
                {update.isPending ? "Saving…" : "Save"}
              </Button>
            )}
          </>
        )}
        {canEdit && !setting.is_default && (
          <Button
            variant="ghost"
            className="px-2 py-1.5 text-xs"
            disabled={reset.isPending}
            onClick={() => {
              reset.mutate(setting.key, {
                onSuccess: (fresh) => setDraft(String(fresh.value)),
              });
            }}
            title={`Revert to default (${String(setting.default)})`}
          >
            Reset
          </Button>
        )}
      </div>
    </div>
  );
}

export function SettingsPage() {
  const { user } = useAuth();
  const canEdit = !!user && (user.is_superuser || user.role.name === "admin");
  const settings = useSettings();

  const byCategory = new Map<string, Setting[]>();
  for (const s of settings.data ?? []) {
    byCategory.set(s.category, [...(byCategory.get(s.category) ?? []), s]);
  }

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-2xl font-semibold">Settings</h2>
        <p className="text-sm text-slate-500">
          System configuration. Changes are audit-logged.
          {!canEdit && " You have read-only access; only administrators can edit."}
        </p>
      </div>
      {settings.isLoading ? (
        <div className="flex justify-center p-8">
          <Spinner className="text-brand-600" />
        </div>
      ) : (
        [...byCategory.entries()].map(([category, items]) => (
          <Card key={category}>
            <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
              {CATEGORY_LABELS[category] ?? category}
            </p>
            {items.map((s) => (
              <SettingRow key={s.key} setting={s} canEdit={canEdit} />
            ))}
          </Card>
        ))
      )}
    </div>
  );
}
