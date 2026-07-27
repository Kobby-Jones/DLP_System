import { api } from "./client";
import type { Policy } from "@/lib/types";

export async function listPolicies(): Promise<Policy[]> {
  return (await api.get<Policy[]>("/policies")).data;
}
export async function updatePolicy(id: number, body: Partial<Policy>): Promise<Policy> {
  return (await api.patch<Policy>(`/policies/${id}`, body)).data;
}
export interface EvaluateInput {
  sensitivity: string; risk_level: string; role: string; action: string; destination: string;
}
export async function evaluatePolicy(input: EvaluateInput): Promise<{ response: string; matched_policy_name: string | null; reason: string }> {
  return (await api.post("/policies/evaluate", input)).data;
}
