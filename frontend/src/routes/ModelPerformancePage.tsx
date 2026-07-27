import { useMemo } from "react";
import {
  Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { useActivateModel, useModels, useSyncModels } from "@/hooks/queries";
import { useAuth } from "@/context/AuthContext";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Spinner } from "@/components/ui/Spinner";
import type { MLModel } from "@/lib/types";

// The headline metrics shown per model type, in display order.
const CLASSIFIER_METRICS: [string, string][] = [
  ["accuracy", "Accuracy"],
  ["precision_macro", "Precision"],
  ["recall_macro", "Recall"],
  ["f1_macro", "F1 (macro)"],
];
const BEHAVIOUR_METRICS: [string, string][] = [
  ["detection_rate_recall", "Detection rate"],
  ["precision", "Precision"],
  ["f1", "F1"],
  ["false_positive_rate", "False positive rate"],
];

function pct(value: unknown): string {
  return typeof value === "number" ? `${(value * 100).toFixed(2)}%` : "—";
}

function metricSpecs(model: MLModel): [string, string][] {
  return model.model_type === "document_classifier" ? CLASSIFIER_METRICS : BEHAVIOUR_METRICS;
}

function ConfusionMatrix({ model }: { model: MLModel }) {
  const cm = model.metrics?.confusion_matrix as
    | { tn?: number; fp?: number; fn?: number; tp?: number }
    | undefined;
  if (!cm || cm.tp === undefined) return null;
  const cells: [string, number | undefined, string][] = [
    ["True negatives", cm.tn, "text-slate-600 dark:text-slate-300"],
    ["False positives", cm.fp, "text-red-600 dark:text-red-400"],
    ["False negatives", cm.fn, "text-red-600 dark:text-red-400"],
    ["True positives", cm.tp, "text-slate-600 dark:text-slate-300"],
  ];
  return (
    <div className="mt-4">
      <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
        Confusion matrix (test set)
      </p>
      <div className="grid grid-cols-2 gap-2">
        {cells.map(([label, value, tone]) => (
          <div key={label} className="rounded-lg bg-slate-50 p-3 text-center dark:bg-slate-800">
            <p className={`text-lg font-semibold ${tone}`}>{value ?? "—"}</p>
            <p className="text-xs text-slate-500">{label}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

function ModelCard({ model, isAdmin }: { model: MLModel; isAdmin: boolean }) {
  const activate = useActivateModel();
  return (
    <Card>
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="font-semibold">{model.name}</h3>
          <p className="text-xs text-slate-500">
            {model.algorithm} · v{model.version}
            {model.trained_at && ` · trained ${new Date(model.trained_at).toLocaleDateString()}`}
          </p>
        </div>
        {model.is_active ? (
          <Badge tone="green">active</Badge>
        ) : (
          isAdmin && (
            <Button
              variant="secondary"
              className="px-3 py-1 text-xs"
              disabled={activate.isPending}
              onClick={() => activate.mutate(model.id)}
            >
              {activate.isPending ? "Activating…" : "Activate"}
            </Button>
          )
        )}
      </div>
      <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {metricSpecs(model).map(([key, label]) => (
          <div key={key} className="rounded-lg bg-slate-50 p-3 text-center dark:bg-slate-800">
            <p className="text-lg font-semibold text-brand-600 dark:text-brand-300">
              {pct(model.metrics?.[key])}
            </p>
            <p className="text-xs text-slate-500">{label}</p>
          </div>
        ))}
      </div>
      <ConfusionMatrix model={model} />
    </Card>
  );
}

export function ModelPerformancePage() {
  const { user } = useAuth();
  const isAdmin = !!user && (user.is_superuser || user.role.name === "admin");
  const models = useModels();
  const sync = useSyncModels();

  const classifiers = models.data?.filter((m) => m.model_type === "document_classifier") ?? [];
  const detectors = models.data?.filter((m) => m.model_type === "behaviour_detector") ?? [];

  // Side-by-side classifier comparison for the chart.
  const chartData = useMemo(
    () =>
      CLASSIFIER_METRICS.map(([key, label]) => {
        const row: Record<string, string | number> = { metric: label };
        for (const m of classifiers) {
          const v = m.metrics?.[key];
          if (typeof v === "number") row[m.algorithm] = +(v * 100).toFixed(2);
        }
        return row;
      }),
    [classifiers],
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-2xl font-semibold">Model Performance</h2>
          <p className="text-sm text-slate-500">
            Registered ML models, their evaluation metrics, and which one serves predictions.
          </p>
        </div>
        {isAdmin && (
          <Button
            variant="secondary"
            disabled={sync.isPending}
            onClick={() => sync.mutate()}
            title="Re-read trained artifacts and update the registry"
          >
            {sync.isPending ? "Syncing…" : "Sync from artifacts"}
          </Button>
        )}
      </div>

      {models.isLoading ? (
        <div className="flex justify-center p-8">
          <Spinner className="text-brand-600" />
        </div>
      ) : !models.data?.length ? (
        <Card>
          <p className="text-sm text-slate-500">
            No models registered yet. Train the models (see the ml package), then
            {isAdmin ? " use “Sync from artifacts”." : " ask an administrator to sync the registry."}
          </p>
        </Card>
      ) : (
        <>
          {sync.isError && (
            <Card className="border-red-300 dark:border-red-800">
              <p className="text-sm text-red-600 dark:text-red-400">
                Sync failed — are trained artifacts present on the server?
              </p>
            </Card>
          )}
          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
              Document classification
            </p>
            <div className="grid gap-4 lg:grid-cols-2">
              {classifiers.map((m) => (
                <ModelCard key={m.id} model={m} isAdmin={isAdmin} />
              ))}
            </div>
          </div>

          {chartData.some((row) => Object.keys(row).length > 1) && (
            <Card>
              <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-slate-400">
                Classifier comparison (%)
              </p>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="currentColor" opacity={0.1} />
                    <XAxis dataKey="metric" tick={{ fontSize: 12 }} />
                    <YAxis domain={[90, 100]} tick={{ fontSize: 12 }} unit="%" />
                    <Tooltip formatter={(v: number) => `${v}%`} />
                    <Legend />
                    {classifiers.map((m, i) => (
                      <Bar
                        key={m.id}
                        dataKey={m.algorithm}
                        fill={i === 0 ? "#2563eb" : "#94a3b8"}
                        radius={[4, 4, 0, 0]}
                      />
                    ))}
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          )}

          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
              Behaviour anomaly detection
            </p>
            <div className="grid gap-4 lg:grid-cols-2">
              {detectors.map((m) => (
                <ModelCard key={m.id} model={m} isAdmin={isAdmin} />
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
