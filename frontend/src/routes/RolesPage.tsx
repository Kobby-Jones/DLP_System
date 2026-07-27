import { useRoles } from "@/hooks/queries";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Spinner } from "@/components/ui/Spinner";

export function RolesPage() {
  const roles = useRoles();
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-2xl font-semibold">Roles</h2>
        <p className="text-sm text-slate-500">Role-based access control definitions.</p>
      </div>
      <Card className="p-0">
        {roles.isLoading ? (
          <div className="flex justify-center p-8">
            <Spinner className="text-brand-600" />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <tr>
                  <th className="px-5 py-3">Role</th>
                  <th className="px-5 py-3">Description</th>
                </tr>
              </thead>
              <tbody>
                {roles.data?.map((r) => (
                  <tr key={r.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                    <td className="px-5 py-3">
                      <Badge tone="blue">{r.name}</Badge>
                    </td>
                    <td className="px-5 py-3 text-slate-500">{r.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
