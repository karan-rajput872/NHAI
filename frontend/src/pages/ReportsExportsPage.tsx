import { FileDown } from 'lucide-react';
import { PageHeader } from '../components/PageHeader';
import {
  Button,
  DataTable,
  ErrorState,
  type DataTableColumn,
} from '../components/ui';
import { useDprSession } from '../context/DprSessionContext';

interface ReportDeliverable {
  format: string;
  title: string;
  description: string;
}

const REPORT_FORMATS: ReportDeliverable[] = [
  {
    format: 'PDF',
    title: 'Executive Engineering Appraisal Report',
    description:
      'Formatted summary of compliance score, critical findings, and cited pages.',
  },
  {
    format: 'DOCX',
    title: 'Detailed Observation Memo',
    description:
      'Editable Word memorandum for NHAI technical review committee circulation.',
  },
  {
    format: 'XLSX',
    title: 'BOQ Arithmetic & Rate Audit Sheet',
    description:
      'Line-by-line BOQ quantities, unit rates, computed totals, and variance flags.',
  },
  {
    format: 'JSON',
    title: 'Structured Machine-Readable Export',
    description:
      'Complete extraction and findings payload with EvidenceRef citations.',
  },
];

export function ReportsExportsPage() {
  const { backendOnline } = useDprSession();

  const columns: DataTableColumn<ReportDeliverable>[] = [
    {
      key: 'format',
      header: 'Format',
      render: (item) => (
        <span className="font-mono text-xs font-semibold text-slate-800">
          {item.format}
        </span>
      ),
    },
    {
      key: 'title',
      header: 'Deliverable',
      render: (item) => (
        <span className="font-medium text-slate-900">{item.title}</span>
      ),
    },
    {
      key: 'description',
      header: 'Scope',
      render: (item) => (
        <span className="text-xs text-slate-600">{item.description}</span>
      ),
    },
    {
      key: 'action',
      header: 'Action',
      align: 'right',
      render: () => (
        <Button
          variant="secondary"
          size="sm"
          disabled
          title="Requires GET /api/v1/projects/{project_id}/reports"
          leftIcon={<FileDown className="h-3.5 w-3.5" />}
        >
          Export
        </Button>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports & Exports"
        description="Generate and download formal DPR appraisal reports, BOQ audit workbooks, and structured datasets."
        badgeLabel="Pending Backend API"
        badgeTone="pending"
      />

      <DataTable
        columns={columns}
        data={REPORT_FORMATS}
        keyExtractor={(item) => item.format}
      />

      <ErrorState
        title="Automated Appraisal Report Generation — Pending Backend API"
        message="Backend report generation (app/reports/) is currently an unimplemented placeholder. Export buttons remain disabled until the report endpoint is delivered."
        isPendingBackend={backendOnline !== false}
        requiredEndpoints={[
          'GET /api/v1/projects/{project_id}/reports?format=json|pdf|docx|xlsx',
        ]}
      />
    </div>
  );
}
