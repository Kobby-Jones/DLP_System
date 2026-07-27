import { api } from "./client";
import type { CreateUserInput, Page, User } from "@/lib/types";

export async function listUsers(limit = 50, offset = 0): Promise<Page<User>> {
  const { data } = await api.get<Page<User>>("/users", { params: { limit, offset } });
  return data;
}

export async function createUser(input: CreateUserInput): Promise<User> {
  const { data } = await api.post<User>("/users", input);
  return data;
}

export async function deleteUser(id: number): Promise<void> {
  await api.delete(`/users/${id}`);
}
