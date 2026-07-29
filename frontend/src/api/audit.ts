import { api } from "./client";
import type { AuditLog, DateFilterValue, Page } from "@/lib/types";
import { dateParams } from "@/components/DateFilter";

export async function listAuditLogs(
  action?: string,
  range?: DateFilterValue,
  entityType?: string,
): Promise<Page<AuditLog>> {
  return (
    await api.get<Page<AuditLog>>("/audit-logs", {
      params: {
        action: action || undefined,
        entity_type: entityType || undefined,
        ...(range ? dateParams(range) : {}),
        limit: 100,
      },
    })
  ).data;
}
