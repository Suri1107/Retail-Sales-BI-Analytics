import React from 'react';
import { Shield, Building } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';

interface AdminViewsProps {
  viewType: 'admin-tenants' | 'admin-security';
}

export const AdminViews: React.FC<AdminViewsProps> = ({ viewType }) => {
  const { tenantId, user } = useAuth();

  const tenants = [
    { id: 'TENANT_DEFAULT', name: 'Default Enterprise Tenant', region: 'Global', active: true, rls: 'Enforced' },
    { id: 'TENANT_EUR', name: 'European Retail Division', region: 'Europe (EUR)', active: true, rls: 'Enforced' },
    { id: 'TENANT_US', name: 'North American Operations', region: 'North America (USD)', active: true, rls: 'Enforced' },
  ];

  const roles = [
    { role: 'ADMIN', permissions: 'Full DDL execution, tenant management, user provisioning, audit inspection' },
    { role: 'ANALYST', permissions: 'Read-only queries to Gold analytical views within tenant boundary' },
    { role: 'AUDITOR', permissions: 'Inspection of data quality tables, reconciliation manifests, and line-item logs' },
    { role: 'OPERATOR', permissions: 'Dataset upload initiation, worker lease renewals, and staging status checks' },
  ];

  return (
    <div className="p-6 space-y-5 max-w-[1600px] mx-auto text-slate-800">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-900 tracking-tight flex items-center gap-2">
            {viewType === 'admin-tenants' ? <Building className="w-5 h-5 text-[#2855B8]" /> : <Shield className="w-5 h-5 text-[#25B8BA]" />}
            {viewType === 'admin-tenants' ? 'Tenant Directory & Boundary Management' : 'Role-Based Access Control (RBAC)'}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {viewType === 'admin-tenants'
              ? 'Multi-tenant database isolation, session context bindings, and tenant configuration'
              : 'Enterprise security principal governance and database least-privilege matrix'}
          </p>
        </div>
      </div>

      {viewType === 'admin-tenants' ? (
        <div className="bi-card p-0 overflow-hidden bg-white">
          <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-700">Registered Platform Tenants</span>
            <span className="text-xs font-mono text-slate-400">Current context: {tenantId}</span>
          </div>

          <table className="w-full text-left text-xs">
            <thead className="bg-[#F8FAFC] text-slate-500 border-b border-[#E5E9F2] font-semibold">
              <tr>
                <th className="py-3 px-4">Tenant Identifier</th>
                <th className="py-3 px-4">Organization Name</th>
                <th className="py-3 px-4">Region</th>
                <th className="py-3 px-4 text-center">Status</th>
                <th className="py-3 px-4 text-center">Row-Level Security</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {tenants.map((t) => (
                <tr key={t.id} className="hover:bg-slate-50 transition-colors">
                  <td className="py-3 px-4 font-mono font-bold text-[#2855B8]">{t.id}</td>
                  <td className="py-3 px-4 text-slate-800 font-medium">{t.name}</td>
                  <td className="py-3 px-4 text-slate-600">{t.region}</td>
                  <td className="py-3 px-4 text-center">
                    <span className="px-2 py-0.5 rounded-full bg-[#ECFDF5] text-[#10B981] font-semibold text-[10px] border border-[#A7F3D0]">
                      Active
                    </span>
                  </td>
                  <td className="py-3 px-4 text-center">
                    <span className="px-2 py-0.5 rounded-full bg-blue-50 text-[#2855B8] font-semibold text-[10px] border border-blue-200">
                      {t.rls}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="bi-card p-0 overflow-hidden bg-white">
          <div className="p-4 border-b border-[#E5E9F2] flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-700">Platform Security Matrix</span>
            <span className="text-xs font-mono text-slate-400">Authenticated: {user?.role || 'Guest'}</span>
          </div>

          <div className="p-4 space-y-3">
            {roles.map((r) => (
              <div key={r.role} className="p-3.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] flex items-start gap-3">
                <span className="px-2.5 py-1 rounded-md bg-[#152747] text-white font-mono font-bold text-xs">
                  {r.role}
                </span>
                <p className="text-xs text-slate-600 mt-0.5 leading-relaxed">{r.permissions}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
