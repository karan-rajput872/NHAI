import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { AlertCircle, ArrowLeft, FolderPlus, Info } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import { PageHeader } from '../components/PageHeader';
import { Button, ErrorState } from '../components/ui';
import { useDprSession } from '../context/DprSessionContext';
import { PendingBackendEndpointError } from '../services/api';
import {
  createProject,
  PROJECTS_API_AVAILABLE,
} from '../services/projectService';
import type { CreateProjectRequest, ProjectMode } from '../types/project';

interface FormErrors {
  name?: string;
  nh_number?: string;
  state?: string;
  corridor_length_km?: string;
  project_mode?: string;
  consultant_name?: string;
}

function validateProjectForm(values: CreateProjectRequest): FormErrors {
  const errors: FormErrors = {};

  if (values.name.trim().length < 3) {
    errors.name = 'Project name must be at least 3 characters.';
  }

  if (!/^[A-Za-z0-9\-\s/]{2,24}$/.test(values.nh_number.trim())) {
    errors.nh_number = 'Enter a valid highway identifier (e.g., NH-44).';
  }

  if (values.state.trim().length < 2) {
    errors.state = 'State or regional office name is required.';
  }

  if (
    !Number.isFinite(values.corridor_length_km) ||
    values.corridor_length_km <= 0 ||
    values.corridor_length_km > 5000
  ) {
    errors.corridor_length_km =
      'Corridor length must be between 0.1 and 5,000 km.';
  }

  if (!(['EPC', 'HAM', 'BOT'] as const).includes(values.project_mode)) {
    errors.project_mode = 'Select EPC, HAM, or BOT.';
  }

  if (values.consultant_name.trim().length < 2) {
    errors.consultant_name = 'Consultant organization name is required.';
  }

  return errors;
}

export function ProjectNewPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { setActiveProjectId } = useDprSession();

  const [form, setForm] = useState<CreateProjectRequest>({
    name: '',
    nh_number: '',
    state: '',
    corridor_length_km: 0,
    project_mode: 'HAM',
    consultant_name: '',
  });
  const [lengthInput, setLengthInput] = useState('');
  const [fieldErrors, setFieldErrors] = useState<FormErrors>({});

  const mutation = useMutation({
    mutationFn: (payload: CreateProjectRequest) => createProject(payload),
    onSuccess: (created) => {
      setActiveProjectId(created.project_id);
      void queryClient.invalidateQueries({ queryKey: ['projects'] });
      navigate(`/projects/${created.project_id}`);
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const candidate: CreateProjectRequest = {
      ...form,
      name: form.name.trim(),
      nh_number: form.nh_number.trim().toUpperCase(),
      state: form.state.trim(),
      consultant_name: form.consultant_name.trim(),
      corridor_length_km: Number(lengthInput),
    };

    const errors = validateProjectForm(candidate);
    setFieldErrors(errors);

    if (Object.keys(errors).length > 0) {
      return;
    }

    mutation.mutate(candidate);
  };

  const isPending =
    !PROJECTS_API_AVAILABLE ||
    mutation.error instanceof PendingBackendEndpointError;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Register New DPR Project"
        description="Create a highway DPR appraisal workspace before uploading Main Report, BOQ, Schedules, and Drawings."
        badgeLabel={
          PROJECTS_API_AVAILABLE ? 'Live Integration' : 'Pending Backend API'
        }
        badgeTone={PROJECTS_API_AVAILABLE ? 'live' : 'pending'}
        actions={
          <Link to="/projects">
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<ArrowLeft className="h-3.5 w-3.5" />}
            >
              Back to Projects
            </Button>
          </Link>
        }
      />

      {!PROJECTS_API_AVAILABLE && (
        <div className="flex items-start gap-2.5 rounded-md border border-slate-200 bg-white px-4 py-3 text-xs text-slate-700 shadow-xs">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-blue-600" />
          <p>
            <strong>Backend Notice:</strong>{' '}
            <code className="rounded bg-slate-100 px-1 py-0.5 font-mono">
              POST /api/v1/projects
            </code>{' '}
            is not yet implemented on the backend. Client-side validation works
            below, and submission will report unavailable status without
            simulating project creation.
          </p>
        </div>
      )}

      <form
        noValidate
        onSubmit={handleSubmit}
        className="rounded-lg border border-slate-200 bg-white p-6 shadow-xs"
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label
              htmlFor="proj-name"
              className="block text-xs font-medium text-slate-700"
            >
              Project Name <span className="text-rose-600">*</span>
            </label>
            <input
              id="proj-name"
              type="text"
              placeholder="e.g., 4-Laning of NH-44 Section A"
              value={form.name}
              onChange={(e) => {
                setForm({ ...form, name: e.target.value });
                if (fieldErrors.name) {
                  setFieldErrors({ ...fieldErrors, name: undefined });
                }
              }}
              aria-invalid={Boolean(fieldErrors.name)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
            {fieldErrors.name && (
              <p className="mt-1 flex items-center gap-1 text-xs text-rose-600">
                <AlertCircle className="h-3.5 w-3.5" />
                {fieldErrors.name}
              </p>
            )}
          </div>

          <div>
            <label
              htmlFor="proj-nh"
              className="block text-xs font-medium text-slate-700"
            >
              NH Number <span className="text-rose-600">*</span>
            </label>
            <input
              id="proj-nh"
              type="text"
              placeholder="e.g., NH-44"
              value={form.nh_number}
              onChange={(e) => {
                setForm({ ...form, nh_number: e.target.value });
                if (fieldErrors.nh_number) {
                  setFieldErrors({ ...fieldErrors, nh_number: undefined });
                }
              }}
              aria-invalid={Boolean(fieldErrors.nh_number)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
            {fieldErrors.nh_number && (
              <p className="mt-1 flex items-center gap-1 text-xs text-rose-600">
                <AlertCircle className="h-3.5 w-3.5" />
                {fieldErrors.nh_number}
              </p>
            )}
          </div>

          <div>
            <label
              htmlFor="proj-state"
              className="block text-xs font-medium text-slate-700"
            >
              State <span className="text-rose-600">*</span>
            </label>
            <input
              id="proj-state"
              type="text"
              placeholder="e.g., Maharashtra"
              value={form.state}
              onChange={(e) => {
                setForm({ ...form, state: e.target.value });
                if (fieldErrors.state) {
                  setFieldErrors({ ...fieldErrors, state: undefined });
                }
              }}
              aria-invalid={Boolean(fieldErrors.state)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
            {fieldErrors.state && (
              <p className="mt-1 flex items-center gap-1 text-xs text-rose-600">
                <AlertCircle className="h-3.5 w-3.5" />
                {fieldErrors.state}
              </p>
            )}
          </div>

          <div>
            <label
              htmlFor="proj-length"
              className="block text-xs font-medium text-slate-700"
            >
              Corridor Length (km) <span className="text-rose-600">*</span>
            </label>
            <input
              id="proj-length"
              type="number"
              min={0.1}
              max={5000}
              step={0.1}
              placeholder="e.g., 42.5"
              value={lengthInput}
              onChange={(e) => {
                setLengthInput(e.target.value);
                if (fieldErrors.corridor_length_km) {
                  setFieldErrors({
                    ...fieldErrors,
                    corridor_length_km: undefined,
                  });
                }
              }}
              aria-invalid={Boolean(fieldErrors.corridor_length_km)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
            {fieldErrors.corridor_length_km && (
              <p className="mt-1 flex items-center gap-1 text-xs text-rose-600">
                <AlertCircle className="h-3.5 w-3.5" />
                {fieldErrors.corridor_length_km}
              </p>
            )}
          </div>

          <div>
            <label
              htmlFor="proj-mode"
              className="block text-xs font-medium text-slate-700"
            >
              Project Mode <span className="text-rose-600">*</span>
            </label>
            <select
              id="proj-mode"
              value={form.project_mode}
              onChange={(e) => {
                setForm({
                  ...form,
                  project_mode: e.target.value as ProjectMode,
                });
                if (fieldErrors.project_mode) {
                  setFieldErrors({ ...fieldErrors, project_mode: undefined });
                }
              }}
              className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            >
              <option value="EPC">EPC (Engineering, Procurement, Construction)</option>
              <option value="HAM">HAM (Hybrid Annuity Model)</option>
              <option value="BOT">BOT (Build-Operate-Transfer)</option>
            </select>
            {fieldErrors.project_mode && (
              <p className="mt-1 flex items-center gap-1 text-xs text-rose-600">
                <AlertCircle className="h-3.5 w-3.5" />
                {fieldErrors.project_mode}
              </p>
            )}
          </div>

          <div className="sm:col-span-2">
            <label
              htmlFor="proj-consultant"
              className="block text-xs font-medium text-slate-700"
            >
              Consultant Name <span className="text-rose-600">*</span>
            </label>
            <input
              id="proj-consultant"
              type="text"
              placeholder="e.g., Highway Engineering Consultants Pvt. Ltd."
              value={form.consultant_name}
              onChange={(e) => {
                setForm({ ...form, consultant_name: e.target.value });
                if (fieldErrors.consultant_name) {
                  setFieldErrors({
                    ...fieldErrors,
                    consultant_name: undefined,
                  });
                }
              }}
              aria-invalid={Boolean(fieldErrors.consultant_name)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
            />
            {fieldErrors.consultant_name && (
              <p className="mt-1 flex items-center gap-1 text-xs text-rose-600">
                <AlertCircle className="h-3.5 w-3.5" />
                {fieldErrors.consultant_name}
              </p>
            )}
          </div>
        </div>

        <div className="mt-6 flex items-center justify-end gap-3 border-t border-slate-100 pt-4">
          <Link to="/projects">
            <Button variant="secondary" size="md">
              Cancel
            </Button>
          </Link>
          <Button
            type="submit"
            variant="primary"
            size="md"
            loading={mutation.isPending}
            leftIcon={<FolderPlus className="h-4 w-4" />}
          >
            Create DPR Project
          </Button>
        </div>
      </form>

      {mutation.isError && (
        <ErrorState
          title={
            isPending
              ? 'Project Creation Unavailable (Pending Backend API)'
              : 'Failed to Create Project'
          }
          message={
            mutation.error instanceof Error
              ? mutation.error.message
              : 'Unable to submit project.'
          }
          isPendingBackend={isPending}
          requiredEndpoints={['POST /api/v1/projects']}
        />
      )}
    </div>
  );
}
