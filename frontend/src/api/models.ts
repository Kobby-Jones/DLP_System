import { api } from "./client";
import type { MLModel } from "@/lib/types";

export async function listModels(): Promise<MLModel[]> {
  return (await api.get<MLModel[]>("/models")).data;
}
export async function syncModels(): Promise<MLModel[]> {
  return (await api.post<MLModel[]>("/models/sync")).data;
}
export async function activateModel(id: number): Promise<MLModel> {
  return (await api.post<MLModel>(`/models/${id}/activate`)).data;
}
